# MICHAT / xianshangkefu 挂件：重开会话并发送（实测片段）

2026-10-26，目标 `https://kfalv.ywhbet.cn/hongchuan/chatlinkmmiduok.html?phone=<phone>&pid=<inviteCode>&userName=<phone>`，headless Chromium 已开 CDP `127.0.0.1:9222`。

## DOM 结构（关键部分）

```html
<div class="mess-dialogue_content">
  <div class="InputArea">
    <div id="textcontent" class="InputArea-value">
      <iframe frameborder="0" style="width:100%;height:100%"></iframe>
      <div style="position:absolute;top:6px;left:5px;color:#888">Please input...</div>
    </div>
  </div>
</div>
```

- 输入区是 `#textcontent`；里面是 same-origin 空 src iframe（不是跨域，别去 frames 里找输入框）。
- 会话活跃时 `#textcontent` 有真实尺寸；会话结束/折叠时整条链 `mess-dialogue_content → InputArea → InputArea-value → iframe` 全是 0×0。

## 会话已结束的判定

页面正文（`inner_text("body")`）出现：

```
您好，由于很久没有收到您的消息，系统自动结束了对话。如果还有需要，欢迎随时联系我们。
This conversation has ended. You can choose to
  Continue chatting        Leave a message
```

此时探测结果（实测）：

```python
[{'tag': 'INPUT',  'type': 'file',  'vis': False, 'rect': {'w': 0, 'h': 0}},
 {'tag': 'INPUT',  'type': 'text',  'ph': 'Please enter the phone number', 'vis': False, 'rect': {'w': 0, 'h': 0}},
 {'tag': 'TEXTAREA','ph': 'Evaluation content (optional)', 'vis': False, 'rect': {'w': 0, 'h': 0}},
 ...]
```

→ 这不是页面坏了，是会话结束 + 挂件收起。

## 可用代码

```python
from playwright.sync_api import sync_playwright
import time

MSG = "你好，我是做团队的，手上有一些客户资源，想跟你们合作做代理，" \
      "请问代理后台怎么开？需要什么条件？方便留个联系方式详聊吗"

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = None
    for c in b.contexts:
        for x in c.pages:
            if "kfalv" in (x.url or ""):      # 按 URL 子串挑，别用索引（盯梢脚本会堆重复页）
                pg = x; break
        if pg: break

    pg.set_viewport_size({"width": 1280, "height": 900})
    pg.bring_to_front(); time.sleep(1)

    # 1) 重开已结束的会话
    try:
        pg.get_by_text("Continue chatting", exact=False).first.click(timeout=8000)
    except Exception:
        pg.mouse.click(512, 804)             # 兜底：截图里按钮中心附近的坐标
    time.sleep(4)

    # 2) 输入（#textcontent 这时才有真实 bounding box）
    el = pg.query_selector("#textcontent")
    box = el.bounding_box()
    print("box:", box)                        # 实测 {'x':5,'y':783,'width':1270,'height':60}
    el.click(); time.sleep(0.5)
    pg.keyboard.type(MSG, delay=15)

    # 3) 发送
    try:
        pg.query_selector("text=Send").click()
    except Exception:
        pg.keyboard.press("Enter")
    time.sleep(5)

    # 4) 验收：自己的消息必须出现在正文里
    print(pg.inner_text("body")[-600:].replace("\n", " | "))
```

期望在正文里看到：

```
Me 02:33:53 | 你好，我是做团队的，手上有一些客户资源，想跟你们合作做代理，请问代理后台怎么开？...
```

## 排错对照表

| 现象 | 原因 | 处理 |
|---|---|---|
| `visible inputs: []` / `no input` | 会话已结束或挂件收起，输入区 0×0 | 先点 `Continue chatting`，等 3–5s 再找 `#textcontent` |
| `frames[1]` 里 0 个 input | 输入区不是跨域 iframe | 别在 frames 里兜圈子，回主帧找 `#textcontent` |
| 点了 Send 但正文没有 `Me ...` | 未真正进入会话 | 重开会话后重发；不要假定 200/无异常=送达 |
| 页面越开越多 | 盯梢脚本每轮 new_page | 按 URL 子串复用同一个 page |
| 找不到 `Continue chatting` 文本 | 文案本地化/版本差异 | 截图定位按钮坐标，或点 `Leave a message` 走另一条表单路 |
