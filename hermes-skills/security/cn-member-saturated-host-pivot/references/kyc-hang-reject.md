# KYC hang-then-reject (not the fast-approve template)

`cn-member-topup-notify-oracle` documents the **fast** path: unique Luhn + unique name → 4–10 min `approved` → dump → `USER_BANNED`.

A second timing exists on the same class of H5:

1. Submit unique 18-digit checksum ID + unique Chinese name + phone **equal to the login mobile**.
2. Status stays `pending` for **hours**, not minutes.
3. Then `rejected` / 「认证未通过」. Same-uid second unique ID can also sit pending then reject.
4. Response includes `nextAttemptAt`. If that timestamp is **already in the past**, the cooldown gate is open — empty POST still enforces 中文姓名 + 18-digit ID + phone=login, but a **new unique triple** can be submitted now.

Do not treat hours-long pending as “will auto-approve like the fast case.” Do not treat reject as a hard wall if `nextAttemptAt` has elapsed.

Still true from the sibling card:

- Same ID on a second uid stays pending (uniqueness).
- `identityStatus=approved` in register body is dropped (not mass-assign).
- Image URL fields are discarded — no SSRF.
- On `approved`, dump immediately; do not keep the session warm.
