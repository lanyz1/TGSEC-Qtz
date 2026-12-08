---
name: remote-control-panel-intel
aliases: ["进了远控面板能看到啥", "木马面板里捞设备信息", "RAT后台有上线主机", "远控后台扒受害者数据"]
description: "Use when a RAT panel is reached: mine device telemetry."
tags: [rat, mine]
---

# 远控面板落地后的情报开采（设备农场 telemetry → 凭据/资金）

**定位**：`android-rat-panel-pentest` 管「怎么进面板」；本卡管「**进去之后**怎么把设备农场的 telemetry 变成可行动情报」。适用于任何带设备清单 + 输入记录/剪贴板/短信的远控面板，不绑定具体产品。

## 1. 先把面板的「免费元数据」吃干净

进面板后第一轮不要急着点设备控制，先把这几类接口全拉一遍并落盘：

| 面 | 价值 |
|---|---|
| 设备清单（model/os/appName/publicIP/capabilities/lastSeen/status） | 运营方真实出口 IP、定制马甲名、机型分布、在线窗口 |
| 键盘记录（按 deviceId 分页，`total` 给全量） | 密码、助记词、链地址、转账对象 |
| 短信/通知/剪贴板/通讯录/文件 | 验证码、私钥、内部群、文档 |
| 初始化信息（`isInitialized/adminUsername/webroot/version`） | 管理员名 + 部署路径 + 同源同代码多实例 |

**判据**：`appName` 与 `publicIP` 是画像锚点；`lastSeen` 全 offline ⇒ 控制通道（WS）基本被锁，重心转历史 telemetry。

## 2. 默认口令规律优先于字典

同一套产品多实例部署时，**测试实例常保留默认口令**：`<adminUsername>@123` 是最常见的形态（未鉴权的初始化接口直接吐 `adminUsername`）。先试 3–5 个规律变体；生产实例往往已改强，不要用十万级字典单点烧。

## 3. 键盘记录 → 凭据/资金的四类提取

1. **BIP39 助记词**：以「逐字符增长」重复出现，**取最长那条**（12 词）；正则 `^([a-z]{3,8}\s){11}[a-z]{3,8}$`。
2. **链地址**：Tron `T[A-Za-z0-9]{33}`、EVM `0x[a-f0-9]{40}`；与钱包 app 名（imToken/TokenPocket/Trust/Coin98/OKX）关联。
3. **掩码密码**：`••••6•` 形态 ⇒ 长度 + 末位可见；按 device+时间聚合还原输入顺序，用于撞后台/口令复用的候选生成。
4. **业务线索**：支付 App（MoMo/支付宝/银行）、IM（LINE/WhatsApp/Telegram）里的手机号、账号、转账金额 ⇒ 资金链与人员画像。

## 4. 助记词必须离线验证，别把「私钥」当「资金」

```python
from bip_utils import Bip39SeedGenerator, Bip44, Bip44Coins, Bip44Changes
addr = (Bip44.FromSeed(Bip39SeedGenerator(m).Generate(), Bip44Coins.TRON)
        .Purpose().Coin().Account(0).Change(Bip44Changes.CHAIN_EXT).AddressIndex(0)
        .PublicKey().ToAddress())          # m/44'/195'/0'/0/0
```

- 与日志里出现过的地址比对 ⇒ 证明助记词归属该设备使用者。
- 余额：Tronscan `apilist.tronscanapi.com/api/account?address=`；TronGrid `/v1/accounts/<addr>` + `wallet/triggerconstantcontract` 的 `balanceOf(address)` 查 USDT。
- ⚠️ Tronscan `balance` 单位 **sun（1e6）**：5000016 = 5 TRX。
- ⚠️ **灰尘钱包是常态**：测试用助记词的地址往往只有个位数 TRX + 地址投毒灰尘（`risk:true` 的 1–8 sun 转账）。报告写「已获取助记词/私钥，对应地址余额 X」，**不写「控制资金」**。真金库通常在交易所账户或其他地址。

## 5. 长尾监控（设备离线也能等）

面板不关，人就还会用手机。挂 `scripts/rat_keyboard_watch.py`：状态文件存每面板 `max(id)`，只打印新增行；cron `no_agent=True` 空输出不推送；首次运行静默建基线（否则历史全量会被当成「新按键」刷屏）。

## 6. 死路清单（同族产品通用，别重跑）

- APK 构建接口：先校验 Java/Gradle/项目目录，**环境不满足时上传的文件不落盘** ⇒ 上传 RCE 不成立
- 下载接口：只认服务端固定路径，`filename/name/path` 全忽略 ⇒ 任意文件读不成立
- 设备/日志查询参数：基本参数化（`'`/`OR 1=1`/`SLEEP(3)` 无差异），`?id=` 常被忽略（无 IDOR）
- 找回密码：这类面板通常没有 reset/forgot，只有 `initialize`（且拒绝重入）
- 设备控制（截图/点击/输入/短信/文件）几乎都在 **WS**，HTTP 面拿不到；WS 常按运营方 IP 放行

## 参考
- `references/hi-remote-control-family.md` — Hi远程控制/BLYL8 族实测（端点、字段、样本形态、监控）
- `scripts/rat_keyboard_watch.py` — 键盘记录增量监控（cron no_agent）

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `rat_keyboard_watch.py` | 远控面板键盘记录增量监控（cron no_agent 用）。 |

```bash
cd /root/.hermes/skills/security/remote-control-panel-intel/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
