# Member Data Chain (CN white-label / scam platform)

## Chain (each step verified on a live target)

1. Login oracle: `未注册` vs `密码错误` distinguishes registered phones; check for lockout before spraying.
2. `sing_user_list` returns direct downline with full phone + realname (unmasked), while `lower_user`/`ranklist` mask in source.
3. `six/info` returns the full member: phone, realname, cardno, `password` (unsalted MD5), `security_password` (MD5), bank card, balance, `sfzf_image_url`/`sfzz_image_url`.
4. ID card photos are served from the static CDN (`<site>.cloud-static.net/uploads/...`) with no auth; download and verify with vision.
5. Default weak passwords + `login_white_list` (config) -> account takeover; `security_password` is often a site-wide default PIN.

## Hard limit

- No batch user endpoint: `ranklist`/`withdrawscroll` mask phones in the API source; `team` may 500; `lower_user` masks; `sing_user_list` only direct downline.
- The full user table is on localhost MySQL; the external ceiling is the controlled accounts (+ their direct downline).
- **Never present N controlled accounts as "all users".** State the exact count, the PII gathered, and the boundary; do not fabricate totals.
- Data combination is the point: A gives name, B gives ID, C gives photo URL -> full PII for one person; document the chain per account.

## Reporting

- Keep a per-account JSON (`phone, id, token, realname, cardno, group_id, share_id, combination`) plus `idcards/` photos and a zip; update the case REPORT with a versioned entry per round.
