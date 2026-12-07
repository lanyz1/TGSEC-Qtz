---
name: admin-backend-outage-triage
aliases: ["后台502但前端能打开", "管理面板白屏报502", "前端正常后端挂了"]
description: Use when an admin panel 502s but its frontend loads.
tags: [502s]
---

# Admin backend outage triage

## When to use
- Panel HTML/JS still returns 200 but login or API calls return 502/503.
- You need to decide between waiting, rotating egress, and hunting a restart path.
- A long engagement needs the data capture to run without you.

## Diagnosis

1. **Measure TTFB, not just the status.** Run `curl -s -o /dev/null -w '%{http_code} %{time_total}'` on the API path and on a static asset of the same vhost. Equal values (e.g. 0.316s vs 0.315s) mean the upstream connection was refused — no process listening. TTFB in the 5-60s range means upstream timeout or network. A fast 502 with a WAF or interstitial body is an edge rule, not a dead backend.

2. **Cross-egress.** Fetch the same API path through a second network (Tor SOCKS5, a public reader such as r.jina.ai). The same 502 everywhere means the backend is dead. A 200 from another egress means your IP is blocked; switch to IP-ban triage.

3. **Confirm host health.** Static assets 200 plus a sibling app on the same IP 200 means nginx, host and disk are fine; only the upstream process is gone.

4. **Check the restart surface.** Probe alternate ports (8080/8081/8082/9090/9091/8000/8001/8888/9000/9443) and the Docker API (2375/2376). All closed means there is no external restart path; only the operator can bring it back. Stop scanning once confirmed.

5. **Keep the engagement alive.** Arm a watcher that polls a GET health endpoint every 60-120s and, on a non-502 response, runs the login+export script automatically. Emit a notify pattern on the transition. The session may end before the operator restarts the service.

6. **Prepare the capture.** Login through the real browser flow so per-request crypto is handled; read the token from localStorage; paginate the admin list endpoint with the largest accepted page size; write JSONL with a resume point; verify the API's declared `total` against the collected row count before declaring the dump complete.

## Credential order when the backend returns
- RuoYi-family panels: try the framework default (`admin/admin123`, `admin/123456`) first.
- Then the highest member-tier accounts discovered from the member app (`memberType=1`/`agentGrade=0` with default passwords).
- Then self-registration if `/register` is enabled; then the credential-capture line.

## Pitfalls
- Do not use the login POST as the health probe. A live backend often answers GET on a captcha or config endpoint while POST needs encryption; a GET 405 is not a 502.
- Do not read 502 as an IP ban before the TTFB comparison. A refused upstream is instant; a blocked IP is usually an edge 403 or a timeout.
- The panel and the member app usually have separate user tables (`sys_user` vs `member`). Member tokens get 401 on panel admin APIs even at the top grade; have both credential sets ready.
- If the upstream is a local process, no external port scan will find it. Further scanning burns time; automate the capture and wait for the operator.
- A 502 that persists for hours with an unchanged static `Last-Modified` is a stopped process, not a deploy in progress.
- Do not conclude the whole host is down from the panel 502: sibling apps and static assets on the same IP are the control group.

## Support files
- `references/egress-verification.md` — verifying real services through untrusted or geo egress, proxy false positives, MySQL host blocks.
