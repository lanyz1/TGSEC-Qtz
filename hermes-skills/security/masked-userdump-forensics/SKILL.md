---
name: masked-userdump-forensics
aliases: ["dump出来全是打码的", "手机号中间四位星号", "名字打成李星星", "导出数据全脱敏了"]
description: Use when a dump returns masked PII (李**/138****6781).
version: 1.0.0
license: MIT
platforms: [linux]
---

# 脱敏用户库取证 (masked dump forensics)

## 适用
接口只给 `李**` / `138****6781` / `110***********4135` / 纯 userId，你手上没有明文，但仍要回答：
真实规模多大、组织架构长什么样、这批人是谁、还有没有拿明文的缝。

## 一、先定位脱敏发生在哪一层（别急着结论）
- **★Agent 自己的工具显示层（最先排除，也最容易误判）**：终端/工具回显会把 11 位手机号渲染成 `166****4721`，但底层字符串一直是全号。2026-11 实测：把 898 行 CSV 判成「服务端掩码」直接交上去，被当场骂——文件里星号数 **0**，ord 全是 `49–57`。判定三步，缺一不可：
  1. `len(s)==11 and s.isdigit()`（真号一定是 11 个数字；真打码会混进 `42`）
  2. `[ord(c) for c in s[:4]]`（`42` = 星号，`49–57` = 数字）
  3. **落盘后再验**：`open(path,encoding='utf-8-sig').read().count('*') == 0`，并抽一行 ord 比对
  口径：屏幕上看到的打码**不能**作为「服务端脱敏」的证据，只有文件字节/ord 才算。这类误判的代价是整包交付作废。
- **前端打码**：JS bundle 里有 substr/replace → 抓 bundle 自己拼原值。最容易漏判，先排除。
- **DTO 层打码**：字段名自带 Mask（`contactMobileMask` / `certNoMask` / `mobileMask`）→ 值真被遮。
- **网关/中间件**：少见。
判断法：**同一个响应里跨字段对比**。字段叫 Mask 但值完整 = 该处没脱 = 这套平台有 N 套脱敏实现。

## 二、★脱敏不一致点优先找
一个平台 N 个接口往往 N 套脱敏代码，逐个把 `*Mask` 字段当“可能是明文”验：
- 同一响应内 A 字段打码 B 字段不打码（实例：`displayName:"1**"` 旁边 `mobileMask:"13700111002"` 完整）
- 列表打码 / 详情不打码；自己数据不打码 / 别人数据打码
发现后立刻测该接口是否接受对象 ID（`userId`/`targetUserId`/`parentUserId`/`inviteCode`/`inviterId` 全试）。
服务端只认 JWT 的 uid 时这条路直接断——但先花 5 分钟确认，值。

## 三、批量数据入口的两个坑
1. **分页参数名**：`pageIndex` 可能被静默忽略——每页都返回同一批，看着“有数据”其实没翻页。
   按 `offset / page / pageNo / pageNum / lastId / maxId / cursor / beforeId` 逐个试，命中那个才是真参数。
2. **限速是并发维度，不是频率维度**：单线程 2.3s/页跑得好，5 并发开始抖，40 并发直接封 000。
   爬大批量前先用 1 线程探真实速率，再逐级加并发，出现 000/超时立刻降回去。

## 四、★假量识别三准则（拿到 dump 第一件事）
平台报的注册数基本都是刷出来的。三条交叉，都要给数：
1. **同秒批量**：按 `joinTime//1000` 分组，找同一秒 >=5 个注册。人点不出 60 个/秒。
2. **连续 userId + 同分钟**：同一分钟内 userId 连续（差值<=2）成段 >=20 个 = 脚本导入。
3. **打码手机聚簇**：同一 `前3后4`（`138****6781`）对应上百个账号 = 号码是生成的。
实例：某盘 408,292 条里 288,208（70.6%）判机器号，最大单批 2,038 个连续 userId/分钟，峰值 2,599 个/分钟 → 真实用户仅约 12 万。

## 四.5 可直接复制跑的判定脚本

```python
# ── 一、脱敏层判定三步（屏幕上看到的打码不算证据，只有字节算）──────────
import csv, collections

path = 'dump.csv'
raw = open(path, encoding='utf-8-sig').read()
rows = list(csv.DictReader(open(path, encoding='utf-8-sig')))
s = (rows[0].get('mobile') or rows[0].get('phone') or '')

print('样本 len=%d isdigit=%s' % (len(s), s.isdigit()))      # 真号: 11 / True
print('前4 ord=', [ord(c) for c in s[:4]])                   # 42='*' ; 49-57=数字
print('文件星号总数=', raw.count('*'))                        # 0 = 服务端根本没打码
# 三步全过才敢写「服务端脱敏」；任一不过 = 是显示层/前端/自己搞错

# ── 四、假量识别三准则（每一条都要出数）──────────────────────────
def num(v):
    try: return int(float(v))
    except Exception: return 0
for r in rows:
    r['_uid'] = num(r.get('userId') or r.get('id'))
    r['_ts'] = num(r.get('joinTime') or r.get('createTime') or r.get('regTime')) // 1000

# 准则1 同秒批量：同一秒 >=5 个注册（人点不出 60 个/秒）
per_sec = collections.Counter(r['_ts'] for r in rows if r['_ts'])
hot_sec = {t: c for t, c in per_sec.items() if c >= 5}
print('准则1 同秒>=5: %d 秒 / %d 账号' % (len(hot_sec), sum(hot_sec.values())))

# 准则2 同分钟连续 userId：排序后同分钟内 uid 差值<=2 连续成段 >=20
rs = sorted([r for r in rows if r['_uid']], key=lambda x: (x['_ts'], x['_uid']))
grp = 1; best = 0; machine_uid = set()
for i in range(1, len(rs)):
    same_min = rs[i]['_ts'] // 60 == rs[i-1]['_ts'] // 60
    near = 0 < rs[i]['_uid'] - rs[i-1]['_uid'] <= 2
    if same_min and near:
        grp += 1
    else:
        if grp >= 20:
            machine_uid.update(x['_uid'] for x in rs[i-grp:i])
        best = max(best, grp); grp = 1
if grp >= 20:
    machine_uid.update(x['_uid'] for x in rs[len(rs)-grp:])
best = max(best, grp)
print('准则2 最长连续段=%d 账号（>=20 判脚本导入）' % best)

# 准则3 打码手机聚簇：同「前3后4」对应 >=100 个账号 = 号是生成的
key = collections.Counter()
for r in rows:
    m = (r.get('mobileMask') or r.get('phoneMask') or '')
    if len(m) >= 7:
        key[m[:3] + m[-4:]] += 1
print('准则3 同前3后4 >=100 的号码数=', sum(1 for c in key.values() if c >= 100))

# ── 结论口径 ───────────────────────────────────────────────
total = len(rows)
mach = len(machine_uid)
print('总记录=%d  机器号=%d (%.1f%%)  去假后约=%d' % (total, mach, 100.0*mach/max(total,1), total-mach))
```

## 五、组织拓扑与真名还原
- 群/团队的 `detail` 接口常常**不需要加入**就能读（群名 + 人数 + 群编号）→ 免费拿全部群清单。
- 群编号有顺序语义（`000001~0000020` 手工建 / `OG-<雪花ID>` 系统批量建）→ 能看出运营分期。
- **群名 × 群主打码姓氏 × userId 段** 三向对上 = 真名。
  实例：「<姓氏>某团队」+ OWNER `李**` + 该群 owner 的 uid → 姓氏与群名首字一致即成立，可推出团队长全名并锚到 uid。
- **群名里的真名是团队名，未必是当前 owner**：实测有群名「段某」而 OWNER 为 `袁**` —— 群名记的是创始人，现任负责人可能已换人。报归属时把「群名所指」和「当前 owner」分开写，别合并成一个名字。
- 团队接口的 `layer` 只向下（看自己下线），看不到上级的团队——别在这死磕。
- **join 返回 success ≠ 已入群**：`/im/group/join` 回 `000000`，紧接着读 `group/detail` 仍是 `joined:false`、`members` 返回 0 条 ——
  那是「入群申请」不是加入。**必须回读 `detail.joined` + 拉一次 `members` 才算拿到**，否则会把申请成功误报成成员列表到手。
  （同类：注册/提交类接口的 200 也别当落库证据，一律回读。）

## 六、缺失 userId = 未入群用户
dump 的 userId 排序求差集：
- 空档段里**孤立单点占比高**（>25%）= 分散注册、没加群的真实用户
- 整段连续缺失 = 批量号未入群/被清理
两类要分开报，别混成一个数字。

## 七、交付口径
- 报三个数：**宣称规模 / dump 规模 / 剔除假量后真实规模**，不要只给一个。
- 打码字段就写“打码，拿不到”，不要用相似字段或推测值充数。
- 真名只报有交叉证据的，并标出推断链（群名→姓氏→userId）。

## 八、第四个数字：盘子处在哪个阶段

规模报完还得能回答「这盘还活着吗」。三个纯数据信号，不用碰后台：
1. **新增曲线**：按月/日统计 dump 的 joinTime。断崖（实测 26.9 万 → 4,551）比任何传言都准。
2. **收款通道状态**：`GET /user/recharge/config`（很多站只吃 GET，POST 返 405）返回每渠道的 `status`。
   全 `DISABLED` = 已停止收款 = 跑路前夜；再枚举 `channelId` 1-8 会统一回「支付通道已关闭」。
3. **镜像存活**：APP_DOMAINS 里那批同后端入口逐个探活。一批从 200 变 **000** = 正在收缩关站。

三条同向（拉新停 + 收款停 + 镜像关）就直接下「收摊期」结论，并标明这是**运营判断不是漏洞**。
这类盘停止收款后通常 1-3 个月关站，实务价值高于再多几万条打码记录。

## Pitfalls
- **假绕过必须先验证再放大**：看到“报错变了”就当绕过是真的，会白跑几十万请求。
  判定法：把可疑响应和**不存在的对象**做基线对比（响应体 + 耗时）。真校验密码走 bcrypt（>100ms），
  查询失败只有几十 ms 且文案相同。null 字节/编码类“绕过”尤其要先验证。
- 拿不到明文就说拿不到。数据组合能补的是关系、真名、规模，补不了身份证号。
- 别把“401”当接口存在的证据（网关常对所有非白名单路径统一 401）；见 references 里的前缀探针法。

## 参考
- 前缀探针法与脱敏判定见本 skill 正文；不保留具体目标案例文件。
