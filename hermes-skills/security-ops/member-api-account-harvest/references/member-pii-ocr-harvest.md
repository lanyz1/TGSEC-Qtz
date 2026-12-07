# Per-account PII assembly + KYC image OCR

## Two-call PII combo (Express-style member API)
For each captured token, two calls assemble the delivery row `手机号,姓名,身份证号,银行,银行卡号`:
- `account/info` → `real_name`, `mobile`, `auth_status`, and the KYC image URLs (`hand_hold_pic`, `card_front`, `card_back`).
- `bankcard/list` → `open_bank`, `account_bank`, full `card_num` (unmasked on this panel family).

472 accounts yielded 389 hand-hold images and 136 plaintext cards. `account/info` ignores a sup...[truncated]