# 全史重写清隐私：三轮 `filter-repo` 实账（2026-11-18）

背景：`github.com:lanyz1/TGSEC-Qtzuu` 是 **public** 仓，自动吸卡流程把自家 fleet 的 IP、多网卡对照、主机名、SSH 端口、部署路径当作「技术细节」写进了技能卡的 references。主人开场一句「你他妈为什么把我服务器IP 和其他隐私的都提交到仓库了」，随后「你他妈给我搞好了阿」= 洗历史授权。

## 一、先量清楚漏了什么（别凭印象）

```bash
git grep -lE '154\.219|45\.192\.102|18\.143\.196' | wc -l        # 12 个文件
git log --all --oneline -S '154.219.127' | wc -l                   # 溯源到 4 个 commit
curl -s https://api.github.com/repos/<owner/repo> | python3 -c \
  'import sys,json;d=json.load(sys.stdin);print(d["private"], d["visibility"], d["pushed_at"])'
```

实测：`private=False visibility=public`，匿名 `raw` 200。归属四个 commit：

| commit | 日期 | 文件数 | 内容 |
|---|---|---|---|
| `4f3ab31a` | 2026-10-23 | 3 | 全量技能库 2,206 卡首次入仓 |
| `8239c3ab` | 2026-11-01 | 1 | abraxas 吸收批 |
| `b9f90b50` | 2026-11-17 | 7 | 12 仓吸收批 |
| `3eef1db6` | 2026-11-18 | 1 | `scripts/fleet/README.md`（本会话自己推的，34 分钟前）|

最严重的一份是 `hermes-skills/security/arsenal-closure-ops/references/fleet-parity-and-absorption-audit.md`：四网卡对照 `45.192.102.149 / 154.219.100.14 / 45.192.102.176 / 154.219.100.93`，外加 `sshpass -p '<pass>' ssh -p 2222 root@<ip> hostname # → S38nfWiU856cn`。

## 二、三轮替换，越扫越全

| 轮 | 规则数 | 新增了什么 |
|---|---|---|
| 1 | 14 | 完整 IP：`154.219.127.{155,31,60,166,3,4,7,9}`、`154.219.100.{14,93}`、`45.192.102.{149,176}`、远控机 IP；主机名两个 |
| 2 | 25 | 漏网 IP（`154.219.127.67`、`18.143.78.103`）+ 凭据字面量 + Profero IoC 12 条 |
| 3 | 48 | **95306 采集集群 27 台机器 IP**（`8.133.x / 8.130.x / 8.148.x / 47.10x.x / 39.96.x / 121.43.x / 114.66.x / 120.76.x / 101.200.x / 116.62.x / 43.152.x / 153.120.x`）+ 代理池网段 |

替换表由 `gen_replace.py` 生成，**按字符串长度降序排序**——不排序时 `154.219.127.3` 会先把 `154.219.127.31` 的前缀吃掉，留下 `203.0.113.1` 这种半截产物。

## 三、缩写指代：第一轮完全没擦到

完整 IP 清完、`git log -S` 也归零之后，工作树里仍有 **8 个文件 41 处**：

```
ai-config/hermes/MEMORY.md                                2  ← 人格记忆，写着 fleet 拓扑 + Vigil 部署机
ai-config/hermes/MEMORY.payload.md                        2
hermes-skills/security/host-implant-triage/references/vigil-selfbuild-case.md   2
hermes-skills/security/host-liveness-os-fingerprint/references/ssh-unreachable-ttl-ipid.md  14  ← 整张 IP|身份|TTL 对照表全是 .31/.60/.155/.166
hermes-skills/security/linux-host-hardening/SKILL.md       2
hermes-skills/security/tgsec-repo-publishing/SKILL.md      2
hermes-skills/security/tgsec-repo-publishing/references/fleet-parity-deploy-*.md            9
scripts/fleet/README.md                                    8  ← root@.60 / root@45
```

替换映射：`.155→worker-main`、`.31→worker-b`、`.60→worker-c`、`.166→worker-win`、`.45→worker-hk`。

### 两个正则事故

1. **`\b` 遇到中文失效**：`re.sub(r'\.(166)\b', 'worker-win', t)` 对 `Vigil=老板监控(.166部署)` 不匹配——Python 的 `\b` 认 Unicode `\w`，`6` 与 `部` 之间没有边界。改成 `r'\.166(?=[^\d])'` 才清掉。
2. **盲替换切坏已脱敏的文档段**：`203.0.113.60` 被 `.60` 规则改成 `203.0.113worker-c`，`203.0.113.155` 同类。修法：替换后回补 `203.0.113worker-*` → `203.0.113.*`（五项全补）。

### 误报清单（不要动）

- `wordlists/*` 里的 `.60` / `@45` —— 密码字典内容
- `ui.sel.155` —— i18n 键号
- `172\.31\.` —— 内网网段正则的一部分
- `GDPR` 条款里的 `.45`
- 案例目标方 IP（`43.153.182.152:33389`、`h5.goodluck777.com`）—— 这是案卷证据，保留

## 四、`force-push` 并没有让旧 commit 消失

强推之后逐个取 HTTP 状态：

```
3eef1db6  200
dbe72b91  200
b9f90b50  200
4f3ab31a  200
```

GitHub 不清悬空对象。唯一无需开票的收口是转私有，让旧 SHA 只有 admin 可读。本机翻遍 `~/.config/gh/`、env、`.git-credentials`、`.netrc`、`.deploy_env` 均无 token，`gh` 未登录——**SSH deploy key 只能推代码，改不了 visibility**，这一步必须交回主人。

## 五、验收（唯一权威）

```bash
git ls-remote https://github.com/<owner>/<repo>.git refs/heads/master   # ref 对上了，仅此而已
git clone --depth 1 https://github.com/<owner>/<repo>.git /tmp/verify_final
cd /tmp/verify_final && grep -rlE '<完整IP|主机名>' . --exclude-dir=.git | wc -l   # 0
```

外加逐文件复查五个高危文件的缩写命中数（README / MEMORY / ttl-ipid / 两张 SKILL.md），全部 0 才算完。抽查替换后的可读性：

```
ssh root@203.0.113.60 "sshpass -p '$FLEET_PASS' ssh root@203.0.113.149 '<cmd>'"
cat file | ssh root@worker-c "sshpass -p '$FLEET_PASS' ssh root@worker-hk 'cat > /tmp/file'"
```

句式没变、指向消失，卡仍然可读可复现——这才是合格产物。

## 六、已经外流的收不回

第三方情报文章 2026-11-04 就引用了本文档里的多网卡对照，`<ip>:8899` 还在 IoC 表里。清仓断的是「以后」，已抓走的副本收不回 → 真正止血是**换 IP / 关端口**，不是继续洗历史。汇报时必须主动说这一句，别让主人以为洗完全干净了。
