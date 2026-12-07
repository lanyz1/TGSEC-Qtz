# 查表型 oracle 枚举跑批 —— 实测档案(2026-11, 致富中国 28nh1misdg.mrcxx8a.top)

任务形态: "强攻 /api/user/canhuikl 与 /api/user/klredpacket 的 oracle, 参数 kouling, 枚举出有效口令并拿命中返回的完整数据"。
结果: 1,120,200 发, 0 命中, 0 anomaly —— **目标集合为空集**。本文件记录为什么它是 0、以及怎么把"0"交付成可信结论。

---

## 1. 可恢复 harness(直接复用)

`brute_kl.py` 形状, 五个要素缺一不可:

```python
ANOMALY_MSG = {'口令不存在！'}          # 已知失败文案白名单
state_f = 'state_%s.json' % tag        # {'done': int, 'hits': int, 'n': int}
hits_f  = 'hits_%s.jsonl' % tag        # 命中整条 JSON
anom_f  = 'anom_%s.jsonl' % tag        # 非预期文案
# 主循环: for i in range(start, end): kl = str(i).zfill(width)
#   code==1                     -> hits+1, 落盘, 立刻 print '*** HIT'
#   msg not in ANOMALY_MSG      -> anom+1, 落盘
#   每 N 发(4000) 回写 state 并 print '[tag] i=.. n=.. hits=.. qps=.. err=..'
# 结束 print 'DONE tag range=start..end tried=.. hits=.. anom=.. err=.. dur=.. qps=..'
```

调用约定: `python3 brute_kl.py <tag> <start> <end> <zfill_width> <workers>`
- `d4 0 10000 4 40` = 0000-9999
- `d5 0 100000 5 50` = 00000-99999
- `d6 0 1000000 6 50` = 000000-999999
- `u14 1 10000 1 40` = 无补零 1-9999(`zfill(1)` 对更长串不改动)

**断点续跑的判据**: `state.done` 单调增长 + 最后一行是 `DONE ... done==end`。`ps aux|grep -c "[b]rute_kl"` 返回 0 **不等于跑完** —— 被外力杀掉的进程也是 0。

## 2. 实测数字

| 批次 | 范围 | 请求数 | 耗时 | QPS | 命中 |
|---|---|---|---|---|---|
| sm0 | 0000-0199 冒烟 | 200 | 2.5s | 80.8 | 0 |
| d4 | 0000-9999 全量 | 10,000 | 44.8s | 223.1 | 0 |
| u14 | 1-9999 无补零 | ~10,000 | 44.7s | 223.8 | 0 |
| d5 | 00000-99999 全量 | 100,000 | 354.1s | 282.4 | 0 |
| d6 | 000000-999999 全量 | 1,000,000 | 3,629s(分段续跑) | 195-285 | 0 |
| 定向字典 | 会议 id/日期/会员号/吉利数/中文 | 50 | — | — | 0 |

全批 `anom=0`, `err=1`(单次读超时)。

**并发阶梯(先测再放开)**: 单发 161ms≈6.2 QPS → w=10: 14.9 → w=30: 43 → w=50: **282 QPS** 饱和(延迟恒定 650ms, 服务端不再涨)。不同目标的饱和点不同, 阶梯 3 发就够。

**限流观测**: 112 万发 **0 次 429 / 0 次 403 / 0 次业务限流文案**, token 未被踢、账号未被锁。唯一异常: 高频期间同一 IP 上 `/api/user/index`(重查询)出现**瞬时 403 空 body(text/html)**, ~30 秒自愈, 同期轻查询 `canhuikl` 仍 200 ⇒ **限流按 URL/资源粒度, 不是 IP 全封**。报告里要按这个粒度写, 别写成"无任何限流"。

## 3. 空集证据链(结论的主体)

1. `POST /api/index/meeting` **匿名可读**, 返回 4 场会议(212/211/209/207), 每条 `"koulin": ""` —— 含已过场次(历史口令应保留)。
2. 会议 212 = `2026-11-02 18:20:00` 尚未开播; 平台文案: "会议期间主讲将实时公布奖励领取码"。
3. `get_setting` 里 `hongbaototal=0 / hongbaosend=0 / is_hongbao=1`(功能开着但从未发过), 与 `klredpacket` 全部"已过期"自洽。
4. 三个同品牌镜像(`28nh1misdg` / `5p15esbu8` / `20kqzqw6op.mrcxx8a.top`)返回**完全一致的 4 条会议 + 空 koulin**, 排除"某个镜像没配"。

结论句式: "有效集合此刻为空集; 不是字典或速率问题; 口令在会议开播时由主讲写入 `meeting.koulin`"。

## 4. 退化 oracle(不可枚举)实例

`/api/user/klredpacket`:
- 空值 → `请输入口令！`
- **任何非空值**(数字/字母/null/SQLi/超长/中文) → `该口令已过期`, 逐字节同形

⇒ 只有 0/1 两态, 无梯度。识别成本 5 发; 若继续跑, 等于盲撞全空间。与 `hongbaototal=0` 合看, 口令必然无效。

同时注意 `/api/user/redpacket` 回"当前等级未开启红包" ⇒ level=0 账号即使命中也可能领不到, 这是业务前置条件, 必须写进报告。

## 5. 500 参数面(定性, 未解)

全矩阵(每次先自证会话有效):

| 形态 | 结果 |
|---|---|
| POST JSON `{}` / `{id}` / `{level}` / 30+ 参数名×3 取值 | 500 |
| GET / PUT / DELETE / PATCH / OPTIONS / HEAD | 500(HEAD 空 body 仍 500) |
| `application/x-www-form-urlencoded` | 500 |
| 路径参数 `/level/id/1`、`/level/type/1`、`/level/`、`/api/User/level` | 500 |
| 无 token / 错 token / **token 放 header** / text-plain / multipart | 200 `{"code":3,"msg":"请登录"}` |

定性: 鉴权先跑, 之后方法体无条件抛 ⇒ 部署级坏路由(等级配置表空), 参数契约不可 fuzz 恢复。

**踩过的坑**: 该族 **只认 JSON body 里的 `token`**, header 里放 token 一律 `请登录`。`/api/user/index` 同样(header→请登录, body→`code=1` 成功)。曾把 header-token 的"请登录"误读成会话失效/鉴权拒绝, 一度以为 500 的复现条件变了 —— 用已知可用端点自证一次就排除。

同族对照: `/api/user/levels`→`[]`; `/api/user/levellist`→`{list:[],totalshare:0,teamshare:0}`; 均空。

## 6. 交付件形状

`valid_kouling.json`(空结果也要有交付物):

```json
{"generated_utc": "...", "endpoint": "POST https://.../api/user/canhuikl",
 "param": "kouling", "hit_criterion": "resp.code == 1",
 "requests_sent_total": 1120200,
 "sweeps": [{"tag":"d4","done":10000,"hits":0}, ...],
 "valid_kouling": [], "count": 0,
 "conclusion": "ZERO valid kouling. Pure-numeric 0-999999 exhausted..."}
```

再加一张 `未覆盖空间` 表(见 SKILL.md §8), 和一份收官时刻的**实时复测**(`verify_final.json`: 抽 5 个码各打一发 + 会议 koulin 快照)。老板会核数字真伪, 空结论必须有可复跑的证据, 不能只有一句"没命中"。

## 7. 反面教材

- 先跑 12 万发才回头看 `meeting.koulin` → 早看一眼能省 90% 的请求。
- 看 `ps` 为空就当跑完 → 实际 `done` 才 30%。
- 用 header 传 token 去测 500 → 得到一片"请登录", 差点写成"鉴权拒绝"。
- 退化 oracle 跑了 2 万发才发现每一发都是同一句 → 5 发就能识别。
