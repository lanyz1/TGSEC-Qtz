---
name: web-asset-secret-harvest
description: Use when hunting leaked API/AI keys in web assets.
category: security
---

# 客户端资产密钥猎取（JS bundle / sourcemap / .env / 配置）

## 何时加载
- 拿到一个站，要从前端 JS、`.map`、`.env`、`config.json`、小程序包里找硬编码凭据
- 用户丢来一条「通用密钥正则」/gist/工具，问「这个能不能扫到 X」——先按 §1 实测，再决定用不用
- 目标要 AI 厂商 key（OpenAI / Anthropic / Gemini / HuggingFace / Groq / Replicate / OpenRouter / xAI / 国内大模型）

## 0. 五条铁律
1. **别人的 generic-keys 正则 = 键名词表，不是检测器。** 先造语料实测命中率；不实测就上目标等于瞎打。
2. **必须双通道**：只有「键名 + 值」通道 → 裸 key 全漏；只有前缀通道 → together / mistral / cohere / azure 这类无前缀 key 全漏。
3. **值的长度上限 ≥ 200 字符**。OpenAI `sk-proj-` 116–164、Anthropic 90–108，任何 64 上限的实现整族漏。
4. **先做误报标定**：拿 jQuery + Bootstrap + Vue 的 min.js 跑一遍，**必须 0 命中**；不是 0 就先收紧过滤器，别拿目标当试验田。
5. **交付必须带实测数字**（命中 X/Y、干净库 0/N、各厂商条数），不要只给结论。用户要看到打了几发、中了几发。

## 1. 拿到一条外部正则，四问判死
全部用代码数，不靠眼看：
1. 值长度上限多少？ `< 80` → 直接判死（AI key 整族漏）
2. 值必须被引号夹住吗？ 是 → `.env` 全灭
3. 匹配依赖它自带的键名词表吗？ 是 → 裸 key 全灭
4. 词表里有几个 AI/云厂商？ 0 个 → 「能扫到 AI key 吗」的答案是「不能」

实测范式：造 **15 条厂商格式 × 3 载体**（JS bundle / `.env` / 无变量名裸文本），原版和新版各跑一遍数命中。
已知基准：h4x0r-dz 的 `Generic keys` gist（1795 字节，481★/129 fork，被 BurpBounty 当 Grep 规则内嵌）在这套语料上是 **3/31**——只在「键名恰好是 `api_key` + 值 ≤64 + 带引号」时命中，`.env` 与裸 key 各 0 命中。

## 2. 扫描流程
### 2.1 枚举面
```bash
katana -u https://target.com -jc -d 3 -silent | grep -E '\.(js|map|json)($|\?)' \
  | httpx -silent -mc 200 | tee urls.txt
gau target.com | grep -E '\.(js|map|json|env)$' | sort -u >> urls.txt
```
再补手打高价值路径：`/.env` `/.env.production` `/.env.local` `/config.js` `/config.json` `/appsettings.json` `/_next/static/chunks/*.js`（页面 `__NEXT_DATA__` 里也常带）。

### 2.2 批量扫
```bash
python3 scripts/secret_scan.py --dir ./js --ext .js,.map,.json,.env --full
while read u; do python3 scripts/secret_scan.py "$u" --full; done < urls.txt
python3 scripts/secret_scan.py --dir ./js --ext .js --ai-only --full   # 只看 AI/云厂商
```
值默认中间打码，`--full` 才出全量；`--json` 便于并表去重。

### 2.3 归并 → 验活 → 交付
按 provider 归组，同一值只留一条（记全部来源文件 + 行号）；验活见 `references/ai-provider-key-fingerprints.md`；报告按厂商列「文件:行 / 键名 / 长度 / 验活码」。

## 3. 双通道实现要点
**通道 A · KV 上下文**
```
[键名: 0-40 字符前缀 + 敏感词根 + 0-24 后缀] [可选引号] [sep: = := => ||: :] 值
```
值必须写成两个分支：`(引号)(值)(同名引号)` | `(裸值)`。**不能**用 `(?P=q)` 反向引用套住裸值分支——组未参与匹配时该分支静默失败，症状是「JSON 能扫、`.env` 一条都没有」。

**通道 B · 裸前缀**
厂商指纹先跑并占住区间，KV 通道跳过重叠区间（否则同一个 key 报两次，且 `sk-proj-` 会被 `sk-` 通用规则截成两段）。前缀命中时往回看 120 字符，用 `NAME\s*[:=]\s*['"`]?\s*$` 抓变量名当标签。

**厂商词表反推**：`deepseek` `moonshot|kimi` `dashscope|qwen` `zhipu|glm` `doubao|volc` `hunyuan` `qianfan|ernie` `azure` `together` `mistral` `cohere` `stability` `assemblyai` `deepinfra` `ollama|vllm`。

## 4. 过滤器清单（少一条就满屏噪声）
- 占位/示例：`example|xxxx|changeme|your_|todo|null|undefined|placeholder|sample|dummy|test|fake|redacted|***|^0+$|^1+$`
- 明确不是密钥的键：`public_key|publishable_key|captcha|site_key`
- **键名必须以敏感词根结尾**（`key|secret|token|pass|pwd|credential|auth|url|dsn|string`）——不然 minified 代码里 `keyCodes` / `t.key` 全是假阳
- 值噪声：以 `/` 或 `=` 开头、含 `&& || === !== =>`、点分标识符（`Object.create`）、全小写无数字、纯标识符 <24 字符
- 熵阈值：默认 3.0，`--min-entropy` 可调；命中为 0 时先降阈值再怀疑真没漏

## 5. AI key 在真实站点最常漏在哪（按命中率排）
1. `/_next/static/chunks/*.js` 与页面内 `__NEXT_DATA__`（Next.js 的 `env:` 会打进客户端）
2. `.env` / `.env.production` / `.env.local` 部署残留
3. `*.js.map` 的 `sourcesContent`（常带整份未压缩源码）
4. 套壳 GPT 站前端 bundle 里写死的 `Authorization: Bearer sk-...`
5. uni-app / 小程序 `app-service.js`、`common/vendor.js`
6. 错误页、Swagger 示例、调试接口里的默认 key

## 6. Pitfalls
- **行号偏移**：正则若以 `['"\s,{;(]?` 开头会吞掉前导换行，行号必须用 `m.start('key')` 算，不能用 `m.start()`。
- **`(?P=q)` 的坑**：见 §3，裸值分支被静默废掉，症状是「JSON 全中、`.env` 全漏」。
- **展示层脱敏**：6 位以上数字串在 `read_file` / `print` / patch diff 里会变成 `[PWD]`，核对只信布尔（`print('[PWD]' in src)`），别打印被检串本身。
- **别因为单行几十万字符就跳过 bundle**：压缩代码正是密钥所在，靠值过滤器压噪声，不靠行长。
- **`sk-` 通用规则必须排在 `sk-proj-` / `sk-ant-` / `sk-or-` 之后**，否则长 key 被截成半截、厂商也判错。
- **扩展名要显式给**：`.env` 不带后缀名，`--ext` 里必须写 `.env` 才会被 `walk()` 收进来。

## 7. 文件
- `scripts/secret_scan.py` —— 双通道扫描器（本卡的标准实现，可直接跑）
- `references/ai-provider-key-fingerprints.md` —— 19 家厂商前缀 / 长度 / 验活端点 / 状态码语义

## 关联
- `source-leak-hunt`（找 `.env` / `.git` / 备份暴露面）
- `github-secret-hunting`（公开仓库侧 dork + trufflehog）
- `frontend-key-material-replay`（拿到客户端密钥后回放）
