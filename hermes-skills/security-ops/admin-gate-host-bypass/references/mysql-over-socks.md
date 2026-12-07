# MySQL brute through a SOCKS exit

Use when the MySQL endpoint is reachable but the source IP is blocked (`ERROR 1129 Host ... blocked because of many connection errors`) or only rotating/foreign IPs are allowed.

## PyMySQL has no `sock=` parameter

PyMySQL 2.x rejects `connect(sock=...)` with "unexpected keyword argument". Monkeypatch the socket factory before connecting:

```
import socket, socks, pymysql

def socks_create_connection(address, timeout=None, source_address=None):
    s = socks.socksocket()
    s.set_proxy(socks.SOCKS5, "127.0.0.1", 9050, username=tag, password="x")
    s.settimeout(timeout or 15)
    s.connect(address)
    return s

socket.create_connection = socks_create_connection
pymysql.connect(host=HOST, user=u, password=p,
                connect_timeout=15, read_timeout=15, autocommit=True)
```

Restore the original `socket.create_connection` after the probe if the process keeps working.

## Interpreting errors

- `1045 Access denied` — credentials wrong; the attempt counted.
- `1129 Host ... blocked` — this source IP exceeded `max_connect_errors`; rotate exit. It does not mean the password is wrong.
- `2003 timed out` / `2006 gone away` — circuit or network failure; retry with a new tag, do not count as a try.

## Budget notes

- The 1129 block is per source IP, including Tor exits. A fresh circuit gets a fresh handshake, so rotation restores the brute.
- Try every sibling endpoint first: a cluster often exposes the same MySQL on many IPs and only some are blocked for your IP. Direct attempts are an order of magnitude faster than Tor.
- MySQL returns 1045 for both a non-existent user and a wrong password; there is no user oracle. Test a short list of likely app users (`root`, `www`, `web`, `mysql`, brand name) before concluding.
