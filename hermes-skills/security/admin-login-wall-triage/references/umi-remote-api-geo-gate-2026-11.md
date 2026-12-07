# umi SPA + remote API geo gate — pointer

Canonical: `admin-panel-access-gates/references/umi-remote-api-geo-gate-2026-11.md`

Quick oracles for login-wall triage:

- SPA all-path same tiny HTML → pull `UMI_APP_API_URL` from umi; stop POSTing `/api/*` on SPA origin.
- API host bare nginx 403 len≈146 from VPS → residential egress, not password wrong.
- Live JSON `Invalid email or password` → body key **`email`**.
- `Too many login attempts` / 429 → rotate exit; fake-email probe when testing lock.
- Challenge banner `Sundapp wallet login` → family sundapp; read crypto-mev sundapp refs on disk if skill disabled.
- Deliver SPA/API/session/superadmin true-false table before grinding.
