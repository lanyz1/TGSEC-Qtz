---
name: recon-toolchain-profiles
aliases: ["侦察工具选哪个", "工具参数怎么配", "流水线怎么搭", "扫描器用哪套"]
description: Use when 选侦察工具：PD/chainreactors 全家桶的真实参数与流水线。
category: security
tags: "侦察,子域,端口,指纹,nuclei,httpx,subfinder,naabu,ksubdomain,gogo,fscan,spray,ffuf,k8spider,iox,ccupp,uncover,githacker"
metadata:
  tags: "recon,工具链,子域,端口,指纹,fuzz"
  category: "security"
---

# 侦察工具链选型与真实参数

上游 `wgpsec/AboutSecurity` 44 张工具卡蒸馏成一张：**什么场景用哪把刀、参数照抄、输出怎么接下一段**。
工具链两派：ProjectDiscovery（subfinder/dnsx/naabu/httpx/nuclei/katana/tlsx）与 chainreactors（gogo/spray/zombie/ksubdomain 生态）。两派可混用，管道就是 stdin/stdout 一行一条。

## 1. 外网标准流水线（一条线跑完）

```bash
subfinder -d target.com -all -silent \
 | dnsx -silent -a -resp \
 | naabu -silent -top-ports 1000 -p 80,443,8080,8443,9000 \
 | httpx -silent -sc -title -tech-detect -cl -server \
 | tee web.txt

# 深挖：爬 + 历史 URL，再喂 XSS/SQLi/nuclei
cat web.txt | cut -d' ' -f1 > urls.txt
katana -list urls.txt -d 5 -jc -jsluice -silent | anew all.txt
gau --subs --blacklist png,jpg,gif,svg,woff,ttf,ico,css target.com | anew all.txt
nuclei -list urls.txt -severity critical,high -stats
```

## 2. 子域：快 vs 全

```bash
subfinder -d target.com -s crtsh,github,shodan      # 被动源可指定
subfinder -dL domains.txt -silent -o subs.txt
sudo ksubdomain enum -d target.com -f wordlist.txt -o results.txt   # 无状态爆破，快 10x，需 root
sudo ksubdomain verify -d subs.txt -b 5m --silent -o alive.txt      # 只做存活校验
```

`ksubdomain` 直接操作原始套接字；验证用 `verify`，枚举用 `enum`，**别拿 verify 当爆破**。
DNS 记录一次拿全：`dnsx -l subs.txt -a -aaaa -cname -ns -mx -txt -resp`；通配过滤 `-wd target.com`。

## 3. 端口：精度分层

```bash
naabu -host target.com -p -                 # 全端口（-p - 就是 1-65535）
naabu -host target.com -p 1-1000 -rate 2000
masscan -p1-65535 10.0.0.0/24 --rate 100000 -oL mass.txt    # 大段才用，需 root，结果要二次确认
mapcidr -l cidrs.txt -aggregate                              # 先聚合再扫，省一半包
echo 10.0.0.0/16 | mapcidr -sbh 256                          # 切 /24 分批
```

## 4. 指纹：三把刀别混

```bash
fingerprintx -l targets.txt --fast          # 51 协议，快，端口→协议
nerva -l targets.txt --json                 # 120+ 协议（DB/MQ/工控），慢但全
echo target.com | tlsx -san -cn -so -tv -cipher -jarm   # 证书 SAN（反查兄弟域）+ 配置
```

`tlsx -san` 是**找兄弟域**的关键：一张证书常带 5-20 个未公开子域，配合 `-jarm` 打同一套基础设施。
`-U` 是 UDP（SNMP 161）。

## 5. 目录/参数/爆破

```bash
spray -u http://target -d wordlist.txt --suffix .php,.jsp,.asp   # chainreactors，自带指纹
spray -u http://target -w "/backup_{?d#4}.zip"                    # 模式生成，备份文件神器
ffuf -u http://target/FUZZ -w wl.txt -mc 200,301,403 -fs 0
ffuf -u http://target/api?FUZZ=1 -w params.txt -mr "error|invalid"  # 参数名发现
dirsearch -u http://target -e php,zip,bak -r
zombie -l targets.txt -s ssh -U users.txt -P pass.txt              # 多协议爆（ssh/ftp/mysql/mssql/redis/rdp）
```

## 6. 内网落地（拿到一点之后）

```bash
gogo -i 10.0.0.0/24 -p top1000 -o result.json -f json   # 主动+被动指纹，TLS 证书自动提取
fscan -h 10.0.0.0/24 -nopoc -nobr                        # 只要资产不要洞/爆破时最快
fscan -h 10.0.0.0/24 -p 22,80,445,3389,6379 -hn 10.0.0.1,10.0.0.254
adinfo -d domain.local -u user -p pass                   # 一条命令出域控/委派/信任
bloodhound-python -d domain.local -u user -p pass -ns DC -c All
k8spider all                                             # Pod 内：DNS 服务发现枚举 K8s Service
```

`gogo` 吃 /24 最舒服，输出 json 直接进下一环；`fscan` 默认带爆破，扫生产必须 `-nobr`。

## 7. 隧道与 C2 侧

```bash
iox fwd -l 8888 -r 10.0.0.2:3389        # 正/反向端口转发
iox proxy -l 1080                        # socks5
# 再 proxychains nmap -sT 10.0.0.0/24
```

## 8. 源码/资产面

```bash
githacker --url http://target/.git/ --output-folder ./src    # .git 泄露恢复（比 git-dumper 全）
uncover -q 'ssl:"target.com"' -e shodan,censys,fofa           # 聚合空间引擎（key 需配）
ccupp -n 张三 -b 19900101 -p 13800138000 -i 110101199001011234   # 中文画像字典（姓名/生日/手机/身份证→口令）
```

`ccupp` 出的是**中文场景弱口令字典**（拼音变体、日期、520/1314 等文化数字），配合 `zombie`/`hydra` 的 `-P`；这是国内目标最有效的一本字典。

## 9. 选型对照

| 场景 | 首选 | 备选 |
|---|---|---|
| 被动子域 | subfinder | gau/uncover |
| 爆破子域 | ksubdomain（root） | dnsx+字典 |
| 大段端口 | masscan | naabu |
| 单机全端口 | naabu -p - | nmap -p- |
| 服务指纹 | fingerprintx | nerva |
| HTTP 探活/技术栈 | httpx | — |
| 爬+JS 端点 | katana -jc -jsluice | gau |
| 目录 | spray（模式生成） | ffuf/dirsearch |
| 内网综合 | gogo | fscan |
| 域情报 | adinfo | bloodhound-python |
| 证书/兄弟域 | tlsx -san | crt.sh |

## 10. Pitfalls

- `naabu -p -` 和 `-top-ports` 别同时给，会互相覆盖；大段先 `mapcidr -aggregate`。
- `masscan` 结果是"有响应"不是"服务在"，必须 nmap/naabu 复核，否则假阳性一片。
- `ksubdomain`/`masscan` 要 root（原始套接字）；容器里缺 `NET_RAW` 会静默 0 结果。
- `httpx` 默认只探 http/https，端口非标必须 `-ports` 或直接给 `host:port`。
- `nuclei -tags` 是模板 tag 不是 CVE 号；打指定洞用 `-id CVE-xxxx-yyyy`。
- `ffuf` 不用 `-fs`/`-fc` 过滤会淹在 200 里；先跑一轮看基线长度。
- `gogo`/`fscan` 在目标段会触发 IDS，节奏 `-t` 要压；生产段先用 `-nopoc -nobr`。

## 11. 归档

- 上游 249 卡：`/root/absorb/AboutSecurity/repo/skills/`（tool/ 44 张原文含每工具完整 cheat-sheet）
- 漏洞文档：`/root/absorb/AboutSecurity/repo/Vuln/`（664 篇，与本仓 TGSEC 重合度 99.4%）

## 关联

`site-triage-fast`、`cdn-origin-tracing`、`space-mapping-engine-recon`、`network-tunneling`、`password-spray-methodology`、`fscan` 用法见 `pentest-tools`
