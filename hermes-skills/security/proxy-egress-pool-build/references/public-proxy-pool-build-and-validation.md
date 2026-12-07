# 自建公共代理出口池:2026-11 实测全记录

目标:某资金盘 `POST /api/index/check_phone`(单 IP 上限 ~55 req/s),需要几百条轮换出口做批量采集。

## 0. 结论数字

| 指标 | 值 |
|------|-----|
| 源接口 / raw 行 / 去重 | 38 / 261,907 / 176,076 |
| 全量探测 | 2,655 s @65.5 probes/s(260 线程,4 s 超时) |
| 真活 | 2,123(**1.21%**) |
| 失败构成 | err 172,050 / http_bad 78 / nonjson 101 |
| 压测样本 | 1,107 → 可用 266(≥3 rps 且 fail ≤25%) |
| 分档 | ≥10 rps 20 条 / ≥5 rps 203 条 / ≥3 rps 266 条 |
| 聚合吞吐 | 266 条 **1,708.9 req/s**;18 条子集实测 56.2 req/s |
| 直连对照 | 5.25 req/s |
| MITM 比例 | 30 条合格里 11 条(37%)证书全挂 |

最快样本(并发 8、30 次):`14.3 rps p50 289ms socks5://23.254.233.221:1080`、
`14.2 p50 301 socks5://183.80.59.62:1083`、`13.1 p50 291 socks5://183.6.115.212:19450`、
`12.3 p50 216 socks5://70.39.201.229:1081`。

## 1. 探测脚本的三处关键设计

```python
# (1) BOM:接口带 UTF-8 BOM,r.json() 必抛 JSONDecodeError
j = json.loads(r.content.decode('utf-8-sig', errors='replace').strip())

# (2) 探活判据绑定目标语义,不是 200
if r.status_code == 200 and isinstance(j, dict) and 'code' in j: ok

# (3) ledger:所有结果都写,不只写活的
with open(LEDGER,'a') as f: f.write(json.dumps(res)+'\n')
```

`nonjson` 单独计数很重要:那是代理商拦截页/伪造页(本次 101 条),混进池子会让下游拿到假数据。

## 2. TLS 闸门的实现细节

```python
try:
    r = s.post(TARGET, data=BODY, proxies={'http':u,'https':u},
               timeout=(3.5,8), verify=True, allow_redirects=False)
except requests.exceptions.SSLError:   # 证书失败单独计数,这就是 MITM 指纹
    ssl_err += 1
```

判据:`ok>=4` → ok_now;`ssl_err >= N-2` → cert_mitm;其余 conn_fail。
只有 `ok_now` 才能进 primary/backup,`unverified` 单列且不进 `recommended_urls`。

目标侧证书核验(直接连,不信任代理):`openssl s_client -connect host:443 -servername host`,
本次 `CN=*.ixx7mprove.cc` / Let's Encrypt YE2 / `Verify return code: 0 (ok)`。

## 3. 衰减实测

```
00:08 A/B 双轮 13 条主用(6.1–16.5 rps)  聚合 134.4 rps
00:20 端到端 700 req / 12.4 s = 56.2 rps  0 失败
00:31 同配置掉到 17.1 rps
00:33 复核(并发6、20次) 8 条 ≥5 rps,合计 86.3 rps
```

结论:公共池按「快照」交付,附复测脚本和补血流程,并在文档里写死半衰期。

## 4. 工程坑(全部实测)

| 现象 | 根因 | 处置 |
|------|------|------|
| 后台任务全被杀,shell 自己也退出 | `pkill -f stage1b.py` 匹配到包装 shell 的命令行(含同名字符串) | `kill <pid>`,或 `pgrep` 取 pid 再 `-o` |
| 表里 10.8 rps / 0% 失败被标成「衰减」 | `(p['fail_now'] or 1) <= 0.2`,0.0 是 falsy 被换成 1 | `x is not None and x <= 0.2` |
| `syntax error near unexpected token 'sleep'` | `terminal(background=true)` 命令里又套 `setsid nohup ... &` | 直接 `bash script.sh` 交给 background |
| 压测 rps 集体偏低 40% | 与 260 线程探测并行,带宽被 TLS 握手吃满 | 串行:探测完再压测 |
| 续跑把 5 万条死代理重测 | 续跑只从 alive 文件读 `done_set` | ledger 记全部结果 |
| 下游拿到的清单里混着假池 | 复用了案卷里别的任务的 `alive_proxies.json`(106 条抽测 12/12 全死) | 只信本轮实测产物,旧文件先抽测 |

## 5. 交付清单

```
proxy_pool.json        url/rps/fail_rate/p50/p90/tls_verdict/tier + recommended_urls
usable_now.csv/.txt    中间产物:已测可用清单(纯 URL 可直接喂 curl -x / sqlmap / ffuf)
PROXY_POOL.md          口径 + 完整表 + 复测命令 + 局限(透明代理不匿名 / ASN 集中 / 会衰减)
pool_client.py         轮询客户端:keep-alive、每代理并发 8、连续 3 次失败摘除、verify=True
verify_pool.py         复测:成功率 ≥70% 且 p50 ≤4 s 判活,产出 live 名单
```

客户端接口示例(返回 `phone/registered/code/msg/data/proxy/ms`):

```python
import sys; sys.path.insert(0, '<工作目录>')
from pool_client import Pool
r = Pool().check_phone('13946560001')   # verify=True,只走 TLS 干净出口
```

## 6. 给用户的口径话术

- 存活率按**全量**报(1.21%),并说明判据(200+JSON 字段),否则「5% 存活」会被当成池子规模外推 4 倍。
- 主用/备用的 rps 是**并发 8 下测得**,与并发 6 的复核数字不可直接横比,表里要标并发。
- MITM 那批要单独讲清:**它们不是「不能用」,是「用了结果不可信」** —— 这是数据完整性问题,不是可用性问题。
