# Swagger discovery on an exposed upload/file service

## Why this order

Uploader roots often 404. Docs routes are GET-only, so a POST fuzz reports them as 405 — that is the
only cheap signal you get. The Swagger UI page never hardcodes the spec at the path you expect; it
carries it in an inline `config` object.

## Commands

```bash
# 1. Method-aware discovery: anything not 404 is worth a GET retry.
while read -r p; do
  code=$(curl -s -o /dev/null -w '%{http_code}' -X POST "http://HOST:PORT$p")
  [ "$code" != "404" ] && echo "$code $p"
done < api-paths.txt
```

```bash
# 2. Follow the 301 and read the inline config for the real spec URL.
curl -sSL "http://HOST:PORT/docs" | grep -o '"url":"[^"]*"'
# -> "url":"/swagger/doc.json"

# 3. Pull and enumerate the spec.
curl -sS "http://HOST:PORT/swagger/doc.json" -o spec.json
python3 - <<'PY'
import json
d = json.load(open('spec.json'))
print(d.get('info', {}).get('title'), len(d.get('paths', {})))
for p, ops in d['paths'].items():
    print(p, '->', ','.join(ops))
for name, schema in (d.get('definitions') or {}).items():
    print(name, json.dumps(schema)[:200])
PY
```

## Reading the spec

- `parameters` tell you `path` vs `query` vs `formData`; response `$ref`s name the fields you will
  actually get back.
- Note which endpoints have no security block — those are the unauth surface.
- The spec also confirms whether `delete` / `info` / `temp-url` exist before you spend requests guessing.

## Pitfalls

- Gin-style services answer HTTP 200 with `{"success":false,"error":"Method Not Allowed"}`; check the
  body, not only the status code.
- `/swagger/v1/swagger.json` is a guess. The published path is whatever `config.url` says — often
  `/swagger/doc.json` or `/docs/swagger.json`.
- A 403 on the root does not mean the docs are closed; docs paths are frequently outside the WAF rule
  that blocks `/`.
