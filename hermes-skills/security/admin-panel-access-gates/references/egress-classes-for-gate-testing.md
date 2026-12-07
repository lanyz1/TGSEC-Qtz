# Egress classes for gate testing

Companion to SKILL.md sections 3 (lockout fingerprinting) and 6 (TOTP). Everything here exists to stop
you paying rotation budget for wrong conclusions.

## Three states, not two

`000` / `Network is unreachable` from your own box says nothing about the host. Separate:

1. **host dead**
2. **host alive, you are blocked**
3. **host alive, your whole egress CLASS is blocked (geo/reputation keyed)**

Only state 1 justifies writing a dead end.

### Cheap splitter: third-party vantage points

```python
r = requests.post("https://check-host.net/check-tcp",
                  params={"host": f"{ip}:{port}", "max_nodes": 15},
                  headers={"Accept": "application/json"}, timeout=30)
rid = r.json()["request_id"]
time.sleep(20)
res = requests.get(f"https://check-host.net/check-result/{rid}",
                   headers={"Accept": "application/json"}).json()
# node -> [{"time": 0.17}] = TCP open ; [{"error": ...}] = refused/pending
```

Observed once: all 8 foreign nodes `time=0.15-0.20`, while my own egress and every domestic
residential proxy returned `000`. Verdict: host alive, block is per-class. Costs your egress zero
requests — always run this before declaring a host dead.

## Scoring a residential rotator pool

A pool's headline count is meaningless. Score it on the verbs you actually need:

| metric | what it means |
|---|---|
| total returned | raw pool size (rotators often hand back ~197/200 new on each call) |
| reach the protected path | `GET /api/admin/<x>` answering `401` = the request reached the app through that exit |
| POST-capable | can `POST` the login path at all |

Real numbers from one pool of 200: **137** reached `/api/admin/*`, **7** could `POST`. A GET-only exit
is good for path enumeration and worthless for credential testing — score both verbs before you
plan a brute.

Verifying rotation actually rotates: pull twice and diff the sets. Overlap of 3/200 = rotating;
overlap of 200/200 = static pool, and any "fresh exits didn't help" conclusion from it is garbage.

## Rotator parameters lie

`area=overseas` / `area=hk` / `area=香港` / `country=US` may all return the *same country class* and a
`200 OK`. Check the returned ranges, never the parameter name. If you need a foreign class to cross
a geo-wall and the API only serves one country, no amount of extra IPs will cross it.

Tor is a single, pre-burned class: if `api.ipify.org` works through the SOCKS port but the target
port returns `000`, that is a class-level block, not a broken tunnel.

## Arithmetic that ends a brute before it starts

Account-dimension lock, confirmed by a batch of fresh exits **all** returning
`LOGIN_ATTEMPTS_EXCEEDED` (bucket keyed on user id, not source IP). Every probe refreshes the timer,
so the "wait out 15 min then guess" window is unreachable. 4000-password dictionary at 5 tries per
15 min ≈ **200 hours**. Write the number in the report and pivot — a slow brute left running is not
progress, it is a way to feel busy while losing.

Contrast with IP-dimension locks (section 3): those DO fall to rotation, and the test is the same,
only the conclusion inverts.

## Do not burn the asset you just found

Discovery and scanning have opposite risk profiles. Three freshly-found live hosts answered on a
top-200 scan at ~0.5 s; `nmap -sT -p- --min-rate 3000` ran; all three went `Network is unreachable`.
A usable asset was traded for a port table. On a fresh hardened host: single-shot service probes on
the ports you care about, low timing, one connection per port — then harvest. Full sweeps only after
the host is already burned or has nothing left to give.

## SPA open / API nginx-403 (class gate, not dead host)

When the admin SPA is 200 from the VPS but every call to the bundle's `UMI_APP_API_URL` returns bare
nginx `403 Forbidden` (often Content-Length 146) on GET and POST alike:

- That is **state 3 (class blocked)** or a source allowlist — not state 1 (host dead).
- One CN (or target-country) residential exit is enough to prove it: same path flips to application
  JSON (`401 Not authorized` / `Invalid email or password` / `429 Too many login attempts`).
- Score the rotator on **POST /api/auth/login**, not only GET. Document the flip in the case file
  before any password spray.
- Case write-up: `umi-remote-api-geo-gate-2026-11.md`.

## Public CORS / URL-fetch relays

80/443 only. `allorigins` 522, `corsproxy.io` 403 (keyless), `codetabs` connection error on a `:8443`
target. Their failure means **wrong tool**, never "target down". For non-standard ports from a foreign
vantage point you need a real VPS/VPN exit or a port checker — not a URL relay.
