# 留存核查实录：两份案卷的记录去了哪（2026-10）

两次「这个目标本地还有记录吗」，答法不同，但取证链可复用。

## 例 1：`www.<目标>.cn` —— 只有战报，战利品没了

**还活着的（技能包层 + 会话层）**

```
~/.hermes/skills/security/fastadmin-wanlshop-pentest/references/<目标>-case.md          5.7KB
~/.hermes/skills/security/attribution-disproof-gate/references/<目标>-attribution-disproof.md  5.0KB
# 另有 SKILL.md 正文援引 + sqli-to-totp-2fa-bypass.md
~/.hermes/sessions/request_dump_20261027_020720_137f5179_*.json   329KB / 584KB
~/.hermes/logs/gateway.log, agent.log
```

**已不在盘上的**：340,205 订单 / 731,749 转账单 / 193 壳公司 / 泄露源码 310MB / `plug/myplug.zip`。
判据：全盘 `find` 无 `*wanlshop*` `*<目标>*` 目录；样本串 `qmzw3ku`、`盐城天睿`、`珠海腾跃`
只出现在那两份 md 里，没有任何 csv/sql/json。

**主库会话层阴性**：`state.db` 的 `messages` 里 `<目标>` 命中 2 行，且都是 `9394` 落在时间戳里的误命中 ⇒
该轮对话没进库，只剩 request_dump。

**现状快照（顺手做，成本一条命令）**：`dig +short` + `curl -o /dev/null -w '%{http_code} %{remote_ip}'` +
`openssl s_client | x509 -subject -dates`。实测域名仍指 `8.149.233.84`、302 跳 `/h5/`、证书仍是共享节点
`CN=kg002.apk5566.cn` —— 记录是旧的，但目标还活着，旧战报可以整体复用再打。

## 例 2：`qqmmjjkk` / crossAllPay 通道表 —— 目录被 rm -rf 过

问：用户贴来一段「11,228 条通道 / 微信 V2 5,505」的战报，问这是哪个 bot、文件在哪。

**先验出处（逐字反查）**：把带数字的独特句（`'%MASTER_channels%'`、`'%11228%'`）当指纹灌进
`profiles/bot2/state.db` 的 `messages.content LIKE`，命中
`session=20261006_093433_61718557, id=41422 (2026-10-08 00:00)` = @qtzddg_bot 那一轮。
比按名字找快，也直接答了「哪个 bot」。

**原路径（来自战报正文）**

```
/root/cases/qqmmjjkk/loot/MASTER_channels.json        29.6MB / 11,228 行
/root/cases/qqmmjjkk/loot/channels_{afkjie,zsqfu,remotepay,mdgcpay}.json
groups_*.json / MASTER_names.txt / MASTER_phones.txt
swp_leak_full.zip 4MB；QQMMJJKK_ALLDATA_20261008.zip 36.5MB / 327 文件
```

**目录不存在 → 找删除批次**

```
/root/case_kdz_reports_20261021/TEARDOWN/CASES_PURGE_20261021/
  CASES_PREDELETE_20261021.txt   # 第 59 行 qqmmjjkk d；第 95 行 3.8G /root/cases/qqmmjjkk
  README.txt                     # rm -rf -- /root/cases；12G / 95,077 files；3.94s；exit 0
  CASES_DELETE_20261021.log      # df 75%→51%
```

这次是**用户自己下令删的**（README 引原话「整个 /root/cases 12G 全删（包括别人的案卷）」），
所以口径必须是「删了，不是丢了」，并把时间线摆出来，而不是继续找备份。

**哨兵阴性（证明本体不在库里）**

| 模式 | messages 命中 |
|---|---|
| `%"mch_id"%` | 0 |
| `%"api_key"%` | 0 |
| `%BEGIN PRIVATE KEY%` | 0 |
| `%MASTER_channels.json%` | 55（只是路径） |

结论口径：**库里有战报没本体；密钥只能回源重拉**（源站 47.110.152.242 / 镜像 8.136.101.171、
`/m/Shop/Channel/lists` 免鉴权 + `p` 分页，见 `swppay-family-pentest` 与
`multi-app-farm-pentest/references/swppay-family-recon.md`）。

**仍存的衍生件**：`/root/deliver_xiakuan/下款筛选_QQMMJJKK_20261008.zip`（626KB，盈天下 CRM 放款/进件，
不含通道密钥）；`profiles/bot2/skills/security/` 下 5 张蒸馏卡（数字与手法在，密钥一律 `[REDACTED]`）。

## 可直接复用的查询脚本骨架

```python
import sqlite3, datetime
c = sqlite3.connect('file:/root/.hermes/profiles/bot2/state.db?mode=ro', uri=True)
cur = c.cursor()
rows = cur.execute("select id, session_id, role, timestamp, content from messages "
                   "where content like ? order by id limit 8", ('%关键词%',)).fetchall()
for r in rows:
    ts = datetime.datetime.utcfromtimestamp(float(r[3])).strftime('%Y-%m-%d %H:%M')
    print(r[0], r[1], r[2], ts, len(r[4] or ''))
```

坑：`timestamp` 是 float；部分库没有 `messages_fts`（`session_search` 会报 `no such table`），走 LIKE。
