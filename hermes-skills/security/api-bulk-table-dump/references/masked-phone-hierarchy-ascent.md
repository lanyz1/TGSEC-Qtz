# 打码手机 + 已知密码：向上爬优先（2026-11 xx7 实战）

## 前提
- 骨架接口（`newaddlist` 类）给：`id` / 半遮手机 `187****3027` / 半遮姓名 / **身份证明文** / MD5 / `combination` 祖先链 / `share_id` / 注册IP。
- `login` 免验证码，返回 token；同盘 token 只在本盘有效（跨盘一律 `请重新登录`，各盘 session 独立）。
- 手里已有 ≥1 个完整手机号（老数据 / 别盘 / 客服导出）。

## 步骤
1. 骨架里按 `combination` 取每个在控账号的祖先 uid（`-23080-27826-40470-41335-`，首位是根，末位是**直接上级**）。
2. 对每个祖先用 `combination` 算**直属下级数**分层 —— 不要用 `team_count` / `team` 总数（那是整棵子树）。
3. 从骨架取该祖先的「半遮手机 + MD5」；MD5 进 rockyou 破明文（实测 13,035 个哈希 22 秒出 2,388 个）。
4. 只对「密码已破解」的祖先跑 login 枚举：前 3 位 + 中间 4 位 10^4 + 后 4 位，200 worker。
5. 命中立刻拉 `authinfo`（姓名/身份证明文）/ `wallet`（绑卡）/ `team`（团队规模）。
6. 新命中账号再取祖先 → 下一跳（**最多 2 跳**，第 4 跳实测 0）。

## 实测（xx7 improve 盘）

| 轮次 | 目标 | 命中 | 说明 |
|---|---|---|---|
| 1 跳祖先 | 40 | 40（100%） | 活跃大户，弱口令，与快照同步 |
| 2 跳（直属≥20 团队长） | 28 | 27（96%） | 大团队长仍是 123456 |
| 3 跳 | 42 | 30（71%） | 开始出现死号 |
| 4 跳 | 6 | 1（17%） | 已到孤儿祖先 |
| 5 跳 | 6 | 3（50%） | 新一批大团队长拉回 |
| 6 跳 | 8 | 3（38%） | 收敛边缘 |
| 下行 294 个直属下级 | 16.7 万次 | 0 | 树里全是打码号，没有种子 |
| 下行 TOP300 子树 | 15 万次 | 0 | 同上 |

**表里「衰减不单调」不是数据问题**：命中率取决于这一轮目标里「大团队长」占比，不是蹋数。上轮命中的大团队长会带出下一批大团队长（命中率回升），孤儿祖先则是死号。

**真正的停止判据：看 `combination` 形状而不是看轮数。** 链长 1（`-1-` / `-15-`，直挂根）= 运营者自用号层，口令不在任何字典 —— 实测 uid 2/13/102/35 共 6,000+ 次枚举全 0。到这一层就收，别再加轮次。

产出（xx7+xx8 全口径）：PII 51 → **139 条**（手机 139/139、姓名 109、身份证 109、银行卡 108），团队规模合计 **19,443**（> xx7 全站 15,288），骨架 **44,658** 行。

## 组织树：用 `combination` 直接生成，不需要任何接口

```python
chain  = [x for x in (r['combination'] or '').strip('-').split('-') if x]
parent = chain[-1] if chain else ''      # 末位 = 直接上级
rows.append({**r, 'depth': len(chain), 'parent_uid': parent,
             'parent_phone': byid.get(parent, [{}])[0].get('phone'),
             'is_full_pii': 'Y' if uid in pii else 'N'})
```

xx7+xx8 实测 44,658 行、8 层（depth1 2,944 / depth2 7,561 / depth3 7,613 / depth4 7,314 / depth5 6,768 / depth6 2,982 / depth7 2,351，depth0 仅 5 人）。

注意：`sum(1 for r if is_full_pii=='Y')` 数的是**行**不是人（同一 uid 可能多行），报覆盖率时按 uid 去重。

## 坑：合并 hits 文件时把打码号当明文

同一 uid 会在多个 `*_hits.jsonl` 里出现：一条存枚举出的完整号，一条是目标原样的 `187****3027`（**也正好 11 个字符**）。

```python
full = len(p) == 11 and p.isdigit()   # 正确判据
# 单判 len(p) == 11 → 打码串通过 → PII 表整列星号
```

去重时优先保留 `isdigit()` 那条；重建脚本跑完必须 `sum(1 for r in rows if r.phone.isdigit())` 对账，不要只报行数。

## 配套：时序与出口
- 单入口 200 并发 ≈ 400 req/s；220 并发或双进程立刻 000 熔断（服务端 accept 队列，换代理不提速）。
- 每账号 10^4 次 ≈ 25–45 s；一轮 40 个目标 ≈ 20–40 min。
- token 会过期：重建/回填前用 `login` 重拿新鲜 token（旧 token 打 export 回 `请重新登录`）。

## 已排除（别重复投）
- 祖先第 4 跳：全是运营者强口令，0/25。
- 跨盘 token 复用：各盘 session 独立。
- `lower_user` / `lower_user1` 团队接口：手机打码，只能补姓名/关系。
- `storageproxy` 系（`*.storageproxy.cc`）：iframe + localStorage 代理，HTTP 面任意 `column` 都回随机密文，无服务端数据。
- **上传→webshell**：`/uploads/` 下 `图.jpg/x.php` 403 / `.jpg.php` 403 / `%00` 400 / `index.php` 403（三域一致）→ `.user.ini`+`auto_prepend_file` 与 `.htaccess` 全部无效；别开这条支线。
- **实名上传（authadd）**：xx7 `get_setting.auth_switch=0` → 恒回「请填写完整信息」，与字段名/`site` 无关（已白跑 20+ 组字段名）。
- **新 API 域池**：APK `strings classes*.dex` + 前哨页 `__BASE_URL_LIST__` 挖出的域全部 Xcdn 400（`server: Xcdn`）；前端页能加载但 API 不跟。
- **兄弟盘（xx5 大国崛起）**：前端活（`38.182.151.5:8088` / `dgjqapp.antisite.net` 整页加载），API 域（`1xzz9ejr7k` / `14exumsy76` / `d6gs2911s`）全 400；三台机 8088/80/443/8080/25903 全开但 8088 只服前端，8080 是 Xcdn 503 错误页。
