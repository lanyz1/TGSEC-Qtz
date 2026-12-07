# CDN Edge vs Origin (wildcard line domains)

## Signals

- `Server: Xcdn` + `x-request-id` on the edge; `server: cloudflare` + `cf-ray` when CF fronts it.
- The same 3-4 A records for every name (`db`, `mysql`, `ssh`, `origin`, `direct`) = wildcard DNS; the zone is proxied, not a real host list.

## Rules

- A `Host: <ip>:<port>` request only bypasses the edge's vhost routing; it does not reach the origin.
- `web_url=http://localhost:8081` in the member config means the admin SPA is on the origin; port 8081 is closed on every edge IP.
- `application/`, `.git`, `runtime` returning a uniform nginx 403 is a global location deny, not an IP block; a proxy does not change it.
- The origin only accepts CDN回源 IPs. Direct origin scans (two /24s x 9 DB ports) return 0.
- Stop DNS brute/history once the wildcard is confirmed; it cannot leak the origin.

## Remaining origin paths

1. App-layer RCE/SSRF to `127.0.0.1:8081` or `127.0.0.1:3306`.
2. CDN provider panel account (third-party; do not attack other tenants).
3. Origin SSH/DB credential.
