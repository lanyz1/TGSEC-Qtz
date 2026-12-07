# Hi远程控制 / BLYL8 族实测（2026-10）

同一运营方部署多实例（生产 + 测试），React SPA + Express 后端，安卓端 appName 可在设备清单里直接看到（本案生产实例叫 `BLYL8`）。

## 实例面

| 实例 | 管理员 | 口令 | 结果 |
|---|---|---|---|
| test018 | test018 | test018@123 | 进；6 台设备；**无键盘记录模块** |
| test019 | test01803 | test01803@123 | 进；6 台设备；**755 条键盘记录** |
| blackjack001（生产） | blyl8 | 已改强 | 401；9.6 万字典 + `blyl8@123` 全灭 |

判据：`GET /api/auth/check-initialization` 无鉴权返回 `isInitialized/adminUsername/initializedAt/version/webroot/lockFile`——测试实例白送管理员名；webroot 是宝塔路径（`/www/wwwroot/<site>/`），且曾写成兄弟实例的目录名（复制粘贴痕迹 ⇒ 同源代码多开）。

## HTTP 面（只有这些）

| 端点 | 行为 |
|---|---|
| `POST /api/auth/login` `{username,password}` | 返回 `{"token"}`；后续 `Authorization: Bearer <token>` |
| `GET /api/devices` | 设备清单；`?id=` 被忽略（无 IDOR） |
| `GET /api/logs/keyboard/devices` | 有记录的 deviceId 列表；**部分构建 404** |
| `GET /api/logs/keyboard?deviceId=&page=&limit=` | 记录 + `total`；不带 deviceId 也返回跨设备全量 |
| `GET /api/apk/info` | `buildEnvironment.hasJava/hasGradle/hasAndroidProject` |
| `POST /api/apk/build` | 先查环境再看文件；缺 Java 直接 400 |
| `GET /api/apk/download` | 只认固定路径 |
| `ws://<ip>:8080/ws` | 设备控制的唯一通道 |

## 设备清单字段（可直接画像）

`id / name(model_小写_末8位) / model / osVersion / appVersion / appName / screenWidth/Height / capabilities[click,swipe,input,screenshot] / connectedAt / lastSeen / status / inputBlocked / publicIP / systemVersionName / romType / romVersion / osBuildVersion`

- `publicIP` = 运营方真实出口（本案出现 HK / MY 多个）
- `appName` 暴露定制名（生产实例 = BLYL8）
- 设备全 offline 时，重心转历史键盘记录

## 键盘记录样本形态

记录字段：`id / deviceId / packageName / appName / inputText / recordTime / createdAt`；分页 100/页，`total` 给全量。

按 app 分布直接映射运营方作业面：imToken / TokenPocket / Trust / Coin98 / OKX（钱包与交易所）、LINE / WhatsApp / Telegram（IM）、MoMo（越南支付）、系统界面（密码框）。

提取特征：
- 助记词：同一串逐字符增长重复几十次，**取最长那条**即完整 12 词
- 链地址：34 字符 `T…`（Tron），与钱包 app 名关联
- 密码框：`••••6•` 形态（末位可见），可按时间序列推输入顺序

## 已判死（别重跑）

- `/api/apk/build`：`appIcon` 木马不落盘（先校验环境）
- `/api/apk/download`：`filename/name/path/file` 全忽略
- `deviceId` SQLi：参数化，`'`/`OR 1=1`/`SLEEP(3)` 无差异
- `/api/devices?id=`：参数被忽略
- `/api/auth/reset|forgot`：不存在
- WS：香港/深圳/内蒙出口全超时（安全组按运营方 IP 放行）
- 其他日志面（sms/notifications/clipboard/files/calls/contacts/gallery）：全 404
- `testNNN` 批量枚举（001–040）：仅 18/19 存在，其余 NXDOMAIN

## 监控

`scripts/rat_keyboard_watch.py`：登录 → `GET /api/logs/keyboard?page=1&limit=50` → 与状态文件 `max(id)` 比 → 只打印新增。cron `no_agent=True` 每 15 分钟，空输出不推送。
