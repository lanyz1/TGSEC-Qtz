# 无 EOCD / 坏 ZIP 的 APK 手工解包

## 分诊（别直接上脱壳）

```bash
file x.apk                      # 常报 "Zip archive data" 但 unzip 仍失败
unzip -l x.apk                  # End-of-central-directory signature not found
```

第一步证明**下载是完整的**，排除截断：

```bash
remote=$(curl -sSI -H 'Range: bytes=0-0' "$URL" | grep -i content-range)
ls -l x.apk          # 与 Content-Range 的总长比对
```

完整但打不开 ⇒ 包本身没有中央目录（加固/反分析惯用）。

## 结构判据

```python
import re
b = open('x.apk','rb').read()
print('EOCD', b.rfind(b'PK\x05\x06'))          # -1 = 无
print('ZIP64 EOCD', b.rfind(b'PK\x06\x06'))
print('CD sigs', b.count(b'PK\x01\x02'))        # 0 = 无中央目录
print('LFH sigs', b.count(b'PK\x03\x04'))
print('dex', b.find(b'dex\n035'))
```

EOCD=0、CD=0、LFH 大量 ⇒ 按 LFH 顺序手工遍历。

## 手工解包（LFH 遍历）

```python
import struct, zlib, os

def extract(path, outdir):
    b = open(path, 'rb').read()
    i, n = 0, 0
    os.makedirs(outdir, exist_ok=True)
    while True:
        i = b.find(b'PK\x03\x04', i)
        if i < 0 or i + 30 > len(b):
            break
        (ver, flag, method, mt, md, crc, csz, usz,
         nlen, elen) = struct.unpack('<HHHHHIIIHH', b[i+4:i+30])
        name = b[i+30:i+30+nlen].decode('utf-8', 'replace')
        data = b[i+30+nlen+elen : i+30+nlen+elen+csz]
        i += 30 + nlen + elen + csz
        if not name or name.endswith('/'):
            continue
        try:
            if method == 8:
                data = zlib.decompress(data, -15)
            elif method != 0:
                continue
        except Exception:
            continue
        dst = os.path.join(outdir, name.replace('..', '_'))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        open(dst, 'wb').write(data)
        n += 1
    return n
```

要点：
- `method 8` 是 **raw deflate**，必须 `zlib.decompressobj(-15)` / `zlib.decompress(data, -15)`；用默认 wbits 会报 `incorrect header check`。
- `flag & 1`（加密位）的条目录不出来，跳过并计数。
- 解完必须验 `classes.dex` 头是 `dex\n035`；是则说明包本身没加密，只是索引被抹。
- 条目数、总字节数写进结论，方便证明「不是零星解出」。

## 解完看什么

| 指纹 | 含义 | 投入判断 |
|---|---|---|
| `assets_ijiami.dat` + `lib*libexec*.so` | 爱加密 VMP 壳 | 成本极高，非核心目标就止损 |
| `libtmessages.*.so` | Telegram 分支/fork | 看是否真业务 |
| `classes.dex` 只有几百 KB + 大量 `.so` | 壳 dex + 原生实现 | 真逻辑在 so 里 |
| 多个 `libflutter.so` / `libapp.so` | Flutter | 走 blutter 路线 |

## 域名/API 提取的误报

`grep -a` 从 `.so` 里挖域名的命中**多半是符号名**（导入表、调试字符串、构建路径）。采信前确认是**C 字符串常量**（前后有 `\x00`）且不是 `.dynstr` 段里的符号。只按「文件里出现过这个词」下结论，会把包名/类名前缀误判成后端域名。
