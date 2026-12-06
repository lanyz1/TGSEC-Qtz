---
name: aspnet-webforms-blackbox
aliases: ["老aspx站怎么打", "黑盒看WebForms看什么", "这站是aspx的", "老IIS站从哪下手"]
description: Use when a target runs legacy ASP.NET WebForms (.aspx).
---

# ASP.NET WebForms 黑盒：字段契约 → 错误泄露 → postback 驱动

适用：非 MVC/Core 的 .aspx 站点（登录 / 注册 / 密码重置 / 申请人门户），页面带
`__VIEWSTATE` / `__VIEWSTATEGENERATOR` / `__EVENTVALIDATION`。

## 0. 先指纹

- `__VIEWSTATEENCRYPTED` 存在 ⇒ ViewState 已加密，**直接放弃** ViewState 反序列化路线。
- `ARRAffinity` cookie ⇒ Azure App Service；500 页里的 `D:\DWASFiles\Sites\<site>` 就是站点名，拿去搜同站其它环境。
- Telerik `WebResource.axd` ⇒ 老 WebForms + Telerik 控件族，重点看 RadCaptcha / RadDatePicker（这两处是本类站点最常见的坑）。

## 1. 字段契约：读，不要猜

- **禁止**假设 `ctl00$MainContent$` 前缀。同站不同页面可能裸名（`txtEmail`）也可能带前缀；
  提交错名字的报错是 `Invalid postback or callback argument. Event validation is enabled`（500）——
  **这不是 WAF，是字段名/值不在页面允许集合**，换名字而不是换 payload。
- 一次性导出所有控件再填：
  `[...document.querySelectorAll('input,select,textarea')].map(e=>({n:e.name,id:e.id,t:e.type,v:e.value,vis:e.offsetParent!==null}))`
- **radio/select 提交的是编码值，不是标签**：实测 `335/337`=男/女、`340/341/342`=SC/SPR/Non-SC、`8`=Singapore。
  传 `M`/`SC`/`SG` 会被 event validation 或业务层静默拒。值必须从页面 option 的 `value=` 读。
- **拼错的孪生字段才是活的**：正确拼写那个可能整行被 `<!-- -->` 注释掉，真正提交的是错拼版
  （如 `txtCaptcah` maxlength=5 活跃，`txtCaptcha` 被注释）。两个名字都 grep，看哪个在注释外。
- 隐藏开关字段要跟着设：`hidTrNRIC=hide|show`、`hidTrNation=hide|show` 决定 NRIC/国籍是否参与校验，按页面初始值来。

## 2. 错误页是最高产的情报源

- UAT/staging/dev 常关 customErrors：`/ForgotPwd.aspx` 之类直接回 500 `HttpCompileException`，
  把**源码行 + 绝对路径**打出来。一条编译错误就能给出密码重置的真实签名
  （例：`ProfileBLL.ResetPassword(txtEmail, txtNRIC, txtDOB)` ⇒ 重置不需要旧密码，只要三要素）。
- 从生产页 CSP 找兄弟环境：`script-src` / `connect-src` 里常列 `*-uat`、`*-appuat`、`*.azurewebsites.net`，
  这些环境验证更松、错误更详细，先打它们。
- 500 页同时暴露依赖（Redis / Syncfusion / 装载 DLL）与路径，是下一跳方向，别只截一行报错就关。

## 3. 客户端验证不是闸门

- `IsPageValid()` 之类返回 true 只证明前端过了，**服务端仍可静默拒绝**。判定用「导航完成 + 可见文本 diff」，不能只看 URL 变没变。
- 绕过坏掉/拦路的前端校验：先在该控件 `onclick` 的 `WebForm_PostBackOptions("<id>", ...)` 取唯一 id，
  再 `page.evaluate("__doPostBack('<id>','')")` —— 走 postback 但不触发 validator。
- 三种失败必须分清：
  - `Event validation` 500 ⇒ 字段名/值错（可修）
  - 表单重渲染 + 具体校验文案（`Enter a valid Captcha Code`）⇒ 该校验没过
  - 跳到通用 `Error.aspx` ⇒ 服务端异常，**不是**校验问题；停止改 payload，去找能看见异常文本的环境
  - 表单重渲染 + 某可见字段被清空/回退（日期框空了、checkbox 掉了）⇒ 该控件的**隐藏镜像字段**没同步（见 §5 RadDatePicker），不是 captcha 错也不是字段名错

## 4. Telerik RadCaptcha

- 图片：`Telerik.Web.UI.WebResource.axd?type=rca&isc=true&guid=<guid>`；输入框可能只是裸 text 字段，
  RadCaptcha 外层 DOM 里未必有 text input —— 必须靠「导出全部 input」找（本例为 `txtCaptcah`）。
- 语音版：`type=rca` 换 `type=cah`，对 OCR 通常比图片稳——**但先验通道存在**：换 `type=cah` 若回 0 字节或非音频 Content-Type，说明该部署没开语音，立刻回图片路线。
- OCR 判据：ddddocr 默认模型会把拉丁字符吐成 CJK（`工2uve`）——**结果含非 ASCII 就是字符集错，不是图错**。
  `DdddOcr.set_charset` 不存在；用构造参数 `charset=` 或 `beta=True`，并与 Tesseract
  `--psm 8 -c tessedit_char_whitelist=A-Za-z0-9` 交叉验证。**两个引擎一致才算识别成功**，单引擎结果只是猜测。
- 三家（ddddocr / rapidocr / tesseract）在强扭曲图上会**同时读错且互不一致**：rapidocr 把相邻字并成一个框、ddddocr 漏字、O/0 与 I/1/l 混淆。
  一致才用；不一致时**不要在三家之间投票，直接上视觉模型读原图**——取原图、活浏览器回填、失败归因全套见 `references/captcha-vision-handoff.md`。
- captcha 与 session 绑定且一次性：抓图 → OCR → 填 → post 必须在同一 session、数秒内完成。

## 5. Playwright 驱动老表单

- 自签/内网证书：`launch(args=['--ignore-certificate-errors'])` + `new_context(ignore_https_errors=True)`。
- 隐藏 select：`select_option` 会卡 `element is not visible`；改用 `evaluate` 赋值 + `dispatchEvent(new Event('change',{bubbles:true}))`。
- RadDatePicker 初始化常抛 `Cannot read properties of null` / `h is not a constructor`，且 `$find('<id>')` 本身常返回 null：
  不要依赖 Telerik 客户端 API，直接写**纯 DOM 三件套**——可见输入 `dpDob$dateInput`、隐藏镜像 `dpDob`、
  以及 `dpDob_dateInput_ClientState` 的 JSON：
  ```python
  set('dpDob$dateInput','15/05/2001'); set('dpDob','15/05/2001')
  st.value = json.dumps({'enabled':True,'emptyMessage':'','validationText':'',
      'valueAsString':'2001-05-15-00-00-00','minDateStr':'1926-11-21-00-00-00',
      'maxDateStr':'2014-11-21-00-00-00','lastSetTextBoxValue':'15/05/2001'})
  ```
  **服务端绑定的是隐藏镜像 `dpDob`，不是可见框**。只写可见框 ⇒ 服务端收到空日期 ⇒ 表单静默重渲染、
  **零错误文案**。判据：提交后截图里该日期框又变空 = 镜像没写进去。
  `valueAsString` 格式固定为 `YYYY-MM-DD-00-00-00`，写成 `15/05/2001` 无效。
- 启动报 `Executable doesn't exist at .../chromium_headless_shell-<rev>` = pip 包与缓存浏览器版本漂移，跑一次 `playwright install chromium`。

## 6. 交付口径

- 明确区分「字段契约已还原（可复现）」与「流程已走通（拿到账号）」——两者不是一回事。
- 残余闸门是 captcha 识别准确率时，报告直接写「卡在 OCR」，不要包装成「应用有洞但打不进」。
- 源码行泄露、内部路径、重置签名这类情报，即使没拿到 shell 也要单独列，它们决定下一跳。
