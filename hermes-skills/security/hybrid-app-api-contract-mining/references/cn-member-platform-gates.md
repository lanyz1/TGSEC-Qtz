# CN member-platform gates: line / RuoYi / admin login

Recurring control plane of CN white-label member platforms (博彩/资金盘/会员盘). Every rule here was hit as a blocking gate; read it before concluding an API is dead.

## 1. The "line" (线路) gate

- Business endpoints are annotated per method. The POST handler can require an active line/tenant row while the GET handler of the same path does not.
- Symptom: every POST returns `暂无可用线路，请联系客服反馈` while `GET /api<path>?o=<cipher>` returns real data.
- The gate is server state, not request state: changing Host/domain, adding `lineId`/`tenantId` params or CN `X-Forwarded-For` does not clear it.
- Operators turn it off between campaigns. Probe the client config endpoint for the switches:
  - `online_switch`, `recharge_switch`, `withdraw_switch` — `0` means that flow is closed platform-wide.
  - `invite_url`, `download_url`, `online_link`, `offline_link` — new domains and operator contact paths.
- Practical consequence: while lines are 0, KYC / recharge / withdraw / card flows are unreachable by design. Harvest read-only surfaces instead of hammering POSTs.

## 2. RuoYi surface map

Fingerprint: `{"code":500,"msg":"…","data":null}` envelopes, `/api/system/*`, `/api/captchaImage`, `/api/login`, `/api/getInfo`, audit fields `createBy/createTime/updateBy/updateTime`.

| path | behaviour | meaning |
|---|---|---|
| `/api/system/dict/data/type/<type>` | 200 with rows, no token | permitAll dict endpoint — usable even with a customer token or none |
| `/api/system/user/list`, `/api/system/role/list`, `/api/system/menu/routers` | 401 no token, `403 没有访问权限` with a customer token | token recognized, subject has no admin role |
| `/api/getInfo`, `/api/system/user/profile`, `/api/system/config/configKey/<k>` | `500 暂无权限` with a customer token | user context resolvable but not a sys_user |
| `/api/captchaImage` | `{"captchaEnabled":false}` | admin login captcha may be off; does NOT imply brute-force works |
| `/api/actuator` | links = health/info only | no heapdump/env; do not assume actuator RCE |
| `/api/admin/<resource>` | 401 anon, 500 with customer token | admin-app controller family exists; wrong subject, not wrong path |
| `/api/login` vs `/prod-api/login` | same backend (`/prod-api/*` is proxied to `/api/*`) | two prefixes, one app |

The 401-vs-403-vs-500 split is a free authorization map: 404 = route absent, 401 = no token, 403 = token but no permission, 500 = token accepted but subject lookup failed.

## 3. Admin login: uniform error = pre-auth gate

- Send a too-short username (`zz`) and a too-short password (`x`) first. If field-validation messages appear, the endpoint is reachable and the body format is right.
- Then send a nonexistent user with a valid-length password and a real user with a wrong password. If both return the identical string, the message is NOT password verification — it is an IP/tenant/line precondition. Stop brute-forcing; rotate egress (CN IP) or find the tenant selector instead.
- JWT checks: `alg:none`, payload swaps under the original signature, and default-secret forgery all fail on a live RuoYi — one cheap try each, then stop. rockyou against HS256 rarely lands; do not spend hours there.

## 4. Member API inventory worth sweeping

When the client bundle yields `/client/*` paths, these families carry data:

- `mine/getCustomerInfo`, `mine/getMyGroup`, `mine/fundsDetailList`, `mine/withdrawList`, `mine/getCustomerBankList`, `mine/getCustomerAddressList`
- `team/registerRealNameList` — often unscoped (global latest registrations incl. plaintext password columns)
- `customer/getVoteList`, `customer/getVoteCustomerList` — global leaderboards with `customerId + realName`
- `home/getMettingPage`, `home/getOfflcialChat`, `home/getConfigValueByKey` — content, meeting links, switches
- `bonus/*`, `subsidy/*`, `agricultureInfo/*`, `reformFund/*` — project/subsidy listings

Sweep each with GET + empty payload before touching POST; then re-sweep the DATA hits with `searchValue`, `pageNum/pageSize`, `orderByColumn` to test paging and filters.

## 5. Evidence

Persist raw responses for: register result (id + token), profile GET, the global list page that contains your own account, and the config keys. "The account is in the DB" is proven by the server echoing your id back plus your row appearing in a feed that also contains unrelated real users.
