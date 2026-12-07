# zhikangtiangong.com IM 后台（2026-11）

- SPA: `https://zhikangtiangong.com/admin/`
- Login: `POST /admin/auth/login`；API `baseURL=/admin`
- Body: `username/password/googleCode/smsCode`；SMS 关（「后台短信验证未开启」）
- 功能：`/im/user/page` `/wallet/*` `/withdraw/*` `/realname` `/security/user-invite-codes` `/log/login/export`
- DNS TXT → `kieosaw.rvpzg.com` + `im.desiresex.shop` + `im.xinyuim.com`
- OpenIM: `/api/auth/user_token` 活；`openIM123456`→1002；短串 `openIM123` 也要试；chat 登录要滑块；根路径 16B stub 无 H5 → 别排 Playwright
- 锁：admin 10010≈30min（文案带剩余秒）；多用户名各自锁；10009=IP
- 粘 Session 喷：假用户探通 → 同 Session 试密；admin 刚解锁连打会立刻再锁；HIT=0（本轮）
