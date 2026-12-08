# alias 污染、假 MISS 与补卡形状（2026-12-08 实测，2,663 卡）

本轮背景：用户一句「我不要你只会蒸馏吸收，我要的是你蒸馏的也确实能在实战渗透当中运用得上、能调用得到，而不是堆数量」。前四类死锁（同名双份 / 路径漂移 / superseded 悬空 / 插件通道）修完后，仍发现一条**谁都没查过的隐形通道**把排序整个打平。

---

## 一、alias 污染：全库 `aliases = "None"`

### 症状

`skill_find "jwt alg none"` 的 TOP1 是 `smart-contract-onchain-audit`（2349 分），真正的 `jwt-attacks` **掉出前 6**。同时 `selftest.py` 从 30/30 掉到 **29/30**。

其它查询看起来正常，只有带 `none` / `null` 这类词的查询是坏的 —— 所以上一轮的全量可达率（TOP1 86.9%）根本没抓到它。

### 根因（两个叠加）

**1. builder 写字面量**

`arsenal_build.py` 的 `alias_text()`：

```python
# 坏代码
v = meta.get("aliases")
return " ".join(v) if isinstance(v, (list, tuple)) else str(v)
```

绝大多数卡的 frontmatter 没有 `aliases:` → `meta.get("aliases")` 返回 `None` → `str(None)` = 字符串 `"None"` → **2,663 张卡的 `aliases` 列全部是字面量 `None`**。

**2. finder 给短 alias 开高价**

`skill_find.py` 的 phrase 通道逻辑是「如果整条 alias 短语出现在 query 里，加 `ALIAS_PW`（2000 分）」。查询 `jwt alg none` 里含 `none`，而 `none` 是每张卡 alias `"None"` 的子串 → **每张卡恒定 +2000**，所有卡的分数被同一个常数抬平，排序退化成「看谁其它通道分高」。

### 修法（两条，缺一不可）

```python
# arsenal_build.py —— 空值语义
def alias_text(meta):
    v = meta.get("aliases")
    if v is None:
        return ""
    items = [str(x) for x in v] if isinstance(v, (list, tuple)) else str(v).split(",")
    out = []
    for s in items:
        s = s.strip().strip('"').strip("'")
        if not s or s.lower() in ("none", "null", "nil"):
            continue
        out.append(s)
    return " ".join(out)
```

```python
# skill_find.py —— 长度门槛 + 双档权重
# phrase 命中（整条 alias 出现在 query 内）：要求 len(alias) >= 6
#   理由：none(4) / null(4) / nil(3) 这类英文单词天然是别的词的子串
# 弱命中（query 是某条 alias 的子串）：要求 len(query) >= 10，且权重只给 0.35
# 同时 ALIAS_PHRASES 载入时 .lower().strip() 并过滤 "none"/"null"
```

### 修复后

| 指标 | 修前 | 修后 |
|---|---|---|
| `selftest.py` route-hit | 29/30 | **30/30** |
| `jwt alg none` TOP1 | `smart-contract-onchain-audit` (2349) | **`jwt-attacks`** |

两处改完都要重建索引（builder 改了必须重建才生效；finder 读侧改动立即生效但重建过更一致）。

### 通用判据（下次先用这个查）

```bash
# 1) 库里有没的字面量空值
sqlite3 /root/.hermes/arsenal/arsenal.db \
  "select count(*) from skills where aliases in ('None','null','nil')"

# 2) 随便挑两条查询，看 TOP1 分数是不是都卡在同一个整数值（常数抬平的迹象）
/usr/bin/python3 /root/.hermes/arsenal/skill_find.py "任意查询A" --top 3 --json
```

**凡出现「排序和查询内容无关」，先查 ALIAS 通道，再查权重。** 加权重前先跑网格，别拍脑袋 —— 本库已有教训：全局打分改动（卡名前缀加权 / headings 封顶 / 路由卡衰减）三招实测均退化，已全部回滚。

---

## 二、假 MISS：审计脚本用英文 description 造查询

### 事实

全量跑完（`scripts/full_reachability_audit.py`，2,663 卡）：

```
enabled   785 : TOP1 710 (90.4%)  TOP3 754 (96.1%)  TOP10 778 (99.1%)  miss 7
disabled 1878 : TOP1 1603        TOP3 1784        TOP10 1858        miss 20
全量     2663 : TOP1 2313 (86.9%) TOP3 2538 (95.3%) TOP10 2636 (98.99%) miss 27
```

7 张 enabled miss：`admin-spa-auth-mining`、`api-object-scope-audit`、`cdn-domain-gate-tenant-pivot`、`express-admin-path-case-bypass`、`member-api-oracle-enumeration`、`public-bucket-credential-mining`、`web-sec`。

看着像 7 张核心卡全废。

### 真因

审计脚本的查询是从卡片自己的 `description` 抽词拼的，而本库大量启用卡的 description 是**纯英文**：

```
admin-spa-auth-mining          <= hides gate its
express-admin-path-case-bypass <= routes edge spa
http-parameter-pollution       <= disagre vers ser
```

这些是英文句子在换行处被切碎的产物。**英文片段打中文库，必然 MISS。**

### 真判据：用卡自己写的中文口语原话去查

把每张卡的 `aliases` 第一条拿来当查询：

```python
# 从 DB 取第一条 alias 当查询（builder 用空格分隔多个短语，中文内部无空格 → split 是对的）
row = db.execute("select aliases from skills where name=?", (name,)).fetchone()
query = row[0].split()[0]
```

实测 **11/11 全部 RANK1**：

| alias 原话 | 命中卡 | 结果 |
|---|---|---|
| 换个id能看到别人订单 | `api-object-scope-audit` | RANK1 |
| 后台路由404但存在 | `express-admin-path-case-bypass` | RANK1 |
| 只有会员接口能出数据 | `member-api-oracle-enumeration` | RANK1 |
| 公开桶里翻用户上传 | `public-bucket-credential-mining` | RANK1 |
| 单页后台的接口怎么挖 | `admin-spa-auth-mining` | RANK1 |
| 所有路径都跳域名提示页 | `cdn-domain-gate-tenant-pivot` | RANK1 |
| 桶里有明文的账号密码 | `user-media-bucket-credential-mining` | RANK1 |
| 前端接口加密怎么解 | `cn-member-frontapi-reversal` | RANK1 |
| SQL注入有现成payload吗 | `web-sec` | RANK1 |
| jeecg那套后台能进吗 | `jeecgboot-pentest` | RANK1 |
| 宝塔面板忘了密码 | `bt-panel-pentest` | RANK1 |

**真孤儿 0。**

### 口径纪律

- 报可达率必须同时写清「查询是怎么造的」。审计脚本给的是**下界**（英文 description 的卡天然吃亏），不是「这卡调不到」。
- 宣布孤儿前必须跑一轮 alias 原话复测。
- 反过来也别过度：alias 复测全中只证明「照着卡里写的口语能调到」，不等于「老板任意原话 100% 命中」。两个数字分开报。

---

## 三、补卡形状：`## 可直接复制跑的命令`

### 三分类之后还要再分一层

`scripts/actionability_scan.py` 给出 `no_code 250 / thin 21 / router_only 22`（合计 271）。但「没有代码块」不等于「缺口」，先按目录内容分类：

| 类 | 判据 | 数量 | 处置 |
|---|---|---|---|
| A | 有 `scripts/` 且脚本是完整实现 | 54 | 卡面补 `## 脚本清单` 指路即可 |
| B | 只有 `references/` | 118 | 从 references 抽命令上提到 SKILL.md |
| C | 光秃秃 | 99 | 再分方法论 / 技术卡 |

C 类里启用 26 张 → **方法论卡约 10 张**（`engagement-scope-gating` / `deliverable-packaging` / `autonomous-pentest-agent-architecture`）+ **技术卡约 16 张（真缺口）**。

启用 785 张里 57 张无任何命令 = **7.3%**；扣掉方法论卡后真技术缺口只有 16 张。

### 方法论卡不要硬塞命令

`autonomous-pentest-agent-architecture` 15KB，讲的是六角色职责边界（mainagent/goals/planner/worker/auto/pentest）、`graph_overview` 蒸馏上限、cold graph 折叠阈值 R6/K2/N20/M8、terminal reason 归因表。给它塞个 curl 是骗自己 —— 归入方法论组，不算缺口。

### 技术卡的统一形状

四要素缺一不可：**真端口/真端点、占位符、可判定的指纹响应、失败判据**。

```markdown
## 可直接复制跑的命令

```bash
H='https://<host>'; TOK='<token>'

# 1) 指纹（三态：这里是可判定的字节数/状态码/错误码）
for p in /a /b /c; do
  printf '%-16s ' "$p"
  curl -sk -o /dev/null -w '%{http_code} %{size_download}B\n' "$H$p"
done
# 396B = 没中 / 302 → /login = 命中 / 403 + ICP 文案 = 该 Host 未备案

# 2) 主路径（真实端点 + 参数名）
curl -sk -X POST "$H/<real-endpoint>" -H "Authorization: $TOK" \
  -H 'Content-Type: application/json' -d '{"<param>":"<value>"}'

# 3) 失败判据（哪个响应该让你停下来，别换编码回炉）
#    "非法请求" = 应用层 method 门，换代理无效
```
```

### 本轮 15 张（与数字）

```
saml-sso-assertion-attacks              4,014B  SAML 解包/签名覆盖判定/改断言重放/XSW/XXE
unauth-sms-send-chain                   3,870B  五路径指纹/连发5次判限速/注册态 oracle/md5 复算/验码爆破
masked-userdump-forensics               9,806B  脱敏三步(字节非屏幕)/假量识别三准则
pii-harvest-pipeline-ops                9,276B  token 前缀/短超时重试/分片首行验/PII 五层删除+残留计数
database-presence-evidence-chain        9,680B  五层差分探针(自增→唯一冲突→对照组→回读→tokenVersion)
mcp-http-sse-client                    12,216B  Streamable 三件头/判 content-type/legacy SSE 端点公告
llm-key-pool-failover                  12,156B  健康探测/状态码分档/熔断 jsonl(1m/5m/30m)/轮转+粘性验证
asset-platform-sync                    11,444B  MCP 五方法/三类失败判据
cn-review-queue-xss-delivery            5,129B  四写面 curl(KYC 三图/风采/反馈/头像)+纯信标
whitelabel-console-offline-pivot       13,184B  bundle 导路径/方法矩阵/七路径变体/KYC status 赋值
adjacent-system-credential-pivot        6,849B  挖 SDK 域/客服 IM 线索/三态 oracle/段级黑名单
national-strategy-scam-family-pentest   9,622B  家族指纹/__BASE_URL_LIST__/newaddlist 三版本/全量翻页
chinese-scam-im-platform-attack          5,641B  blutter 提端点/getMyInviteUsers 直推层/md5 密码登
fund-ledger-chain-verification          6,059B  TRON trongrid/EVM eth_call+balanceOf/BTC rawaddr/真伪判据
windows-narrator-lockscreen-bypass      5,969B  L3 硬判据 explorer owner=WsiAccount/4688 审计/边界测试
```

复测：`no_code` **250 → 232**、`thin` **21 → 20**。三机 md5 **15/15 SAME**。

---

## 四、两个通用陷阱（本轮踩到的）

### 1. `while read` + ssh/scp = 只处理第一条

```bash
# 坏的：只跑第一条就退出
while read -r f; do
  sshpass -p "$PASS" scp "$f" "root@$H:$DEST"
done < list.txt
```

ssh/scp 会读 stdin，把循环剩余的行吃掉。修法三选一：

```bash
ssh -n ...                                    # 不读 stdin（ssh 专属）
scp ... </dev/null                            # 重定向整个命令的 stdin
done < <(cat list.txt)                        # 治不了 ssh，仍需 -n
```

**交付前先看行数**：本轮首跑输出 `files: 15` 但只打了 1 行 md5，差一点把一行当 15 行交付。批量操作必须 `wc -l` 对账「期望条数 vs 实际处理条数」。

### 2. patch 的 diff 回显会被脱敏，别信终端

diff 回显里 `TRC20` 显示成 `TR控制端0`、`password` 显示成 `[PWD]`，看起来像把内容写坏了。**文件真字节是好的。**

验证写卡结果一律读字节：

```python
b = open(path, 'rb').read()
print('TRC20 count =', b.count(b'TRC20'))
print('password count =', b.count(b'password'))
```

同理，终端里看到的 6 位以上数字串、`Bearer <token>` 都可能被显示层替掉；判文件完整性只用 md5 / 字节计数。
