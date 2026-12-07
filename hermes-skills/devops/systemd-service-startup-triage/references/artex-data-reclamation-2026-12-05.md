# artex data reclamation — 2026-12-05 follow-up

Target placeholders: target `203.0.113.39`, allowed fleet exit `203.0.113.60`, blocked local source `203.0.113.155`. Credentials are not recorded here.

This is the cleanup half of the artex disk-full incident. Startup evidence is in `artex-startup-2026-12-05.md`.

## Inventory at the start of cleanup

- `/opt/qtzuu-app/data` = 84G: `tasks` 58G, `traffic/_index/index.sqlite` 20G, `transcripts` 3.1G, `exec-home` 1.6G, `traffic/_blobs` 1.3G.
- `df -h /`: 99G total, 93G used, 1.4G free, 99%.
- The app was active, but the disk was still one write burst from another crash.

## Authorized cleanup pass 1 — task directories (about 22G)

Stopped `artex.service` first. Then classified `tasks` directories against Postgres:

```bash
docker exec artex-pg psql -U artex -d artex -Atc \
  "select id||'|'||status||'|paused='||paused||'|queued='||queued from tasks order by id;"
ls -1 /opt/qtzuu-app/data/tasks | sort > /tmp/artex_dirs.txt
docker exec artex-pg psql -U artex -d artex -Atc \
  "select id from tasks order by id;" | sort > /tmp/artex_dbids.txt
comm -23 /tmp/artex_dirs.txt /tmp/artex_dbids.txt   # orphan dirs
```

Observed state:

- `paused=true` rows: `9,16,22,23,24,28,29` — old stopped tasks; directories removed.
- Orphan dirs: `3,8,10,11,12,13,14,15,17,18,20,21,26,34,38,43,52` — no DB row; removed.
- `paused=false` / `created` rows: kept; these are resumable or live task scopes.
- 24 directories removed, about **22G**.
- `df` after: `71G used / 24G free / 75%`; service restarted, `*:8787` listening, HTTP 200.

Use explicit IDs; do not `rm -rf tasks` wholesale. The app may have `paused=false` tasks that are still referenced even when their status string is `paused`.

## Authorized cleanup pass 2 — old transcripts and installers (about 1.7G)

- Removed only transcripts whose task ID was deleted: `exp<id>-*.jsonl`; left `conv-*` and transcripts of kept tasks. Freed **1.1G**.
- Removed `/root/pkgs` (installer archives, **421M**) and `/root/qtzuu` (old download, **158M**).
- Removed `exec-home/.npm/_cacache`.
- `df` after: `69G used / 26G free / 73%`; service remained active, HTTP 200.

## Remaining hot data — do not delete blindly

- `traffic/_index/index.sqlite` **20G**, held open by `qtzuu` (PID in `lsof`); traffic history index.
- `tasks` **36G**, remaining kept tasks (`33` 5.1G, `42` 7.1G, etc.).
- `traffic/_blobs` **1.3G**, bound to traffic history.
- `exec-home/.local/lib` **975M**, `ms-playwright` **287M**: runtime/browser dependencies.
- Docker Postgres volume **3.5G**; never `docker system prune --volumes`.
- Small candidates: `spill` 250M, `Downloads` 81M, `var/log` 93M, `var/cache` 43M.

## Commands worth reusing

```bash
# inventory
df -h /
du -xhd2 /opt/qtzuu-app/data 2>/dev/null | sort -h | tail -30
docker system df
lsof /opt/qtzuu-app/data/traffic/_index/index.sqlite

# post-clean verification
systemctl is-active artex
docker exec artex-pg pg_isready -U artex -d artex
ss -tlnp | grep -E '8787|8788'
curl -sS -o /dev/null -w 'HTTP:%{http_code}\n' --max-time 5 http://127.0.0.1:8787/
```

## Remote execution through an allowed exit

Local source was filtered; the allowed fleet node reached the target. To avoid nested SSH quoting, put the target-side commands in a local script, base64 it, and run it over `bash -s` on the allowed node:

```bash
b64=$(base64 -w0 /root/ir/target-task.sh)
sshpass -e ssh root@203.0.113.60 "echo '$b64' | base64 -d > /tmp/task.sh; \
  SSHPASS='<target-password>' sshpass -e ssh root@203.0.113.39 'bash -s' < /tmp/task.sh"
```

Keep the target password in an environment variable; do not put it in the script, the skill, or the report. Prefer `sshpass -e` on the allowed node.

## Hard boundaries

- Do not delete an open SQLite index or Docker volume just because it is the largest file.
- Do not remove `paused=false` / `created` task dirs; they can be live or resumable.
- Do not delete `conv-*` transcripts without mapping them to a deleted task/conversation.
- Do not use `sort -n` with `comm`; IDs are lexical strings here.
