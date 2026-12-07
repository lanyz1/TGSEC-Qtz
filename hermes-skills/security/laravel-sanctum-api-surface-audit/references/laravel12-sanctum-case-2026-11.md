# 案例：Laravel 12.57.0 + Sanctum 会员盘（2026-11）

脱敏记录，仅保留可复用的结构与数值，无凭据/密钥/真实 PII。

## 指纹

- `laravel/framework v12.57.0`（Whoops 页取出）
- Bearer 形态 `数字|随机串` → Sanctum personal_access_tokens
- 业务码 `code: 1` 成功 / `code: 3` 未登录
- 表前缀 `fa_yl_`；`admin_extensions` 表存在（laravel-admin）但面板不在本机
- `APP_DEBUG=true`，`ValidationException` → Whoops 500 页（约 50 帧 / 5KB 源码）

## 路由面（131 条，三来源合一）

- APK/uni-app `app-service.js` 静态抽取：113 条
- POST 词表 fuzz（13 前缀 × 207 词 = 3105 组合）：22 条真路由
- 嵌套 fuzz 新增 18 条：`team/receive`、`receive-account/pay`、`salary/info`、`sign/info`、`invite/detail|config|receive`、`address|bank` 的 `detail|update|delete`

判据：POST 未知 → nginx 404；GET 打在 POST-only 路由 → Laravel 405；不带 Host → 502。

## 源码泄露（invite/detail 空 body）

```
App\Http\Controllers\Api\User\InviteController->detail():50-67
  FaYlInviteConfig::query()->where(['id' => $id])->first()
中间件：normalizePath → shouldMonitor → recordAndDetectSweep
        SanctumAuthCacheService::forgetAllTokensForMember
解密中间件：json_decode($decrypted['data']) → $request->merge($data)
```

## 反扫实测

- 40 个 token 抽样：活 20 / 死 19 / 未知 1
- 死因：单账号短时扫多路径触发 `forgetAllTokensForMember`
- 修复：`code:3` → 用留存口令重登换 token 重试（见 SKILL.md §4）

## 数据通道产出

| 通道 | 字段质量 | 备注 |
|---|---|---|
| `user/info` + `user/real/detail` | 本人真名打码、uid | 基础 |
| `user/team/lower` | 下级打码号 + 真名 + uid | 防爬 |
| `user/transfer/record` | **对手方全号 + 真名 + uid** | 58 条 → 17 个新全号 |
| `user/salary`、`user/sign` | 低价值 | 可砍 |

## 阴性结论（带证据）

- IDOR：19 端点 × 4 参数 × 双账号差分，去 `time` 后逐字节相同
- 头信任：4 个头全无效；裸 `Bearer <id>` → 401
- SQLi：`1'` 回 id=1；`sleep(3)` 1.06s
- LFI/SSRF：article/help 丢参
- 上传：内容识别 + 强制随机名 + `.png`，filename 穿越无效
- 高段端口：23119/31769/32716 为 SYN-ACK 假阳性，`-sT` 复扫全 filtered

## 版本–CVE 判定

Laravel 12.57.0 < 12.68.0，GHSA-f9x3-7vq9-cph6（TokenGuard 类型混淆）在册，但目标走 Sanctum，十组 `api_token` 变体全 `code:3` → 不在影响面。
