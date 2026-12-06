---
name: android-kernel-hook-and-detection-bypass
aliases: ["App检测到frida了", "root检测怎么绕", "内核态插桩怎么搞", "Zygisk模块藏frida", "壳检测过不去"]
description: Use when 安卓端要绕过 Frida/root/壳检测：内核态插桩(KernelPatch+Gum)、Zygisk 最小干预、frida 魔改。
---

# Android 内核态 Hook 与检测对抗（2026-10 族）

用户态 Frida 已经被打穿（端口扫描、`/proc/<pid>/maps` 找 gum、`TracerPid`、线程名、`frida-server` 特征）。2026 年这批仓库给的是**三条绕过路线**，按侵入深度排序。

## 0. 路线选型

| 路线 | 侵入 | 能过什么 | 代价 |
|---|---|---|---|
| **内核态插桩**（KernelPatch KPM + Gum/Lua） | 需 root + 内核模块 | Frida 端口/maps/ptrace/TracerPid 全消 | 设备/内核强绑定，偏移要自己修 |
| **Zygisk 最小干预**（劫持单个 JNI 函数） | 需 Magisk/KernelSU + Zygisk | 特定壳的特定检测点 | 只解决一个维度，壳更新要跟 |
| **frida-server 魔改**（fridare） | 只需替换 server | 端口/名称/协议面/符号特征 | 明确「不是免杀」，内存特征仍在 |

选型口诀：**能改一个函数就不上内核模块；能换 server 就不改壳**。

## 1. 内核态插桩（La0D3ng0/android-kernel-hook）

链路：`Manager App（白名单/模块开关）→ KernelPatch KPM（管目标进程、页表、生命周期）→ Daemon（在目标进程内加载 .ghm / Gum / Lua / ART Hook）→ 模块按包名启用能力`。

模块只写一个入口：
```cpp
#include "rtgum/ghost_api.h"
extern "C" __attribute__((visibility("default")))
void ghostEntry(GhostApi *api) {
    if (api && api->log) api->log("hello from module");
}
```

能力矩阵（都是模块级，不是全局）：
- Native Hook：Gum Interceptor、replace/revert、Stalker、Lua 绑定
- ART Hook：独立 mako 后端、反射方法定位、**ART Shadow Data Page**
- Shadow Page：代码页/数据页双视图、增量 patch、fork 生命周期
- Trace/DBI：CPU 单步、ring buffer、ARM64 指令重定位、多 Trace 上下文
- 内存与符号：内核跨进程读写、VMA dump、ELF 符号缓存、地址反查
- 扩展：DEX 内存加载、Binder/Linker 拦截、JNI 生命周期 Trace

**验证指标（这三条同时成立才算藏住）**：
1. `TracerPid` 保持 `0`（没有 ptrace 附着）
2. 目标进程 `maps`/`smaps` 里没有 Gum/Lua 的匿名可执行映射
3. 没有监听端口（`frida-server` 默认 27042 那套不存在）

**作者自己划的边界（别当成万能）**：这只减少「常见用户态 Frida 暴露面」；内存特征、代码完整性校验、异常时序、PAC/BTI、KernelPatch/root 状态、厂商私有检测，仍需逐设备逐 App 验证。

环境：Pixel 8（`shiba`）/ Android 16 / API 36 / KernelPatch 0.13.9（Stage 0 兼容 0.12.2）；非 Pixel 设备容易崩——作者明说小米设备「非常容易崩」，EPAN 不支持的机型要在 KPM 里做指令模拟，复杂度陡增。

## 2. Zygisk 最小干预（SecNeo 壳案例）

目标：某运营商 App 双开检测。壳在 JNI 动态注册阶段注册 `com.secneo.apkwrapper.H.gha`，被调用时返回风险标记。

**做法（零线程、零 Java 类加载、零 ART 结构依赖）**：
1. Zygisk `postAppSpecialize` 阶段，`mprotect` 放开 `JNIEnv` 函数表所在页写权限
2. 把表里的 `RegisterNatives` 换成自己的实现
3. 壳注册时检查方法名 == `gha` → 保存原始 `fnPtr`，替换成 `my_gha`
4. `my_gha` 只在 `key == "appmo"` 时返回 `0`，其余 key 原样转发原始实现

```c
// 关键：只改一个 key，副作用最小
static jint my_gha(JNIEnv *env, jobject thiz, jstring key) {
    const char *k = (*env)->GetStringUTFChars(env, key, 0);
    jint r = (strcmp(k, "appmo") == 0) ? 0 : orig_gha(env, thiz, key);
    (*env)->ReleaseStringUTFChars(env, key, k);
    return r;
}
```

**为什么不用 Xposed**：壳扫 `de.robv.android.xposed` 符号，任何 Xposed 类被加载进目标进程，引导页直接退出——根本轮不到多开检测。Zygisk 模块本身不引入这些符号。

**验证**：
```bash
adb logcat -s MCHook
# MCHook: target process matched: com.greenpoint.android.mc10086.activity
# MCHook: RegisterNatives hooked, orig=0x...
# MCHook: intercepted register of H.gha, orig=0x...   ← 这行才是成功
```
**坑**：判断模块生效不能只看「App 没崩」——Zygisk 守护进程启动前 fork 的进程根本没被注入，App 可能因别的原因暂时不崩。必须看日志或比对进程启动时间。壳更新后方法名/签名会变，要重新定位。

## 3. frida-server 魔改（fridare）

改名称、端口、协议面标识、去符号、花指令、静态补丁、Docker 源码重编译。四平台（iOS/Android/Linux/Windows）。
用途：降低**环境检测命中率**，不是免杀。内存里的 Gum 特征、代码完整性、线程行为仍然在。
组合建议：fridare 改 server + 内核态跑 Gum（不上 frida-server）→ 两条路互补。

## 4. root 与设备完整性（现实约束）

| 手段 | 原理 | 成功率/风险 |
|---|---|---|
| Shizuku(uid2000) + GhostLock/FNE | 借 adb 权限起漏洞链拿本次开机 root | 不稳（W1 成功 / W2 多崩），失败可能 panic、坏文件系统 |
| 小米 CN-RKP 绕过（RKP-CN-Bypass） | 运行时把 `ro.boot.hwc` 从 `CN` 改 `GL`，让 keystore2 不跳过 RKP | 不烧 keybox、不写启动分区；只对 rkp_only 机型有效 |
| 厂商 adbd 白名单绕过 | 厂商 adb 授权名单外的包也能装 | 机型特定 |
| 内核 LPE 判定 | 先看内核版本/补丁级/可加载模块，再决定打不打 | 打错直接变砖 |

**Key Attestation 恢复**的边界：RKP-CN-Bypass 解决的是「CN-RKP 跳过逻辑」这一层；TEE 真损坏、keybox 被烧、bootloader 状态异常，这类不解决。作者自己说根因分析来自单台设备，不是普遍承诺。

## 4.5 内核指针泄漏原语：`trace_pipe_raw`（源 `wushidia/PJZ110-CVE`）

shell 域下 `trace` / `kallsyms` 不可读是常态，但 **kmem tracepoint 的 raw 记录仍带真实指针**。

前提：`/sys/kernel/tracing/events/kmem/rss_stat/trigger` 可写（部分机型软开启后可用）。

```bash
echo 1 > /sys/kernel/tracing/events/kmem/rss_stat/trigger
cat /sys/kernel/tracing/per_cpu/cpu0/trace_pipe_raw
```

raw 二进制记录能解出：direct-map 基址、目标进程的 `cred` 与 `task_struct` 地址、page alloc/free 事件 id。拿到这些就能做 UAF 利用的堆风水 —— PJZ110（一加 13，内核 6.6.118）就是靠它打 POSIX CPU timer UAF 提权：非 leader 线程大量建 CPU timer → `execve()` 失败留下陈旧 `rb_node` → `cleanup_timerqueue()` 二次操作。

**判定口诀**：`trigger` 可写 + `trace_pipe_raw` 可读 = 有指针。任何 Android 内核目标先试这条，比硬猜 KASLR 便宜得多。

## 5. 检测维度对照（改一处只解决一处）

| 检测维度 | 用户态 Frida | 内核态 Gum | Zygisk 单点劫持 | fridare |
|---|---|---|---|---|
| 27042 端口 | 命中 | 无 | 无 | 改名/换端口 |
| maps 里的 gum/linjector | 命中 | 无（作者实测） | 无 | 仍有 |
| `TracerPid != 0` | 命中 | 0 | 0 | 0 |
| Xposed 类符号 | — | 无 | 无 | — |
| root 检测（su/ksu 路径） | — | 仍在 | 仍在（Magisk/KSU） | — |
| 代码完整性/内存扫描 | — | 仍可能 | 仍可能 | 仍可能 |

## 6. 一句话链

`先判检测维度 → 单点问题用 Zygisk 劫持 RegisterNatives（只改一个 key）→ 全维度隐身才上 KernelPatch + 模块 → 验证 TracerPid/maps/端口三条同时干净 → 再谈过 Play Integrity`

---
来源：La0D3ng0/android-kernel-hook、liu269569205/ChinaMobile-DualApp-Bypass、suifei/fridare、SYSTEM-WinLogon/shizuku-temp-root、DGGK2333/RKP-CN-Bypass、GetSongWu/SignCallBack（2026-10 频道）。
