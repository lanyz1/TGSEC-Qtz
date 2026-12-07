# Flutter AOT 签名函数静态还原（blutter + capstone）

适用：Go IM / 自研网关挂了 `X-Sign` 类签名中间件，字符串爆破 ≥2 万发仍 0 命中，必须从 `libapp.so` 里把签名函数挖出来。
前置：三发阶梯已经问出头集合与 ts 单位（SKILL.md §1）；否则先做三发，不要一上来反编译。

## 1. blutter 跑起来

```bash
git clone --depth 1 https://github.com/worawit/blutter /root/tools/blutter
uv pip install --python <venv>/bin/python pyelftools==0.33
/root/tools/blutter/blutter.py /tmp/apk/lib/arm64-v8a /tmp/blutter_out
```

产物：`pp.txt`（对象池）、`asm/<pkg>/**`（每函数一个 .dart）、`blutter_frida.js`。

**Dart 3.12.2 实测：`asm/*.dart` 的 `size: -1`、函数体空。** 别指望直接读伪代码，
拿 `pp.txt` 的池偏移 + capstone 自己反汇编。这不算失败，只是换刀。

## 2. 从字符串反查函数（关键一步）

```bash
strings -a libapp.so | grep -n 'X-Sign'      # 行号 ≈ 池内偏移线索
grep -n 'X-Sign\|X-Nonce\|X-Timestamp' pp.txt
```

三个头名在 pp.txt 里**连续**（实测相邻 3 行）→ 记下 `pp+0xcb0 / 0xcb8 / 0xcc0`。
再看这三个头上下的常量：

- 紧邻的 **64 hex 串**（实测 `pp+0xcca0`）= HMAC key 候选；
- `Obj!_cK {int 0x40}` = 64 = **SHA-256 块长**；
- 邻近的 `int 0x1312d00`（20,000,000）= 时间偏移量候选。

一个 64 hex 常量贴在三行签名头旁边，基本就锁定签函数了。

## 3. capstone 找引用点

池基址寄存器是 `x27`。两种取池偏移的形态：

```
ldr xD, [x27, #0xcXX]              # 只能覆盖小偏移
add xD, x27, #0xc, lsl #12         # 高位 0xc → 0xca0–0xcff 段
ldr xD, [xD, #0xNN]                # 再取低位
```

`.text` 范围先用 pyelftools 取（实测 `vaddr 0x2d0000 size 0x6674d0`）。
扫 `add` 立即数编码（ARM64 64-bit ADD-immediate）：

```python
enc = 0x91000000 | (1 << 22) | (imm12 << 10) | (27 << 5) | rd   # imm12=0xc, Rn=x27
```

命中后在同函数内找 `ldr rd, [rd, #0xcXX]`，偏移落在 0xca0–0xcc8 → 即签函数。
实测一次命中：签函数在 `0x3b5f40–0x3b638c`。

**为什么不能直接扫 `ldr [x27,#0xNNN]`**：偏移超过 ldr 立即数范围（12 位 scaled），编译器必须先 add 高位再 ldr 低位；只扫 ldr 一定 0 命中。

## 4. 读函数体：特征 → 语义

反汇编该区间（capstone，`0x3b5f40` 起 0x2c0 字节那种粒度），按特征认语义：

| 机器码特征 | 语义 |
|---|---|
| `bl 0x8739a0` + `/0x3e8`（1000）+ 负数补 `0x3e7` | `microsecondsSinceEpoch / 1000` = **毫秒**时间戳 |
| 随后 `ldr [x0,#0x2500]` 再 add | 全局时间偏移（服务端校时），本地时间可能差一截 |
| `mov x2,#0x10` + 逐字节 `f(byte,0x100)` | **16 字节随机 → 32 位 hex** nonce |
| `pp+0xc98 = int 0x40`；`cmp keylen,#0x40`；`0x80` 缓冲分配 | **标准 HMAC-SHA256**（key 超 64 字节先哈希） |
| 64 hex 串先经 `List<int>` 转换再用 | key 是 **hex 解码后的 32 字节**，不是原始字符串 |
| digest 后调 `0x72992c` | 输出编码（hex） |
| `0x92fcdc` + `mov x2,#0xc` 分配 12 槽 | 3 组 header 的 map 字面量 |

一路读到这里，key、算法、编码、头名全部确定，只剩 **msg 的拼接**。

## 5. 还差 msg 时怎么办（止损）

已知算法后在 msg 上打 248 发变体（path / 全 URL / query / `GET\npath\nts\nnonce` /
ts±20000000 / nonce 大小写 / hex 大小写）——**实测仍 0 命中**。

说明 msg 里有一段不是这几样：可能是 body 摘要、设备号（`device_install_id`）、
或外层函数传进 `[x29+0x10]` 的那个参数。

**决定性动作是设备侧 hook**：`blutter_frida.js` 挂真机，在签函数入口读 `x1/x2` 入参，
一次就能看清拼接。没有设备就别在这条线上继续盲拼，成本已经超过收益。

## 6. 兜底判断

- 签名只覆盖 `ts+nonce` → 抓一对真实 `(ts, nonce, sign)`，在 ts 容忍窗口内重放即可，不用破算法。
- 签名覆盖 `path+body` → 每请求都要重算，必须真算法，回到 §5 找设备。
