#!/usr/bin/env python3
"""扫 zmengzhu 直播房间号段 → 找目标盘的历史场次 → 全量拉聊天 → 提取姓名/手机号/团队前缀。

用法:
  python3 room_scan_and_extract.py --host-name 富民 --channel-uid 38735640 \
      --start 46458000 --end 46470106 --out ./zm_out

要点:
- chat11-api.zmengzhu.com/room/history/msg 完全无鉴权，带直播域 Referer 即可
- roomId 是全平台递增的，扫段必撚到别家直播间，用 host 名/channel_uid 过滤
- limit 最大 100，offset 翻页；开会中同一 room 会持续追加（用 id 去重）
"""
import argparse, json, os, re, ssl, time, concurrent.futures, urllib.request

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE
UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Mobile/15E148"
REF = "https://app2n28m0.ruizaiyun.com/"
API = "https://chat11-api.zmengzhu.com/room/history/msg"


def hist(room, limit=100, offset=0, timeout=15):
    u = f"{API}?room={room}&limit={limit}&offset={offset}&_={int(time.time()*1000)}"
    try:
        req = urllib.request.Request(u, headers={"User-Agent": UA, "Referer": REF})
        return json.loads(urllib.request.urlopen(req, timeout=timeout, context=CTX).read()).get("data") or []
    except Exception:
        return []


def probe(room, host_name, channel_uid):
    d = hist(room, limit=100)
    if not d:
        return None
    for m in d:
        if (channel_uid and str(m.get("user_id")) == str(channel_uid)) or \
           (host_name and host_name in str(m.get("user_name") or "")):
            return room
    return None


def full_fetch(room):
    out, off = [], 0
    while True:
        d = hist(room, limit=100, offset=off)
        if not d:
            break
        out += d
        off += len(d)
        if len(d) < 100:
            break
    return out


def text_of(m):
    c = m.get("content", "")
    try:
        j = json.loads(c) if isinstance(c, str) else c
        return str(j.get("text") or j.get("content") or "")
    except Exception:
        return str(c)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", type=int, required=True)
    ap.add_argument("--end", type=int, required=True)
    ap.add_argument("--host-name", default="富民", help="主播名/盘名关键字")
    ap.add_argument("--channel-uid", default="", help="playInfo.channel_uid")
    ap.add_argument("--out", default="./zm_out")
    ap.add_argument("--threads", type=int, default=25)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    rooms = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=a.threads) as ex:
        futs = {ex.submit(probe, r, a.host_name, a.channel_uid): r for r in range(a.start, a.end + 1)}
        for f in concurrent.futures.as_completed(futs):
            r = f.result()
            if r:
                rooms.append(r)
                print("[room]", r, flush=True)
    rooms.sort()

    msgs = []
    for r in rooms:
        got = full_fetch(r)
        for m in got:
            m["_room"] = r
        msgs += got
        print(f"[fetch] {r}: {len(got)} msgs", flush=True)

    # 去重
    seen, uniq = set(), []
    for m in msgs:
        k = m.get("id") or id(m)
        if k in seen:
            continue
        seen.add(k)
        uniq.append(m)

    names, phones, pairs = {}, {}, {}
    for m in uniq:
        n = str(m.get("user_name") or "")
        t = text_of(m)
        if n and m.get("user_role") == "user":
            names[n] = names.get(n, 0) + 1
        if re.fullmatch(r"1[3-9]\d{9}", n):
            phones[n] = n
        for p in re.findall(r"1[3-9]\d{9}", n):
            phones[p] = n
        for p in re.findall(r"1[3-9]\d{9}", t):
            phones[p] = n
        for mm in re.finditer(r"([\u4e00-\u9fa5]{2,5})(1[3-9]\d{9})", t):
            pairs[mm.group(2)] = mm.group(1)

    json.dump(uniq, open(os.path.join(a.out, "zm_chat_all.json"), "w"), ensure_ascii=False)
    json.dump({"names": names, "phones": phones, "pairs": pairs},
              open(os.path.join(a.out, "zm_pii.json"), "w"), ensure_ascii=False, indent=1)
    print(f"rooms={len(rooms)} msgs={len(uniq)} names={len(names)} phones={len(phones)} pairs={len(pairs)}")


if __name__ == "__main__":
    main()
