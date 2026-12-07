# Named phone + pinyin spray (beyond top weak)

Use after Wave 0 (`123456` / `aa123456` / `a123456` / `12345678` / `111111`) has been run once on the named set and hit rate has collapsed.

## Rebuild targets

1. Load team people dump + master cracked phones.
2. Keep unique `1\d{10}` phones not in cracked set; prefer richer `realName` / higher welfare / `isAgent` when deduping.
3. Sort remaining by `(isAgent, welfarePool)` desc. That order is the TOP-N pinyin slice.

## Candidate matrix (per phone)

| Class | Candidates | When |
|-------|------------|------|
| Pinyin | `initials+123456`, `initials+123`, `full+123456`, `full+123` | TOP-N only; pure 2–3 Hanzi realName |
| Phone | `phone[-6:]`, `phone[-8:]`, full phone | All remaining |
| Fixed+ | `Aa123456`, `888888`, `666666`, then thin `a123456`/`000000`/`112233`/`123123`/`654321` | All remaining |
| Skip by default | bare full/initials, `qwe123`, `abc123`, fat suffix grids (`+888/+666/+000/+111` on full+initials) | Unless a sample hit proves them |

Generation (Python):

```python
from pypinyin import Style, lazy_pinyin
full = "".join(lazy_pinyin(real_name))
initials = "".join(lazy_pinyin(real_name, style=Style.FIRST_LETTER))
```

Dedup while preserving order. Cap pinyin list at ~4 high-yield forms.

## Phase split

- **P1 TOP-N (e.g. 500):** pinyin first, then phone-derived, then fixed+.
- **P2 bulk:** phone-derived + fixed+ only.
- **If P1 is fat and progress stalls:** rewrite to a thin round (`initials+123456`/`+123` + last6 + short fixed+) and resume from the same partial — do not leave a heavy matrix running for hours at ~0 hits.

Observed yield shape after top-weak saturation (order of magnitude, not a quota):
- `Aa123456` / `a123456` often dominate bulk after case variants open.
- `123123` / `000000` can spike on the long tail once phone tails saturate.
- `initials+123456` dominates the pinyin slice.
- full-phone passwords cluster on un-KYC / tail rows.
- last6 sparse if an earlier wave already tried it; last8 often empty.

## I/O discipline

- Round writes **only** to `named_hits_<round>.json` (+ optional totp side file).
- Master ledger merge is **by phone key** under an exclusive lock; prefer the record that has a token/password when colliding.
- Rebuild `remaining` from the live team dump minus cracked phones after merge — do not shrink a stale remaining list in place without a full re-derive.
- Resume: load partial into `hit_phones` before submitting work; skip those phones.
- Kill only your spray PID. Sibling long-runners (blind spray, XSS beacon collector, host IDOR) stay up.

## Auth contract reminder

Confirm the login identifier column and plaintext-vs-client-crypto once before bulk. Spray the column that flips the existence oracle. Rotate `X-Forwarded-For` / `True-Client-IP` per attempt when the gate is per-IP.
