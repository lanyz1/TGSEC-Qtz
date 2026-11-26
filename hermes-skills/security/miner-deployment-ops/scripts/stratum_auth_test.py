#!/usr/bin/env python3
"""挖矿池 + 收款地址连通验证（不需要显卡）。

用法:
    python3 stratum_auth_test.py <host> <port> <wallet> [worker] [--tls|--plain]

判据:
    {"id":2,"result":true}          -> 地址被池子接受
    随后收到 mining.notify            -> 池子真在派活（job_id / target）
    result:false + error              -> 地址格式或 worker 名被拒
                                       （worker 名里不能带 / 或空格）

实测（2026-11）:
    prl.kryptex.network:8048 (TLS) + prl1... 地址 -> result:true + notify
"""
import socket, ssl, json, time, sys

def run(host, port, wallet, worker, use_tls=True, timeout=15):
    raw = socket.create_connection((host, port), timeout=timeout)
    if use_tls:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        s = ctx.wrap_socket(raw, server_hostname=host)
    else:
        s = raw
    s.settimeout(timeout)

    def send(obj):
        s.sendall((json.dumps(obj) + "\n").encode())

    def recv_lines(n, budget=12):
        buf, out, t0 = b"", [], time.time()
        while len(out) < n and time.time() - t0 < budget:
            try:
                chunk = s.recv(4096)
            except socket.timeout:
                break
            if not chunk:
                break
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                if line.strip():
                    out.append(line.decode("utf-8", "replace")[:300])
        return out

    send({"id": 1, "method": "mining.subscribe", "params": ["probe/1.0"]})
    sub = recv_lines(2)
    send({"id": 2, "method": "mining.authorize", "params": [f"{wallet}.{worker}", "x"]})
    auth = recv_lines(3)
    s.close()
    return sub, auth

if __name__ == "__main__":
    if len(sys.argv) < 4:
        print(__doc__)
        sys.exit(1)
    host, port, wallet = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    worker = sys.argv[4] if len(sys.argv) > 4 and not sys.argv[4].startswith("--") else "probe-01"
    tls = "--plain" not in sys.argv
    sub, auth = run(host, port, wallet, worker, tls)
    for l in sub:
        print("S>", l)
    for l in auth:
        print("S>", l)
    ok = any('"id":2' in l and 'true' in l for l in auth)
    note = any('mining.notify' in l for l in auth)
    print("VERDICT", "WALLET_OK" if ok else "WALLET_REJECTED", "JOBS_FLOWING" if note else "NO_JOB")
