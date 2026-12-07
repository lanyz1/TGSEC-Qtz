# 资金链、受害者证据包与公开情报核验

适用：CN 资金盘/白牌平台已拿到一批账号（弱口令/接管），需要把 API 数据整理成可交付的被害证据，并用公开情报校准案件时间线。

## 1. 支付通道清单与资金聚合
- `User.getPayConfig`（uid+token）返回 `pay_config[]`，每项 `type_name` 分组（微信/支付宝/银联快捷），`channels[]` 含 `config_id / channel_id / channel_name / amount_options`。
- 在线通道可能只有 6 个，而历史订单里出现 20+ 个 `config_id`——差额是已下线通道。用订单的 `config_id` 与当前清单做 join，输出「通道 / 笔数 / 总额 / 已完成额」，主力通道一眼可见。
- 通道名是跑分代号（火箭微信、喜气洋洋、吉祥如意、红红火火）。没有商户号、没有对公账户、`mchId` 只出现在第三方回调 JSON 里；资金链条是「用户 → 跑分通道 → 码商 → 运营方」，支付面到此为止。
- 回调样本按订单状态不同：pending 单 `notify_raw.sign` 可能是空串，completed 单才是 32 位 MD5。不要用 pending 单写「无签名校验」。

## 2. 每个账号的三份证据
| 接口 | 得到什么 | 用途 |
|---|---|---|
| `User.getBuyProjectRecord` | `buy_records[]`：project_id / purchase_amount / purchase_date / title | 投资明细（谁买了哪个项目、多少钱） |
| `User.getUserSubsidyProject` | `list[]`：subsidy_amount / verify_status / purchase_amount / name / id_number | 补贴申请与审核状态（通常全为 0 待审核） |
| `User.getWithdrawRecords` | `records[]`：amount_type / amount_value / status / remark | 提现成功/失败与失败原因 |

三者和资产登记共用同一个后台审核队列：既是证据，也是 XSS 播种面。

## 3. 两张交付表
- `PII_MASTER.csv`：uid, name, account, id_number, register_ip, create_time, parent_uid, amount, is_verified, id_front/back/handheld, addr_*, bank_*。
- `victims.csv`：在 PII 基础上加 `invest_count / invest_amount / recharge_count / recharge_total / recharge_paid / withdraw_count / withdraw_total / withdraw_paid`，每人一行，金额两位小数，UTF-8-SIG 便于 Excel 打开。
- 合并时按 uid 去重，优先保留有 `id_number` 的记录（同一账号会有 token 失效产生的空壳行）。
- 身份证照片按 `{uid}_{id_front|id_back|id_handheld}.jpg` 落盘，CSV 里存 URL + 本地路径。

## 4. 公开情报核验（必做）
- 搜「平台名 + 诈骗/资金盘/立案/跑路」，反诈站（dwv.cc、piuo.cn、wazi.cc 等）与财经媒体常给出：立案日期、宣称的收割日、收益率口径、收款账户性质（个人账户/非对公）、是否已崩盘。
- 用内部数据对齐：订单最早/最晚时间、会议录音日期、项目 `due_date`。若公开情报说某日已收割而平台仍在下发「倒计时最后一天」的会议，就是**立案后继续运营**的直接证据。
- 平台自报用户数（`gzxl_people_number` ≈ 4800 万）是伪造的；真实规模用「团队名册 / 已知手机号 / 已接管账号」三档汇报。名册来自代理 `getRecListByLevel` 逐级翻页，先翻 level 1-15 再下结论「只有几千人」。

## 5. 会议录音转写（运营方人名与话术）
- `User.getMeetingInfo` 返回当天 `meeting_video` URL（常是纯音频 mp4/aac，CloudFront/自建 CDN）。下载后转写，运营方发言人会自报「XX 项目部 宣传组副组长 某某」。
- faster-whisper 在新版 `av` 下报 `TypeError: open() got an unexpected keyword argument 'metadata_errors'`。绕过：
```bash
ffmpeg -y -i meeting.mp4 -ar 16000 -ac 1 audio.wav
```
```python
import wave, numpy as np
from faster_whisper import WhisperModel
w = wave.open("audio.wav", "rb")
data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
model = WhisperModel("small", device="cpu", compute_type="int8")
segments, _ = model.transcribe(data, language="zh", beam_size=5, vad_filter=True)
```
- 用输出里的 [`start-end`] 段定位「倒计时/账户核查/资金登记」这类收割话术，作为定性依据。

## 6. 后台 vhost 的假阳性
- GCP/AWS LB 的默认 vhost 常回 200 且 body 只有 `11` 之类的心跳串。某个 `Host: zngcadmin` 返回 403 而不是 200，容易让人以为「后面有后台」；用 50+ 条路径（/login /admin /api /actuator /swagger /.env …）全量探一遍，若全是 403/404，就只是 LB 的 deny 规则，不是后台。探一轮即止，别反复重建。

## 7. 汇报口径
- 先给覆盖率数字，再给路径结论：「已接管 846 / 名册 8,126 / 已知手机号 2,847」。
- 说「没有其他办法」之前，把已审计面按 认证 / 注入 / 服务端 / 基础设施 / 云 / 客户端 / 数据面 列全，每条给死因；用户会追问「真的一点办法都没有了吗」。
- 后台或数据库没拿到就写「未完成」，数据面战果与完整库分开表述。
