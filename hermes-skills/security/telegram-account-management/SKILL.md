---
name: telegram-account-management
aliases: ["TG号丢了怎么找回", "改绑手机号收不到码", "二步验证邮箱忘了", "tg号被改绑了怎么弄回"]
description: >-
  测绘引擎·Telegram 改绑手机号/丢号找回/2FA 恢复邮箱边界. 官方FAQ核实.
owned: true
tier: ops
pack: survey-skill
---

# telegram-account-management（测绘引擎）

本卡已收编为测绘引擎作业卡。打站 / 假支付 / Actuator / 芋道代付仍走专卡。

全文与脚本目录：`docs/learning/skill-store/skills/telegram-account-management/`

溯源（仅标记）：`hermes/productivity`

---

# Telegram 账号管理

Telegram 账号操作（改绑号码、找回登录、二步验证、设备会话、自毁）的官方事实与处理流程。关键结论均来自 telegram.org/faq 原文核实（2026-08-05 提取，原文引用见 references/telegram-faq-extracts.md）。用户场景多为国内用户 + 跑 Telegram 社群，账号安全相关问题会反复出现。

## 核心事实（先记住这些，别给错希望）

1. **登录 = 旧手机号收短信码 → 再输二步验证密码**。两步缺一不可。
2. **恢复邮箱只能重置二步验证密码**，不能收登录码、不能绕过短信步骤。用户说"我绑了邮箱"时别误判为可恢复——先确认短信码这步能不能过。
3. **没有任何设备登录 + 旧号收不到码**：官方唯一路径 = 联系运营商补办**同号码**新 SIM 卡 → 用旧号登录 → 再改号。号码已销户被回收则官方无解。
4. **账号自毁**：默认 **18 个月**不活跃自动永久删号（FAQ 原文；旧资料里的 6 个月已过时）。若用户设过更短期限（1/3/6 月）则更快。
5. **Passkey** 可以不靠短信登录，但**必须事先在已登录设备上设置过**，丢号后补不了。
6. **换绑新号**：新号码若已注册过别的 Telegram 账号，必须先把那个账号删除才能绑定。

## 工作流

### A. 还能登录（任意一台设备有活跃会话）
设置 → 点头像/手机号 → 更改号码 → 输新号 → 新号收码 → 完成。旧号死活无所谓。

### B. 全设备掉线，但旧号能找回（停机/保留期内）
1. 运营商营业厅复机/补卡。国内停机一般 90 天保留期；**海外卡（2026-08 马来西亚实测）**：
   - 预付费停机后一般还有 **30–90 天宽限期**，**运营商 App 直接充值即可复活**，不需要 SIM 卡实体
   - SIM 丢了但号码还在 → 运营商 App/营业厅申请补卡（需证件验证）
   - 马来西亚常见运营商：Maxis/Hotlink、CelcomDigi、U Mobile、YES、unifi Mobile
2. 新 SIM 装手机 → 旧号收码登录
3. 设置 → 更改号码 → 换成新号
4. 顺带在 设置→隐私与安全→活跃会话 清理旧设备

### C. 全设备掉线，旧号已回收（或海外卡无法补回）
- **先实测 2 分钟再下结论**：登录页输旧号 → 点「Didn't get the code?」→ 看 UI 实际给什么选项（版本更新可能加新入口），并确认账号是否还活着
- 官方立场 = 无解，**诚实告知**：数据救不回，只能等自毁后重新注册新号（旧聊天/群/频道全没）
- **最后尝试（成功率低但值得，三线并行）**——官方申诉入口：
  1. telegram.org/support 表单（字段：问题描述 / 法定姓名 / 邮箱 / 手机号）
  2. X/Twitter 私信 @smstelegram（官方支持号）
  3. 登录界面「Didn't get the code?」里的联系支持入口（版本而定）
  - 附强证据：**恢复邮箱（关键筹码）+ @用户名 + 设备历史**；英文文案模板见 `templates/support-appeal-en.md`
  - 官方从不承诺此路；个别案例靠 @smstelegram + 证据成功，属运气成分——明说，不给虚假希望
- 同时并行运营商复活旧号（见流程 B），这是唯一官方明文支持的路径

### D. 能收到短信码，但忘了二步验证密码
登录到密码步骤 → 忘记密码 → 恢复邮箱收码 → 重置。

## 判定顺序（先问清再给方案）
1. **还有没有任意设备处于登录状态？**（旧手机连 WiFi 也算——已登录会话不需要 SIM 卡）→ 有 → 流程 A，当场解决
2. 旧号能不能补回 SIM？（能 → 流程 B；不能 → 流程 C）
3. 能收到短信码吗？（能 → 流程 D 处理 2FA）
- 无论哪条路：先让用户在登录页输入旧号点「Didn't get the code?」实测 UI 选项，这 2 分钟免费且可能直接暴露路径

## 陷阱
- ❌ 假设"绑了恢复邮箱 = 能找回账号"——**邮箱只救密码，不救短信码**，这是最常见的误判
- ❌ 让用户直接拿新号注册新账号——等于放弃旧账号全部数据，先问清意图
- ⚠️ 旧号可能已被回收转卖他人时，**别用旧号尝试登录**——验证码会发到新号主那里并惊动对方，白费且有害
- ⚠️ QR 登录无法用于恢复：只能给已登录的手机授权新设备会话，全设备掉线时无效
- ❌ 报自毁期限用旧数据（6 个月）——FAQ 现为 18 个月默认
- 给"改绑手机号"类常规问题时先确认用户是否仍能登录，别默认能登录就直接给步骤

## 技术注记：抓取官方 FAQ
```bash
# 本机(git-bash + Windows 原生 curl.exe)坑：curl -o 不认 MSYS 路径(/tmp、/c/...)，
# 报 curl: (23) client returned ERROR on write。用 bash 重定向代替 -o：
cd /c/Users/Administrator && curl -s --max-time 30 "https://telegram.org/faq" > tg_faq.html
# telegram.org 国内被墙，但本机 TUN 常开，curl 直接可达
```
- 定位章节：FAQ 是单页长文，用锚点名搜，如 `name="i-don-39t-have-access-to-telegram-on-any-other-devices"`、`name="q-how-does-2-step-verification-work"`
- 解析：先 `re.sub(r'<[^>]+>',' ',html)` 剥标签、`&#39;`→`'`、压缩空白，再按关键词 find + 切片提取
- 用完删除临时 html 文件，别留在用户目录

## 2026Q3 新洞：CVE-2026-107181 Telegram Desktop IPC 分号注入→账号接管

- 影响 **Telegram Desktop ≤ 7.2.8**，修复 7.2.9；CVSS 8.1/8.6，远程可利用。
- 根因：`Core::Sandbox` 用 `;` 分隔 IPC `OPEN:` 记录，文件名可注入 `;OPEN:interpret:` 内部 scheme，读取 `tdata` 目录任意文件。
- 利用链：`tg://x?a=1;OPEN:interpret:../../../tdata/key_datas` 类链接 → 一次点击读出 tdata 三件套（key_datas / D877F783D5D3EF8C* / settingss）→ 离线接管账号。
- 前提：目标使用 Desktop 版且点击攻击者构造的 `tg://` 链接；无需 2FA 密码。
- 判型：目标版本 ≤7.2.8 + 有 tdata 目录；社工投递链接后验证账号是否可登录。
- 原始研究：`beaksec.github.io`（77169 2026-10-11 编译）。
- 情报源：`1day-nuclei-kit/references/77169-intel-2026q3.md`。
