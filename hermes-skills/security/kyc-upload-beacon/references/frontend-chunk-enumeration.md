# Frontend chunk enumeration (Vite legacy bundle)

Goal: decide whether an admin or audit UI exists in the public bundle before hunting its domain.

1. Fetch the index; note the entry bundle (`index-legacy-<hash>.js`) and any version string.
2. Download the bundle.
3. Routes: `grep -oE 'path:"/[a-zA-Z0-9_/-]*"' bundle.js | sort -u`
4. Lazy chunks: `grep -oE '"\./[^"]+\.js"' bundle.js | sort -u`
5. API paths: `grep -oE '"/appai/[a-zA-Z0-9_/]+"' bundle.js | sort -u`
6. Download every chunk and re-grep for API paths and route names.
7. When two deployments exist, diff their endpoint lists: the newer bundle's extra endpoints are the newest, least-tested features.

Decision rule: no admin/audit/review route and no chunk named for one means the admin UI is not in this bundle. Stop grepping for hidden routes; the conditional app is server-side.

Downloading chunks through a Cloudflare-blocked host: use a residential proxy in the operator's country. A datacenter IP is refused; a same-country residential exit passes and returns the SPA shell.
