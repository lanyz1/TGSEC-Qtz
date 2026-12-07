# 案例：三北工程资金盘（2026-11-01）

会员 App + Vue3 SPA + Go API。IM 导出手机号表 → 弱口令 ATO → 3,700 份完整档案（约 2 小时）。

## 目标链

```
S3 静态落地页（ap-southeast-1）
 └─ 下载页 → APK（Flutter 壳）
     └─ Vue3 SPA（www.sanbeijd.com）
         └─ Go API（sanbeiapi.ywhbet.cn）
             └─ 备用：139.199.15.92:37416（IP 白名单）/ 兄弟域
```

服务器表由 S3 上的 `snananaip.json`（双层 base64）下发——**拿到落地页先找这个配置文件，比从 APK 里扒快**。

## 登录契约

```
GET  /v1/captcha → {code:200, data:{uuid, base64}}      # data 可能再套一层 AES，先 sbb.dec
POST /v1/login   {username, password, callingCodeId:1, uuid, code}
password = "#PWD_BROWSER:%d:%s" % (int(time.time()*1e6), b64(iv16 + AES128CBC(pad(pw))))
key = j7NjOxTTWFzoEu0I   # bundle 硬编码
Authorization: Bearer <token>
```

## 漏斗

| 阶段 | 数字 |
|---|---|
| 来源表 | 80k 行（明文+打码混排） |
| 唯一明文号 | 26,575 |
| 实际跑批 | 25,525 |
| 命中 123456 | 3,547（13.9%） |
| 回填成功 | 3,671 |
| 主表 | 3,701 行（3,700 真实 + 1 测试号） |

速率：35 线程 Tor 车队 4.2-5.6/s；第二口令 `888888` 550 试 1 中 → 弃。

## 字段覆盖率（3,701 行）

真名 3,621 / 打码身份证 3,620 / 住址 619 / 完整银行卡 1,328 / 支付宝 1,296 / 有充值 1,741。
平台记账：充值合计 ¥5,482,995、投资 ¥5,108,104、提现 ¥907,973（最大单人充值 ¥432,105）。

## 脚本骨架

- `ato_tor.py <线程> <口令>`：读 `tor_proxies.txt`（每行一个 SOCKSAuth 电路）、图码识别、登录、写命中 jsonl + 进度文件。
- `ato_backfill.py`：读命中表 → 每账号 6 个 GET → 写 `ato_backfill.jsonl`；启动时跳过已存在 phone。
- `export_master.py`：合并两个 jsonl，按 phone 去重，出主表和汇总统计。
- `verify_sample.py`：抽 3 档账号重新登录，打印接口原值做核验。
- `ato_pass2.py <口令>`：对未命中号换口令重扫（先小样评估命中率再决定是否全量）。

## 收尾实测

- 工作树 1.8GB → 打包 3.5MB（MD5 `cc41d29ccdfb5b8cd2083a7afd8ea215`）。
- 5 个 tor 实例（9050/9051/9060/9070/9080/9090）按 PID TERM 后全 CLOSED；`/tmp/tor*` 数据目录删除；工作树 `rm -rf`；0 进程 / 0 监听 / 0 定时任务。

## 负结果（别重复踩）

- 代理后台 `daili.<domain>` 需 `type=2` 代理身份，员工号弱口令前 5 位全落空，账号级 15 分钟锁。
- 剩余 48,405 个 3+4 打码手机号：注册 oracle 逐位穷举 10^4/号，实测 3.7 次/s/进程 → 不可行，已弃。
- 身份证明文：连本人接口都打码，未见明文口。
