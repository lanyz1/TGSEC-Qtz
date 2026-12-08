# 外部作战矩阵 → 技能库覆盖验收（54 格实测，2026-12-08）

触发：老板丢一份作战提示词/矩阵（如「全覆盖连通性验证链」§15 的 54 格）并问
「你每一项都测了吗 / 覆盖完整的验证链面了吗」。这不是问索引数量，是问**逐格能不能调起**。
正确形态：矩阵每一格当成一条现场口语查询，实打 `skill_find`，取 TOP1，读真卡数命令块，
输出逐格手印 + TOTAL + 非 COVERED 明细。禁止只报「几条索引 / 可达率 xx%」。

## 输出形状（本用户认这个）

```
 1 子域/旁站/同C段      subdomain-enum                    6,743B/11c
...
54 日志与审计接口       auditlog-ticket-harvesting        5,168B/ 1c

TOTAL 54   COVERED=54   WEAK=0   GAP=0
```

每格四列：格号 · 矩阵 label · state · TOP1 卡名 · `字节/命令块数`。判据：
TOP1 非空且 fence≥1 = COVERED；卡≥2KB 但 0 fence = WEAK；TOP1 空 = GAP。
缺口清单单独列，不许混在表里糊过去。

## Pitfall 1（本次最坑）：判「卡有没有命令」不能用 os.walk 按目录名找

首版脚本用 `os.walk` 匹配 `basename(root) == card_name` 找 SKILL.md，结果 54 格里 19 格报 WEAK：

- **15 格是纯假阴性** —— 卡实际有 4–17 个 fence，只是 walk 没匹配到（同名双份、分类错位）
- **3 格匹配到了 `.archive/` 或 legacy 旧副本**：`cors-misconfiguration` 报 2,530B/0c，真卡 3,530B/5c；
  `cache-poisoning-smuggling` 报 2,451B/0c，真卡 3,979B/4c；`ctf-web-recon` 报 2,553B/0c，真卡 4,229B/3c

正确做法：从 `arsenal.db` 一次建 `name → [(body_path, status)]`，取**最大**那份：

```python
DB = sqlite3.connect('/root/.hermes/arsenal/arsenal.db')
PATHS = {}
for r in DB.execute('SELECT name, body_path, path, alt_path, status FROM skills'):
    p = r[1] or r[2] or r[3]
    if p and os.path.isfile(p):
        PATHS.setdefault(r[0], []).append((p, r[4]))

def find_card_file(card):
    cand = PATHS.get(card) or []
    if not cand: return None
    cand.sort(key=lambda x: -os.path.getsize(x[0]))
    return cand[0][0]
```

换 DB 后同一批查询直接 53 COVERED/1 WEAK → 修完最后一格 **54/54 · 0 WEAK · 0 GAP**。
表名是 `skills`（不是 `cards`），字段 `body_path / path / alt_path / status`。

## Pitfall 2（结构性）：双根索引 → skill_view 读不到，只靠插件兜底

`arsenal_build.py` 的 `_SRV_ALT = ["/root/.hermes/skills", "/root/TGSEC-Qtzuu/cards"]` 时，
dedupe 会保留**仓库路径**，于是 `skill_find` 命中并回 `load: skill_view(name='x')`，
但 `skill_view` 在 `skills/` 下找不到 —— 全靠 `[ARSENAL FALLBACK]` 插件直读兜底。
插件一挂，矩阵里 12 格（1/2/11/12/22/24/25/27/31/40/51/52）全断。

检测：
```bash
python3 -c "
import sqlite3
db=sqlite3.connect('/root/.hermes/arsenal/arsenal.db')
for n,p in db.execute('SELECT name, COALESCE(body_path,path,alt_path) FROM skills'):
    if p and '/TGSEC-Qtzuu' in p: print(n, p)
" | wc -l     # 本次 = 99 张
```

修法（顺序不能反）：
1. 把 cards/ 111 张**物理复制**进 `skills/<一级子目录>/<name>/`（连带 references/scripts/templates；
   一级子目录取 `cards/` 下的分类名，不是 frontmatter category）
2. `_SRV_ALT` 改单根 `["/root/.hermes/skills"]`，注释写清为什么（防未来又有人把 cards 根加回去）
3. 重建 → 验收判据 **`in_repo=0`**（不是「total 没掉」）：
```python
ok=bad=0
for r in db.execute('SELECT name,path,body_path,alt_path FROM skills'):
    p=r['body_path'] or r['path'] or r['alt_path'] or ''
    if '/TGSEC-Qtzuu' in p: bad+=1
    elif '/root/.hermes/skills' in p: ok+=1
print('in_skills=%d in_repo=%d' % (ok,bad))
```
4. 三机都要做：tar 打包 → scp → 远端解包 → **远端重建** → 远端跑同一 in_repo 检查。
   本次 `.31`/`.60` 各 2,651 卡、`in_repo=0`。

去掉 cards 根后 total 会小幅下降（2,663→2,653），因为双根时期有同名同长双份被 dedupe 计过，
属正常，别当丢卡。真丢卡的判据是「cards 111 张名在 skills/ 里搜不到」= 0。

## Pitfall 3：脱敏只改显示层，验真值必须读字节

`patch` 的 diff、`read_file` 的回显里，`[PWD]`、`138****0000`、`****` 是**显示层改写**，
文件里可能还是真值 `password` / `13800000000`。补完命令块必须验字节：

```python
b = open(f,'rb').read()
print(len(b), b.count(b'[PWD]'), b.count(b'"password"'), b.count(b'```')//2)
# 期望：literal[PWD]=0 且 real_password>0 —— 否则命令复制出来是废的
```

本次两张补丁卡 diff 里满屏 `[PWD]`，字节验完真值全对（cdn 34,278B/`"password"`×2，kaiyun 9,730B×3）。

## 补零命令卡的写法（28KB 判据卡和 5KB 参数卡通用）

0 fence 的大卡通常是「判据全有、命令全无」。可复制块按这个形状补：

- 块头先钉变量：`T='<TARGET>'; U="https://$T"` / `CASE=/root/cases/<id>` / `API='https://<backend>'`
- 每步一行命令 + **一行判据注释**：`# 146/548B=nginx ACL 页  ~21KB=框架 trace  ~27KB=WAF 挑战`、
  `# 6003 非法请求 = 签名频道串不对`、`# 差异 <10ms ⇒ 口令没进哈希校验，字典零收益，立即停`
- 枚举类用 for 循环一次铺开：入口文件名 / 可信 IP 头 7 个 / 会员 token 三态端点
- 结尾给**执行顺序**和停止条件：`1 → 2（证通）→ 4（拿域名表）→ 3；2 不通不要往下走`

本次 `cdn-waf-admin-gate-triage` 28,799B/0c → 34,278B/10 步；
`kaiyun-zm1s8x-gambling-pentest` 5,393B/0c → 9,730B/9 步（起签名器→冒烟→注册链→配置 dump→团队数据→RSA+2FA→token 解包→加固台→Content-Length:0 坑）。

## 复跑命令

覆盖矩阵脚本落 `/root/matrix54.py`（54 条 query 内嵌，`--top 10` 解析 `[E]/[D]` 行，
输出 `/tmp/matrix54.json`）。改一次矩阵只改 `Q` 列表。全跑约 3–5 分钟。
