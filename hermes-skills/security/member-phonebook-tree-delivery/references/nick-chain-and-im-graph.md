# nick 链真名/边提取 + TIM Web SDK 群成员

两份「不靠弱口令、不靠新爬树」的增量来源。前提：已有一份全站 phonebook（含 `nick`）和一批真实 `parentId` 边。

---

## 1. nick 链：全库最大的真名/上下级隐性字段

### 形态

`nick` 常见三种写法，都出现在同一个 userIm 全量导出里：

```
陈其江～张丽英～翟瑞丽团队     人~上级~上级的上级~团队
王海桑~陈敬民                  人~上级
中华慈善~熊建国                团队名前缀~人（顺序会反！）
雷战团队～孙助理                团队~人
131****9235                    脱敏手机（无名字）
```

分隔符不止 `~`/`～`：`-`、`—`、`–`、`·`、空白也大量在用（`杨彬-王红-张凯骏`、`马志远  圆梦启航`）。统一 `re.split(r'[~～\-—–·\s]+', nick)`——只切 `~`/`～` 会漏掉过半的链：补上 `-` 后真名从 98380 直接跳到 159768，多补 6.1 万个。团队名和人名会混在同一链里、顺序不固定——这是能不能用的关键判据。

### 先用真实边验证，再批量

拿 `team_relations.jsonl`（有真实 `parentId` 的号）做监督样本：

```python
# 对每个有 parentId 且有链式 nick 的人：
#   nick part1  应等于  其父的 realName
ok = sum(1 for uid,pid in parent.items()
         if clean(parts(nick[uid])[1]) == realname[pid])
```

实测 **6481 / 7309 = 88.7%**。剩下 11% 抽查后基本是**父节点 `realName` 被污染**（XSS payload、URL、整串 nick 被写进 realName 列），不是链本身错。所以：

- 验证前先过滤父 `realName` 含 `<img` / `http` / `~` 的脏行；
- 用干净子集算命中率，别把脏父当反例否掉整条链路。

### 提真名（part0）

```python
BAN = ('团队','助理','官方','客服','军团','圆梦','园梦','复兴','辉煌','慈善','中华',
       '领航','百万','为国','为民','共铸','共筑','共创','振兴','华夏','东方','天路',
       '总监','经理','导师','老大','老板','老师','群主','助教','交流','引领',
       '俱乐部','工作室','负责人')

def clean_name(raw):
    s = ''.join(ch for ch in raw if '\u4e00' <= ch <= '\u9fff')
    if not s:
        return ''
    # 整段就是真名：2–4 字且不等于任何团队词，直接用（郭为民/江振兴/宋中华/陈百万）
    if 2 <= len(s) <= 4 and s not in BAN:
        return s
    # 只有超长段才剥团队词
    for b in BAN:
        s = s.replace(b, '')
    if len(s) > 4:
        s = s[:4]
    return s if 2 <= len(s) <= 4 and s not in BAN else ''
```

- 只填 `realName` 为空／`未实名` 的号，标 `realNameSrc='nick_chain'`；
- 不覆盖 team/members 或 KYC 来的权威真名；
- 实测 64014 条链 → 补出 54724 个真名，全站真名占比从 8.9% 拉到 23.4%。
- **团队词只做整段判等，不做子串替换**：`郭为民`、`江振兴`、`宋中华`、`陈百万` 都含团队词但都是人名，一替换就只剩姓氏、被 2 字下限丢掉。判据是 `len<=4 and s not in BAN` 直接收。
- **纯中文 nick（无链）也是真名源**：`nick` 整串就是 2–4 个汉字且不等于团队词时，拿已有 `realName` 验证命中率 **95.5%**（1942/2033），可直接再补 1 万+，同样只填空值。

### 建边（part1..part3）

名字 → uid 的映射必须唯一，否则宁可不建：

```python
name2uids = defaultdict(list)
for uid, p in people.items():
    rn = p.get('realName')
    if rn and rn != '未实名':
        name2uids[cn(rn)].append(uid)
uniq = {n: u[0] for n, u in name2uids.items() if len(u) == 1}   # 只信唯一名

for uid, p in people.items():
    parts = re.split(r'[~～]', p.get('nick') or '')
    cur = uid
    for raw in parts[1:4]:
        nm = clean_name(raw)
        cand = uniq.get(nm)
        if cand is None or cand == cur:
            break            # 歧义/无匹配/自环 → 停这条链，不猜
        edges.add((cur, cand))   # (child, parent)
        cur = cand
```

实测：64014 条链 → 36127 条边，其中 **35217 条是全新的**（原库只有 910 条重合）。交付后直接边 16543 → 51367。

- 2.6 万「同名多 uid」歧义 + 2.3 万「无匹配」没吃。下一轮先上「联合键（名字+团队）」那一节，它比簇投票更稳、且只需一轮；仍未解的再用同团队其他人的真实父级反推；
- 边方向是 `(child, parent)`，落库时写 `{userId: child, parentId: parent}`，交付脚本按 `(parentId, childId)` 去重，不会和 path 边打架。

### 簇传播：吃下「同名多 uid」的歧义

唯一名字映射会漏掉 2 万+ 条链。第二招是按名字分组投票：同一 `parts[1]` 名字的人，在真实数据里绝大多数确实是同一个父级。

```python
# 1) 按 (depth, 规范化名字) 分组
groups[（depth, nm)].append(uid)

# 2) 每组统计组内成员「已知权威 parent」（team_relations 里非 nick_chain 源）的票数
votes = Counter(real_parent[u] for u in members if u in real_parent)
if not votes: continue
 top, cnt = votes.most_common(1)[0]
if cnt < 2 and len(votes) > 1: continue      # 平票/单票多候选 → 跳过

# 3) 全组指向 top
for uid in members:
    if uid != top and real_parent.get(uid) != top:
        edges[(uid, top)] = f'cluster_d{depth}'
```

**只做 depth==1。** `A~B~C` 里 part1 才是直属父，part2/3 是祖父、曾祖。把「part2 同名的人」直接指向 C 是在建隔代边——一轮就能灌进 3 万+ 条假直属边（实测 35914 条），把 `relations_direct.csv` 从可信 1.6 万吹到 5.4 万而全是错的。d2/d3 若确实要留，只能进 `relations_all_levels`。

配套纪律：

- **每条边打 `source` 标**（`nick_chain` / `cluster_d1` / `path_parent` / …），合流后按 source 精确删即可回滚，不必整文件重写；
- 建完立刻用真实 `parentId` 抽样 diff 一次，命中率没到 85% 就别入库；
- 一次只加一个 depth 层，加完重打交付包看边数变化，别让两个不确定源同时进。

### 联合键（名字 + 团队名）解歧义 —— 优于簇投票：更稳、一轮完事

同名多 uid 的第二解：不只比名字，还要求候选 uid **同时**与该链的团队段绑定。建两套索引：

```python
team = seg(parts[-1]) if len(parts) >= 3 else ""      # nick 末段当团队名
by_name[n].add(uid)                                    # 源：realName 或 nick part0
if team:
    by_name_team[(n, team)].add(uid)                   # 联合键索引
```

解析按置信度降序，逐段沿链走（part1→part2→…，每段建一条 `(child, parent)`）：

1. `len(by_name[n]) == 1` → 唯一名，直接建边，`confidence=unique_name`；
2. 否则 `len(by_name_team[(n, team)]) == 1` → 联合键唯一，建边，`confidence=joint_name_team`；
3. 仍多候选 / 无候选 → 停这条链，不猜（计数留存）。

实测（18.4 万 people、6.4 万条链）：唯一名命中 59455 次、联合键再解 20270 次，**净新增 16328 条边**，`relations_direct` 从 9.4 万→11.3 万、双方真名边同步 +1.9 万；剩余 47385 次仍歧义、16989 次无匹配，保持跳过。

零请求、纯本地计算、几秒跑完。**真名/边进入平台期时先跑这一招，再考虑喷号**：它把已付过成本的 nick 字段再搾一轮，收益比同等登录配额高得多，且不会因 429 退化。落地脚本 `recon/329_nickchain_v2.py`（纯唯一名）+ `330_nickchain_v3_joint.py`（联合键）。

---

## 2. TIM Web SDK 拉群成员（会员 userSig 即可登录）

TIM REST（`console.tim.qq.com/v4/group_open_http_svc/*`）会硬性要求 admin 身份：

```json
{"ActionStatus":"FAIL","ErrorCode":60010,
 "ErrorInfo":"set the identifier field of the RESTful API request to the admin account of the app"}
```

但**客户端 SDK 用普通会员 userSig 就能登录并读群**，不需要 secretKey。

### 取 userSig

`GET /api/user/im`（带会员 Bearer）返回：

```json
{"prefix":"IM_DFSC_PROD_","uid":"IM_DFSC_PROD_<uid>",
 "virtuals":[{"id":"@TGS#_...","people":6331}, ...],
 "sign":"eJw1ys0KgkAYheF7..."}
```

`sign` 就是 userSig，`uid` 就是 userID。注意 `virtuals` 里的人数可能是虚的（社群规模），别当真实成员数。

### 在真浏览器里跑 SDK

npm 上 `tim-js-sdk` 的最新版 dist 路径与包名文档常对不上，直接用 registry 拿 tarball 最稳：

```bash
curl -s https://registry.npmjs.org/tim-js-sdk | python3 -c \
  "import json,sys;print(json.load(sys.stdin)['dist-tags']['latest'])"
curl -sSL -o tim.tgz https://registry.npmjs.org/tim-js-sdk/-/tim-js-sdk-<ver>.tgz
tar -xzf tim.tgz && ls package/tim-js.js        # UMD 构建在这里
```

把 `tim-js.js` 和一个小 `index.html` 放到同目录，起 `python3 -m http.server <port> --bind 127.0.0.1`，**页面用 http 同源打开再注入**——https 页面加载 http 脚本会被 mixed content 拦，CDN 上常见 404。

```js
window.__tim = TIM.create({SDKAppID: <sdkappid>});
window.__tim.on(TIM.EVENT.SDK_READY, () => window.__ready = true);
await window.__tim.login({userID: imuid, userSig: sign});
```

拿到 `SDK_READY` 后：

```js
await __tim.getGroupList();                                  // 真实加入的群 + 群名
await __tim.getGroupMemberList({groupID: gid, count: 100, offset: 0});
```

成员对象里有 `userID` / `nick` / `joinTime` / `role`；`nick` 往往正是第 1 节那种真名链——**这是补真名的可用副产物**。

### 坑：Community 群 offset 无效

`offset=0/100/5000` 返回的首批 userID 看起来确实不同，但整轮拉完去重后只剩 **962 个唯一用户**（3 个 2 万人上限的群）。判据：拉 25000 行后 `len(set(uids))` 只有约 1000。

- 不要把行数当成员数报；
- 只把它当「额外几百到一千个 nick 真名链」的来源；
- 需要全量名册还是得回 team/members 或后台导出。

---

## 3. 浏览器里跑长任务的写法

`js()` 单次调用有约 5 秒 IPC 上限，长循环会直接超时；标签页崩溃时 `window.*` 变量全部丢失。两个一起解决：

```js
// 1) 后台任务：立即返回，不 await
window.__q = [];                       // 结果队列（字符串）
window.__prog = {done:false, n:0, qlen:0};
(async () => {
  let buf = [];
  for (const x of items) {
    const r = await api(x);
    buf.push(r);
    window.__prog.n += 1;
    if (buf.length >= 1000) { window.__q.push(JSON.stringify(buf)); buf = []; }
    window.__prog.qlen = window.__q.length;
  }
  if (buf.length) window.__q.push(JSON.stringify(buf));
  window.__prog.done = true;
})();
```

```python
# 2) 轮询 + 边拉边写盘（进程/标签页死了也不白干）
while True:
    p = js("window.__prog")
    while True:
        s = js("window.__q.length ? window.__q.shift() : null")
        if not s: break
        f.write(s + "\n")          # 每块是 JSON 数组字符串
    if p.get("done") and not qlen: break
    time.sleep(2)
```

- 队列元素用 **JSON 字符串**而不是对象数组，CDP 传输稳、不超时；
- 每块 1000 条左右；块太大会让单次 `js()` 逼近 5 秒上限；
- 落盘后再做 uid 去重——重复块是常态，不是数据源错。
