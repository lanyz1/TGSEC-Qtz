#!/usr/bin/env python3
"""多 SOCKS 出口 × 多账号并行收割社区/群组 activity 流水（成员列表截断时拿全量姓名）。
用法：填好 BASE/CREds/PORTS/资源列表来源后直接跑。断点续跑，进程杀了重跑不重扫。
实测：9 出口 × 9 账号，918 社区 apply+翻页 12 分钟跑完；单出口单号 100+ 分钟还撞 429。
"""
import json, os, re, threading, time, urllib.parse, urllib3, requests
urllib3.disable_warnings()

BASE = "https://target.example"            # 平台 base
UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) Mobile/15E148"
OUT = "_act_harvest.jsonl"                  # 收割结果（append 模式，去重键 pid+name+ts）
STATE = "_act_state.json"                   # 断点：{"done": [pid,...]}
SUF = re.compile(r"(加入了社区|加入了团队)$")  # 从 description 剥掉动作后缀得姓名

# 账号（phone + password，每账号配一个出口）
CREDS = [{"name": "acc1", "phone": "13800000001", "password": "xxx"},]
PORTS = [9050, 9051, 9052, 9053, 9054, 9055, 9056, 9057, 9058]  # 本地 SOCKS 端口，与 CREDS 等长
LOCK = threading.Lock()
PERSONS = {}  # (pid, uid) -> {"uid","name","role","comm"}  members/officers 的 uid↔真名，详情面唯一稳定给 uid 的地方


def make_worker(name, phone, pw, port):
    pr = {"http": "socks5h://127.0.0.1:%d" % port, "https": "socks5h://127.0.0.1:%d" % port}
    s = requests.Session(); s.verify = False; s.proxies = pr
    s.headers.update({"User-Agent": UA, "Accept": "application/json",
                      "Origin": BASE, "Referer": BASE + "/"})
    s.get(BASE + "/api/v1/session", timeout=40)
    tok = urllib.parse.unquote(s.cookies.get("XSRF-TOKEN") or "")
    s.post(BASE + "/api/v1/login", timeout=40,
           headers={"X-XSRF-TOKEN": tok, "Content-Type": "application/json"},
           json={"phone": phone, "password": pw})
    # 关键：login 会轮换 XSRF-TOKEN，必须重取，否则后续 POST 全 419
    tok = urllib.parse.unquote(s.cookies.get("XSRF-TOKEN") or "")
    s.headers["X-XSRF-TOKEN"] = tok
    return {"s": s, "tok": tok, "name": name, "port": port}


def call(w, method, path, params=None, js=None):
    s, tok = w["s"], w["tok"]
    for k in range(4):
        try:
            if method == "GET":
                g = s.get(BASE + "/api/v1" + path, params=params, timeout=45)
            else:
                g = s.post(BASE + "/api/v1" + path, json={} if js is None else js,
                           headers={"X-XSRF-TOKEN": tok, "Content-Type": "application/json"},
                           timeout=45)
            if g.status_code == 419:          # CSRF token 旧：刷新 /session 重试
                s.get(BASE + "/api/v1/session", timeout=40)
                tok = urllib.parse.unquote(s.cookies.get("XSRF-TOKEN") or "")
                s.headers["X-XSRF-TOKEN"] = tok; w["tok"] = tok
                time.sleep(1); continue
            if g.status_code == 429:          # 本出口限流，退避重试
                time.sleep(12 + k * 6); continue
            return g
        except Exception:
            time.sleep(2 + k)
    return None


def harvest(w, todo, idx, done, have, fh, cnt, t0):
    while True:
        with LOCK:
            if idx["i"] >= len(todo): return
            item = todo[idx["i"]]; idx["i"] += 1
        pid = item["pid"]
        a = call(w, "POST", "/v3/communities/%s/apply" % pid)   # 空 body 免审核入会
        if a is None or a.status_code not in (200, 201):
            with LOCK:
                done.add(pid)
            time.sleep(1.2); continue
        time.sleep(1.2)                                          # apply 间隔压在限流线下
        # 详情：members[15]{id,name} + officers[8]{role,id,name} —— uid↔真名的主来源
        # apply 后有 1–5s 传播延迟，紧跟的 GET 会 404，必须重试；404 不等于解散
        for k in range(6):
            d = call(w, "GET", "/v3/communities/%s" % pid)
            if d is not None and d.status_code == 200:
                dj = (d.json() or {}).get("data") or {}
                rows_p = [(m.get("id"), (m.get("name") or "").strip(), "member")
                          for m in (dj.get("members") or [])]
                rows_p += [(o.get("id"), (o.get("name") or "").strip(), o.get("role") or "officer")
                           for o in (dj.get("officers") or [])]
                with LOCK:
                    for uid, nm, role in rows_p:
                        if uid and nm:
                            PERSONS[(pid, uid)] = {"pid": pid, "comm": item["name"], "uid": uid,
                                                   "name": nm, "role": role}
                break
            if k == 2:                                           # 迟迟不 200：补一次 apply 再等
                call(w, "POST", "/v3/communities/%s/apply" % pid)
            time.sleep(2.0 + k * 0.5)
        g = call(w, "GET", "/v3/communities/%s/activity" % pid, params={"page": 1})
        if g is None or g.status_code != 200:
            with LOCK:
                done.add(pid)
            continue
        j = g.json(); last = int(j.get("last_page") or 1)
        rows = list(j.get("data") or [])
        for pg in range(2, last + 1):
            gg = call(w, "GET", "/v3/communities/%s/activity" % pid, params={"page": pg})
            if gg is None or gg.status_code != 200: break
            rows.extend(gg.json().get("data") or [])
        with LOCK:
            for r in rows:
                desc = (r.get("description") or "").strip()
                nm = SUF.sub("", desc).strip()
                key = (pid, nm, r.get("occurred_at"))
                if key in have: continue
                have.add(key)
                fh.write(json.dumps({"pid": pid, "comm": item["name"], "kind": r.get("kind"),
                                     "name": nm, "raw": desc, "amount": r.get("amount"),
                                     "ts": r.get("occurred_at")}, ensure_ascii=False) + "\n")
                cnt["new"] += 1
            done.add(pid); cnt["ok"] += 1
            if cnt["ok"] % 20 == 0:
                fh.flush()
                json.dump({"done": sorted(done)}, open(STATE, "w"))
                print("ok %d new %d left %d el %ds" % (cnt["ok"], cnt["new"],
                      len(todo) - idx["i"], int(time.time() - t0)), flush=True)


def main():
    # 资源列表：{"pid": ..., "name": ..., "mc": ...}，按 mc 降序
    comms = json.load(open("_comm_list.json", encoding="utf-8"))
    comms.sort(key=lambda z: -(z.get("mc") or 0))
    st = json.load(open(STATE, encoding="utf-8")) if os.path.exists(STATE) else {}
    done = set(st.get("done") or [])
    have = set()
    if os.path.exists(OUT):
        for ln in open(OUT, encoding="utf-8"):
            try:
                d = json.loads(ln); have.add((d["pid"], d.get("name"), d.get("ts")))
            except Exception:
                pass
    todo = [c for c in comms if c["pid"] not in done]
    workers = []
    for i, c in enumerate(CREDS):
        w = make_worker(c["name"], c["phone"], c["password"], PORTS[i])
        workers.append(w); time.sleep(0.5)
    idx, cnt, t0 = {"i": 0}, {"new": 0, "ok": 0}, time.time()
    fh = open(OUT, "a", encoding="utf-8")
    ths = [threading.Thread(target=harvest, args=(w, todo, idx, done, have, fh, cnt, t0),
                            daemon=True) for w in workers]
    for t in ths: t.start()
    for t in ths: t.join()
    fh.close(); json.dump({"done": sorted(done)}, open(STATE, "w"))
    # uid↔真名落盘：与 activity 的姓名集合是两个口径，交付时分开报
    if PERSONS:
        json.dump(list(PERSONS.values()), open("_persons_uid_name.json", "w"), ensure_ascii=False, indent=1)
        print("persons %d" % len(PERSONS))
    print("DONE ok %d new %d" % (cnt["ok"], cnt["new"]))


if __name__ == "__main__":
    main()
