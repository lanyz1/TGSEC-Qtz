---
name: icp-canister-recon
aliases: ["canister上的接口怎么找", "icp0.io资产怎么批量扫", "这个容器归属是谁的", "ICP上能枚举多少容器"]
description: "Use when 目标在 ICP(*.icp0.io / canister)：接口、资产、归属与批量枚举。"
version: 1.0.0
tags: [icp, internet-computer, canister, icp0, candid, asset-canister, attribution, hosting-factory, principal]
---

# ICP Canister 侦察与归属（Internet Computer）

类级打法：目标落在 ICP 网络（`*.icp0.io` / `*.raw.icp0.io` / `*.ic0.app` / `*.icp.net`，或 JS 里出现 `xxxxx-xxxxx-xxxxx-xxxxx-cai`）时，如何把 canister 的身份、接口、全部资产、控制器与同族批量关系摸清并交付。

Related：`crypto-drainer-farm-pentest`（诱饵页定性 / 链上收款，ICP 只是它的镜像层）· `frontend-source-without-decompile`（前端源码还原）· `origin-ip-discovery`（自定义域溯源）。

## When to load

- URL 带 `icp0.io` / `ic0.app`，或页面 JS 里硬编码 canister id
- 某 Vercel / GitHub Pages 站有 ICP 镜像（同 build hash 的静态克隆）
- 要判「这个 canister 是谁的」「是运营方还是建站托管工厂」
- 要枚举某钱包/控制器名下全部 canister（钓鱼站常批量开户、用完即弃）
- 用户要求「拿 shell / 进内网」而目标只有 canister 面 —— 先读「现实」节，别把预算烧在不存在的东西上

## 现实（先定预期）

ICP 是 wasm canister 网络：**没有 shell、没有 SSH、没有内网**，也没有传统 Web 服务器进程可打。真实攻击面只有五块：

1. canister 的公开方法（candid 接口，query/update 都可能匿名可达）
2. asset canister 的资产清单（含**没被页面引用**的文件：source map、备份、旧版、配置）
3. 控制器（controller）与 module_hash —— 谁有权升级 = 谁是主人
4. 自定义域（CNAME 到 `<cid>.icp0.io`）
5. 数据型 canister 的查询方法（用户表、订单、收款记录常整表可读）

交付形态随之改写：**接口清单 + 全量资产 + 控制器归属 + 同族清单**，而不是「已 getshell」。

## 侦察流水线

1. **识别 / 存活**：`curl -sI https://<cid>.icp0.io/`。`raw.icp0.io` 绕过边界缓存（拿到源资产）；网关 `451` = denylist（内容下架但 canister 仍在，仍可用 raw 探）。
2. **元数据（零鉴权）**：`curl -s https://ic-api.internetcomputer.org/api/v3/canisters/<cid>` → `controllers` / `module_hash` / `subnet_id` / `running_status`。控制器就是主人；控制器本身是 canister（cycle 管理型）时继续往上追一层。
3. **接口**：匿名取 candid：`dfx canister call <cid> __get_candid_interface_tmp_hack`（ic-py 亦可）。拿到 did 就能列全部 method + 参数类型，再按方法名挑数据面（`list` / `get_*` / `stats` / `admin*`）。
4. **资产清单**：asset canister 普遍有 `list` query（匿名），返回全部 path + hash —— **价值最高的一步**：未链接的 `.map`、`.env`、旧版 bundle、`asset-manifest.json` 都会现形。`dfx canister call <cid> list '(record {})'`；拿不到就退回 `/asset-manifest.json` + 目录探测（任意路径回到同一 index 字节数 = SPA fallback，别误判为存在）。
5. **同构建比对**：两边 `main.*.chunk.js.map` 或 `index.html` 的 sha256 一致 ⇒ 同一 build ⇒ 是镜像，不是新团伙（本类最常见的误判）。
6. **自定义域**：`dig` CNAME 到 `<cid>.icp0.io`，反查同域其它站点。

## Canister ID 枚举（把托管工厂/钱包名下全量挖出来）

canister id 就是 principal：`crc32(0x01 || index_be) || 0x01 || index_be`，base32 小写、每 5 字符插 `-`、后缀 `-cai`。

- 解码：base32 去掉 `-` 后 → 前 4 字节 CRC、第 5 字节固定 `0x01`、其余大端 = **canister index**（单调递增，同批创建相邻）。
- 枚举：对 index 取 ±N 窗口（N=200~500 足够覆盖一个 batch），重建 id → 探 `https://<cid>.icp0.io/` → **再用 dashboard API 的 controllers 过滤**。
- **HTTP 200 不能当命中**：网关对未知/停用 canister 也可能回通用页；判据是 controllers 匹配 + 首页 title/hash 有实质内容。
- 坑：窗口跨 0 会 `can't convert negative int to unsigned` → `max(0, base-N)` 截断；线程池里单点异常必须吞掉继续，否则整批 sweep 前功尽弃。

脚本：`scripts/icp_canister.py`（`info` / `assets` / `sweep` 三个子命令，纯标准库）。

## 归属判据（别把托管方写成运营方）

- 一个控制器名下几十上百个 canister、标题五花八门（博客/银行/小游戏/克隆页）⇒ **建站托管工厂 / 批量开户钱包**，不是单一钓鱼运营方。实测一个控制器抽样 ~400 个 canister，387 个归其控制，页面主题毫无关联。
- 真归属看四点：① canister 资产里的收款地址 / 联系信息 ② 与主站同 build hash ③ 自定义域与 DNS ④ 控制器地址是否有对应链上活动。
- 托管工厂下的**第三方用户内容不碰**：报告里写清「工厂本身 + 命中样本分布」，攻击面停在 canister 数据面，不做越权写入。

## 交付清单

- `canisters.csv`：id / index / controller / module_hash / 首页 title / 451 状态
- 资产清单：path + hash（标出未链接文件）
- 同构建证据：两侧 build 文件 sha256 对照
- 归属结论 + 误伤边界说明

## Pitfalls

- 把 gateway 通用页当目标首页（先比字节数与 title，再用 raw 域复核）
- 用 `dfx` 却没装/无网络 → 退回 ic-py + `Identity(anonymous=True)`；ic-py 的 `Raw, Query` 导入在新版已移除，别照旧版示例抄
- 目标站点要求「webshell/内网」时反复打 HTTP 层：ICP 没有这些，定性一次写死，转数据面与归属

## References

- `references/chainlink-stake-icp-mirror.md` — 2026-11 实战：Vercel 死模板 → ICP 镜像 → owdog 控制器工厂 387 台样本

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `icp_canister.py` | ICP canister recon (stdlib only). |

```bash
cd /root/.hermes/skills/security/icp-canister-recon/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
