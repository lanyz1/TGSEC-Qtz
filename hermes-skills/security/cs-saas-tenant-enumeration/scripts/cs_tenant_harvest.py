#!/usr/bin/env python3
"""客服 SaaS 多租户枚举：租户表 → 坐席表 → 每租户欢迎语/toAgentID/URL。

用法:
  python3 cs_tenant_harvest.py --base https://<host> --out loot/cs_saas.json
  # 可选：--proxy socks5h://127.0.0.1:9060   （CDN 封本机 IP 时走代理）
  # 可选：--position zgmkf --position ztkf  （只跑指定租户；默认全跑）
  # 可选：--op op1                         （operationID header 值，任意）

产出 JSON:
  {positions:[...], agents:[...], greetings:{positionID:{userID,conv,msgs:[...],toAgentIDs:[],urls:[]}}}

纪律：一租户一个访客，串行、带 sleep；别高并发（欢迎语是固定的，快也没用）。
"""
import argparse, json, os, re, subprocess, sys, time


def make_curl(proxy):
    def curl(args, timeout=20):
        cmd = ["curl", "-sk", "-m", str(timeout)]
        if proxy:
            cmd += ["-x", proxy]
        cmd += args
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 8)
        return r.stdout
    return curl


def post(curl, base, path, body, tok=None, op="op1"):
    a = ["-X", "POST", "-H", "Content-Type: application/json", "-H", f"operationID: {op}"]
    if tok:
        a += ["-H", f"token: {tok}"]
    a += ["-d", json.dumps(body), base + path]
    raw = curl(a)
    try:
        return json.loads(raw)
    except Exception:
        return {"_raw": raw[:400]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, help="https://<host>（不带 /customer-api）")
    ap.add_argument("--out", default="loot/cs_saas.json")
    ap.add_argument("--proxy", default=os.environ.get("CSPROXY", ""))
    ap.add_argument("--op", default="op1")
    ap.add_argument("--position", action="append", default=None)
    ap.add_argument("--sleep", type=float, default=0.5)
    args = ap.parse_args()

    curl = make_curl(args.proxy)
    B = args.base.rstrip("/")
    API = B + "/customer-api"
    IMM = B + "/api"

    out = {"base": B, "positions": [], "agents": [], "greetings": {}}

    # 0) 先用 default 拿一个访客 token（两条泄漏端点不严格要求，但带上更稳）
    boot = post(curl, API, "/user/register_temp_user",
                {"positionID": "default", "platformID": 5, "language": "zh"}, op=args.op)
    tok = (boot.get("data") or {}).get("token", "")
    print(f"[boot] register_temp_user(default) -> errCode={boot.get('errCode')} token={'yes' if tok else 'no'}")

    # 1) 租户表 = 品牌名总表
    pos = post(curl, API, "/position/list",
               {"pagination": {"pageNumber": 1, "showNumber": 200}}, tok, args.op)
    positions = ((pos.get("data") or {}).get("positions") or [])
    out["positions"] = positions
    print(f"[positions] total={((pos.get('data') or {}).get('total'))} got={len(positions)}")
    for p in positions:
        print(f"   {p.get('positionID',''):<22} {p.get('positionName','')!r} status={p.get('status')}")

    # 2) 坐席表
    ag = post(curl, API, "/agent/list",
              {"pagination": {"pageNumber": 1, "showNumber": 200}}, tok, args.op)
    agents = []
    for it in ((ag.get("data") or {}).get("agents") or []):
        agents.append(it.get("agent", it))
    out["agents"] = agents
    print(f"[agents] total={((ag.get('data') or {}).get('total'))} got={len(agents)}")
    for a in agents:
        print(f"   {a.get('userID',''):<22} name={a.get('name','')!r:22} nick={a.get('nickname','')!r:16} pos={a.get('positionID','')}")

    # 3) 逐租户抓欢迎语 / toAgentID / URL
    targets = args.position or [p.get("positionID") for p in positions if p.get("positionID")]
    for pid in targets:
        reg = post(curl, API, "/user/register_temp_user",
                   {"positionID": pid, "platformID": 5, "language": "zh"}, op=args.op)
        d = reg.get("data") or {}
        if not d.get("token"):
            print(f"[greet] {pid:14} REG FAIL {str(reg)[:90]}")
            continue
        t, uid, conv = d["token"], d.get("userID", ""), d.get("conversationID", "")
        time.sleep(args.sleep)
        sm = post(curl, IMM, "/msg/search_msg",
                  {"userID": uid, "conversationID": conv, "pageNumber": 1, "showNumber": 10}, t, args.op)
        msgs = []
        for it in ((sm.get("data") or {}).get("chatLogs") or []):
            c = it.get("chatLog", it)
            msgs.append({"from": c.get("sendID"), "nick": c.get("senderNickname"),
                         "type": c.get("contentType"), "content": c.get("content")})
        blob = " ".join(str(m.get("content") or "") for m in msgs)
        to_agents = sorted(set(re.findall(r'toAgentID\\"?\s*:\s*\\"?([^"\\]+)', blob)))
        urls = sorted(set(re.findall(r'https?://[a-zA-Z0-9._/-]{6,90}', blob)))
        out["greetings"][pid] = {"userID": uid, "conv": conv, "msgs": msgs,
                                 "toAgentIDs": to_agents, "urls": urls}
        print(f"[greet] {pid:14} msgs={len(msgs):2} toAgentID={to_agents} urls={urls[:2]}")
        time.sleep(args.sleep)

    os.makedirs(os.path.dirname(os.path.abspath(args.out)) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"\n[done] -> {args.out}  positions={len(out['positions'])} agents={len(out['agents'])} greetings={len(out['greetings'])}")


if __name__ == "__main__":
    sys.exit(main())
