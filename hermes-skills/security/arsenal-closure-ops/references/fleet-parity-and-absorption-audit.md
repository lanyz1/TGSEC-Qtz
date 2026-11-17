# 舰队技能库对齐 + 吸收审计（2026-10-23 实测）

## 1. 多宿主主机的发现（本次卡了半小时）

目标 `203.0.113.149` 从本机 nmap 全端口只有几个静默高端口，22 是 `filtered`；但登录上去一看：

```
$ hostname -I
203.0.113.149 203.0.113.14 203.0.113.176 203.0.113.93
```

⇒ 同一台机的另一张网卡地址是 `203.0.113.31`，22 端口是 `2222`：

```bash
sshpass -p '<pass>' ssh -p 2222 root@203.0.113.31 hostname   # → worker-a
```

判据：`ping` 的 rtt ~0.3ms（同机架）而 22 全 filtered，别急着判“主机死”。

## 2. 全量 md5 对账（唯一可信的同步验收）

```bash
# 本地
cd /root/.hermes/skills && find . -name SKILL.md -exec md5sum {} + | sort -k2 > /root/loc.md5
# 远端
sshpass -p '<pass>' ssh -p 2222 root@<host> \
  "cd /root/.hermes/skills && find . -name SKILL.md -exec md5sum {} + | sort -k2" > /root/rem.md5
```

```python
def load(p):
    d = {}
    for l in open(p):
        l = l.rstrip()
        if not l: continue
        h, path = l.split('  ', 1); d[path.strip()] = h
    return d
L, R = load('/root/loc.md5'), load('/root/rem.md5')
print('missing', sorted(set(L)-set(R)))
print('extra',   sorted(set(R)-set(L)))
print('diff',    [p for p in L if p in R and L[p] != R[p]])
```

本次结果：首轮 `missing=1`（security/chinese-shortvideo-family-pentest），`diff=0` → 补推 + 远端 `arsenal_build.py` 重建 → 2227/2227 全等。

## 3. 计数口径（容易误报“掉卡”）

| 口径 | 2227 | 2225 |
|---|---|---|
| `find ~/.hermes/skills -name SKILL.md` | 2227（含 `.archive/` 下 2 张归档重复卡）| |
| `arsenal_build.py` → total | | 2225 |
| python `glob('**/SKILL.md')` | 2224（glob 不匹配点开头目录）| |

结论：差 2 永远是 `.archive/`，不是丢卡。

## 4. “吸收”怎么验（本次抓到假吸收）

三步：

1. **目标 token 查库**：`select count(*) from body_fts where body_fts match '"<域名或案名>"'` + `name/desc/tags like`
   - 28 个 case/engagement 目标 → 全部 0 命中 ⇒ 没有 target 级吸收
2. **手法指纹查库**：接口名/参数名（`rm_session`、`user_post`、`reveal_secrets`、`captcha_id`）→ 命中说明**按形态吸收**了
3. **被引用文件是否真存在**：案卷里写“技能：X/references/yyy.md（本轮新增）” → `ls` 一下
   - 本次 `gambling-platform-pentest/references/tw5500-kc503-ecb-geetest-chain.md` **不存在** ⇒ 假吸收

命中后仍要人工读命中卡确认覆盖深度（FTS 会因分词误命中，如 `ulab` 居然 9 卡命中，实际只是子串）。

## 5. 补吸收后的验收命令

```bash
cd /root/.hermes/arsenal && python3 arsenal_build.py | tail -3
python3 skill_find.py "极验 自出票 captcha_id" --phase auth | head -8
```

判据：新卡/新段落排第 1 且 `hits=body,deep,desc,head,phase`。
