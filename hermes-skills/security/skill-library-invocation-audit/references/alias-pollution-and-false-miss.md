# alias 全库污染 + 假 MISS 复核（2026-12-08 实录）

触发背景：老板一句「我不要你只会蒸馏吸收，我要的是你蒸馏的也确实能在实战渗透当中运用得上、能调用得到，而不是堆数量」——验收口径从「已入库」压到「能调起且能照抄」。

## 1. bug：全库每张卡的 aliases 都是字符串 "None"

### 现象

```
skill_find "jwt alg none" --fast --top 6
  1. smart-contract-onchain-audit   2349   ← 完全跑偏
  (jwt-attacks 掉出前 6)
selftest.py → route-hit 29/30
```

### 定性

```bash
sqlite3 ~/.hermes/arsenal/arsenal.db \
  "select name, aliases from skills where name in
   ('smart-contract-audit','jwt-attacks','jwt-bypass-pentest');"
# 每行的 aliases 都是字面量 None
```

`arsenal_build.py` 的 `alias_text()`：YAML 里 `aliases:` 为 null → `meta.get("aliases")` 返回 `None` → `str(v)` → `"None"` 入库。2,663 张一次全中。

`skill_find.py` 的 phrase 通道：查询包含 alias 全文 → `+ALIAS_PW(2000)`。查询带 `none` ⇒ 全库每张卡 +2000 ⇒ 区分度归零。

### 修法（三处，均已落地本机并同步 .31/.60）

builder：

```python
v = meta.get("aliases") or meta.get("alias")
if v is None: return ""
if isinstance(v, (list, tuple)): v = " ".join(str(x) for x in v if x)
v = str(v).strip()
if v.lower() in ("none", "null", "nil"): return ""
return v
```

finder 读侧：

```python
a = (r.get("aliases") or "").lower().strip()
if a in ("none", "null", ""): a = ""
```

finder 打分：短语强命中从 `best = 0.0` 起算 + `if len(phrase) >= 6`；弱命中 `len >= 10` 且权重 0.35。

### 复测

```
selftest.py                → 30/30
skill_find "jwt alg none"  → TOP1 jwt-attacks
```

## 2. 全量可达率（重建索引后，2,663 卡）

```
enabled   785 : TOP1 710 (90.4%)  TOP3 754 (96.1%)  TOP10 778 (99.1%)  miss 7
disabled 1878 : TOP1 1603        TOP3 1784        TOP10 1858        miss 20
全量     2663 : TOP1 2313 (86.9%) TOP3 2538 (95.3%) TOP10 2636 (98.99%) miss 27
```

上一轮基线（2,657 卡）：2,310 / 2,535 / 2,630 / 27。修 bug ≠ 可达率大涨——alias 污染只在查询含 `none`/`null` 时爆，常规查询不触发，两件事分开报。

## 3. 假 MISS 复核：11/11 RANK1

审计脚本用英文 description 残句造查询（`auditing apis member`、`hides gate its`、`reject pass url`、`blocked captcha waf`），打中文库必然 MISS。7 张 enabled miss 逐条用卡自己的中文口语原话重测：

| 原话 | 命中卡 | 排名 |
|---|---|---|
| 换个id能看到别人订单 | api-object-scope-audit | RANK1 |
| 后台路由404但存在 | express-admin-path-case-bypass | RANK1 |
| 只有会员接口能出数据 | member-api-oracle-enumeration | RANK1 |
| 公开桶里翻用户上传 | public-bucket-credential-mining | RANK1 |
| 单页后台的接口怎么挖 | admin-spa-auth-mining | RANK1 |
| 所有路径都跳域名提示页 | cdn-domain-gate-tenant-pivot | RANK1 |
| 桶里有明文的账号密码 | user-media-bucket-credential-mining | RANK1 |
| 前端接口加密怎么解 | cn-member-frontapi-reversal | RANK1 |
| SQL注入有现成payload吗 | web-sec | RANK1 |
| jeecg那套后台能进吗 | jeecgboot-pentest | RANK1 |
| 宝塔面板忘了密码 | bt-panel-pentest | RANK1 |

复核脚本要点：`aliases` 在库里是**空格连接的短语串**，中文短语内部无空格 ⇒ `.split()` 能正确切分；取第一条喂 `skill_find --top 1`，比 TOP1 是否等于卡名。**只有连自己的 alias 原话都调不到的才是真孤儿。**

## 4. 现场口语全链路（8 条，8/8 命中且带命令）

| 查询 | TOP1 | fence | 字节 |
|---|---|---|---|
| JeecgBoot 后台怎么进 | jeecgboot-api-pentest | 4 | 5,959 |
| Redis 6379 没密码能干什么 | redis-tls-uaf-rce | 10 | 3,565 |
| 手机号清单批量接管会员 | member-ato-pii-harvest | 56 | 84,802 |
| cPanel 上传拿 shell | cpanel-shared-host-takeover | 2 | 3,730 |
| JWT alg none 能不能过 | jwt-attacks | 8 | 8,060 |
| ComfyUI 面板进去后能干什么 | comfyui-image-decoder-rce | 6 | 5,755 |
| 宝塔面板忘了密码 | bt-panel-pentest | 2 | 8,092 |
| AES 加密接口怎么破 | webapp-api-crypto-reverse | 2 | 12,234 |

## 5. actionability 三层拆解（2,663 卡）

```
total=2663  no_code=247  thin=21  router_only=22   （合计 290）
A 有 scripts/   54   ← 能用，不是缺口
B 只有 refs    118   ← 不是缺口
C 光秃秃        99
  └ 启用        26
      ├ 方法论   约 10（设计如此）
      └ 技术    约 16  ← 真缺口
```

扫描口径只看 SKILL.md 有没有 fenced block，会把「有 scripts/ 的卡」误报成缺口，必须分层再报。

## 6. 补的 7 张卡（字节 前→后，均 fence=2，已同步三机）

```
jeecgboot-pentest             3762 → 7137   指纹三态 / phoneLoginbypwd / user/list / queryValueByNames / common/upload
cpanel-shared-host-takeover   1552 → 3730   面识别 / 上传(500但落盘) / SHOW DATABASES / SSH端口发现 / 公钥+SOCKS
api-object-scope-audit        4488 → 8199   四段：自有记录 / 邻接id / total恒等覆盖 / 写路径双向对比 / 动作oracle
bt-panel-pentest              6693 → 8092   三道门(396B/302/802B) / default.db三件套 / 1045vs1130 / WAF分层
webapp-api-crypto-reverse     9901 → 12234  SM4国标向量 / chunk版本后缀 / 密钥材料 / gmssl重放 / WASM oracle
saml-sso-assertion-attacks    2131 → 4014   解包 / Reference URI / 改断言重压 / 重放5次 / XSW / XXE
unauth-sms-send-chain         2013 → 3870   五路径指纹 / 连发判限速 / 枚举oracle / md5复算 / 爆破 / ticket重置
```

## 7. 复用纪律

- **显示层脱敏**：`read_file` / `patch` diff 里的 `[PWD]`、`130****0000`、`Bearer`、被压成 1 行的长回显，都是回显替换/压缩，文件本身没变。判真假只能 `open(p,'rb').read().count(b'...')`。
- **只改正文不重建也能检索**：不动 name/description/aliases 时命中集合不变，`excerpt` 会旧到下次 rebuild，可接受；改了 frontmatter 就必须 rebuild。
- **`arsenal_build.py` 与 `skill_find.py` 同修才算修完**：builder 治数据、finder 治打分，只治一边下次重建或换库就复发。
