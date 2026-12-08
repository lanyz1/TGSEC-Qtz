---
name: installer-endpoint-abuse
aliases: ["install.php还在", "安装页面没删", "action参数试一下"]
description: Use when install.php is exposed. Probe action= for SSRF.
tags: [act, exposed]
---

# Installer / setup wizard endpoints

Small self-hosted products (customer-service systems, faka shops, CRMs) often ship an `install.php` that was never deleted. The wizard is self-documenting: its inline JS names every action and parameter. Read it, then decide which actions are safe to touch.

## 1. Find and fingerprint
```
/install.php /install/ /install/index.php /setup /setup.php /install.lock
```
- 200 with a wizard page = file not removed. An `install.lock` means "already installed", it normally does **not** remove the file.
- Read the source: `var API = '/install.php'` plus `api('<action>', {…})` reveal the verbs (`save`, `test`, `install`, …). Unknown verbs often answer `未知操作`, which confirms enumeration works.

## 2. `test`-style actions are a server-side TCP oracle (SSRF)
Handlers accepting `host`/`port`/`user`/`pass` connect from the web server:
```
POST /install.php?action=test {"host":"8.8.8.8","port":3306,...}
  -> Connection timed out
POST /install.php?action=test {"host":"127.0.0.1","port":3306,...}
  -> auth error (port open)
```
- timeout vs auth/protocol error separates closed from open: an internal port scanner.
- Point `host` at your own listener to prove egress and to spoof "connection OK" — the app then fully trusts your fake DB.

## 3. Rogue MySQL server for LOAD DATA LOCAL INFILE
Run `scripts/rogue_mysql.py <port> <remote-path> [outdir]`:
1. Send handshake v10 with wide capability flags (include `CLIENT_LOCAL_FILES`).
2. Capture the client auth packet: it carries the username and the capabilities actually negotiated.
3. Reply OK, wait for `COM_QUERY`, answer with `0xFB + filename`; the client sends the file.

**Verified limitation:** PDO used only as a connection test sends `0x01 COM_QUIT` immediately and never issues a query, so LOCAL INFILE never triggers. Check the captured capabilities and whether a query arrives before investing further. The technique works when the app issues a query on connect (`PDO::MYSQL_ATTR_INIT_COMMAND`, mysqli with `local_infile=1`, or a handler that runs `SELECT 1`).

## 4. What NOT to touch
- `install` / `reinstall` on a live system: the UI itself warns all existing data will be wiped. Dropping the operator's tables destroys the evidence you came for.
- `save`: rewrites `config.php`, pointing the live site at a new DB or breaking it.
If you must demonstrate the danger, quote the UI warning in the report instead of firing it.

## 5. Reporting
Class: unauthenticated installer endpoint + SSRF (port oracle) + potential arbitrary file read (only if a query is issued). Evidence = the action/params plus two contrasting error strings (timeout vs auth error) and the rogue-server connection log.

## References
- `references/zms8-installer-case.md`
- `scripts/rogue_mysql.py`

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `rogue_mysql.py` | Rogue MySQL server: complete auth, then answer the first COM_QUERY with a |

```bash
cd /root/.hermes/skills/security/installer-endpoint-abuse/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
