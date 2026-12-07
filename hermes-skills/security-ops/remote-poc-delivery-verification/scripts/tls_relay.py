import socket, ssl, threading

# Local TLS bridge for raw-socket PoCs aimed at a TLS-only / SNI-routed vhost.
# Usage: edit LISTEN/TARGET/SNI, run `python3 tls_relay.py`, then point the PoC
# at 127.0.0.1:<LISTEN_PORT>. Verify the relay first with a known endpoint:
#   curl -sS http://127.0.0.1:19321/<known-path>

LISTEN = ('127.0.0.1', 19321)
TARGET = ('203.0.113.10', 443)   # target IP, port 443
SNI = 'vuln.example.com'          # the vhost that carries the vulnerable config

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE


def handle(client):
    try:
        up = ctx.wrap_socket(socket.create_connection(TARGET, timeout=8),
                             server_hostname=SNI)
    except Exception:
        client.close()
        return

    def relay(a, b):
        try:
            while True:
                data = a.recv(65536)
                if not data:
                    break
                b.sendall(data)
        except Exception:
            pass
        finally:
            try:
                b.shutdown(socket.SHUT_WR)
            except Exception:
                pass

    threading.Thread(target=relay, args=(up, client), daemon=True).start()
    relay(client, up)
    for s in (up, client):
        try:
            s.close()
        except Exception:
            pass


if __name__ == '__main__':
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(LISTEN)
    srv.listen(64)
    print('relay up', LISTEN, '->', TARGET, SNI, flush=True)
    while True:
        c, _ = srv.accept()
        threading.Thread(target=handle, args=(c,), daemon=True).start()
