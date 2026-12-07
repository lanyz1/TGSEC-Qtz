# 国梦 / pdoob APK 分发 → gis20x 同族 API（2026-11）

## 触发
主站 `gmxkoci.pdoob.com` / `guomeng.zglw-ops.top` 会员面需 CN 代理（本机 20021），后台 `gtadminops` admin 账号级 429。

## 链
1. CT/`%pdoob.com` → `doskcuw` / `qskpenn` / `rsjuwns.pdoob.com` 下载页直接吐 APK。
2. `rsjuwns` APK → `BASE_URL=https://gis20x.zglw-ops.top`（国投六网同栈，X-XL 签名）。
3. **gis20x 本机直连无 20021**；health / kefu/list / agreements / bank-list / business-config 匿名签名可读。
4. guomeng JWT 撞 gis20x = 401（token 不通用）；邀码公式 `invite[-5:]-23456=uid` 可复用。
5. 客服：`https://glwkf.rzcoz.com/c/h62vahsq` 需 `?appKey=`，缺则 `10007 入口不存在或已停用`。
6. iOS 下载链：`ndgzm.nzctjvr.com/...`；安卓仍走 pdoob 分发子域。

## 负结果（别重复）
- gis20x 注册滑块同报 `20007`，刷狠 429。
- kkyfl 兄弟桶 `gtgmtong/gtgmstatic/gmzloxiw/ysvoke` LIST 全 403。
- Jenkins `47.110.65.106` = `operations-test.jinlei.cc`，弱口/CVE 需认证。
- 148 meetsex Host 现多 404。

## 口径
同族 API 能直连 ≠ 全库。全库仍靠后台 export / XSS 偷 admin 会话。
