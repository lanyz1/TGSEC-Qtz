---
name: comfyui-image-decoder-rce
aliases: ["传图能rce吗", "Pillow解码图片越界", "j2k上传打执行", "解码上传图能拿shell"]
description: "Use when ComfyUI/Pillow 解码上传图：J2K 越界写 RCE。"
---

# ComfyUI / Pillow · OpenJPEG `read_sod` 越界写 → RCE

上传一张 `.j2k`，`PIL.Image.open(...).load()` 解码时完成越界写，改写堆上 tuple 的元素，程序做 `repr()` 时走 `tp_repr` → `system()`。
**实测链**：`giaoimgiao/comfyui-openjpeg-rce`（2026-10，Pillow 12.3.0 + vendored openjpeg 2.5.4，aarch64 Linux）。

实战意义：ComfyUI / SD WebUI / 任何"上传图片 → Pillow 处理"的站，**上传口就是 RCE 口**，不需要用户点开、不需要任何配置。

## 0. 三个前提，先查再打（缺一即放弃，别浪费 payload）

```bash
# ① Pillow 版本 + vendored openjpeg
python3 -c "import PIL; print('Pillow', PIL.__version__)"
python3 -c "from PIL import features; print(features.version('jpg_2000'))"   # 2.5.4

# ② 解释器必须非 PIE —— 整条链的地基（要拿 system@plt 的固定地址）
readelf -h $(readlink -f $(which python3)) | grep Type     # 要 EXEC，不能 DYN
```

**非 PIE 在哪出现**：Ubuntu/Debian 官方 `python3.x-nopie` 包（显式非 PIE）、部分容器基础镜像、自编译未开 `-fPIE`、Android/Termux 的 python、不少 IoT/边缘设备的系统 python。**发行版默认 `python3` 基本都是 PIE → 打不动**，这是本链唯一的硬门槛。

黑盒侧怎么判 PIE：拿到任意命令执行/文件读（哪怕 LFI 读 `/proc/self/maps`）看 `python3` 的映射基址是否随机；或看镜像标签是不是 `-nopie`。没有这条就别往上传口灌 11MB 图片。

## 1. 根因：按 A 表分配，按 B 表索引

JPEG2000 码流两张表打架：

```c
/* openjpeg j2k.c · opj_j2k_read_sod() 等价逻辑 */
tp_index = opj_calloc(nb_tlm_entries, sizeof(opj_tp_index_t));  /* ① 按 TLM 条目数分配：23 × 24 = 552 B */
tp_index[i] = ...;   /* ② i 来自 SOT 的 TPsot，可到 25 —— 超过 23 就写出数组尾 */
```

TLM 只声明 23 条、SOT 给 25/26/27，就写到**固定偏移 +0x230 处**的 3 个条目 = 6 个 8 字节。固定偏移、值可控（值 = 文件内偏移，所以图片要够大让地址"可表达"，实测 11–14MB）。

## 2. 利用链五步

```
① Groom  把 0x230 尺寸档的空闲块排空，再成对分配 [gap][tuple]，让数组必然落在 gap 上，邻居是我们的 tuple
② 图片带参  .j2k 里编好越界写出去的 3 个值 = 3 个目标地址
③ 越界落地 6 槽
④ 假对象 + 假 PyTypeObject（都在自己缓冲区里）
⑤ 触发 repr(元组[2]) → PyObject_Repr → Py_TYPE(obj)->tp_repr(obj) → system("id")
```

**6 槽实测映射**（相对 victim 用户指针）：

| 槽 | 写入值 | 作用 |
|---|---|---|
| `victim-0x10` | `A-2` | chunk 头 size 字段 |
| `victim-0x08` | `A` | prev_size |
| `victim+0x08` | `A+12` | **ob_type**（类型指针）★ |
| `victim+0x10` | `B+4` | ob_size |
| `victim+0x20` | `B+16` | 元素1（不用） |
| `victim+0x28` | `C+4` | **元素2 = 我们的缓冲区地址** ★ |

假对象布局：`+0x00` = `"id\0"`（后续被当命令串）、`+0x08` = 指向缓冲区内的假 `PyTypeObject`；假类型 `+0x58` = `system@plt`（`tp_repr` 槽）。

**为什么选 repr**：任何"对象转字符串"都走 `tp_repr` —— 日志打印、`str()`、f-string、错误回显、JSON 序列化前转换。服务端极易自然命中，不用等交互。

## 3. 三个必踩的坑（按顺序排掉，否则 100% 不命中）

1. **PIE**：`DYN` 的解释器拿不到固定 `system@plt`，整链失效。Ubuntu 官方包 PIE（打不了），`python3-nopie` 非 PIE（能打）。
2. **pymalloc 边界 512B**：CPython 小对象池只管 ≤512B。`tuple(5)`=64B 走 pymalloc（另一片内存，永远不相邻）；`bytes(519)`=552B、`tuple(110)`=904B 走 glibc malloc（可相邻）。**受害者必须 >512B**。
3. **偏移必须实测校准**：Gap 用 `bytes(519)` → glibc chunk `0x230`（size 字段 `0x231`）；`tuple(110)` → chunk `0x390`；受害者 user 指针相对 gap 实际偏移 `0x240`（比理论 `+0x230` 早 0x10）。builder 里 `-14/-10/+12` 常数是测出来的，照抄别按直觉推。

## 4. 打 ComfyUI 的落点

- `LoadImage` 节点默认走 Pillow，上传即 `Image.open()`；带 `load()` 的预处理节点（Resize/Crop/Composite）会主动触发解码。
- 上传接口常是 `POST /upload/image`（`multipart/form-data`，字段 `image`），**无需 token** 的实例大量存在于公网。
- 打之前先探 `/system_stats`、`/object_info`（ComfyUI 默认无鉴权），拿节点列表确认有没有图像解码节点。
- 同族目标：SD WebUI `img2img`、任何"头像上传→缩略图"的 Python 站 —— 它们都在服务端 `PIL.open().load()`。

## 5. 校准与自验（没命中时）

- 官方 `exp/oneclick.sh` 会依次检查环境（Python/Pillow/非 PIE）→ 生成图 → 堆编排 → 解码 → 打印 `HIT tuple@... item2 = blob(...)`；日志落 `/tmp/oneclick_last.log`。
- 没命中就看 `相邻对 N/128`：这个数字是堆编排成功率，低于 ~120 说明 gap 布局被别的分配打断，减小 payload 或换 gap 尺寸档重排。
- 命中后进程常崩（解释器状态被破坏），`uid=` 已经打印即算成功，别把崩溃当失败。

## 6. 打不到时的替代面

Pillow 解码链在 PIE 环境失效后，同一入口还有：图片解析类 CVE（libwebp/libtiff/libheif 历史溢出）、`ImageMath.eval` 注入、`PIL.ImageFont` truetype 解析、以及 ComfyUI 自身的 `/prompt` 节点注入（`CheckpointLoader` 的路径穿越）。别死磕一条。
