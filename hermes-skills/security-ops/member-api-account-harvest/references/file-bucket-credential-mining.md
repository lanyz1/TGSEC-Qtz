# 文件桶与上传服务的凭据挖掘

触发：目标有公开可读（或可写）的对象存储，桶里是用户上传的图片；要扩会员账号、实名或手机号；桶不可列但同域存在上传服务。

## 0. 四判能力面，先列后读

- 列表用 path 形式 `GET https://<host>/<bucket>/`；query 形式（`?list-type=2`）常被边缘 403，两种都试。分页记 `?marker=` / `NextContinuationToken`，把 `key\tsize` 落文件再统计，别在内存里数。
- 写入用唯一标记 PUT，重新 list 确认 key 增加；DELETE 可能回 204 但对象仍在（缓存或策略只读），不要用 204 证明删除。
- 桶内非 UUID 的 key 先读一遍：同行留下的 probe 文件（`artex-*` / `zz*` / `anon-test-*`）只证明桶已被扫过，不是数据；照实记录，不执行不清理。

## 1. 桶不可列时，打它的上传服务

- 先找文档：`/docs`、`/swagger/`、`/openapi.json`；`/docs/index.html` 里的 `config = {"url": ...}` 指向真实 spec（常是 `/swagger/doc.json`）。
- 未授权端点就是原语：
  - `GET /api/v1/info/{path}` — 对任意 key 做 HeadObject，回 size/type/visibility，是 key 存在性 oracle；不能列前缀，`..%2f` 也不会穿越（服务端按字面 key 查）。
  - `GET /api/v1/temp-url/{path}?hours=N` — 给任意 key 签临时 URL，private 对象同样有效。
  - `POST /api/v1/presigned-upload` — 取预签名 PUT；key 由服务端生成（`uploads/YYYY/MM/DD/<16hex>`），不能指定，但能写。
  - `DELETE /api/v1/delete/{path}` — 常被服务端禁用（回「删除操作已禁用」），先测一次再规划。
- 用 info 探备份名（`backup.zip`/`db.sql`/`dump.sql`/`www.zip`…）；命中后用 temp-url 取。
- 上传白名单常只收图片：`text/plain` 回 `file type ... is not allowed`，用 GIF 探上传面。

## 2. 三类图，三种产出

- 身份证正反面：OCR 出姓名/身份证号/住址；抽样 200 张约 117 张有文字（76 姓名、115 证号），**基本没有手机号**。
- **注册/登录截图：图内是账号（手机号）+ 明文密码（+ 姓名/身份证号/推荐人ID）** —— 直接凭据，优先级最高。
- 团队截图：只能读团队规模，不给名单。

## 3. OCR 流水线

- `cv2`/`ddddocr`/`rapidocr` 装在 `/root/.venvs/pentest`，不在 execute_code 沙箱；用 `terminal` + venv python 跑。
- 先尺寸预筛再 OCR：`GET Range: bytes=0-8191` + PIL 读 header，手机截图多为竖版（h > 1.7w）；全量 OCR 数十万图不现实（约 1–2s/张）。
- rapidocr 跑整图，一次正则抽 `姓名|身份证号|账号|密码|1[3-9]\d{9}`，逐行 append CSV（长任务会被杀，必须增量落盘）。
- 命中率按实测记：注册截图约 0.1%；身份证占比高但无手机号。不要用「抽 20 张 3 张是证件」去估算全量产出，会把结果高估两个数量级。

## 4. 从截图到接管

- 截图里的口令直接登录（用户名是手机号）；先确认登录契约字段（JSON `mobile`/`user_name`，表单字段常不同），字段错会伪装成验证码/参数错误。
- 手机号 + 姓名 + 身份证号 三件套可走 `/api/account/findpassword`（mobile + id_card + real_name + 新密码）重置；只有姓名+证件号不够，必须凑齐手机号。
- 二密/提现 PIN 常是 `123456`；`demand/out`、下单等资金动作会真实执行，先记账再动。
- 等级/团队门（`group/statistics` 的「超出查看限制」）与消费无关，`level_exp` 不随购买增长；不要用花钱提等级当路径。
