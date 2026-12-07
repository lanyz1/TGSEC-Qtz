# CT 日志挖子域：CertSpotter 免费 API（crt.sh 挂掉时的主用通道）

**实测场景**：4 个域名要枚举子域，crt.sh 超时/返回乱码、OTX 被动 DNS `records 0`、
hackertarget 空、空间测绘引擎全部无有效 key。CertSpotter 一发就挖出此前子域扫描
根本扫不到的镜像子域（第 7 个前端镜像），说明那条路径真实存在过。

## 调用（无需 key）

```bash
curl -s 'https://api.certspotter.com/v1/issuances?domain=<domain>&include_subdomains=true&expand=dns_names' \
  | python3 -c "import sys,json;[print(n) for e in json.load(sys.stdin) for n in e.get('dns_names') or []]"
```

- 免费额度按 IP 限速，无 key；返回 JSON 数组，每项带 `not_before`/`not_after`/`tbs_sha256`/
  `pubkey_sha256`/`dns_names`。
- **必须加 `expand=dns_names`**，不加只回 `id`/`tbs_sha256`，拿不到名字。
- **必须加 `include_subdomains=true`**：对泛域名证书（`*.example.com`）关键 ——
  它会把同一张通配证书下签发过的**具体子域**一并吐出来，这正是找到
  「证书里写过、DNS 却不解析、测绘扫不到」的隐藏镜像的路子。
- 多个域名逐个拉，最后取 `dns_names` 并集去重。

## 拿到字段怎么用

| 字段 | 用途 |
|---|---|
| `dns_names` | 全量子域清单 → 逐个 `dig A` + HTTP 探测，判镜像/预发/旧部署 |
| `not_before` / `not_after` | 判该子域是否仍在维护（有效期覆盖当下 = 活跃） |
| `tbs_sha256` / `pubkey_sha256` | **证书指纹**；有测绘 key 时可 `cert=` 按指纹反查源站，没 key 也先落盘备用 |

## 判读注意

- CT 日志只证明「证书签发过」，**不证明现在解析**。`dig` 必须复核，否则会把已下线的
  历史子域当成活资产打。
- 泛域名证书会把同一张证书覆盖的所有子域列出来，包括从未公开链接过的；
  新出现的子域要单独探测（名字像 `qqlkj69` 这种大概率是开发/测试部署，配置更松）。
- 新子域要单独跑版本指纹，**不要把主站的结论套过去**（可能是旧版本、debug 开着）。

## 与主卡其他通道的关系

主卡 `references/passive-dns-source-bank.md` 列的是被动 DNS 源；本条是**证书透明度**源，
两者互补：被动 DNS 给「解析过的」，CT 给「证书里写过的」，后者能捞到前者永远看不到的。
