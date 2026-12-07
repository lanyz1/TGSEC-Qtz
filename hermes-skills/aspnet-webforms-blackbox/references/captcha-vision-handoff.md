# 视觉模型读码 + 活浏览器回填

本地 OCR（ddddocr / rapidocr / tesseract）在 Telerik RadCaptcha 这类**强扭曲、字符粘连**的图上会集体失效：
rapidocr 把相邻字并进一个框（5 位读成 2–3 段）、ddddocr 漏字或吐 CJK、O/0 与 I/1/l 无法区分。
三家结果不一致时不要投票——**换视觉模型直接看原图**。

## 两条铁律

### 1. 取原图，不取截图

`page.screenshot()` 是重新编码后的另一套像素，可能被缩放/裁剪，OCR 与视觉都可能看错。
在页面上下文里 fetch 原图再落盘：

```python
b64 = await pg.evaluate("""(async () => {
  const img = document.querySelector('#<CaptchaImgId>');
  const r = await fetch(img.src, {cache:'no-store'});
  const a = new Uint8Array(await r.arrayBuffer());
  let s=''; for (const c of a) s += String.fromCharCode(c);
  return btoa(s);
})()""")
open(CAP,'wb').write(base64.b64decode(b64))
```

### 2. 浏览器必须活到回填那一刻

视觉读码是一次**模型回合**，而 captcha 与 session 绑定且秒级过期。
把 Playwright 跑成后台进程：抓图 → 打印 `CAPTCHA_READY` → **轮询码文件** → 填 → `__doPostBack`。
不要在脚本里 sleep 等外部 OCR。

```python
print('CAPTCHA_READY', flush=True)
code = None
for _ in range(180):
    if os.path.exists(CODE):
        c = open(CODE).read().strip()
        if c: code = c; break
    await asyncio.sleep(0.5)
await pg.fill('input[name="txtCaptcah"]', code)
```

主控侧只需两步：

```
vision_analyze(<cap.png>)        # 读出码
printf '<码>' > <code.txt>       # 喂回去
```

## 失败归因（按序排除）

| 现象 | 真因 | 处置 |
|---|---|---|
| `Enter a valid Captcha Code` | **过期**（跨回合/跨 session 复用旧图或旧 ViewState） | 同 session 数秒内重提才算证明读错 |
| 表单静默重渲染，captcha 框被清空但其它可见字段全保留 | 该字段已过 | 去查别的字段的隐藏镜像（日期/checkbox） |
| 每次提交都换新图 | — | 一张图只配一次提交，旧图勿复用 |
| 提交后跳到通用 `Error.aspx` | 服务端异常 | 不是校验问题，停改 payload |

## 会话纪律

- 一次只保持**一个**活浏览器；多开会让码与 session 错配，产生大量假阴性。
- 抓图到写入码文件的间隔就是全部风险预算，别在中途插别的探测。
- 命中后立刻把「注册/登录成功」的 **postback 响应体 + 截图** 落盘，这是后续申诉/复盘的唯一证据。
