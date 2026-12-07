# Admin panel 502 triage

Use when an admin panel (or its API path) returns 502 and you need to know whether it is dead, blocked, or your IP.

## Measure first

- Time the 502 and a known static asset on the same host: `curl -w '%{http_code} %{time_total} %{time_starttransfer}'`.
- 502 in the same RTT as a static 200 (~0.3 s) = **upstream connection refused** (no listener), not a timeout.
- 502 after 5–60 s = upstream timeout / firewall / DNS problem.
- Static 200 plus a working sibling API on the same IP = host, nginx and disk are fine; only that upstream is down.

## Rule out your egress

- Fetch the same 502 path through a third-party fetcher (`https://r.jina.ai/http://host/path`) and through a different proxy/Tor. If they also get 502, it is global, not an IP ban.
- A WAF/geo ban usually shows a challenge or a custom block page, not nginx's 154-byte default 502.

## Try to restart it

- Probe Docker/Portainer APIs (`2375/2376/9000/9443` + `/version`, `/containers/json`). Closed is the normal case; if open, `POST /containers/<id>/start`.
- Probe common app ports with a **real protocol response**, not a bare TCP connect — a SOCKS proxy that accepts every CONNECT produces false "open" results. FTP banner, MySQL handshake, HTTP status are real signals.
- If no control plane is exposed, the upstream can only be restarted by its operator. Send the nudge through the platform's own support channel, keep a 120 s probe on a real endpoint (e.g. `/captchaImage`, not the SPA route), and pre-load credentials for the moment it returns.

## Do not

- Do not read a 502 as "panel gone" and pivot away. The frontend and static assets usually still serve; the routes, chunk map and hardcoded keys remain minable.
- Do not report a member-API 401 as proof the admin controllers do not exist; the panel is a separate deployment with its own token table.
