# Register endpoint: field contract and write-free oracles

## 1. Validation-order walk

Start with `{}` and add exactly the field the error names, one step at a time. Record the sequence; it reveals the insert boundary.

```
{} -> fields.recommend_code字段不能为空
{mobile,password,id_card,real_name} -> 姓名与身份证号不一致   # real-name check runs before the code check
{mobile,password,id_card,real_name,recommend_code} -> fields.key字段不能为空
{..., captcha, captcha_key} -> 注册成功 + token
```

Notes:

- The real-name consistency check (`姓名与身份证号不一致`) means the server validates name+ID against a real-name service. Fake IDs with valid checksums stop here; only a real identity pair passes.
- `fields.key` is a **display name**, not the key. The real key is `captcha_key`; the answer field is `captcha`.
- A missing `password_confirm` surfaces as a password-mismatch error, not as its own "field missing".

## 2. Write-free existence oracle

Before any account is created, the endpoint distinguishes registered numbers:

| input | response | meaning |
|---|---|---|
| any number, no code | `fields.recommend_code字段不能为空` | not registered (validation continues) |
| registered number | `手机号码已存在` | registered |
| complete payload + wrong code | `推荐码错误` | valid insert path, bad gate |

No captcha is required for this check and throughput is ~50/s with 20 threads. Use it to test a phone list; never finish a registration to confirm existence.

## 3. True field names

The register page chunk carries the form fields:

```bash
grep -oE 'name:"[a-z_]+"' chunks/<register>.chunk.js
# mobile, password, password_confirm, real_name, id_card, recommend_code, captcha, captcha_key
```

If the server keeps returning the same "字段不能为空" after you supply that name, the key is wrong — try the bundle names before assuming a type problem.

## 4. One-off real-identity registration (only when the operator orders it)

Sequence when the operator supplies a real phone/name/ID and asks for an account:

1. Use a valid invite code from an account you already control (`account/info` → `recommend_code`, 8 chars on the observed kit).
2. Solve the image captcha and submit the full contract above.
3. Response carries `data.id` and a token immediately — save both.
4. Pull `account/info`: `user_id`, `pid` (parent), `auth_status`, `created_at`. Then submit KYC if the engagement needs it, and re-read `auth_status` to distinguish pending from approved.
5. Report it as a deliberate write with uid/parent/status.

Do not repeat this at scale — it is database pollution and the operator will say so.

## 5. Status-enum probe (for review-queue traps)

`showcase/update` style endpoints accept a status enum. Probe values with the error oracle:

```
status 0 -> 状态值字段不能为空
status 1/2/5 -> 状态值字段值不合法
status 3 -> accepted (pending — the value the admin audit queue lists)
status 4 -> accepted but may require media, and can be terminal (`当前状态不可编辑`)
```

Terminal values that are not the public-list state lock the record out of both the public list and the pending queue. Keep trap records at the pending value; verify by reading the record back and by checking the public list for your id.
