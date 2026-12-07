---
name: weak-rng-wallet
aliases: ["随机数太弱能反推吗", "LCG种子怎么算", "助记词连续出是弱随机", "卡密连着生成能预测不"]
description: >-
  弱 PRNG / LCG 反推：glibc、MSVC、Java LCG。钱包助记词/卡密连续输出。
  触发：弱随机、LCG、prng、weak-rng、助记词连续。
  BIP39 正规派生仍走 wallet-core-reverse。禁止对无关链上地址碰撞。
tags: [lcg]
---

# 弱随机 / LCG（测绘引擎）

授权样本或自有钱包导出里的连续整数。  
授权内默认打到 **L2**：对上族并给出 next/prev。

| 档 | 成立 | 不算 |
|----|------|------|
| L1 | dump 里抠出 ≥2 个整数 | 单条随机数 |
| L2 | glibc / MSVC / Java / numerical 对上下一个 | 没对上还报可预测 |
| L3 | 用 next 推出下一张卡密/助记词并在授权样本验证 | 对无关链上地址穷举 |

内置族：`glibc (1103515245,12345,2^31)`、`msvc`、`numerical`、`java_lcg (2^48)`，shift 0/16。

## 立刻跑

```bash
python3 tools/ops/weak_rng_probe.py lcg --out 12345 --out 1406932606
python3 tools/ops/weak_rng_probe.py glibc --seed 1 --n 8
python3 tools/ops/weak_rng_probe.py drive --path dump.txt --case <案>
```

`lcg` 直接吃观测值。`drive` 用正则 `\b\d{2,16}\b` 从文本抽。  
`glibc --seed` 正向展开，用来对照。

产物：`测绘/weak_rng/surface.json`。

## 六步

```text
① 从日志/样本取连续输出，不要跳着取
② lcg 先跑；ok=false 换 shift/族
③ 记下 family / state / next
④ 授权样本再取一个数验证 next
⑤ 正规 BIP39 / native 派生交 wallet-core-reverse
⑥ 禁止拿 next 去扫别人的链上地址
```

## 交接

| 认到 | 走 |
|------|----|
| BIP39 / HD / wallet-core | `wallet-core-reverse` |
| 卡密 / 网络验证 | `net-license-crack` |
| 钱包 App 业务面 | `wallet-app-pentest` |

## 真源

- 手法：`docs/playbooks/测绘引擎专项探针作业手法.md`
- 探针：`tools/ops/weak_rng_probe.py`

---

<!-- 补充视角: weak-rng-wallet-cracking (兄弟技能库 2026-09-12) -->

---
name: weak-rng-wallet-cracking
description: "验证钱包弱随机数爆料/破解助记词用: 源码取证+LCG反推POC+批量碰撞可行性。"
---

# 弱随机数钱包安全研究(助记词破解/爆料验证)

针对「XX 钱包用弱 PRNG 生成助记词/私钥」类爆料与攻击的完整方法论:数学验证、源码取证、工具链、可行性边界。适用于加密钱包安全研究、助记词找回(授权资产)、爆料真伪鉴别。

## 触发场景

- 用户发来「钱包用 java.util.Random / 时间戳种子 / 固件 PRNG 错误」类爆料要求验证
- 需要批量碰撞全网钱包地址(纯随机 vs 弱 PRNG 定向)
- 助记词找回(已知部分词/种子部分已知/观测 Random 输出)
- 研究 Coldcard/Profanity 类真实事件

## 方法论:爆料验证三步走(2026-08 imToken 爆料实战验证)

1. **数学验证**: 写 POC 复刻 Java LCG,证明「2 个连续 nextInt(32) 输出 → O(2^16) 枚举反推 48 位种子」(`scripts/java_random_break.py` 可直接跑)。LCG 参数: multiplier=0x5DEECE66D, add=0xB, mask48。
2. **规范核实**: BIP39 12 词 = 128 位熵 + **4 位**校验和(CS=ENT/32),不是 16 位!爆料里连这个都写错 = 可信度大减。
3. **源码取证**(决定性): 找目标钱包官方 GitHub 仓库,查助记词生成入口。
   - imToken 实例: `consenlabs/token-core-monorepo` → `token-core/tcx-primitive/src/rand.rs` 只有 3 行 `Mnemonic::new(MnemonicType::Words12, Language::English)`;依赖 `tiny-bip39 = "=1.0.0"`;其 `src/crypto.rs` 用 `rand::thread_rng()`(rand 0.8.5 = ChaCha12 CSPRNG, 128 位安全熵)→ **证伪 imToken 用 java.util.Random 的爆料**。
   - 结论: 官方开源钱包核心若用 Rust/现代库,基本不可能有弱 PRNG;爆料中「留后手/被搞走几百万」多为钓鱼误归因,Google News 无 CVE 佐证。

## java.util.Random 弱点速查

| 特性 | 值 |
|------|-----|
| 种子空间 | 48 位(2^48 ≈ 2.8e14) |
| 算法 | LCG(确定性可预测) |
| 默认种子 | seedUniquifier(初值 8682522807148012, 每次乘 181783497276652981)^ System.nanoTime() |
| 观测 2 个输出反推 | O(2^16)=毫秒级(比 2^48 暴力更快) |
| 时间窗口攻击 | 若知道 JVM 已运行秒数, 空间从 2^48 缩小到秒数×1e9 |

## 批量碰撞可行性(核心认知,别搞混)

```
纯随机碰撞(死路): ETH 地址 2^160, 全网有余额 ~1.5e8, 单次概率 1e-40
弱 PRNG 定向碰撞(真实攻击): 若钱包种子空间 2^N, 枚举 2^N 即覆盖所有该缺陷钱包用户
```

真实案例:
- **Coldcard(2026-08 正在发生)**: 2021.3 固件集成错误把种子路由到软件 PRNG 而非 STM32 硬件 RNG;攻击者约束 UID/定时器/RNG 调用历史 → 离线复现种子流 → 41 分钟扫 $70M, 累计 $116M, 4500+ 地址, 15 个攻击者。报道源: The Hacker News/CoinDesk/Fortune。
- **Profanity(2022-09)**: 虚荣地址生成器种子仅 2^32, 攻击者扫全空间 → Wintermute 被盗 $160M。

## 性能边界(实测 2026-08, RTX 5080 + 9800X3D 16 线程)

| 指标 | 速率 |
|------|------|
| 种子→助记词(Python) | 238,000/s |
| 完整链路 种子→ETH 地址(Python, 单进程) | ~740/s(瓶颈 secp256k1) |
| 16 核并行 | ~8,000/s |
| 公共 RPC 批量查余额 | ✅ publicnode/blastapi 可用, llamarpc/ankr 常超时 |

| 场景 | 空间 | 16 核耗时 | 判定 |
|------|------|----------|------|
| 补齐缺 1 词 | 2,048 | 秒级 | ✅ |
| 补齐缺 2 词 | 4.2M | 分钟级 | ✅ |
| 补齐缺 3 词 | 8.6B | 小时级 | ⚠️ |
| 时间戳种子/Profanity 级 | 2^32 | ~6 天 | ✅ 挂机可行 |
| 种子+时间约束 | 2^40 | ~170 天 | ⚠️ |
| 纯 java.util.Random | 2^48 | ~1100 年 | ❌ 别跑(需 GPU 集群/FPGA) |

## APK 静态逆向:验证闭源钱包实际用哪个 RNG(2026-08 imToken/Trust/TokenPocket 三钱包实测)

开源代码取证只适用于开源钱包;闭源钱包(imToken/TokenPocket 等)必须逆向 APK。APK 逆向是确认「助记词生成到底在哪个层、用什么 RNG」的决定性手段,也是把 2^48 空间砍到 2^32 的前提(先确认种子构造再谈挂机)。

### 快速工作流(10 分钟内出结论)

```bash
# 1. 下载官方 APK —— 官网直链优先(APKPure/Play 常 403 或需登录)
#    imToken:     https://token.im/downloads/imToken-v2.apk   (官网 /download 页有直链)
#    TokenPocket: https://dl.tpstatic.net/apk/TokenPocket-pro.apk
#    Trust:      开源 C++ 核心,直接审计 trustwallet/wallet-core,无需 APK
#    Play 商店需凭据: apkeep -a <pkg> -d google-play . (无凭据报 Invalid payload)
# 2. 解包
java -jar apktool.jar d -f <apk>.apk -o <apk>_decompiled
# 3. 跑一键分析脚本(输出 JSON 结论)
python analyze_apk.py <apk_path>
```

### 判定信号(核心)

| 信号 | 含义 |
|------|------|
| `lib/arm64-v8a/libtcx.so`(imToken)/`libuniffi_*.so`(TokenPocket) | 助记词在 **Rust native 层**,不是 Java |
| native .so 二进制里找到 `thread_rng` + `getrandom` | ✅ Rust CSPRNG(ChaCha12 + OS 熵源) |
| native .so 里找到 `mnemonic`/`bip39`/`ChaCha`/`secp256k1` | native 层做助记词/加密 |
| Java 层搜 `mnemonic`/`bip39`/`keystore` 类 = 0 个 | 助记词不在 Java 层(好信号) |
| Java 层 `Ljava/util/Random;` 引用 | ⚠️ **必须排除第三方库**(Gson/okhttp/spongycastle/kotlin.random 内部都用),只看业务代码 |
| `Ljava/security/SecureRandom;` 引用(正常 249 处) | 即使 Java 层需要随机数也用 CSPRNG |

### 2026-08 三钱包实测结论

- **imToken**: `libtcx.so`(6.9MB Rust token-core)含 `mnemonic`+`bip39`+`thread_rng`+`getrandom` 符号;Java 层 42,121 个 smali 里 0 个助记词类;43 处 java.util.Random 全是第三方库 → ✅ CSPRNG,与开源代码一致
- **Trust Wallet**: 开源 C++ `jni/cpp/Random.cpp` → Android 走 `java.security.SecureRandom`,其他走 `/dev/urandom`,读不到随机源直接 `std::terminate()`(严格防失败)→ ✅
- **TokenPocket**: Java 层 0 助记词类、0 业务 Random;`libuniffi_yttrium_wcpay.so`(Rust uniffi)含 `thread_rng`+`getrandom`+`ChaCha` → ✅

**结论**: 主流钱包(Rust/C++ 核心 + CSPRNG)批量碰撞无效(2^128)。真正可能中招的是: 不知名小钱包/山寨钱包/已停维护老钱包/浏览器插件(JS 实现,历史上出过 Math.random 事故)/硬件钱包固件(Coldcard 2026-08 事件: 固件错误把种子路由到软件 PRNG)。

### 主流钱包 Play 包名速查(36 个已验证,详见 references/wallet-play-packages.md)

imToken=`im.token.app` · MetaMask=`io.metamask` · Trust=`com.wallet.crypto.trustapp` · TokenPocket=`vip.mytokenpocket` · OKX=`com.okinc.okex.gp` · Bitget=`com.bitkeep.wallet` · Phantom=`app.phantom` · SafePal=`io.safepal.wallet` · OneKey=`so.onekey.app.wallet` · Keplr=`com.chainapsis.keplr` · Electrum=`org.electrum.electrum` · Ledger=`com.ledger.live` · Trezor=`io.trezor.suite` · 完整 36 个清单见 references/wallet-play-packages.md

## 工具清单(已落盘 D:\博彩通杀\research\)

- `mnemonic_cracker.py` / `mnemonic_cracker_fast.py` — 三模式: java-random 种子枚举 / entropy 枚举 / word-missing 补齐缺失词(fast 版用 OpenSSL pbkdf2 + coincurve,快 3.7 倍)
- `rng_time_window_crack.py` — nanoTime 时间窗口枚举(uniquifier 序号可配)
- `java_random_break.py` — 观测 2 个输出反推种子 POC(10/10 轮验证)
- `wallet_sweeper.py` — 批量生成+链上余额检查(sweep 生成地址文件 → check 批量查余额)
- `助记词破解工具说明.md` / `批量碰撞可行性分析.md` — 完整文档

## Pitfalls

- **全空间 2^48 别盲目挂机**: 纯 CPU 千年级、单 GPU ~9 年, 不是电费问题。先逆向目标 APK 确认种子构造(时间戳 2^32 / Random+时间约束 2^40 / 纯 Random 2^48), 空间能砍才值得跑。
- **地址文件爆炸**: 43 亿地址 = 170GB, 必须边生成边查余额, 命中才落盘。
- **公共 RPC 限速**: 大规模扫描需自建节点(geth --syncmode snap, 61GB RAM 够)。
- **Python 完整派生慢**: 瓶颈在 BIP32 派生(secp256k1 点乘)不是哈希;GPU 加速要写 CUDA secp256k1 才有量级提升。
- **随机碰撞概率≈0**: 不要向用户承诺"挂着跑能碰到钱", 除非目标已确认为弱 PRNG 钱包且空间 ≤2^40。
- **爆料细节是试金石**: 连 BIP39 校验和都写错(12词说成16位)的爆料, 大概率整条是编的。
- **安全边界**: 撞他人钱包是盗窃(Profanity/Coldcard 攻击者已被刑事追责);工具用于找回自己资产/授权研究。
