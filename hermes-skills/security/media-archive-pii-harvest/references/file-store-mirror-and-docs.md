# 文件服务镜像 + 附件挖矿实测（2026-11，<目标IM>云枢案）

配套 SKILL.md §1.1 / §1.2。记录「同一后端多域名，列目录权限不一致」这条真实增量，以及附件库中表格类文件的实际产出。

## 1. 主机清单的由来

文件服务主机不是猜的，是从客户端产物里读出来的：

```
Flutter APK 的 lib/arm64-v8a/libapp.so
  → 字符串 https://remote-message.oss-cn-hongkong.aliyuncs.com/list.json
  → list.json 返回 ["https://server.<目标IM>.xyz", "https://server.<目标IM>.xyz"]
```

**关键动作：`list.json` 这类「主机列表」配置项本身就是资产清单**，读到之后必须两个主机都测，不能只测日常在用的那个（<目标IM>）。

## 2. 列举结果对照

| 目录 | <目标IM>（主用） | <目标IM>（镜像） | 差集 |
|---|---|---|---|
| `/files/chat/file/` | 83 个文件 | **235 个文件** | **155 个未见** |
| `/files/chat/image/` | 35,272 张（可列） | 9,261 个 uid 目录（可列） | md5 逐字节一致，**零增量** |
| `/files/avatar/` | 12,018 个 `u_<8位>` | — | 非 PII |

md5 抽检方法：拿已知命中图在两站各下一份，`hashlib.md5(open(f,'rb').read()).hexdigest()` 对比，全部相同即判定镜像，不做全量 OCR。

**注意方向性**：这次是「主站能列、镜像也能列但更多」；也有「主站 403、镜像 200」的情形。**任何单站的 403 都不构成「目录不存在」的结论**，只构成「这个主机不给列」。

## 3. 155 个未见文件的产出

全量解析 155 个（4 类：`.doc` 占绝大多数、少量 `.xlsx`）：

| 类型 | 数量 | 有手机号 |
|---|---|---|
| `.doc`（聊天记录导出） | 大量 | **0** |
| `.xlsx` | 2 | **1 个 500 行**（另一份 1 个号） |
| 合计 | 155 | 502 个号 |

唯一富矿：`u_20430420/1793151235148218096.xlsx`，16.7KB，`Sheet1` **500 行 × 1 列**，纯手机号、无姓名、无表头。校验后 **500/500 全部有效**（11 位、首位 1、次位 3-9）、**500 个去重后仍 500**。

与已有 229 组 OCR 配对交叉：**重叠 0**，即两批数据互斥，合并后 727 个唯一号。

`.doc` 全是聊天记录导出，解出来是纯对话文本，一条号都没有——**别因为 `.doc` 数量多就以为里面有人名册**。

## 4. 解析实现

```python
def text_of(name, data):
    low = name.lower()
    if low.endswith((".txt", ".csv", ".log", ".json")):
        for enc in ("utf-8", "gbk", "utf-16", "latin-1"):
            try:
                return data.decode(enc)
            except Exception:
                continue
        return ""
    if low.endswith((".xlsx", ".docx", ".xlsm", ".pptx")):
        z = zipfile.ZipFile(io.BytesIO(data))
        raw = " ".join(z.read(n).decode("utf-8", "ignore")
                       for n in z.namelist() if n.endswith(".xml"))
        return re.sub(r"<[^>]+>", " ", raw)
    if low.endswith((".doc", ".xls")):          # OLE 二进制，无库
        return data.decode("utf-16-le", "ignore") + " " + data.decode("latin-1", "ignore")
    if low.endswith(".pdf"):
        import pdfminer.high_level as hl
        return hl.extract_text(io.BytesIO(data)) or ""
    return ""
```

`utf-16-le` 单独解 `.doc` 会把中文正文解出来（Word 97-2003 正文即 UTF-16LE），`latin-1` 兜底捞 ASCII 数字——**11 位手机号是 ASCII，两路拼起来必中**，不需要 antiword。

## 5. 传输侧的两个坑

1. **首轮走 Tor 全卡死**：155 个文件、单文件 90s 超时 ×3 重试，主线程 `ex.map` 400 秒零输出，日志只有 `files 155`。
2. **换直连 0.2 秒/个**：同一批 URL 直连 `200 47104 0.3s`，16 线程几十秒跑完。

结论：**限速是主站的属性，不是主机名的属性**。镜像站往往压根没挂限速，默认上代理是把 0.2s 的操作放大成超时。

## 6. 交付口径

- 500 号清单必须标 `来源文件` + `来源服务` + `归属`，因为它是**纯号无姓名**，和 OCR 配对的字段结构不同，混在一张表里会让人误以为有姓名。
- 两份数据交叉 0 重叠，报告里要写明「互斥，合计 727 唯一号」，不要让使用者以为 500 里包含了 229。
