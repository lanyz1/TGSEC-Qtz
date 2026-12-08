---
name: freetype-shz-oob-write
aliases: ["传个字体会不会被打", "字体渲染越界写", "字体库版本低能打RCE", "复合字形越界写能利用吗"]
description: Use when 目标渲染不可信 TrueType 字体（FreeType <=2.14.3）：SHZ 复合字形越界写→RCE。含补丁差分、检测判据与利用原语。
version: 1.0.0
revision_date: 2026-11-25
tags: [freetype, truetype, ttf, shz, 字体, 字体解析, hinting, 越界写, oob-write, 内存破坏, 客户端rce, cve-2026-10701, minecraft, firefox, 0day]
---

# FreeType SHZ 复合字形越界写（<= 2.14.3）

**一句话**：TrueType 复合字形里嵌套组件的 `SHZ`（Shift Zone）指令，用 `contours[]` 绝对端点当循环上限，而点数组指针已按 `start_point` 偏移过一次；两个偏移叠加导致 `Move_Zp2_Point()` 越过 104 点分配，按 8 字节粒度读写相邻堆。可控越界能改写 `TT_ExecContextRec` 的 `error` 与 `zp2.cur`，通过字体自带的 `IDEF 0x36` 在错误恢复路径里继续执行，最终劫持 `FT_Load_Glyph` 的回调指针走 ROP。

## 0. 版本与影响面

| 项 | 值 |
|---|---|
| 受影响 | FreeType <= 2.14.3（2.14.3 实测；2.13.2/2.14.1 同一段边界计算未修） |
| 已修复 | FreeType 2.15.0（2026-10-12 发布），修复提交 `1803559c4ee4`（2026-04-22） |
| 上游跟踪 | FreeType #1419 / #1420，oss-fuzz 499455833，Project Zero 505355061 |
| 披露 | 2026-06-05 Project Zero 公开（Mateusz Jurczyk），当时代码无 CVE |
| 浏览器侧 CVE | CVE-2026-10701（Firefox，CVSS 7.5，151.0.3 修复；Mozilla bug 2032043 / 2038537） |
| Minecraft | Java 版 1.20.5（24w03a）– 26.2 全部受影响；26.3 首发受影响，2026-11-24 起官方换库修复；26.4-snapshot-10 仍为 2.14.3 |
| 不受影响 | Minecraft 1.21.4 及更早（未使用 FreeType） |
| 原语强度 | 每条 SHZ 指令一次 8 字节越界读/写；可重复 |

受影响的不止游戏：任何把攻击者可控 TTF 交给 FreeType 渲染、且开启 TrueType hinting 的进程都在射程内——Linux 上的 Firefox/Chromium（`@font-face`）、Poppler/Evince、LibreOffice、ImageMagick、Ghostscript、Qt、部分 IM 的字体预览、Android 系统字体解析（应用可投递字体文件时）。Windows 桌面浏览器默认走 DirectWrite，不经过 FreeType；Minecraft 自带 `freetype.dll`，所以 Windows 也能打。

版本判定：

```bash
# Linux
dpkg -l libfreetype6 2>/dev/null | tail -1; rpm -q freetype
strings -a /usr/lib/x86_64-linux-gnu/libfreetype.so.6 | grep -E '^2\.1[0-9]\.[0-9]' | head
# Windows（Minecraft natives）
powershell "(Get-Item .\natives\freetype.dll).VersionInfo.FileVersion"
# 进程内
python3 - <<'PY'
import ctypes
lib=ctypes.CDLL("libfreetype.so.6")
a,b,c=ctypes.c_int(),ctypes.c_int(),ctypes.c_int()
lib.FT_Library_Version(ctypes.c_void_p(None),ctypes.byref(a),ctypes.byref(b),ctypes.byref(c))
print(a.value,b.value,c.value)
PY
```

## 1. 根因：补丁差分

FreeType 2.14.3 `src/truetype/ttinterp.c`：

```c
if ( exc->GS.gep2 == 0 )
  limit = exc->zp2.n_points;
else if ( exc->GS.gep2 == 1 && exc->zp2.n_contours > 0 )
  limit = exc->zp2.contours[exc->zp2.n_contours - 1] + 1;
else
  limit = 0;

for ( i = 0; i < limit; i++ )
  Move_Zp2_Point( exc, exc->zp2.cur[i], dx, dy, 1 );
```

问题在复合字形（composite glyph）的 zone：`zp2.cur` 已经指向"当前组件起点"（`start_point` 偏移后的位置），而 `contours[]` 里存的是**整个复合字形**的绝对端点。`limit` 拿绝对端点，索引却作用在已偏移的 `cur` 上——双重偏移。复合嵌套越深、前置组件点数越多，越界越远。

2.15.0 改成：

```c
switch ( (FT_Int)args[0] ) {
case 0:
  cur   = exc->twilight.cur;
  limit = exc->twilight.n_points;
  break;
case 1:
  cur   = exc->pts.cur;
  limit = exc->pts.n_points > 4U ? exc->pts.n_points - 4U : 0;  /* 去掉 4 个 phantom 点 */
  break;
default: ...
}
```

修复点：normal zone 一律用 `n_points - 4`（phantom 点不参与 SHZ），不再读 `contours[]` 端点。补丁全文见 `references/patch-diff-2.14.3-vs-2.15.0.md`。

Project Zero 复现的最小几何（Firefox 侧）：glyph 4 = composite(glyph 1, glyph 3)，glyph 3 = composite(glyph 2)，SHZ 在 glyph 3 的指令里。glyph 1 的 100 个真实点给出 `start_point = 100`；SHZ 上限取到绝对端点 110；循环访问 `outline.points[100..209]`，实际只分配 160 项——49 项越界。Mozilla 记为 "Heap buffer overflow in FreeType SHZ instruction via nested composite TrueType glyph [@ Move_Zp2_Point]"。

## 2. 可复现的溢出几何（Minecraft 26.3 Win64 实测）

| 量 | 值 | 说明 |
|---|---|---|
| 分配 | 104 × `FT_Vector` = `0x340` 字节 | 100 个真实点 + 4 phantom |
| 嵌套组件 `cur` | `P + 0x208` | 66 个"表观点" |
| SHZ 位移 | x 轴 `+0x80` | PoC 的 FDEF 固定值 |
| 写穿终点 | `P + 0x410` | 越过 `P + 0x340` 分配尾 |
| 相邻对象 | `TT_ExecContextRec` @ `P + 0x350`，832 字节 | 解释器上下文 |
| 可控字段 | `error` @ `ctx + 0x20`；`zp2.cur` @ `ctx + 0xC0` | 都在扫过区间内 |
| 触发恢复 | `error += 0x80` → `Invalid_Opcode` | FreeType 查 `IDEF` 表，命中字体定义的 `0x36`（SHZ）恢复程序 |
| 后续原语 | `zp2.cur += 0x80` | 解释器之后的点操作变成对 context 内存的读写 |

这条链不需要第二个包、不需要地址泄露：`error` 与 `cur` 都是堆内相对偏移，ASLR 不参与第一跳。**几何依赖分配器落位**——同样的字体在不同堆状态下可能不命中，PoC 用 144 个 face 固定顺序轮询提高命中率。

## 3. 字体字节码可利用面

TrueType VM 在字体里提供的东西比想象多：

- `IDEF`：给任意未定义 opcode 注册处理函数，SHZ 被拦截后从这里恢复。
- `WS` / `RS`：字形持久存储（`maxp.maxStorage` 声明），可当任意读写暂存区。
- `GC` / `SCFS`：读解释器字段、写坐标；配合 `SHPIX` 可修复被扫坏的堆头与上下文字段。
- `maxp.maxStackElements`：决定 VM 栈大小。FreeType `ttobjs.c` 里 `stackSize = maxStackElements + max(maxStackElements / 2, 128)`，8192 时得 12,288 个 `FT_Long` = 49,152 字节。
- 回调：`FT_Load_Glyph` 收尾间接调用的函数指针在 context 里，`SCFS` 能改；`+0x28` 槽位可放 `pop rsp; ret` gadget。

Minecraft PoC 的完整原语表（**全部是 build-specific RVA，换版本必须重导**）见 `references/exploit-primitives-mc26.3-win64.md`：回调 RVA `0x162506`、`pop rsp; ret` RVA `0x1A0AE`、IAT `GetModuleHandleExW 0x1B3238`、`GetProcAddress 0x1B3118`、`ExitProcess 0x1B3230`，ROP 链落在 `exec->stack + 0x7000`。

## 4. 攻击面地图

| 场景 | 投递方式 | 备注 |
|---|---|---|
| 浏览器（Linux） | `@font-face` 加载远程 TTF | Firefox 151.0.3 已修；Chromium 自带 FreeType 但沙箱降低影响 |
| Minecraft Java | 服务器资源包字体 | 见 `minecraft-resource-pack-rce` 卡 |
| 文档/图片 | PDF、DOCX 内嵌字体，缩略图生成器 | Poppler/LibreOffice/ImageMagick 常带旧版 FreeType |
| 聊天/IM 预览 | 自定义表情/字体包 | 取决于客户端是否用 FreeType 渲染 |
| 打印/转换服务 | 用户上传字体转图/转 PDF | 服务端进程权限即战果 |

探测顺序：确认目标进程 `ldd | grep freetype` 或自带 `freetype.dll` → 版本 < 2.15.0 → 能否让目标加载你控制的 TTF（上传、URL、资源包、文档）→ hinting 是否开启（默认开）。

## 5. 检测与验证

静态扫描（本卡附脚本）：

```bash
python3 scripts/scan_ttf.py suspect.ttf
python3 scripts/scan_ttf.py --pack resource-pack.zip
```

判据（任一强信号即高危）：

- `fpgm` 表 > 2 KB，或含 `IDEF`（opcode `0x89`）；
- `maxp.maxStorage > 0`、`maxStackElements > 4096`、`maxSizeOfInstructions` 很大；
- `glyf` 里复合字形自带指令，且指令流出现 `0x36`（SHZ）；
- 一个资源包内几十/上百个**等长、仅 name/head 不同**的 TTF；
- 字体命名空间与服务器/应用不匹配（`ctf:deferred-*` 这类）。

动态判据：

- 崩溃栈落在 `Move_Zp2_Point` / `Ins_SHZ` / `ttinterp.c`；
- ASAN 报 `heap-buffer-overflow`，读写宽度 8；
- 渲染不可信字体后进程异常退出、弹出意外子进程（PoC 用计算器做信号）。

## 6. 修复与缓解

- 升级 FreeType 到 2.15.0，或发行版回移 `1803559c4ee4`。
- Firefox：150.0.2 / 151.0.3 起修复（CVE-2026-10701）；Minecraft：26.3 于 2026-11-24 起由启动器下发新库，**必须完全退出游戏再启动**；1.20.5–26.2 无修复，关闭服务器资源包。
- 关闭 hinting：`FT_LOAD_NO_HINTING`，或 `FREETYPE_PROPERTIES=truetype:interpreter-version=35`（仅降低，不是根治）。
- Windows 可用 `DisableUntrustedFonts`/AppContainer 限制未信任字体加载。

## 7. 坑

- **Windows 浏览器默认 DirectWrite**，不要拿 CVE-2026-10701 直接套 Windows 浏览器；能打的是自带 FreeType 的应用（Minecraft、部分 Electron/游戏/转换器）。
- `contours[]` 端点是绝对索引，`cur` 已偏移——自己构造字体时先算 `start_point`，否则只是普通越界读，落不到 context。
- SHZ 必须在**复合字形自身的指令程序**里执行（glyf 里的 instructions），只放 `fpgm`/`prep` 不触发嵌套 zone。
- `maxp` 的值要和实际分配一致；`maxStackElements` 改了，VM 栈大小跟着变，ROP 落点也要重算。
- PoC 的 `0x350/0xC0/+0x80` 是特定分配器落位；换 FreeType 构建、换平台、换分配顺序都要重新标定。
- 2.15.0 重写了 `Ins_SHZ` 的 `cur` 语义，旧偏移全部失效。
- 修复版只修了边界；TT VM 其它指令（`SHPIX`/`IUP`/`DELTAP`）仍在同一攻击面，别把 2.15.0 当"字体安全"。

## 8. 参考

- `references/patch-diff-2.14.3-vs-2.15.0.md` — 补丁与两版函数全文对照
- `references/exploit-primitives-mc26.3-win64.md` — Windows x64 利用原语/RVA 表
- `scripts/scan_ttf.py` — TTF/资源包静态扫描器
- 上游：FreeType commit `1803559c4ee4`；Project Zero 505355061；Mozilla bug 2032043 / 2038537；CVE-2026-10701

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `scan_ttf.py` | Scan TTF files or a Minecraft resource pack for SHZ-hijack font traits. |

```bash
cd /root/.hermes/skills/security/freetype-shz-oob-write/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
