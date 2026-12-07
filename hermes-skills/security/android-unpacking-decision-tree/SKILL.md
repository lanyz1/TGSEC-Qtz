---
name: android-unpacking-decision-tree
aliases: ["apk加壳了怎么脱", "先看是什么壳再脱", "内存dump出来是dex", "脱壳脚本跑不起来", "frida回填class试过没"]
description: Use when 安卓脱壳：先分诊(壳型/SO/Application)→root mem dump(不注入)→Frida 回填→产物验证树。
---

# 安卓脱壳决策树（MobileRE-Skill 蒸馏）

库内 `re-mobile-pack` 是速查版（119 行），本卡是**实战决策树**：先花 5 分钟分诊，再按成本递增选工具，别一上来跑 Frida。

## 0. 决策树（默认路径）

```
Step 0 分诊
├─ 无壳（明文 DEX + 方法体完整 + 无壳特征）→ unzip 提取 DEX，到此为止
└─ 有壳
   Step 1 root 内存 dump（只读 /proc/<pid>/mem，不注入、不 ptrace，对 Frida 检测隐身）
   ├─ 拿到完整方法体 → 结束
   └─ 方法体空/抽取壳未回填
      Step 2 Frida 回填（loadClass 触发 + dump）
      ├─ 拿到 → 结束
      └─ native 占比高 → Dex2C/VMP，转 native 分析（脱壳无效）
```

## 1. 分诊：壳识别

SO 文件名（最常见，先看 `lib/arm64-v8a/`）：

| SO | 厂商 |
|---|---|
| `libjiagu.so` / `libjgdtc.so` | 360 加固 |
| `libshell*.so` / `libtup.so` | 腾讯乐固 |
| `libDexHelper.so` | 梆梆 |
| `libexec.so` / `libexecmain.so` | 爱加密 |
| `libnaga.so` | 娜迦 |
| `libnesec.so` / `libsec2023.so` | 网易易盾 |

Application 类：`com.stub.StubApp`（360）、`com.tencent.StubShell.TxAppEntry`（乐固）等。
辅助：DEX `class_defs` 方法体统计（coded / native / return-void），return-void 占比高 = 抽取。

**三代壳决定策略**：
1. **一代（整体加密）**：整 dex 加密运行时整体解密 → 内存里有完整明文，搜 `dex\n` magic 即可
2. **二代（指令抽取）**：方法体被抽走按需回填 → 必须 `loadClass` 触发回填
3. **三代（VMP/Dex2C）**：方法体在 DEX 层永久丢失 → 脱壳无意义，转 native 分析

## 2. Step 1：root 内存 dump（不注入）

工具：`panda-dex-dumper` / `mem-dex-dumper`（后者带源码可改）。
原理：只读 `/proc/<pid>/mem`，**不注入、不 ptrace**，Frida 检测看不到。

```bash
# mem-dex-dumper 编译（NDK r21+）
aarch64-linux-android29-clang -O2 -static -o mem-dex-dumper mem-dex-dumper.c
llvm-strip mem-dex-dumper
```

扫描流程（理解它才能修）：
1. 解析 `/proc/<pid>/maps`
2. 按 **1 MiB 分块**读，**7 字节重叠**（防 `dex\n` magic 跨块）
3. 扫 `dex\n` + 3 位版本 + NUL
4. 校验 header：`header_size==0x70`、`endian_tag` 合法、`file_size` 在 0x70~1 GiB、string/class 表落在文件内
5. 去重 → 按 `file_size` dump

`panda` 用 SIGSTOP 冻结快照；`mem` 用 `-b mem` / `-b vmreadv` 双后端交叉校验。
**读到一半失败保留部分数据**（日志 `dumped < file_size`），别扔。

### 门禁自检（关键判据）

读不到目标 `/proc/<pid>/maps` 时，**先拿另一个 App 对照**：
- 只有目标读不到 → 怀疑目标 `PR_SET_DUMPABLE=0` → 转 Step 2
- 两个都读不到 → 是环境/权限问题（SELinux、hidepid、Magisk 配置），不是目标防护

`maps` 属主显示 `root:root` 在 Magisk/hidepid 设备上是**全局现象**，不能据此判定目标在防你。

### 地址归属（别 dump 一堆系统 DEX）

命中后回查 `/proc/<pid>/maps`：
- `/data/app/.../base.apk` → 业务 DEX
- `/system/framework/*.jar`、`/apex/*/javalib/*.jar` → 系统噪音，丢掉

### checksum 必修

壳改过内存后 checksum 必然失效，jadx 报 `Bad dex file checksum`：
```bash
python3 tools/dex_rebuilder.py --fix-checksum <dex> -o fixed.dex
```

## 3. Step 2：Frida 回填（升级项）

只在 Step 1 拿不到完整方法体（抽取壳未回填、需 `loadClass` 触发）时用。代价：触发反注入检测、留 Frida 痕迹、慢、可能影响目标。

```bash
python3 tools/unpack.py <包名> [--out 输出目录] [--wait 45]
```
`--wait` = 停滞判定（多少秒无新进度算卡死）；`--timeout N` 才是绝对上限（默认不限）。

连接矩阵：

| 场景 | 参数 |
|---|---|
| USB 直连 frida-server | `--usb` |
| 端口转发（默认） | `--host 127.0.0.1:8888`（自动 adb forward） |
| Gadget / 自定义端口 | `--host 127.0.0.1:<port> --pid <pid>` |
| Gadget 无 root | 自动切外部私有目录；Android 11+ 受限时 `--ext` |
| 多进程（`:remote`） | `--all-pids` |
| 多设备 | `--serial <序列号>` |

内部 8 步（单次 spawn/attach）：
1. `dex_defineclass_dump`：DefineClass 钩子抓动态定义 DEX（最先挂）
2. `codeitem_dump whole`：`loadClass` 全部类（默认全量回填）→ dump，**每 15 批增量落盘**
3. `dex_finder` 补充：stage1 无产物自动开 deepSearch
4. 自动 pull（只拉一个目录，无兜底）
5. `fix-checksum`
6. `dex_dedupe` 去重
7. 方法体标记 + `_unpack_summary.txt`（含 CDEX 提示）
8. 清理设备端产物（`--keep` 保留）

**为什么默认全量回填**：`loadClass` 对一代壳无副作用，对抽取壳必要（触发回填）——不用判断壳类型，无脑全量。

**节奏控制**（壳对异常 loadClass 敏感）：`--batch 50 --delay 800`；仍被杀 = 方法级回填壳，需 FART/AOSP。

## 4. 产物验证决策树

```
jadx 打开 dump（先 fix-checksum）
├─ 能反编译 + 显示业务类 → 成功
├─ 类齐全 + 方法体空 → 抽取壳未回填：检查 loadClass 是否触发 / 是否方法执行粒度壳
├─ 类缺失 / 全是系统类 → 假 DEX 干扰：dex_cache_dump.js 精确 dump（抹 magic/假 DEX）
└─ native 方法占比高 → Dex2C：scan_register_natives.js 定位 + native 分析
```

无 jadx-gui 时用 CLI 转 java 目录后直接读文件：
```bash
java -cp "<JADX_JAR>" jadx.cli.JadxCLI -d ./sources <dump目录>/*.dex
```

## 5. 坑

- **别用 Frida 当第一选择**：注入即暴露；LSPosed/Frida 特征在多数加固里是硬检测。
- **1 MiB 分块 + 7 字节重叠**不能省，否则跨块 magic 漏。
- **header 校验不严会 dump 出一堆垃圾**（`file_size` 越界、表偏移越界）。
- **checksum 不修 jadx 直接打不开**，很多人卡在这以为是脱壳失败。
- **DEX 数量不是越多越好**：系统 framework dex 混进来会让 jadx 卡死，按 maps 归属过滤。
- **三代壳别浪费时间**：native 占比 >30% 且方法体全空，直接转 native 分析。

---
来源：index-login/MobileRE-Skill（2026-10，references/unpacking.md 169 行 + anti-detection/native-analysis/crypto-hook 共 3246 行）。
