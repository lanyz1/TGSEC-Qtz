# Screenshot OCR harvest from a public bucket

Goal: turn a public bucket of user uploads into credentials and PII, without OCR-ing the whole store.

## Filters first (cheap), OCR second (expensive)

| class | shape | typical band |
|---|---|---|
| phone screenshot (login/registration) | portrait, h/w >= 2.0, w 900–1300 | 300–600KB |
| KYC ID card | landscape ~1.6:1 or portrait ~1.67 | 1–5MB |
| avatar / thumbnail | square | < 200KB |
| team dashboard screenshot | portrait, h/w >= 2.0 | 300–900KB |

Fetch only the first 8KB with `Range: bytes=0-8191` and let Pillow parse the header for dimensions —
this is ~10x cheaper than downloading every object.

## OCR

- `rapidocr_onnxruntime` handles phone screenshots and ID cards out of the box.
- For captchas: `ddddocr.DdddOcr(show_ad=False, beta=True)` on `cv2.threshold(gray, 60, 255, cv2.THRESH_BINARY)`
  works ~9 attempts/s with retries; a captcha key is single-use once a login validates.

## Extraction regexes

```python
RE_ACC   = re.compile(r'(?:账号|手机号码|手机号)\s*[:：]?\s*(1[3-9]\d{9})')
RE_PHONE = re.compile(r'(?<!\d)(1[3-9]\d{9})(?!\d)')
RE_PWD   = re.compile(r'(?:登录密码|密码)\s*[:：]?\s*([A-Za-z0-9!@#$%^&*._-]{4,24})')
RE_NAME  = re.compile(r'(?:真实姓名|姓名)\s*[:：]?\s*([\u4e00-\u9fa5]{2,5})')
RE_ID    = re.compile(r'(\d{17}[\dXx])')
```

Validate the 18-digit ID with the GB 11643 checksum before trusting a row — OCR mangles digits.

## From hit to account

1. phone + password → member login endpoint (JSON body; field names vary — check the SPA bundle's login
   call, e.g. `mobile/password/captcha/captcha_key`).
2. Captcha: fetch `/api/captcha` → `{key, captcha}`; solve; one key per attempt.
3. On success: `account/info` → `user_id`, `real_name`, `pid`, `recommend_code`, level.
4. Agent accounts (`group_users > 0`) are the prize: their team endpoints return downline names/phones.
   A level-0 account is usually blocked from other users' team data even with a valid token.

## Pitfalls

- Password regex must stop at the next label; `密码` also appears in `确认密码` and `忘记密码` — test on a
  known screenshot first.
- Registration screenshots sometimes show `手机号码不存在` — the number in the image may be a typo or an
  unregistered placeholder; do not assume every screenshot row is a live account.
- Sample 100–200 filtered images to estimate hit rate before launching a multi-hour run; 0.1% is normal.
