#!/usr/bin/env python3
"""quic_probe.py — 真 QUIC 握手探测（HTTP/3 可用性）

为什么要单独一个脚本：
  UDP/443 收到乱字节静默是 RFC 9000 规定的行为，用 UDP 探测 100% 假阴性。
  唯一可信判据是跑真 QUIC 栈完成 Initial→Handshake。

依赖（与系统 python 绑定，不是 Hermes venv）：
  /usr/bin/python3 -c "import aioquic"    # 本机 = 1.8.0
  缺则：uv pip install --system --break-system-packages aioquic

用法：
  /usr/bin/python3 quic_probe.py <host> [--port 443] [--timeout 6] [--sni 域名]
"""
import argparse, asyncio, ssl, sys

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("host")
    ap.add_argument("--port", type=int, default=443)
    ap.add_argument("--timeout", type=float, default=6)
    ap.add_argument("--sni", default="")
    a = ap.parse_args()

    try:
        from aioquic.asyncio.client import connect
        from aioquic.asyncio.protocol import QuicConnectionProtocol
        from aioquic.h3.connection import H3_ALPN
        from aioquic.quic.configuration import QuicConfiguration
    except ImportError as e:
        print(f"[INVALID   ] aioquic 不可用（{e}）—— 用 /usr/bin/python3 跑本脚本")
        sys.exit(2)

    cfg = QuicConfiguration(is_client=True, alpn_protocols=H3_ALPN)
    cfg.verify_mode = ssl.CERT_NONE
    cfg.server_name = a.sni or a.host
    cfg.idle_timeout = a.timeout

    async def probe():
        try:
            async with connect(a.host, a.port, configuration=cfg,
                               create_protocol=QuicConnectionProtocol,
                               wait_connected=True) as proto:
                q = proto._quic
                print(f"[OK        ] QUIC 握手完成 h3 host={a.host}:{a.port} "
                      f"alpn={q.tls.alpn_negotiated} cid={q.host_cid.hex()[:16]}")
                return 0
        except asyncio.TimeoutError:
            print(f"[INVALID   ] 握手超时 {a.timeout}s —— 可能被丢、或该端点不开 QUIC（两者不可区分）")
            return 1
        except Exception as e:
            print(f"[NEG       ] 握手失败 {type(e).__name__}: {e}")
            return 1

    rc = asyncio.run(asyncio.wait_for(probe(), timeout=a.timeout + 2))
    sys.exit(rc if isinstance(rc, int) else 1)


if __name__ == "__main__":
    main()
