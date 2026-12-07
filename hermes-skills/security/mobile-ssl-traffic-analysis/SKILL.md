---
name: mobile-ssl-traffic-analysis
aliases: ["app流量加密看不懂", "flutter的ssl怎么定位", "抓手机加密流量从哪起", "加密流量Flutter"]
description: "Use when 抓 App 加密流量：Flutter SSL 定位 + Frida。"
---

# App 加密流量分析（Flutter/BoringSSL + 通用抓包）

来源 boqiqibo/Sec-Skills。核心是 `flutter-ssl-analysis` 那张——stripped `libflutter.so` 里定位 BoringSSL 的 SSL 函数。

## 一、Flutter SSL 定位（硬骨头）

Flutter 用 BoringSSL 静态编译进 `libflutter.so`，不走系统证书库，普通代理抓不到。要 hook 必须找到 `SSL_write` / `SSL_read` 的地址。

### ⚠️ 最大的坑：ecapture 要的是 ELF 文件偏移，不是 IDA 虚拟地址

**错误做法**：`file_offset = IDA_VA - 0x1000`
这个 0x1000 是假设值，不同版本 libflutter.so 段布局不同，**直接导致 ecapture hook 失败**。

**正解一 — IDA Python API**
```python
import idaapi
ida_va = 0xYOUR_VA
file_offset = idaapi.get_fileregion_offset(ida_va)
print(hex(ida_va), hex(file_offset))
```

**正解二 — 遍历 PT_LOAD 段**（无 IDA 时）
```python
# file_offset = VA - VirtAddr + FileOffset
for seg in idautils.Segments():
    seg_ea  = idc.get_segm_start(seg)
    seg_end = idc.get_segm_end(seg)
    if seg_ea <= va < seg_end:
        # 读 ELF program header 里该段的 p_vaddr / p_offset
        return va - p_vaddr + p_offset
```

### 定位 SSL_write / SSL_read 的手法
1. 拉目标 APK → 解出 `lib/arm64-v8a/libflutter.so`（stripped 也要）
2. IDA 载入，等 auto-analysis 跑完（BoringSSL 符号没了，靠字符串和特征码找）
3. 特征：`SSL_write` 附近有 `SSL_get_error`、`SSL_do_handshake` 的错误字符串；`SSL_read` 附近有 `SSL_ERROR_WANT_READ`
4. 拿到 VA → 按上面两法换成**文件偏移**
5. `ecapture` 喂偏移：`--ssl_write_addr 0x...` / `--ssl_read_addr 0x...`

### Frida 路线（不走 ecapture 时）
用偏移在 `libflutter.so` 基址 + offset 处 `Interceptor.attach`，读 `args[1]`（buf）和 `args[2]`（len），`hexdump` 出来。

## 二、通用加密流量分析
- `analyze-encrypted-web-traffic` — 加密流量识别与解密路径选择
- 思路顺序：先判是不是 TLS pinning（证书替换失败）→ 再判是不是自建协议（BoringSSL/QUIC/私有 socket）→ 再决定 hook 点

## 三、其余可用件
- `enumeraite` — 枚举方法论 + validation
- `vulnerability-rating` — CVSS 3.1 评分细则（`cvss3.1.md` + `SEVERITY_RATING.md`）
- `web-feature-search` — FOFA / Hunter 语法速查
- `dirsearch-command-generator` — 目录扫描命令生成

## 关联
- App 逆向总路由 → `mobile-app-pentest` / `flutter-app-reverse` / `dart-flutter-reverse`
- 反检测（Frida/root/代理检测绕过） → `mobile-guard-bypass-matrix`

## 附件
`references/`：`SKILL.md`(flutter-ssl-analysis 原文) / `skill.md`(web-feature-search) / `analyze-encrypted-web-traffic.md` / `enumeraite.md` / `vulnerability-rating.md` / `adapters.md` / `methodology.md` / `validation.md` / `CVSS3.1.md` / `SEVERITY_RATING.md` / `repo-README.md`
