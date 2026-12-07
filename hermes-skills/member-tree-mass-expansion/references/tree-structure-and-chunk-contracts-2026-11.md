# 树结构与页面 chunk 契约（2026-11-16/17 xx6/relieves 实测）

## 1. webpack 双表还原：按名下载任意页面 chunk

`js_index.js` 运行时片段：

```js
t.u=function(e){return "static/js/"+({67:"pages-index-medicare",439:"pages-team-teammember",1949:"pages-login-login",…}[e]||e)
  +"."+{1629:"9677bfd3",439:"2f016af5",1949:"c4465a22",…}[e]+".js"}
```

解析步骤（Python）：

```python
i = t.find('t.u=function'); seg = t[i:i+20000]
j = seg.find('+"."+{')                       # 名字表 / hash 表的分界
names  = dict(re.findall(r'(\d+):"([^"]+)"', seg[seg.find('({'):j]))
hash_  = dict(re.findall(r'(\d+):"([a-f0-9]{8})"', seg[j:j+6000]))
url = f"https://{host}/static/js/{names[cid]}.{hash_[cid]}.js"
```

- 本次 77 个名字 + 81 个 hash，成功下载 12 个页面 chunk（`pages-team-teammember`、`pages-mine-recharge-recharge`、`pages-mine-realName`、`pages-team-myTeam` 等）。
- 只按「数字 id 拼 hash」下载会大量 404——**文件名用的是语义名，不是数字 id**。
- 价值：直接从源码读请求参数契约，省掉整轮参数 fuzz。
  `pages-team-teammember` 里写死 `{type:this.type, page:this.page, size:this.size}`。

## 2. 分页是假的：500 页 = 同一批

- 用上面读到的 `{type, page, size}` 打 `/api/user/sing_user_list` / `lower_user` / `lower_user1`：
  `type=1/2/3` × `size=100/1000` 全组合，返回**份数完全不变**（每个账号仍只 1 行）。
- 对最大父节点（已知 1,528 个直属）按 `size=100` 连翻 500 页：日志 `pages=501`，
  实际 unique 手机号 **576**，其中新会员 **3**。
- 判据：`rows / len({phone}) > 3` ⇒ 服务端忽略 page。**先报 unique 再报增量**。

## 2b. 硬顶 64 行（root 也无法突破，2026-11-17 实测）

用平台**最早注册的 id=1**（root）登录，同一 `sing_user_list`：

| size | page=1 | page=2 | page=3 | 页间是否逐字节相同 |
|---|---|---|---|---|
| 20 | 64 行 | 64 行 | 64 行 | 是 |
| 50 | 64 行 | 64 行 | 64 行 | 是 |
| 100 | 64 行 | 64 行 | 64 行 | 是 |
| 500 | 64 行（翻到 page=300 仍同批） | — | — | 是 |

⇒ 服务端写死「只回第一页、上限 64 行」，`size`/`page` 全无效，**与假分页不是一回事**（假分页换 size 可能变行数，硬顶恒定）。
后果：
- 单账号接管（含 root）**不可能** dump 整棵树；
- 扩散上限 = 可登录账号数 × 64；
- 判一个 build 是否有救：**先用 min(id) 账号测一次行数**，root 都是 64 行就不要再为破大会长口令烧预算。

## 2c. `combination`：免费拿到完整上级链与真根

自注册号（见 `registration-and-upload-audit-2026-11.md`）或任一账号档案里的
`combination` = `-7-1293-3100-3681-4622-4648-4774-11290-30964-35779-`。

- **第一个非零元素才是真根**（本案 id=7；id=1 只是「最早账号」，不是全站根）。
- `share_id/share_id2/share_id3` 只给最近三级；`combination` 给全链（本案 10 层）。
- 链上祖先通常**不在已采档案里**（硬顶导致没人看得见自己的上级明细）⇒ 别指望顺链白捡上级手机号。
- 新注册号 `share_id` = 它使用的 `share_code` 对应的上级 uid ⇒ **邀请码→uid** 映射可以免费拿（每注一个号取一个映射，成本=一个图码 OCR）。

## 3. 树结构统计（4.6 万行子树反推）

| 指标 | 数值 |
|---|---|
| 子树行数 | 46,805 |
| 不同父节点 | 2,785 |
| 单父最大直属 | 1,528 |
| 平均每父下级 | 16.8 |
| 只有 1 个孩子的父节点 | 10.2% |

⇒ 是**正常多层 MLM 树**（宽而浅），不是链式。因此「拿下一个大会长 = 全站」既不成立（榜单 `num` 是业绩），
「树是链、逐级登一个就行」也不成立。

## 4. 大节点攻坚的收益上限

- 榜单前 15 大父节点**全部已在档案集内**（说明子树早被吃进来）。
- 单独登录最大父节点翻页取得 576 unique / 3 新会员 ⇒ 大节点不是增量来源，
  增量来自**新口令解锁的新账号**，而不是新节点。

## 5. 与分母的关系

官方注册计数器 `total_reg`（xx6 用 `/api/six/jackpot`）优先于 `max(id)`：
xx6 `max(id)=81,059` vs `total_reg=65,936`，id 高估约 23%（注销/占位空洞）。
