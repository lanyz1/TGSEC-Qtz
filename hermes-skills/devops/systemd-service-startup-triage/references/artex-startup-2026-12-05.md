# artex startup incident — 2026-12-05

Target: `203.0.113.39` (placeholder); fleet allowed exit: `203.0.113.60`; local blocked source: `203.0.113.155`. Real IPs, passwords, and account state remain in the local case file.

## Observed

- Local `.155` -> target `22` and `8787`: connection timed out.
- From `.60`: target `22` OPEN; `http://<target>:8787/` returned HTTP 200 after startup.
- `systemctl status artex`: `activating (start-pre)`, `NRestarts=645`.
- `ExecStartPre`: `artex-prune-sockets.sh`, `artex-break-hardlinks.sh`.
- No app log in journal; `docker ps -a`: `artex-pg` `Exited (255)`.
- `df -h /`: 99G disk, 100% used, 0 available.
- `journalctl`/Postgres: database interrupted during recovery; later `database system is ready to accept connections`.

## Root cause

`/opt/qtzuu-app/data` used 84G: `tasks` 58G, `traffic/_index/index.sqlite` 20G. Disk full crashed Postgres; app could not connect to `127.0.0.1:5432`; `Restart=always` looped 646 times.

## Fix sequence

1. `systemctl stop artex`.
2. Truncate Docker container JSON log (674M), `journalctl --vacuum-size=50M`, `apt-get clean`, remove installer zips; freed ~1.5G.
3. `docker start artex-pg`; `pg_isready` => accepting connections.
4. `systemctl start artex`; after ~12s listened on `*:8787` and `127.0.0.1:8788`.
5. `curl 127.0.0.1:8787` => 200; from `.60` external => 200; app active.
6. `docker update --restart unless-stopped artex-pg`; `systemctl is-enabled artex` => enabled.
7. Remaining disk: ~1.5G (99% used). Did **not** delete `tasks`, `traffic`, or the SQLite index; reported that continued tasks could refill the disk.

## Follow-up: owner-authorized cleanup

After the restart, the owner said 「清理」. A first pass removed 24 orphan/old-`paused=true` task dirs (~22G), taking the disk from 99% used / 1.4G free to 75% / 24G free. A second pass removed transcripts for those deleted task IDs plus installer caches (~1.7G), ending at 73% / 26G free. The app stayed active and HTTP 200. The 20G open traffic index and the 36G of kept task data were not deleted. Exact classification and commands: `artex-data-reclamation-2026-12-05.md`.

## Reusable checks

```bash
systemctl show -p ActiveState -p SubState -p NRestarts --value artex
docker ps -a
docker exec artex-pg pg_isready -U artex -d artex
df -h /
ss -tlnp | grep -E '8787|8788'
curl -sS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8787/
```

## Do not repeat

- Do not `docker system prune --volumes`; it destroys the Postgres data volume.
- Do not delete `data/tasks` or `data/traffic` to free space without owner approval. After an explicit 「清理」, classify task dirs against the DB: delete orphans and old `paused=true` rows only; keep `paused=false` / `created` / `queued` work and the open traffic index.
- Do not assume local timeout means the target is down; test an allowed fleet exit first.
- Do not declare success from `systemctl is-active` alone; wait for the port and HTTP 200.
