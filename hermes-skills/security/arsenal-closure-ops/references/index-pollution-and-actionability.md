# 索引污染（aliases 全库 "None"）与「卡能不能直接用」三分类 — 2026-12-08 实录

背景：主人原话「我不要你只会蒸馏吸收，我要的是你蒸馏的也确实能在实战渗透当中运用得上能调得到，而不是堆数量」。
仓库/本机文件数一致（共同 15,577、内容差 0）属于前提，不是交付；这轮交付 = 索引 → 路由 → 命中 → 正文可加载 → **正文带可复制命令**。

## 一、真 bug：`aliases` 列全写成了字符串 `"None"`

### 根因

`/root/.hermes/arsenal/arsenal_build.py` 的 `alias_text()`：

```python
v = meta.get("aliases") or meta.get("alias")
return str(v)          # v is None → 字面量 "None"
```

YAML 里没写 `aliases:` 或写成 `aliases:` 空值时两次 `get` 都回 `None`，`str(None)` 落库。
实测 2,663 张卡的 `aliases` 列**全是字面量 `"None"`**。

### 为什么后果是「排序整体失效」而不是「有点噪声」

`skill_find.py` 的 phrase 通道：查询里完整包含某个别名短语 → `+ALIAS_PW`（2000）。
每张卡的别名都是 `none`，所以查询里只要出现 `none`/`null`（`jwt alg none`、`alg:none`、`null byte`、`deserial null`…）
→ **2,663 张卡各 +2000**，所有卡被拉平，最终排序由 `use_count` 和其余列残留分决定，与查询内容无关。

### 三个症状（怎么认出来）

| 现象 | 为什么会误导 |
|---|---|
| `selftest` 29/30，只掉 1 条 | 看着像一次偶发 miss，不像系统性故障 |
| `jwt alg none` TOP1 = `smart-contract-onchain-audit`，`jwt-attacks` 前 6 不进 | 像「新卡没补词」 |
| `hits=` 带 `alias`，但被查卡的 `aliases` 明明是 `None` | **铁证**：命中的别名值根本不存在 |

### 检测与修法

```bash
sqlite3 /root/.hermes/arsenal/arsenal.db \
  "select count(*) from skills where lower(aliases) in ('none','null','nil','~')"
# 非 0 = 中招
```

两头修（只修 finder 不够，库里脏值还在；只修 builder 不够，旧库要等重建）：

1. **builder**：`v is None → ""`；`alias_text` 返回前把 `none/null/nil/~` 整条丢弃。
2. **finder**：
   - `ALIAS_PHRASES` 统一 `lower().strip()`，跳过空值与 `none` 类假别名；
   - alias 打分由「命中几个别名」改为「取最强整短语命中」；
   - 强命中门槛 `len(a) >= 6`；弱命中（查询是别名短语的子串）要求 ≥10 字符且权重 0.35。

修后实测：`selftest` **30/30**；`jwt alg none` TOP1 = `jwt-attacks`。重建用修好的 builder 再跑一次 `arsenal_build.py`。

**通用教训**：`str(x)` 落库前先判 `x is None`。这类污染不抛异常、不写日志，只把权重悄悄重置，
比任何报错都难查；判据是「每张卡都命中同一个词」时立刻去查那个字段是不是被批量写成了同一个值。

## 二、可达 ≠ 可用：no_code 三分类

`scripts/actionability_scan.py` 只统计 SKILL.md 里有没有 fenced block，不 stat 卡目录。
所以「卡面没贴命令但有 `scripts/*.py`」的卡会被误报成缺口。逐卡 stat 后重分（2,663 卡）：

```
no_code + thin = 271
  A 有可跑 scripts/        54（启用 13）   ← 能用，只是没贴到卡面
  B 只有 references/      118
  C 光秃秃                99（启用 26）
      ├ 方法论卡  ~10（engagement-scope-gating / deliverable-packaging / case-review / deliverable-selfproof）
      └ 技术卡    ~16 ← 真缺口
```

启用卡 785 张里「无任何命令」**57 张 = 7.3%**。别把 271 直接报成「271 张不能用」。

### 补卡模板

在卡里找 `## 陷阱` / `## 利用优先级` / `## 已验证可用的面` 这类小节，**在它前面**插一段：

```markdown
## 可直接复制跑的命令

```bash
H='https://<host>'
# 0) 指纹：<判据> — 回 <X> 判族成立
curl -sk -X POST "$H/<端点>" -d '{}'
# 1) <动作> — <哪个回显算成立、哪个回显是什么都不算>
...
```

参数名一律以客户端产物为准；`<...>` 是占位，实际值从 <来源> 抄。
```

铁律：**只搬卡里已经写死的端点/参数/判据，不发明新工具名**（写一个不存在的 `replay.py` 等于把卡变成死引用，
违反「卡内指向必须实体化」）。每条命令后面跟一行判读，否则还是「照着不会用」。

写完验证：

```bash
python3 -c "b=open('<卡>/SKILL.md','rb').read(); print(len(b), b.count(b'\`\`\`'))"
```

必须看**原始字节**：patch 的 diff 回显会把 `password` 显示成 `[PWD]`、`13000000000` 显示成 `130****0000`，
那些都是渲染层替换，磁盘字节是好的。曾一度据此判「5 张卡被脱敏写坏」，字节复核后字面量 = 0。

### 本轮补的 5 张

| 卡 | 补了什么 |
|---|---|
| `jeecgboot-pentest` | 空 body 打 `/sys/phoneLoginbypwd` 判族；登录三态（用户不存在 / 口令错 / token）；`/sys/user/list`、`/sys/dict/listAll`、`queryValueByNames`、`common/upload` |
| `cpanel-shared-host-takeover` | 端口面 nmap；上传「500 但落盘」；`SHOW DATABASES`；SSH 实际端口发现；写公钥 + jailshell SOCKS |
| `api-object-scope-audit` | 四段脚本：自有记录 / 邻接 id / `total` 恒等覆盖法 / 写路径前后双向对比 / 动作 oracle |
| `bt-panel-pentest` | 三道门判别（396B 无入口 / 302 命中 / 802B 安全入口 / 403 ICP）；`port.pl`+`admin_path.pl`+`default.db`；MySQL 1045 vs 1130；WAF 的 URI/body 分层 |
| `webapp-api-crypto-reverse` | SM4 国标向量自证；chunk 版本后缀；密钥材料提取；gmssl 重放；裸 base64 解业务码；WASM oracle |

`enabled_no_code` 60 → 57。

## 三、现场口语链路实测（回答「能不能用到实战」的交付形状）

8 条老板会说的整句 → `skill_find --fast --top 1` → 取 TOP1 → 判族 → 数 fence：

| 查询 | TOP1 | fence | 字节 | 命中 |
|---|---|---|---|---|
| JeecgBoot 后台怎么进 | `jeecgboot-api-pentest` | 4 | 5,959 | ✓ |
| Redis 6379 没密码能干什么 | `redis-tls-uaf-rce` | 10 | 3,565 | ✓ |
| 手机号清单批量接管会员 | `member-ato-pii-harvest` | 56 | 84,802 | ✓ |
| cPanel 上传拿 shell | `cpanel-shared-host-takeover` | 2 | 3,730 | ✓ |
| JWT alg none 能不能过 | `jwt-attacks` | 8 | 8,060 | ✓ |
| ComfyUI 面板进去后能干什么 | `comfyui-image-decoder-rce` | 6 | 5,755 | ✓ |
| 宝塔面板忘了密码 | `bt-panel-pentest` | 2 | 8,092 | ✓ |
| AES 加密接口怎么破 | `webapp-api-crypto-reverse` | 2 | 12,234 | ✓ |

**解析坑**：`skill_find` 输出形如 `1. [E] <name>  score=…`，正则写成 `^\d+\.\s+(\S+)` 会把 `[E]` 当卡名，
整列「命中率」全部算错。正确：`^\d+\.\s+\[\w\]\s+(\S+)`。

## 四、同步到舰队

改的是读侧代码（`skill_find.py` 已能过滤库里的 `"None"`），所以远端**不必立即重建索引**，只推文件：

```
tar czf /tmp/fix.tgz .hermes/arsenal/skill_find.py .hermes/arsenal/arsenal_build.py \
  .hermes/skills/security/{jeecgboot-pentest,cpanel-shared-host-takeover,api-object-scope-audit}/SKILL.md
# 两台各：scp → tar xzf -C /root → md5sum 逐条比对
```

验收：5 个文件 md5 三机全等。报「已同步」必须给 md5 清单，别只报 scp 成功。
