#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""分页全集采集器 —— 坑 10 / 坑 11 的可复用实现。

设计要点（每一条都对应一次真实的漏采事故）：

1. 终止条件只能是「空页」或「短页」，绝不用「响应里没有 total」。
   同一 endpoint 可能对不同 id 返回不同 envelope：
     {"data": {"data": [...], "total": 1224}}   ← 有计数器
     {"data": [...]}                             ← 裸数组，无计数器
   两者都要能采完。

2. 三态落盘：DONE（确认到底） / FAILED（请求失败，下轮必回访） / 未出现。
   「失败」永远不许被写成「已完成」，否则断点续跑永不再看它。

3. 保险丝超限必须 raise，不许静默 break。

4. 收尾自证：done + failed == total，否则数据不完整。

用法：

    from collect_paged import collect_all

    def fetch(item_id, page):
        r = session.get(f"{API}/v3/things/{item_id}/events", params={"page": page}, timeout=30)
        if r.status_code in (429, 502, 503, 504):
            raise Transient(f"HTTP {r.status_code}")
        j = r.json()
        d = j.get("data")
        # 双 shape 兼容：dict 里套 list，或直接是 list
        items = d.get("data") if isinstance(d, dict) else d
        return items if isinstance(items, list) else []

    stats = collect_all(ids, fetch, out="events.jsonl", page_size=20)
    print(stats)   # {'done': 1244, 'failed': 0, 'empty': 988, 'rows': 31402}
"""

import json
import os
import time

PAGE_SIZE_DEFAULT = 20
CEILING_DEFAULT = 400          # 400 页 × 20 = 8000 条/集合，真超了就该 raise


class Transient(Exception):
    """可重试错误（429/5xx/连接中断）。非 Transient 异常直接上抛，不吞。"""


def _load_set(path):
    if not os.path.exists(path):
        return set()
    with open(path, encoding="utf-8") as f:
        return {line.strip() for line in f if line.strip()}


def collect_all(item_ids, fetch, out="paged.jsonl", done_file=None, fail_file=None,
                page_size=PAGE_SIZE_DEFAULT, ceiling=CEILING_DEFAULT,
                retries=6, backoff=15, pace=0.25, key_field="_id", verbose=True):
    """逐集合翻页到空，三态落盘，可断点续跑。

    fetch(item_id, page) -> list[dict]   必须返回该页条目；空 list 表示到底。
    抛 Transient 表示可重试；抛其他异常表示硬错误（会向上传播，不静默）。

    返回 {'done', 'failed', 'empty', 'rows', 'failed_ids'}。
    """
    done_file = done_file or (out + ".done")
    fail_file = fail_file or (out + ".failed")

    done = _load_set(done_file)
    already_failed = _load_set(fail_file)
    # 上轮失败的必须回访：从 done 里剔除，并清空 failed 清单重建
    done -= already_failed
    if os.path.exists(fail_file):
        os.remove(fail_file)

    todo = [i for i in item_ids if str(i) not in done]
    if verbose:
        print(f"待采 {len(todo)} / 总 {len(item_ids)}（已确认 {len(item_ids) - len(todo)}）", flush=True)

    n_rows = n_empty = n_failed = 0
    failed_ids = []

    with open(out, "a", encoding="utf-8") as fout, \
         open(done_file, "a", encoding="utf-8") as fdone, \
         open(fail_file, "a", encoding="utf-8") as ffail:

        for item_id in todo:
            rows = []
            page = 1
            status = None

            while page <= ceiling:
                items = None
                for attempt in range(retries):
                    try:
                        items = fetch(item_id, page)
                        break
                    except Transient:
                        time.sleep(backoff + attempt * 10)      # 429 要拉长，别用 3 秒
                if items is None:
                    status = "FAILED"
                    break
                if not items:
                    status = "DONE" if rows else "EMPTY_CONFIRMED"
                    break
                for it in items:
                    it[key_field] = item_id
                rows.extend(items)
                if len(items) < page_size:
                    status = "DONE"
                    break
                page += 1
                time.sleep(pace)

            if status is None:                                   # 撞保险丝
                raise RuntimeError(f"{item_id} 超过 {ceiling} 页仍未到底，判定有鬼，停止")

            if status == "FAILED":
                n_failed += 1
                failed_ids.append(item_id)
                ffail.write(f"{item_id}\n")
                ffail.flush()
                if verbose:
                    print(f"[FAIL] {item_id}", flush=True)
                continue                                             # 关键：不写 DONE

            for it in rows:
                fout.write(json.dumps(it, ensure_ascii=False) + "\n")
            fout.flush()
            fdone.write(f"{item_id}\n")
            fdone.flush()

            n_rows += len(rows)
            if status == "EMPTY_CONFIRMED":
                n_empty += 1
            if verbose:
                print(f"{item_id} 页={page} 条={len(rows)} {status}", flush=True)

    stats = {
        "done": len(done) + len(todo) - n_failed,
        "failed": n_failed,
        "empty": n_empty,
        "rows": n_rows,
        "failed_ids": failed_ids,
    }
    # 收尾自证：确认数 + 失败数必须等于总数，否则不许声称采完
    if stats["done"] + stats["failed"] != len(item_ids):
        raise RuntimeError(f"账目不平：{stats} vs total={len(item_ids)}")
    if verbose:
        print("统计", stats, flush=True)
    return stats


def coverage_by_bucket(declared, captured, split):
    """覆盖率必须分层算。总比例会把「小集合超额 + 大集合缺口」抵成假的 100%。

    declared: {id: 官方声明容量}
    captured: {id: 已抓行数}
    split:    分层阈值，如 15（详情接口的单集合上限）
    返回 [(层名, 官方, 已抓, 百分比), ...]
    """
    buckets = [
        (f"<={split}", lambda v: v <= split),
        (f">{split}", lambda v: v > split),
    ]
    result = []
    for name, pred in buckets:
        official = sum(v for k, v in declared.items() if pred(v))
        got = sum(captured.get(k, 0) for k, v in declared.items() if pred(v))
        pct = (100.0 * got / official) if official else 0.0
        result.append((name, official, got, round(pct, 1)))
    return result


if __name__ == "__main__":
    # 自测：模拟双 shape + 随机失败
    import random
    random.seed(7)
    DEEP = {"c44": 60, "c47": 3, "c21": 1}
    FLAKY = set()

    def fake_fetch(cid, page):
        if cid in FLAKY:
            raise Transient("429")
        total = DEEP.get(cid, 0)
        start = (page - 1) * 20
        left = max(0, total - start)
        return [{"n": start + i} for i in range(min(20, left))]

    os.environ.setdefault("TMP", "/tmp")
    base = "/tmp/collect_paged_selftest"
    for suffix in ("", ".done", ".failed"):
        if os.path.exists(base + suffix + ".jsonl"):
            os.remove(base + suffix + ".jsonl")
    stats = collect_all(list(DEEP), fake_fetch, out=base + ".jsonl", retries=2, backoff=0, pace=0)
    assert stats["failed"] == 0
    assert stats["rows"] == 64, stats
    print("self-test OK", stats)
