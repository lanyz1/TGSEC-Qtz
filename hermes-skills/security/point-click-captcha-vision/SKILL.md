---
name: point-click-captcha-vision
aliases: ["点选验证码过不去", "极验依次点击怎么破", "抓原图做视觉定位", "画圈自证识别"]
description: Use when 点选型验证码挡路(极验v4「依次点击」/图标点选)：CDP抓原图+视觉定位+画圈自证。
version: 1.0.0
tags: [captcha, geetest, point-click, cdp, vision, browser]
---

# 点选型验证码：从网络层抓原图 + 视觉定位

**适用**：极验 v4 `product:'bind'` 的「请在下图依次点击」、自研图标点选题、任何
「给N个目标图 + 1张背景图，按顺序点出目标」的验证码。

**不适用**：滑块拼图（`geetest-captcha-bypass`）、字符 OCR（`captcha-ocr`）、
reCAPTCHA 图块（`recaptcha-bypass`）。

**与同类卡的关系**：`geetest-captcha-bypass` 覆盖 v3 离线公式与 v4「自出票」；
本卡只解决**必须真解一道点选题**的那一层。串行顺序：先试离线/自出票，都不行再来这里。

---

## 铁律：图必须从网络层拿

| 拿图方式 | 结果 |
|---|---|
| `canvas.getImageData()` | 图来自第三方域 → 跨域污染 → SecurityError |
| `btoa(img.src)` | 路径含中文 → `InvalidCharacterError` |
| 打印 URL 再下载 | 输出过滤器改写中文 URL → 404 |
| **`Network.getResponseBody`** | ✅ 原始字节，一次到位 |

```
1. Network.enable          ← 必须在触发验证码之前
2. 点触发按钮
3. 收 Network.responseReceived 中 type=Image 的 requestId
4. Network.getResponseBody → base64Decode → 落盘
```

按 URL 归类：提示图标 / 背景图 / 干扰图。

**提示图标的文件名就是类别**，DOM 顺序 = 点击顺序。极验实测出现过：
`medical_tools` / `food_meals` / `aircraft` / `plants_flowers` /
`hand_tools` / `weather_environment` / `furniture_seating` / `time_clocks`。
取真 URL 一律 `btoa(unescape(encodeURIComponent(src)))` 回传本地解码。

---

## 定位：先试 OpenCV，但别恋战

| 方法 | 可用前提 | 退化表现 |
|---|---|---|
| 模板匹配 `matchTemplate` | 目标是**彩色**、有内部纹理 | 目标为**全黑剪影** → score 全 1.0 且同一位置 |
| `Canny` 边缘匹配 | 背景干净、对比高 | 分数普遍 < 0.3，不可信 |
| HSV 高饱和检测 | 背景低饱和 | 背景本身暖色高饱和 → 掩码整片连通 |

三条都退化时**立即转视觉模型**，不要调参硬磨。

---

## 视觉必须二次自证

单次给坐标准确率约一半（实测多轮均如此）。固定三步：

1. 背景放大 4–6× 交模型 → 要**百分比坐标**
2. PIL 在背景上画绿圈 → 再交模型判「准 / 不准 / 应该在哪」
3. 按反馈重画 → 再确认一次 → 才提交

具体画圈与坐标换算脚本见 `references/geetest-v4-437vip-case.md`。

---

## 点击与判据

- `Input.dispatchMouseEvent`：`mouseMoved → mousePressed → mouseReleased`，点间 0.4–0.6s
- `mouseMoved` 不带 `button`；按下/释放带 `button:"left", clickCount:1`
- 成功：结果条出现「X 秒的速度超过 N% 的用户」+ 面板隐藏
- 失败：点 `.geetest_refresh` **换题** —— 提示类别、背景、坐标全部作废，重抓重解

## ★ 过了码 ≠ 业务通

必须做业务侧差分，否则会把「业务关闭」当成「验证码没过」，白烧一整轮：

```
无效票 → 1029 / 「验证码校验失败」/ 明确的码类错误
有效票 → 业务层错误（500 code:xxxx / 「注册已关闭」/「用户不存在」）
```

---

## 环境坑

1. `pkill -f "<脚本名>"` 会匹配到自己这条 shell 命令行 → 自杀（exit -15）→ 用 PID 精确 kill。
2. 新实例 `--remote-debugging-port` 不生效时，复用现成 CDP 端口；**只开新标签，别碰别人的页**。
3. 抓不到素材（`NO DATA`）基本都是 `Network.enable` 晚于触发。
4. 换题后按 `requestId` 重抓，别按文件名缓存（同名不同图）。
5. 验证码可能是**旁支**：先确认业务接口值不值得打，再投入解题。

---

## 附件

- `references/geetest-v4-437vip-case.md` — 437.VIP 实战：DOM 选择器、画圈脚本、坐标换算、
  成功耗时与通过率、以及「极验过了但注册 500」的判据差。
