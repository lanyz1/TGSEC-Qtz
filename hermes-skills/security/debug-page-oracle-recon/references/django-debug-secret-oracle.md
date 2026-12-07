# Django DEBUG / AI-key oracle

## Trigger

- `DisallowedHost` / DEBUG 404 / 500 HTML from gunicorn/Django
- Goal includes `OPENAI_API_KEY` / provider keys / `SECRET_KEY`

## Fast path

1. Fetch with a **bad Host** (raw IP) → save DisallowedHost HTML.
2. Extract `ALLOWED_HOSTS` → replay with `Host: localhost` (and each listed name).
3. Valid Host + unknown path → DEBUG 404 dumps **URLconf**; scrape every `/ai/`, `/auth/`, `/admin/`, `/backoffice/` pattern.
4. Same IP: probe `5432/6379/8000-8004/8025/3000+` — Veiro-class stacks put gateway/pricing/realtime/mail beside core.
5. Register if `/users/register/` exists; enum `role` with **UPPERCASE** choices (`BUYER`/`SELLER`) when lowercase fails.
6. If Postgres accepts app DB user (often `app:app` / productname twins): dump `auth_user`, copy a known argon2 hash onto empty/`!`-prefixed staff users, grant rows in admin-role tables, then hit `/admin/` and backoffice AI routes.

## Masking pitfall

Django's debug formatter replaces sensitive setting **values** with twenty asterisks whenever the **setting name** matches KEY/SECRET/PASSWORD/TOKEN. Empty `""` still prints as `********************`. Use runtime signals instead:

- `/ai/.../health` provider booleans
- feature flags (`AI_PRICING_ENABLED`, `AI_PRICING_DISABLED` reason codes)
- `SELECT` across text/json columns for `sk-` / `sk-proj-` / `AIza`

If all three say empty → stop re-parsing Settings; escalate to app-process environ (RCE / SECRET_KEY session path / orchestrator API).

## Container FS pitfall

`pg_read_file('/app/.env')` failing with "No such file" on a reachable Postgres only means the **database container** has no `/app`. Core gunicorn may still hold keys in its own env. Do not close the key hunt solely on DB-container reads.

## Forced exception tips

- `/media/../.env` → `SuspiciousFileOperation` confirms app `BASE_DIR`/`media` roots (e.g. `/app/media` → `/app/.env`) without disclosing env contents.
- Authenticated TypeError/500 pages still mask KEY settings the same way — useful for stack/locals names, not plaintext keys.

## Stop conditions

- User declares honeypot → stop.
- Keys proven unset by health+flag+DB → report evidence; remaining lever list only (SECRET_KEY/RCE/orchestrator), no more debug-page loops.
