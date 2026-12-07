#!/usr/bin/env python3
"""conn_matrix.py — 连通性六层矩阵探针（stdlib only）

设计原则（对应 connectivity-exhaustion-proof 主卡）：
  1. 结果三分：OK / NEG / INVALID，永不混用；INVALID 不计入 NEG。
  2. 每组必带对照：死端口（随机高位）+ 本地阳性（127.0.0.1 必开端口）。
  3. 多次采样，给 min/median/max 与成功率；不稳定单列 INTERMITTENT。
  4. 本地资源（conntrack / TIME_WAIT / 句柄）先体检，避免本地假 filtered。

用法：
  python3 conn_matrix.py TARGET [--ports 22,80,443] [--udp 53,123]
      [--sni example.com] [--samples 3] [--timeout 3] [--json out.json] [--no-mtu]
"""
import argparse, json, os, random, socket, ssl, struct, subprocess, sys, time

OK, NEG, INVALID, INTER = "OK", "NEG", "INVALID", "INTERMITTENT"
R = {}          # 结果树
T0 = time.time()


def rec(section, key, status, detail, **extra):
    R.setdefault(section, {})[key] = dict(status=status, detail=detail, **extra)
    print(f"[{status:10}] {section}/{key}: {detail}")


# ---------- 0. 本地体检 ----------
def local_health():
    h = {}
    try:
        c = open("/proc/sys/net/netfilter/nf_conntrack_count").read().strip()
        m = open("/proc/sys/net/netfilter/nf_conntrack_max").read().strip()
        h["conntrack"] = f"{c}/{m}"
        if int(c) > int(m) * 0.9:
            rec("local", "conntrack", INVALID, f"{c}/{m} 接近上限，本轮结论可能作废")
        else:
            rec("local", "conntrack", OK, f"{c}/{m}")
    except Exception:
        h["conntrack"] = "n/a"
        rec("local", "conntrack", INVALID, "不可读（非 Linux 或无权限）")
    try:
        out = subprocess.run(["ss", "-s"], capture_output=True, text=True, timeout=5).stdout
        tw = [l for l in out.splitlines() if "timewait" in l.lower()]
        if tw:
            print("    ss: " + tw[0].strip())
            h["ss"] = tw[0].strip()
    except Exception:
        pass
    try:
        h["nofile"] = str(__import__("resource").getrlimit(__import__("resource").RLIMIT_NOFILE)[0])
    except Exception:
        h["nofile"] = "n/a"
    print()
    return h


# ---------- 1. DNS ----------
def dns_lookup(name):
    """区分 NXDOMAIN / SERVFAIL / NOERROR-empty —— 三者结论完全不同。"""
    if not name:
        return
    for qtype in ("A", "AAAA"):
        try:
            out = subprocess.run(["dig", "+time=2", "+tries=1", "+short", qtype, name],
                                 capture_output=True, text=True, timeout=8).stdout.strip()
            ans = [l for l in out.splitlines() if l and not l.startswith(";")]
            if ans:
                rec("dns", qtype, OK, ",".join(ans[:4]))
            else:
                st = subprocess.run(["dig", "+time=2", "+tries=1", name, qtype],
                                    capture_output=True, text=True, timeout=8).stdout
                if "NXDOMAIN" in st:
                    rec("dns", qtype, NEG, "NXDOMAIN（名字不存在）")
                elif "SERVFAIL" in st:
                    rec("dns", qtype, INVALID, "SERVFAIL（解析器/上游故障，结论不成立）")
                elif "status: NOERROR" in st:
                    rec("dns", qtype, NEG, "NOERROR 但无记录（该类型不存在）")
                else:
                    rec("dns", qtype, INVALID, "dig 无可用判读")
        except FileNotFoundError:
            try:
                inf = socket.getaddrinfo(name, None, socket.AF_INET6 if qtype == "AAAA" else socket.AF_INET)
                rec("dns", qtype, OK, ",".join(sorted({i[4][0] for i in inf}))[:200])
            except socket.gaierror as e:
                rec("dns", qtype, NEG, f"getaddrinfo 失败 {e}（无 dig，粒度不足以区分 NXDOMAIN/SERVFAIL）")
        except Exception as e:
            rec("dns", qtype, INVALID, f"{type(e).__name__}: {e}")
    print()


# ---------- 2. TCP ----------
def tcp_once(ip, port, fam, timeout):
    """返回 (state, ms, err)。state ∈ OPEN / CLOSED / FILTERED / INVALID"""
    s = socket.socket(fam, socket.SOCK_STREAM)
    s.settimeout(timeout)
    t = time.perf_counter()
    try:
        s.connect((ip, port))
        dt = (time.perf_counter() - t) * 1000
        return "OPEN", dt, ""
    except ConnectionRefusedError:
        dt = (time.perf_counter() - t) * 1000
        return "CLOSED", dt, "RST"
    except socket.timeout:
        return "FILTERED", (time.perf_counter() - t) * 1000, "timeout"
    except OSError as e:
        code = getattr(e, "errno", None)
        # 本地资源/路由错误 -> 探测无效，不是目标否
        if code in (99, 101, 105, 113, 23, 24):        # EADDRNOTAVAIL ENETUNREACH ENOBUFS EHOSTUNREACH ENFILE EMFILE
            return "INVALID", (time.perf_counter() - t) * 1000, f"local errno={code}"
        return "FILTERED", (time.perf_counter() - t) * 1000, f"errno={code}"
    finally:
        s.close()


def tcp_matrix(ips, ports, samples, timeout):
    if not ips or not ports:
        return
    for fam, ip in ips:
        famname = "v6" if fam == socket.AF_INET6 else "v4"
        for port in ports:
            res = [tcp_once(ip, port, fam, timeout) for _ in range(samples)]
            states = {r[0] for r in res}
            times = sorted(r[1] for r in res if r[0] == "OPEN")
            key = f"{famname}:{port}"
            if states == {"OPEN"}:
                st = OK
                d = f"open rtt min/med/max={times[0]:.0f}/{times[len(times)//2]:.0f}/{times[-1]:.0f}ms"
            elif states == {"CLOSED"}:
                st, d = NEG, "closed（RST）— 主机活，端口无监听"
            elif states == {"FILTERED"}:
                st, d = NEG, "filtered（零响应）— 防火墙 DROP 或白名单不含本机"
            elif "INVALID" in states:
                st, d = INVALID, "本地资源/路由错误：" + ",".join({r[2] for r in res if r[2]})
            else:
                st, d = INTER, "多次采样不一致：" + ",".join(sorted(states))
            rec("tcp", key, st, d, samples=[r[0] for r in res])
    print()


# ---------- 3. 对照 ----------
def controls(ips, timeout, alive_port):
    """死端口 + 本地阳性。缺这组，上面所有 NEG 都不算数。"""
    dead = random.randrange(20000, 60000)
    for fam, ip in ips[:1]:
        st, _, err = tcp_once(ip, dead, fam, timeout)
        if st == "OPEN":
            rec("control", "dead_port", INVALID, f"{ip}:{dead} 竟然 open —— 中间层撒谎，本批结论作废")
        elif st == "CLOSED":
            rec("control", "dead_port", OK, f"{ip}:{dead} RST（路径诚实）")
        elif st == "FILTERED":
            rec("control", "dead_port", OK, f"{ip}:{dead} 静默（与目标 DROP 行为一致，对照组成立）")
        else:
            rec("control", "dead_port", INVALID, f"{err}")
    st, _, _ = tcp_once("127.0.0.1", alive_port, socket.AF_INET, timeout)
    rec("control", "local_positive", OK if st == "OPEN" else INVALID,
        f"127.0.0.1:{alive_port} -> {st}（脚本链路自检）")
    print()


# ---------- 4. TLS / SNI / ALPN ----------
def tls_check(ip, port, sni, timeout, fam):
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    try:
        ctx.set_alpn_protocols(["h2", "http/1.1"])
    except Exception:
        pass
    s = socket.socket(fam, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect((ip, port))
        ss = ctx.wrap_socket(s, server_hostname=sni or None)
        ver = ss.version()
        alpn = ss.selected_alpn_protocol()
        der = ss.getpeercert(binary_form=True)
        cert = ss.getpeercert() or {}
        cn = ""
        for tup in cert.get("subject", ()):
            for k, v in tup:
                if k == "commonName":
                    cn = v
        san = []
        for k, v in cert.get("subjectAltName", ()):
            san.append(v)
        rec("tls", f"{ip}:{port}", OK,
            f"{ver} alpn={alpn or 'none'} cn={cn or '(无/自签)'} san={','.join(san[:5]) or '-'}",
            der_sha1_prefix=der[:8].hex() if der else "")
        if sni and cn and sni.split(".")[0] not in cn and not any(sni in x for x in san):
            rec("tls", "sni_match", NEG, f"证书不含 {sni} ⇒ 该 SNI 未在此 IP 配置（回默认 vhost）")
        elif sni:
            rec("tls", "sni_match", OK, f"证书覆盖 {sni}")
        if alpn is None:
            rec("tls", "alpn", INVALID, "服务端未选 ALPN（可能不支持 h2 或直接忽略）")
        ss.close()
    except ssl.SSLError as e:
        rec("tls", f"{ip}:{port}", NEG, f"TLS 握手失败 {e}（明文端口/协议不符/被重置）")
    except socket.timeout:
        rec("tls", f"{ip}:{port}", NEG, "TLS 握手超时（注意：ClientHello 卡住 = 疑似 MTU 黑洞，见 --no-mtu 段）")
    except OSError as e:
        rec("tls", f"{ip}:{port}", INVALID, f"{type(e).__name__}: {e}")
    print()


# ---------- 5. UDP（真实协议包） ----------
def dns_packet(qname, txid=None):
    txid = txid or random.randrange(0, 65535)
    flags = 0x0100                                  # RD=1
    q = b"".join(bytes([len(p)]) + p.encode() for p in qname.split(".")) + b"\x00"
    return struct.pack("!HHHHHH", txid, flags, 1, 0, 0, 0) + q + struct.pack("!HH", 1, 1), txid


def udp_check(ip, port, timeout, fam, qname, tries=3):
    """按端口选真实协议包；空包/乱包对任何服务都不回，用它只能制造假阴性。"""
    if port == 53 and qname:
        pkt, txid = dns_packet(qname)
        kind = "DNS 查询"
    elif port == 123:
        pkt, txid, kind = b"\x1b" + b"\x00" * 47, None, "NTP 客户端包(48B)"
    elif port == 161:
        rec("udp", f"{ip}:{port}", INVALID,
            "SNMP 需正确 BER/community，本脚本不构造 —— 用 `snmpget -v2c -c public -t 2 -r 0` 单独测")
        return
    else:
        pkt, txid, kind = b"\x00" * 8, None, "裸 8 字节(非标准协议，静默不可判)"
    last = None
    for _ in range(max(1, tries)):
        try:
            s = socket.socket(fam, socket.SOCK_DGRAM)
            s.settimeout(timeout)
            s.sendto(pkt, (ip, port))
            data, src = s.recvfrom(4096)
            if txid is not None:
                got = struct.unpack("!H", data[:2])[0]
                if got != txid:
                    last = ("INVALID", "回包 txid 不匹配（缓存/串包）")
                    continue
                rcode = data[3] & 0x0F
                names = {0: "NOERROR", 2: "SERVFAIL", 3: "NXDOMAIN", 5: "REFUSED"}
                rec("udp", f"{ip}:{port}", OK,
                    f"{kind} {len(data)}B rcode={names.get(rcode, rcode)} from={src[0]}")
                return
            rec("udp", f"{ip}:{port}", OK, f"{kind} {len(data)}B from={src[0]}")
            return
        except socket.timeout:
            last = ("INVALID", f"{kind} 静默 — DROP / 应用不回 / ICMP 限速，三者不可区分")
        except ConnectionRefusedError:
            rec("udp", f"{ip}:{port}", NEG, "ICMP port unreachable — 包到了主机，端口无监听")
            return
        except OSError as e:
            last = ("INVALID", f"{type(e).__name__}: {e}")
    rec("udp", f"{ip}:{port}", last[0], f"{last[1]}（{tries} 次）")
    print()


def udp_control(ip, fam, timeout):
    """UDP 死端口对照：判 ICMP 路径是否可用。ICMP 被禁时，任何 UDP 静默都更不可判。"""
    dead = random.randrange(20000, 60000)
    s = socket.socket(fam, socket.SOCK_DGRAM)
    s.settimeout(timeout)
    try:
        s.sendto(b"\x00" * 8, (ip, dead))
        s.recvfrom(64)
        rec("control", "udp_dead_port", INVALID, f"{ip}:{dead} 竟有回包 —— 该路径不可信")
    except ConnectionRefusedError:
        rec("control", "udp_dead_port", OK, f"{ip}:{dead} 回 ICMP unreachable（ICMP 路径通，UDP 否可判）")
    except socket.timeout:
        rec("control", "udp_dead_port", INVALID, f"{ip}:{dead} 静默（ICMP 被禁：UDP 静默无从判读）")
    except OSError as e:
        rec("control", "udp_dead_port", INVALID, f"{type(e).__name__}: {e}")
    finally:
        s.close()
    print()


# ---------- 6. MTU ----------
def mtu_probe(ip, timeout):
    if subprocess.run(["sh", "-c", "command -v ping"], capture_output=True).returncode:
        rec("mtu", ip, INVALID, "无 ping 命令")
        return
    lo, hi = 1200, 1500
    best = None
    for size in (1472, 1400, 1380, 1300, 1200):
        r = subprocess.run(["ping", "-M", "do", "-s", str(size), "-c", "1", "-W", str(timeout), ip],
                           capture_output=True, text=True)
        if r.returncode == 0:
            best = size + 28
            break
    if best:
        rec("mtu", ip, OK, f"path MTU >= {best}")
    else:
        rec("mtu", ip, INVALID,
            "全尺寸均失败 —— ICMP 被禁 或 MTU<1228；改用应用层大小包对比（见 references §4）")
    print()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("target")
    ap.add_argument("--ports", default="22,80,443")
    ap.add_argument("--udp", default="53")
    ap.add_argument("--sni", default="")
    ap.add_argument("--samples", type=int, default=3)
    ap.add_argument("--timeout", type=float, default=3)
    ap.add_argument("--json", default="")
    ap.add_argument("--no-mtu", action="store_true")
    ap.add_argument("--local-port", type=int, default=22, help="本地阳性对照端口（127.0.0.1）")
    a = ap.parse_args()

    print(f"== conn_matrix {a.target}  samples={a.samples} timeout={a.timeout}s ==")
    R["meta"] = dict(target=a.target, ts=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), args=vars(a))
    R["_local_health"] = local_health()

    # 解析目标
    ips = []
    try:
        for fam, _, _, _, sa in socket.getaddrinfo(a.target, None):
            if (fam, sa[0]) not in ips:
                ips.append((fam, sa[0]))
    except socket.gaierror as e:
        rec("resolve", a.target, NEG, f"解析失败 {e}（目标名本身不可解析）")
        ips = []
    if a.target.replace(".", "").isdigit():
        ips = [(socket.AF_INET, a.target)]
    print(f"    resolved: {ips}\n")

    dns_lookup(a.target if not a.target.replace('.', '').isdigit() else "")
    ports = [int(p) for p in a.ports.split(",") if p.strip()]
    tcp_matrix(ips, ports, a.samples, a.timeout)
    controls(ips, a.timeout, a.local_port)

    for fam, ip in ips:
        if 443 in ports:
            tls_check(ip, 443, a.sni or (a.target if not a.target.replace('.', '').isdigit() else ""),
                      a.timeout, fam)
    for fam, ip in ips[:1]:
        udp_control(ip, fam, a.timeout)
        for p in [int(x) for x in a.udp.split(",") if x.strip()]:
            udp_check(ip, p, a.timeout, fam, a.sni or a.target)
    if not a.no_mtu and ips:
        mtu_probe(ips[0][1], a.timeout)

    # 汇总
    cnt_t, cnt_c = {}, {}
    for sec, d in R.items():
        if sec.startswith("_") or sec == "meta":
            continue
        tgt = cnt_c if sec in ("control", "local") else cnt_t
        for k, v in d.items():
            if not isinstance(v, dict) or "status" not in v:
                continue
            tgt[v["status"]] = tgt.get(v["status"], 0) + 1
    print("== 汇总 ==")
    for label, c in (("target", cnt_t), ("control", cnt_c)):
        line = "  ".join(f"{k}={c[k]}" for k in (OK, NEG, INTER, INVALID) if c.get(k))
        print(f"  {label:8} {line or '-'}")
    print(f"  耗时 {time.time()-T0:.1f}s")
    if cnt_t.get(INVALID):
        print("  ⚠ 目标侧存在 INVALID：这些类目未测出结论，不得写入「否」")
    if cnt_c.get(INVALID):
        print("  ⚠ 对照组存在 INVALID（多为 ICMP 被禁）→ 该目标的 UDP 静默类结论一律写「未测」，不得写「关」")

    if a.json:
        with open(a.json, "w") as f:
            json.dump(R, f, ensure_ascii=False, indent=2)
        print(f"  json -> {a.json}")


if __name__ == "__main__":
    main()
