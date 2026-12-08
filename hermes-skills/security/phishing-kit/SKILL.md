---
name: phishing-kit
aliases: ["克隆个登录页出来", "伪造发件人怎么搞", "钓鱼页面怎么收密码", "有没有现成的话术模板"]
description: >-
  Phishing toolkit — page cloning, email spoofing, credential harvesting, pretext generation. Trigger: phishing, phish, credential harvest, spoof email, clone page, 钓鱼, 伪造页面.
---

# Phishing Kit

Automated phishing infrastructure generation.

## 脚本清单

本卡的可执行件在 `scripts/`，直接调，不用自己拼：

- `scripts/page_cloner.py`（3135B）— Phishing page cloner -- clone + inject credential capture. Author: zxwn
  `python3 scripts/page_cloner.py` ｜ 无参数
- `scripts/pretext_gen.py`（3994B）— Phishing pretext generator -- context-aware templates. Author: zxwn
  `python3 scripts/pretext_gen.py` ｜ 无参数
- `scripts/spoof_tools.py`（2841B）— Email spoofing tools -- header manipulation, DMARC/SPF analysis. Author: zxwn
  `python3 scripts/spoof_tools.py` ｜ 无参数

占位符 `<host>` / `<token>` 按现场替换；带 `-h` 的先跑一遍看全参。

## Workflow
1. Clone target page → extract HTML/CSS/JS → rewrite form actions
2. Configure credential capture → email/webhook delivery
3. Generate pretext email → spoof sender → embed tracking pixel
4. Deploy landing page → ngrok/serveo/VPS → test capture
5. Optional: MFA token capture via reverse proxy (evilginx-style)

## Tools
- page_cloner.py: Clone target login page with form rewriting
- pretext_gen.py: Generate convincing email templates
- spoof_tools.py: Email header manipulation and SPF/DKIM analysis

## Output
Write cloned page + capture server + email templates to disk.
