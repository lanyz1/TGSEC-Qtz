# 从 bundle 里扫泄漏 key（含 AI 厂商）

## 经典「Generic keys」正则的四个硬伤

社区流传的那条单行正则（一长串键名 + `[a-z0-9_ .,-]{0,25}` + 分隔符 + 引号 + `[0-9a-zA-Z\-_=]{8,64}`）有两个真问题、两个覆盖问题：

1. **值长度上限 64。** 现代 key 早就超了：OpenAI `sk-proj-` 116–164、Anthropic `sk-ant-api03-` ~89–108、xAI ~120、OpenRouter 73。超长 → 闭合引号匹配不上 → **整条不命中**。
2. **值必须被引号夹住。** `.env` 那种 `KEY=value` 无引号形态全灭。
3. **JSON 的引号键打不到。** `{"api_key":"..."}` 里键名和冒号之间隔着 `"`，而分隔符前只允许 `[a-z0-9_ .,-]` → 最常见的形态反而漏。
4. **词表里没有厂商名。** 只靠 `api_key`/`token` 这种通用名蹭，`hf_`、`gsk_`、`r8_` 全部漏。

结论：那条正则真正的资产是**键名词表**，不是匹配逻辑。

## 双通道设计（scripts/secret_scan.py）

**通道 1 — 变量名上下文**：敏感词根（key/secret/token/pass/pwd/credential/auth/dsn/url）+ 可选前后缀 + 分隔符 + 值。
- 值长度放到 8–200，兼容长 key
- 引号可选（`(?:(?P<q>['\"`])...(?P=q)|(?P<v2>...))`），覆盖 `.env`
- 键名必须**以敏感词结尾**（`KEY_TAIL`），否则 `keyCodes`、`api_key_endpoint` 这类误报

**通道 2 — 裸 key 前缀**：不依赖变量名，直接按厂商前缀抓；先跑通道 2 并用 span 去重，避免 `sk-ant-` 被 `sk-` 抢走。

## 噪声过滤（缺一个就误报爆炸）

- `is_noise`：值以 `/`、`=` 开头；含 `&&`/`||`/`===`/`=>`；纯点号标识符（`Object.create`、`l.tokens`）；全小写无数字的标识符
- `PLACEHOLDER`：example/xxxx/changeme/your_/todo/null/placeholder/sample/dummy/test/fake
- `NEG_KEYS`：public_key / publishable_key / captcha / site_key

压缩过的 JS 一行几万字符，上面每一条都是实测出来的（jQuery+Bootstrap+Vue 三件套当干净语料，要求 **0 命中**）。

## AI 厂商前缀表

| 厂商 | 前缀/形状 | 备注 |
|---|---|---|
| Anthropic | `sk-ant-api03-`… | 80+ 后缀 |
| OpenAI 项目 | `sk-proj-` / `sk-svcacct-` / `sk-admin-` | 长 key，必须 >64 |
| OpenAI 旧版 | `sk-` + 40–60 alnum | |
| OpenRouter | `sk-or-v1-` + 64 hex | |
| Perplexity | `pplx-` | |
| xAI | `xai-` | ~80–120 |
| Groq | `gsk_` | |
| Replicate | `r8_` | |
| HuggingFace | `hf_` | 34–37 |
| Google | `AIza` + 35 | 地图/Gemini 共用 |
| Fireworks | `fw_` | |
| ElevenLabs | `sk_` + 48 hex | |
| 国产兼容族 | `sk-` + 32/48 | 靠变量名反推：deepseek/moonshot/dashscope/zhipu/minimax/volcengine |

非前缀型（Together/Mistral/Cohere/Azure 32 hex）只能靠通道 1 的变量名。

## 命中后验活（只读，别刷额度）

```bash
curl -s https://api.openai.com/v1/models -H "Authorization: Bearer $K"
curl -s https://api.anthropic.com/v1/messages -H "x-api-key: $K" -H 'anthropic-version: 2023-06-01' \
  -H 'content-type: application/json' -d '{"model":"claude-3-haiku-20240307","max_tokens":1,"messages":[{"role":"user","content":"hi"}]}'
curl -s "https://generativelanguage.googleapis.com/v1beta/models?key=$K"
curl -s https://huggingface.co/api/whoami-v2 -H "Authorization: Bearer $K"
curl -s https://api.groq.com/openai/v1/models -H "Authorization: Bearer $K"
curl -s https://api.replicate.com/v1/account -H "Authorization: Token $K"
curl -s https://openrouter.ai/api/v1/auth/key -H "Authorization: Bearer $K"   # 直接回 limit/usage
curl -s https://api.x.ai/v1/models -H "Authorization: Bearer $K"
curl -s https://api.elevenlabs.io/v1/user -H "xi-api-key: $K"
curl -s https://api.deepseek.com/models -H "Authorization: Bearer $K"
curl -s https://api.moonshot.cn/v1/models -H "Authorization: Bearer $K"
```

判据：`200 + 模型/账户列表` = 有效；`429` = 有效但限额/欠费（也是真 key）；`401/403` = 失效。

## key 最常漏在哪

1. `/_next/static/chunks/*.js` 与 `__NEXT_DATA__`（Next.js `env:` 会打进客户端）
2. `.env` / `.env.production` / `.env.local`（直接 `https://host/.env` 先试）
3. `*.js.map` 的 `sourcesContent`（整份源码，key 原样）
4. 套壳 GPT 站的前端 bundle（`Authorization: Bearer` 写死）
5. `uni-app` 的 `app-service.js` / `common/vendor.js`
6. 错误页、Swagger 示例、调试接口的默认 key
