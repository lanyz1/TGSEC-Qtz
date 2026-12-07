# Recovering hidden API surface (no automation harness needed)

Use when the bind/upload endpoints are not in the exposed rule table and the JS bundle is name-mangled (`_0x…`). A chromium binary alone does both of these — typically at `~/.cache/ms-playwright/chromium-*/chrome-linux64/chrome`.

## Render a JS page to DOM

```
chrome --headless --no-sandbox --disable-gpu --disable-dev-shm-usage \
  --virtual-time-budget=15000 --dump-dom "https://target/page.html"
```

- `--virtual-time-budget` waits for timers/XHR before dumping; 10–15 s covers most widgets.
- A DOM that is only a loader means the real UI lives in an iframe — switch to the NetLog pass.
- Older harness layouts expect `chrome-linux/chrome`; current bundles ship `chrome-linux64/`. `ln -sfn chrome-linux64 chrome-linux` inside the version dir fixes the path.

## NetLog = the full request list, without CDP

```
chrome --headless --no-sandbox --log-net-log=/tmp/net.json \
  --net-log-capture-mode=IncludeSensitive --virtual-time-budget=15000 \
  --dump-dom "https://target/page.html" > /dev/null
```

Parse by recursively walking the JSON for any string that starts with `http` — do not try to model the NetLog schema. This recovers API paths, `cptid`/`appid` params and SDK hosts from a fully obfuscated bundle; `IncludeSensitive` is what keeps query strings.

## Third-party chat SaaS as an attribution source

CN products commonly rent the customer-service widget (MICHAT / 53KF / similar). The tenant init endpoint is frequently unauthenticated and returns tenant configuration:

```
curl -s -X POST "https://<saas>/api/chat/init?cptid=<tenant>" -d ""
```

Fields worth having: operator display name (`coname`), SaaS account id, logo URL (`winlogo`), storage bucket / CDN domain (`filedomain`), offline-message form schema. `GET /Web/link?cptid=<tenant>` renders the widget page (useful for the victim-facing view).

- A POST with no body returns **411** unless you send `-d ""` (Content-Length: 0).
- Public endpoint, normal use: read your target's tenant config only. Do not probe other tenants or the SaaS itself — that hits unrelated businesses.
- Value: real staff names and a SaaS account id, which feed attribution and password-reuse checks against other leaks.
