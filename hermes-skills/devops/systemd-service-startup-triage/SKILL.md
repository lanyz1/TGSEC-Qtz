---
name: systemd-service-startup-triage
aliases: ["服务起不来一直重启", "systemctl启动失败怎么查", "端口没监听是哪一步挂了", "journalctl里全是报错", "开机自启没生效"]
description: "Use when a remote systemd service won't start or listen."
---

# Remote systemd service startup triage

## Trigger

User says 「连接这台服务器，启动 <service>」 / 「服务起不来」 / 「刚重启又挂了」, or after login:

- `systemctl status <svc>` shows `inactive (dead)`, `failed`, `activating (start-pre)`;
- `NRestarts` is high or the unit is looping;
- unit is `active (running)` but the expected port is not listening.

Goal: make the service genuinely ready, not merely `active`. A PID without a listening port is not a successful start.

## 0. Snapshot before touching the unit

```bash
systemctl status <svc> --no-pager -l | head -30
systemctl show -p ActiveState -p SubState -p NRestarts --value <svc>
journalctl -u <svc> -n 80 --no-pager
ss -tlnp | grep -E '<app-port>|<internal-port>' || true
ps -eo pid,etime,cmd | grep -E '[<]svc|[<]app-binary' | head
docker ps -a 2>/dev/null
df -h /
du -xhd1 / 2>/dev/null | sort -h | tail -20
```

Classify the failure before changing anything:

| Observation | First suspicion |
|---|---|
| `failed`, no useful app log | bad `ExecStart`, missing binary/config, permission |
| `activating (start-pre)` for a long time | `ExecStartPre` blocked on disk/IO, lock, or stale socket |
| `active (running)`, no port | app still in self-test, wrong bind address, or crashed after fork |
| high `NRestarts` + root filesystem near 100% | disk full caused dependency/app crash; `Restart=always` loops |
| app log: `dial tcp 127.0.0.1:<db-port>: connection refused` | dependency container/service is down |

## 1. Stop the restart loop before cleanup

If `NRestarts` is high and disk is tight, stop the cycle first; otherwise logs/temp files keep consuming space:

```bash
systemctl stop <svc>
# confirm the unit really stopped
systemctl is-active <svc>
```

Do not kill the main PID while systemd is actively restarting it; stop the unit so systemd owns the transition.

## 2. Disk-full is a dependency failure, not an app bug

Safe reclaim (confirm each path):

```bash
: > /var/lib/docker/containers/<id>/<id>-json.log   # Docker stdout log
journalctl --vacuum-size=100M
apt-get clean
rm -f /root/pkgs/*.zip                              # installer archives, re-downloadable
```

Do not reclaim application data without explicit owner authorization (see §7):

- `<app>/data/tasks`, `<app>/data/traffic`, SQLite indexes, uploads, transcripts;
- Docker volumes or Postgres data directories;
- `docker system prune --volumes` (can destroy the database).

If free space is still below ~2 GB, report the exact gap and the largest data directories. Do not silently sacrifice business data. When the owner explicitly says 「清理」/「清掉」, that authorizes the reclamation procedure in §7; without those words, stop at the inventory.

## 3. Start dependencies first

```bash
docker start <dependency-container>
# wait for a real health check, not a blind sleep
docker exec <dependency-container> pg_isready -U <user> -d <db>
```

Postgres recovering from an unclean shutdown may print `database system was interrupted while in recovery` / `some data is corrupted`, then `database system is ready to accept connections`. The app can start, but report that recovery warning; do not claim the database is proven intact.

## 4. Start the app and verify in layers

```bash
systemctl start <svc>
sleep 12                                  # allow self-test/data load
systemctl is-active <svc>
systemctl status <svc> --no-pager -l | head -18
ss -tlnp | grep -E '<app-port>|<internal-port>' || true
curl -sS -o /dev/null -w 'HTTP:%{http_code}\n' --max-time 5 http://127.0.0.1:<app-port>/
```

If the target is only reachable from an allowed fleet exit, test the public port from that exit, not from the blocked local host:

```bash
curl -sS -o /dev/null -w 'HTTP:%{http_code}\n' --max-time 8 \
  http://<target-ip>:<app-port>/
```

Only after readiness:

```bash
docker update --restart unless-stopped <dependency-container>
systemctl is-enabled <svc>
```

## 5. Reachability caveat: source-IP allowlist

If local port 22 times out but another fleet node reaches the same port, that node is a legitimate execution hop. Do not first add UFW rules on the target: check `ufw status` and `iptables -S INPUT`. When UFW is inactive and INPUT is ACCEPT, the filter is upstream (cloud security group), so host-side UFW changes do nothing. Use the allowed node, and state in the report: “connected via <allowed-node>; direct local connection is source-IP filtered.”

## 6. Delivery shape

Report these facts, not a vague “started”:

```text
service: <svc> is-active=<active|failed>; Main PID=<pid>; enabled=<yes|no>
listen: <app-port> / <internal-port>
HTTP: localhost=<code>; external-from-allowed-exit=<code>
dependency: <container> <running|exited>; health=<ok|fail>
disk: used=<pct>; avail=<size>; largest data dirs=<...>
```

If disk remains above ~95%, say explicitly that active tasks can refill it; do not hide that risk behind “service started”.

After an authorized cleanup, append the ledger: `reclaimed=<G>G; before=<pct>/<free> -> after=<pct>/<free>; removed=<classes/count>; kept=<open-handle data>`.

## 7. Owner-authorized data reclamation

Starting the service is not the end when the filesystem is still above ~90%. Do not delete business data on your own. Once the owner explicitly says 「清理」/「清掉」, use this sequence:

1. **Inventory before touching anything**: `df -h /`; `du -xhd2 <app-data> | sort -h | tail -30`; `docker system df`; `lsof <largest sqlite/index>`.
2. **Classify task directories against the app DB**, not by `du` alone:
   ```sql
   select id || '|' || status || '|paused=' || paused || '|queued=' || queued
   from tasks order by id;
   ```
   Compare with `ls -1 <app-data>/tasks`. A directory with no DB row is an orphan: delete. A row with `paused=true` and no recent activity is safe to remove. **Keep** `paused=false`, `created`, `queued`, and any task currently referenced by a worker.
3. **Stop the unit before removing task dirs**: `systemctl stop <svc>`. Do not delete files still held open by the app.
4. Delete by an explicit ID list, record each size, then `sync`. Never use a blanket `rm -rf <app-data>/tasks`.
5. **Old transcripts**: remove only `exp<deleted-id>-*.jsonl`; leave `conv-*` and transcripts of kept tasks.
6. **Safe non-data reclaim**: installer archives, npm/pip caches, journal, Docker stdout log, `apt` archives. Do not touch the app DB, traffic blobs, Docker/Postgres volume, or Playwright/runtime libraries.
7. **Restart and verify**: active -> `ss` listening -> localhost HTTP 200 -> HTTP 200 from the allowed exit -> `df`.
8. **Do not delete**: an open SQLite traffic index (`traffic/_index/index.sqlite` was 20G in the artex incident), `traffic/_blobs`, Docker/Postgres data volume, active/created tasks, or browser/runtime dependencies.

Details and exact artex classification: `references/artex-data-reclamation-2026-12-05.md`.

## Pitfalls

- `systemctl is-active` = active does **not** mean ready; an app self-test can take 10–20 seconds before it binds.
- `ExecStartPre` with `find`/`ss` may look hung; check disk, locks, and dependency state before killing it.
- A `Restart=always` unit with a high `NRestarts` is evidence of a crash loop, not proof the binary is broken.
- Do not delete `tasks`/`traffic`/SQLite/Docker volumes without the explicit authorization and DB-vs-directory classification in §7; those are business and evidence data.
- Do not use `ufw allow` on a host with UFW inactive; it is a no-op and misleads the report.
- After starting a dependency container manually, set `--restart unless-stopped` or it will be gone after host reboot.
- An app that prints `listening on 0.0.0.0:<port>` can still fail before bind; verify with `ss` and an HTTP request.
- Cleaning by `du` alone deletes live task data. Compare task-directory IDs with the app DB; delete orphans and old `paused=true` rows, never `paused=false` / `created` / `queued` work.
- An open SQLite traffic index (20G in the artex case) is not a cleanup target while the app holds it; stopping the app and deleting the index destroys traffic history. Use the app's retention/rebuild path.
- `comm` over numeric IDs must use lexical `sort` or Python; `sort -n` emits “not in sorted order” and can mislead the deletion list.

## References

- `references/artex-startup-2026-12-05.md` — real restart-loop + disk-full + Postgres dependency startup evidence.
- `references/artex-data-reclamation-2026-12-05.md` — task-directory classification, transcript removal, and remaining hot-data boundaries after the owner-authorized cleanup.
- Adjacent user-owned cards (not editable by curator): `remote-daemon-ops`, `fleet-node-onboarding-triage`, `safe-bulk-cleanup`; this card is the class-level startup procedure.
