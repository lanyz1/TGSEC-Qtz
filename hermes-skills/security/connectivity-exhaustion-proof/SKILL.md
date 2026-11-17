---
name: connectivity-exhaustion-proof
description: "Use when 要证明连通性已穷尽或某层测试结论作废。"
version: 1.0.0
tags: [recon, exhaustion, spa-fallback, false-negative, origin-hunting, reporting]
---

# 连通性穷尽证明

**定位**：回答两件事 —— 「还有没有一条路能到这台机器 / 这个数据面」和「我这轮到底算不算穷尽」。
**不管**单端口死活的可信度（那是 `host-reachability-verification` 的地盘），本卡管：
（1）类目级覆盖是否齐全；（2）每一类的「否」有没有阴性对照支撑；（3）哪些「否」实际上是测不到的假否。

**触发**：「穷尽所有手段了吗」「还有没有别的路」「换出口/换协议/换端口/换 Host 都试过了？」
「能不能证明真的到不了」「缺少工具就下载工具」。

## 铁律

1. **没有阴性对照的「否」不算测过。** 对照组成本秒级，省掉它要用小时去返工。
2. **「探测无效」单列**，不得并进「否」；也不得把「中间层撒谎」当成目标拒绝。
3. **同状态码 + 同字节数 = catch-all**，该层所有路径级结论作废并重做。
4. **先写全类目再开打。** 打完 8 小时才想起 UDP / IPv6 / SNI 没试，是这类任务最常见的返工原因。
5. **一条路走死就换类目**，不要在同一类目里换 payload 硬磨 —— 同层 182 条 payload 全废是常态。
6. **归属先于投入。** 全部精力压在「源站到底在哪」之前，先过 `attribution-disproof-gate` §2.1；
   打错主体的代价是整轮，不是一条 payload。

## 一、15 类清单（先列全，再逐格填）

| # | 类目 | 最小动作 | 典型判读 |
|---|---|---|---|
| 1 | TCP 全端口 | `nmap -Pn -sS -p- --min-rate 2500` | `filtered` = 安全组没放行，不写「服务下线」 |
| 2 | 定向高端口细扫 | `nmap -Pn -sS -p 8000-9100,24500-25200` | 非常规端口常是面板/自签 TLS |
| 3 | UDP | `nmap -sU -p 53,123,161,500,4500,1900,5353` | `open\|filtered` ≠ 有服务 |
| 4 | SNI / vhost 矩阵 | `curl --resolve 域:443:IP` × 全部候选域 + `Host:` 头 | 全部同字节数 = 单 vhost |
| 5 | `location` 前缀枚举 | 30–40 个常见前缀 | 先做 §二.1 对照，否则结果无效 |
| 6 | 路径穿越 | `../` 与编码变体 | 同上；回 SPA 即作废 |
| 7 | 反向 IP | `api.hackertarget.com/reverseiplookup/?q=<IP>` | 免费无 key，归属判定首选 |
| 8 | 证书 | `openssl s_client -servername <目标域>` | `CN` = 别家公司 ⇒ 非目标 |
| 9 | 子域 / CT | `subfinder -d`、`crt.sh/?q=%25.<域>&output=json` | 0 新增也要记录 |
| 10 | 被动 DNS | robtex pdns / circl.lu / viewdns / rapiddns | 多家全空才能写「无历史解析」 |
| 11 | SSH | banner + `sshpass` 小字典（4–5 用户） | `OpenSSH 9.x Ubuntu` 一般禁 root 口令，跑完就收 |
| 12 | 来源头绕过 | `X-Forwarded-For` / `X-Real-IP` / `True-Client-IP` / `Forwarded` | 全 403 ⇒ 白名单在防火墙层，换头是无效功 |
| 13 | 应用指纹找源站 | 全 `/24` × 该应用**独有未授权接口** | 0 命中 ⇒ 源站不在此段 |
| 14 | SSRF 回调 | 公网自签 https 监听 + 后台「测试/回调」字段 | 只入库不 fetch 是常态 |
| 15 | 上传落地 | 允许扩展名 + 双扩展 + PATH_INFO 四变体 | 可写 ≠ 可执行 |

## 二、三类必做对照

### 1. SPA fallback 对照（最容易被忽略，代价最大）

```bash
# 三个必然不存在的路径，看状态码与字节数是否完全一致
for p in /nope-$$.php /../../etc/passwd /.git/config; do
  printf '%-24s ' "$p"
  curl -sk -o /dev/null -w '%{http_code} %{size_download}\n' "https://<IP>$p"
done
```

- 三条**同状态码 + 同字节数** ⇒ nginx `try_files $uri $uri/ /index.html` 命中：
  穿越 / 前缀枚举 / webshell 落点回读 / 备份文件探测 **全部作废并重做**；
  改用**应用层指纹**（某接口的 JSON 结构）或响应头差异去分辨后端。
- `.php` 也回那个 HTML 字节数 ⇒ 这台**没有 PHP handler**，别再投 webshell / PATH_INFO。
- 实测代价：一台 `try_files` 主机跑完 182 条穿越 + 40 个前缀 + 9 个落点，每条都回 9,880 字节 `index.html`，
  已写下的「已测且为否」全是假的。

### 2. 死端口对照（判中间层是否撒谎）

拿同一个出口去连一个**必然不存在**的端口（如 `9999`）。也「有数据」⇒ 该出口的结论全部作废。

### 3. 已知阳性对照（判探针本身是否工作）

每批探测里放一条**已知会命中**的目标（自己的监听 / 已知开放的 443），确认脚本链路没坏。
脚本返回 0 命中时，先看阳性对照活没活，再谈结论。

## 三、四种常见「假否」

1. **SPA 吞一切** —— 见 §二.1。路径级结论全部无效。
2. **前端 `href` 假 SSRF** —— 后台的「检测 / 健康检查」按钮常只是 `<a href>`；
   grep HTML 就能排除，不要先搭回调服务器。真 SSRF 判定只认**回调命中**，不认延迟差。
3. **允许扩展名上传 = 可写 ≠ 可执行** —— `x.php.apk` 能写进只收 `.apk` 的接口，只说明写成功；
   真正的闸是 `cgi.fix_pathinfo` + 该 `location` 是否接受 PATH_INFO（`/f.apk/shell.php`、`/f.apk/.php`）。
   四变体全 404 ⇒ 写「可写不可执行」，**不要写「上传失败」**。
4. **头绕过全 403 ≠ 应用层鉴权** —— 全 403/RST 说明白名单在防火墙，换编码/换 payload 永远无效；
   换线（白名单内主机 shell、SSRF 打回环）。

## 四、源站定位的唯一硬方法

CDN 后的源站，不要靠「页面像不像」，靠**应用独有的未授权接口指纹**横扫候选段：

```bash
# 用目标自己的公开接口（如 /api/v1/settings）当一个随机性足够的指纹
for ip in $(seq 1 254); do
  r=$(curl -s -m 3 -o /dev/null -w '%{http_code}' "http://X.Y.Z.$ip/api/v1/settings")
  [ "$r" = 200 ] && echo "HIT X.Y.Z.$ip"
done
```

- 0 命中 ⇒ 写「**源站不在此段**」，然后**停止**在该段逐台投字典
  （`attribution-disproof-gate` §5.1 的 15,000 条全零就是这种白烧）。
- 命中 1 台 ⇒ 立刻用它的 vhost / 证书 / 反向 IP 三件套确认，再定归属。

## 五、报告口径

每条结论一行，四要素齐全：`类目 / 载荷或端口数 / 回显特征（状态码+字节数）/ artifact 路径`。

- 「否」必须带对照结果；无对照的写「未测」。
- 「filtered」写「被防火墙静默丢弃（无 allow 规则 / 白名单不含我）」。
- 「源站未定位」是合法结论，但不能写成「目标不可达」。

## 参考

- `references/connectivity-exhaustion-matrix.md` —— 单案例 15 类实测记录（命令 + 回显 + 结果），
  当模板拄；里面的「否」是**该案例当时**的结论，换目标必须重测。
- `host-reachability-verification` —— 单次探测可信度的上游卡（中间层撒谎、假阳性、防抖）。
- `attribution-disproof-gate` §2.1 —— 证书 + 反向 IP 的归属裁决闸，投入前先过。
