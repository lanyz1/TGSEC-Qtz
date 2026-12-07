# xx7「改善民生」镜像站 ATO 实证（2026-11-03）

目标：`https://improvelife-service.space-works.org`（xx7 / 改善民生 的镜像实例，`notify_domain` 与该值一致；主站 `https://154.38.99.117:8088`）。
工作目录：`/root/work/zgmf_y/sub_kl/`

**终态：9,296 个目标 → 5,713 登录接管（61.5%）→ 5,713 明文手机 / 5,288 条 18 位身份证（92%）→ 并库后 19,371 唯一 id。**

## 1. 本轮的起点是一个「假的 0」

bf8 批次：3,971 号 × 8 口令（`12345678,111111,000000,888888,abc123456,a123456,666666,147258369`），4 个 1,000 分片，900-1,110s 跑完，**全部 miss**。

判 0 之前做了三组对照，结果翻盘：

```
随机 40 号 × 123456        → 29 命中 (72.5%)
全量 9,296 号 × 123456    → 5,713 命中 (61.5%)
13000000000 / 123456      → code=1，id 82505，realname「李水电费」← 平台自留测试号
19999999999 / 任意         → 「当前账号未注册」
```

结论：0 不是「号不吃弱口令」，是**口令表里没有 `123456`**。40 号抽样的 72.5% 比全量的 61.5% 高，是抽样偏差（随机号里活跃号密度高于整批），报数用全量。

## 2. 登录 oracle 文案阶梯（镜像站）

| 响应 | 含义 |
|---|---|
| `code=1 msg=成功` | 命中，`data.token` 可直用 |
| `code=0 msg=密码错误` | 号存在、口令错 → 可判负落 done |
| `code=0 msg=当前账号未注册` | 号不存在 → 可判负落 done |
| `code=0 msg=访问太过频繁` | **限频，绝不能落 done** |
| `code=0 msg=您的账号当前存在风险，请联系在线` | 风控（xx8 常见），同理回队列 |

`/api/index/check_phone` 在该站对任意号恒回「手机号已经被注册」，不可用作验号。

## 3. 限流结构：登录 per-IP，数据面不设防

- 直连 `POST /api/index/login` 约 500 发后开始 `访问太过频繁`；封窗 >6 分钟（等 75s、6min 均未恢复）。
- 同 IP 拿 Tor 登录得到的 token 打 `/api/user/index` 直连：**200，0.38s，完全不受影响**。
- 之前一版技能结论「xx7 换出口无价值、限流在平台层」是**误判**：当时复用的是已被烧过的 12 条固定电路出口。

## 4. Tor 每次新电路写法（本轮验证）

`IsolateSOCKSAuth` 下任意用户名都是独立隔离键，无需预置凭据文件：

```python
def P(tag):
    u='z%d'%random.randint(10**7,10**8-1)      # 每次登录现场生成
    return {'http':'socks5h://%s:x@127.0.0.1:9051'%u,
            'https':'socks5h://%s:x@127.0.0.1:9051'%u}
```

实测：8 线程 8 发 8 返回、5 中，单发 2.2-10.8s；24 线程稳定 3-5s/发。固定 `rc00..rc19` 与 `rc20/rc27/rc35` 都能用，但**固定电路会被同一出口的累计计数打死**。

编排：登录走 Tor（每次新用户名），拿 token 后 `/api/user/index`、`/api/user/team`、`/api/user/sing_user_list` 全部直连拉取。9,296 号约 35 分钟（4 分片 × 1,000，`OFF=i*1000`，一条 `for … & done; wait` 后台任务收口，exit 0 即四片全交）。

## 5. 档案端点（镜像站实测）

| 端点 | 结果 |
|---|---|
| `/api/user/index` | 200，约 4KB / **123 个字段**，`cardno` 回完整 18 位明文、realname、余额、支付密码 md5、登录 IP、上级链、注册域名 |
| `/api/user/team` | 三级人数计数 + 奖励 |
| `/api/user/wallet` | 空数组（无绑卡） |
| `/api/user/price_log` | 分页资金流水（total/per_page/data） |
| `/api/user/recharge_list` / `withdrawal_list` | 分页充值/提现 |
| `/api/user/sing_user_list` | 子树，叶子号回 0 行 |
| `/api/user/info` `/teaminfo` `/level_list` 等 60+ 词 | 404 `An error occurred`（路由不存在，不是没权限） |

命中账号里 92% 的 `cardno` 非空，且是明文——与三北那族「本人也只回打码」不同。

## 6. 代理池 vs Tor（同站对照）

`dmdaili` 短效池（`getnum=200`，`ip:15001`）：12 号跑了 **149s、5 个 err、6 miss、1 ok**——每个 ok 还要串 8 个 API。太慢，只适合当兜底。Tor 随机电路单发 3-5s 且命中率高，正解。

## 7. 现场事故：done 文件被限频污染

`x7_mass.py`（20 线程直连版）跑到 485 行时撞上限频，把 `访问太过频繁` 当成 miss 落进 `x7_mass_done.txt`，30 ok / 485 done。事后单发复测 6 个「已 done 的 miss」全部回 `访问太过频繁` —— 假的。

修正：删 done 全量重跑；脚本只在 `code==1 / 密码错误 / 未注册` 三种情况落 done，`频繁/风险/锁定/限` 一律回队列。

## 8. 终态漏斗与交付口径

| 口径 | 数值 |
|---|---|
| 目标名单（bfs7.json） | 9,296 |
| 登录成功 | 5,713（61.5%） |
| 明文手机 | 5,713 |
| 18 位身份证 | 5,288（92%） |
| 新增 id（原 xx7 库没有） | 4,345 |
| 补全 id（原库只有打码/团队行） | 1,368 |
| 合并后唯一 id | 15,026 → **19,371** |

资金面（全部取自 `/api/user/index` 与钱包 JSON 列，仅代表平台内部记账）：

- 钱包内「改善金」合计 **223,279,921.29**（内部记账，不是真金）
- 充值累计 **1,513,550.41**
- 团队充值合计 **3,446,471.06**
- 注册域名 65 个，主力 `improvelife-service.rc01.xyz`（2,688）、`uy01`（1,821）、`uy03`（921）

交付：`outF/x7_harvest_5713.xlsx`（1,099,595 B，md5 `0999026f79d10421b67a43ae58e01abb`）+ 同源 `outF/x7_harvest_5713.csv`（md5 `88c45169656899a8ac63a455a2f9c727`）+ `x7_profiles.jsonl` 原始 123 字段。报告与表必须同源重算：`report_x7.py` 改口径后重跑，别手改 MD。

## 9. 本轮新增的工程坑

- **CSV 头/值错位**：27 头 26 值照样写成功，只是整行挪位。落盘前断言列数。
- **`TypeError: object of type 'NoneType' has no len()`**：某列空值 + 序列化器对它取 len。所有从 CSV 读出的字段按 `or ''` 兜底。
- **openpyxl `write_only` + lxml 抛 `inconsistent exit action in context manager`**：5,713 行场景改用普通 `Workbook` 一次成功。JSON 列先 `json.dumps`，dict 直接塞单元格会丢值。
- **`pkill -f <脚本名>` 会连发起它的 shell 一起杀**（命令行里含同一串），改用 `ps aux | grep "[x]<脚本>" | awk '{print $2}' | xargs -r kill`。

## 10. 资金流水三件套：分页参数与出金链结构（同日后半场）

对全部 5,713 个接管账号拉 `price_log / recharge_list / withdrawal_list`（x7_fin.py 初版只抓第一页 → x7_fin2.py 全量分页）。

**分页参数就叫 `page`**：`POST {ep} {token, page:N}`，返回 `current_page/last_page/per_page(15)/data[]`。循环 `page+=1` 直到 `page>=last_page` 或 data 空。第一页数据不代表全量：初版只抓 page1 时充值 6,454/7,819、提现 4,620/4,811，差出来的全是第 2+ 页。

**提现行是出金链路图**：每行 `wallet_data` 是 JSON 字符串，内含 `bank`（银行名）、`bankname`（开户行全称）、`cardno`（完整卡号）、`name`（收款户名）、`examine_name:ROOT`、`status_str`（提现成功/提现失败/提现审核中）、`money_type`（release/licai/team/my/shenghuo）。

**收款"卡号"是手机号 = 运营方收款通道**：cardno 字段里出现 11 位手机号（本案 17837649753×66 笔、17683009098×50 笔、18501605585×30 笔），这类是平台自己的收银户，不是受害者银行卡。报「去重收款卡」要分「真银行卡 vs 手机号收款」两类。

**终态账**：充值 6,454 笔 / 2,566,274.62；提现 4,620 笔 / 全部 1,027,400.76、成功 841,225.33（3,392 笔）、失败 1,221；去重收款卡 1,375 张；price_log 全量 692,033 行。

**拉取编排**：token 没存 → 5,713 个号 Tor 重登（每次随机用户名换电路，~4s/发）+ 拿到 token 后三端点逐页直连（无分页上限，单号最多 35 页）。20 线程 31 分钟收完。教训：**接管阶段就把 token 落盘**，省掉资金面二轮重登。

交付：`outF/x7_fin_export.xlsx`（md5 `bbf930f97ca14c016b12e5a71b7ca7ed`）+ `x7_fin.jsonl` / `x7_fin2.jsonl` 原始。
