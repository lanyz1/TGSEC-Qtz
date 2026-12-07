# FastAdmin auth model and patch checks

## Token model

| Credential | Issued by | Shape | Where it is used |
|---|---|---|---|
| Frontend session | `/index/user/login` | `PHPSESSID` + `uid` + `token` (UUID) cookies | `/index/*` pages, profile, member center |
| API token | `/api/index/login` | 32-hex string in the JSON body `token` | `/api/<controller>/<action>` |
| Admin session | `/master.php/index/login` | FastAdmin admin session cookie | `/master.php/*` |
| CSRF token | login/profile pages | 32-hex hidden `__token__`, single-use per session | form POSTs |

The API token is stored in the member row and is only set by the API login. A frontend-registered user has `mobile` populated but `phone` empty, so `/api/index/login` (which queries `phone`) reports “当前账号未注册”. Do not spend time trying the frontend UUID cookie as a body/header/cookie token for the API.

## Patch checks

### `_empty` template injection (frontend getshell)
- Vulnerable: `application/index/controller/User.php` `_empty($name)` → `$this->view->fetch('user/' . $name)`; fixed in `V1.0.0.20200920_beta` by deleting the method.
- Test: GET `/index/user/_empty?name=test` without login. A 200 page titled `温馨提示` is the site's custom 404, not the vulnerable action. Log in, then GET the same URL: nginx 404 means the method is gone; a rendered template/exception means it is present.
- If present, the chain is: upload an image whose bytes survive (PHP appended after a valid image header) via the frontend avatar upload, then call `_empty` with a traversal to that file. `is_file()` on Linux needs every intermediate directory to exist, so the traversal base matters.

### `ajax/lang` file read
- Patched builds ignore `controllername` traversal and always return the language pack. Test `../`, `..%2f`, `....//`, double-encoding; a same-size language pack for every payload means patched.
- Do not confuse the frontend `/index/ajax/lang` with the admin `/master.php/ajax/lang`; both were hardened in current releases, but the response bodies differ.

### Route oracle
- Unknown action in a FastAdmin module: 404 or the custom `温馨提示` page.
- Existing action behind auth: JSON `{"code":3,"msg":"请登录"}` (API module) or a login redirect (admin module).
- Use this to enumerate management actions (`gmlist`, `memberlist`, `alluser`, `manage`, `gmuser`) before attempting to reach them.

## Admin lock semantics

- `fa_admin.loginfailure` and `logintime`: after 5 failures the account is locked for 24 h (`请于1天后再尝试登录`).
- The lock is per account, not per IP: XFF rotation, proxy rotation and logout do not clear it.
- Only one password attempt per day while locked; order the candidate list by likelihood and put the highest-probability candidate first.
- The GA code is validated before the username, so a valid code can be used to enumerate usernames for the remainder of its 30 s window. `root` may bypass GA entirely.

## WAF / proxy behaviour seen on FastAdmin origins

- `POST` body `s=` bypasses nginx rules that match the literal `admin` in `$arg_s`; it reaches the router but not past controller auth.
- `/./<literal-name>` bypasses WAF rules keyed on an exact filename (403→404), not extension rules.
- A high-defence reverse proxy may forward only `/api/` paths (502 on `master.php`) and ignore `Host`, so a “new” domain on the same proxy still lands on the old backend.
- Rate limiting after mass login attempts shows up as a falling requests/s counter long before an explicit block; pause or rotate egress rather than pushing through.
