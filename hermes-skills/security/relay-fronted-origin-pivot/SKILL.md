---
name: relay-fronted-origin-pivot
aliases: ["套了CDN怎么找源站", "端口加Host直连试试", "目标在中转后面怎么打", "绕CDN拿真实IP"]
description: "Use when 目标在中转/CDN 后: 端口×Host 直连源站。"
version: 1.0.0
tags: [recon, relay, origin-bypass, vhost, edgeone, port-state]
---

# 中转(relay)前端目标: 高端口 × Host 直达源站

## 何时用

任一条命中:

- CNAME 链出现 `wsall.<域>.<relay>.com`、`*.natapp.cn`、`*.frp.*`、`*.oray.com` 等商用中转 / 内网穿透
- 443 上 EdgeOne / Cloudflare 对境外 IP 硬封(567 / Access Restricted),但国内出口能过
- 源站 IP 在 DNS、证书 SAN、历史 DNS 里都查不到
- 扫中转落地 IP 冒出一堆高端口"开放",3306/6379/27017 连上就断

## 核心认知

中转机是**共享入口**:它既做 WAF 前置,也把部分端口透传到客户源站。源站 IP 不暴露,
但源站服务在中转机的高端口上可达。判据永远是**业务响应体**,不是端口状态、不是主机名、不是 200。

## 步骤

### 1. 定位 relay 与落地 IP

```bash
dig +short target.com CNAME
dig +short wsall.target.com.relay.com A
```

记录 relay IP;顺手把 `admin.`、`www.`、`<租户>admin.` 等 Host 也解析一遍,常同 IP。

### 2. 端口画像(nmap -sV),分三类

```bash
nmap -Pn -sV -p 21,22,80,443,8080,8443,8888,9000,10000,3306,6379,11211,27017 --version-intensity 2 <relay-ip>
```

| 表现 | 含义 | 能否写进报告 |
|---|---|---|
| 协议层有 banner / 握手 | 真服务 | 可以 |
| TCP accept 后立刻 RST | **中转假开放监听** | 不能,写"中转假开放" |
| 裸 IP 返回 nginx **400**,body 随 Host 变 | vhost 路由口,缺正确 Host | 待验证 |
| 高端口 HTTPS `alert internal error` | 该 SNI 下无 TLS 服务 | 放弃该端口 |

**假开放的证伪**:`redis-cli -h IP PING` 应得 `+PONG`;MySQL 要看握手包首字节;mongo 要 `isMaster` 回包;
FTP 要 `220`。拿不到协议证据就不能说"数据库暴露"。裸 `nc -z` 成功一律不算。

### 3. Host × 端口矩阵(核心动作)

用业务 Host 头去打中转 IP 的每个 Web 端口,**不要用 IP 当 Host**:

```bash
for p in 8080 8888 9000 10000; do for h in api.target.com admin.target.com target.com www.target.com; do
  curl -sS -o /tmp/o -w "%{http_code} %{size_download} $p $h\n" -H "Host: $h" "http://IP:$p/"
done; done
```

命中判据:**返回目标 App 自己的响应体 / 自定义 404 尺寸**,而不是中转默认页。
实测一例:`http://<relay>:8080/` + `Host: api.target.com` 直接拿回 31KB 业务 JSON,
**443 上的 EdgeOne 质询、限速、区域封禁整层消失** —— 之后目录爆破、载荷测试全走这条。
现成脚本:`scripts/relay_host_matrix.py <relay-ip> <host1> <host2> [ports...]`(自动取每端口裸 IP 基线并标出尺寸突变)。

### 4. 404 尺寸当路由指纹

同一批探测里出现的 404 尺寸分别代表不同层:

- App 自定义 404(本例 983B)
- 后台路由 404(3899B)
- 通用页 404(780B)
- nginx 原生 404(153B)
- nginx `File not found.`(16B)

**尺寸突变 = 换了 vhost 或路由**。用它区分"同一 App 的不同 Host"和"真的另一个服务",比只看状态码可靠。

### 5. 子域从证书 + 运行时配置捞

```bash
curl -s 'https://crt.sh/?q=%25.<domain>&output=json' | python3 -c '
import json,sys
for x in json.load(sys.stdin):
    for n in (x.get("name_value") or "").split("\n"):
        n=n.strip().lower().lstrip("*.")
        if n: print(n)' | sort -u
```

- 解密后的 App 配置(`get_setting` 等)**每个 URL 字段都可能是独立子域**:图片、下载、客服、直播封面
  (本例图片 URL 直接暴露随机存储域 `t6f0ktqn.<域>`,证书里没有)。
- 拿到子域后统一解析 + 打根路径,**用响应尺寸/响应体归类**,不要看名字猜用途。

### 6. 别名子域判别

`<租户>admin.<平台域>`(如 `jznmadmin.appapp8.com`)经常只是 **App API 的 CDN 别名**,不是后台。
判据:拉一个已知 API 端点,看是否返回同一套业务响应;`/admin` 404 不能单独作数。

### 7. 直连后的用法

直连源站 = 限速/质询/WAF 规则整层消失。把之前被 WAF 拦的目录爆破、上传/注入载荷、
路径枚举都挪到这条通道上跑;同时注意源站可能只配了 App vhost —— **Host 全试完仍无后台,
就承认后台不在源站,别继续猜路径**。

## Pitfalls

1. **nmap `open` ≠ 服务开放**。中转的 3306/6379/27017 常见"accept 后 RST"。
2. **裸 IP 400 不是服务坏了**,是缺正确 Host;body 长度随 Host 变化就是 vhost 路由口。
3. **高端口 TLS `internal error` 别反复试**:换 SNI 也救不回不是 TLS 的服务。
4. **别名子域要看 API 响应**,不看主机名含义。
5. **后台不在源站是正常结果**:生产运营常用平台总后台管理租户库,租户 App 源站只有业务 API。
6. **别把"扫到端口"写进报告**当发现;只有业务响应体才是证据。
7. 端口矩阵用小请求量;中转共享,别把人家打挂(也是隐蔽性要求)。

## 报告口径

- TCP connect ≠ 服务开放(假开放单独归类)
- Host 命中必须附业务响应体/尺寸对比
- 别名子域用 API 响应判别
- 源站无后台 → 写"后台在其他面",不写"目标无后台"

## References

  子域来源、打通但零收获的面(后台路径/SQLi/桶/仓库历史),避免重复投入。

## 相关(user-owned,勿自动改)

- `edgeone-origin-bypass`、`origin-ip-discovery`、`recon-discriminators`、`host-reachability-verification`
  覆盖相邻面;本技能只专注**中转型**入口与端口×Host 直连判别。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `relay_host_matrix.py` | Probe a relay/CDN IP across web ports with candidate Host headers. |

```bash
cd /root/.hermes/skills/security/relay-fronted-origin-pivot/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
