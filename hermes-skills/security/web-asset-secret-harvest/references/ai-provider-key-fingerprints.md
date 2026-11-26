# AI / 云厂商 key 指纹与验活

## 一、有唯一前缀的（裸 key 通道可直接抓）

| 厂商 | 正则 | 典型长度 | 备注 |
|---|---|---|---|
| OpenAI 项目 key | `sk-proj-[A-Za-z0-9_\-]{40,200}` | 116–164 | 主力形态，**任何 64 上限的实现必漏** |
| OpenAI service account | `sk-svcacct-...` | ~110+ | 排在 `sk-` 通用规则之前 |
| OpenAI admin | `sk-admin-...` | ~110+ | 同上 |
| OpenAI legacy | `sk-[A-Za-z0-9]{40,60}` | 48–51 | 老 key；也是国内 `sk-` 族的兜底 |
| Anthropic | `sk-ant-(?:api|admin|sid)\d{2}-[A-Za-z0-9_\-]{40,200}` | 89–108 | `sk-ant-api03-` 最常见 |
| OpenRouter | `sk-or-v1-[a-f0-9]{64}` | 73 | 前缀固定 9 字符 + 64 hex |
| Perplexity | `pplx-[A-Za-z0-9]{40,60}` | 53 | |
| xAI | `xai-[A-Za-z0-9]{60,200}` | 80–86 | |
| Groq | `gsk_[A-Za-z0-9]{40,60}` | 56 | |
| Replicate | `r8_[A-Za-z0-9]{30,45}` | 40 | |
| HuggingFace | `hf_[A-Za-z0-9]{30,40}` | 34–37 | |
| Google（Gemini/Maps） | `AIza[0-9A-Za-z_\-]{35}` | 39 | 前缀 `AIza` + 35 |
| Fireworks | `fw_[A-Za-z0-9]{20,40}` | 31+ | |
| ElevenLabs | `sk_[a-f0-9]{40,64}` | 51 | 注意是下划线 `sk_` |
| DeepSeek / Moonshot / DashScope / Stability | `sk-[A-Za-z0-9]{32,52}` | 35–51 | 前缀不唯一 → 用变量名反推厂商 |

其它常用云/平台：
- AWS AKID：`(?:AKIA|ASIA)[0-9A-Z]{16}`
- GitHub PAT：`gh[pousr]_[A-Za-z0-9]{36,255}`
- Slack：`xox[baprs]-[0-9A-Za-z\-]{10,72}`
- Stripe：`(?:sk|rk|pk)_(?:live|test)_[0-9A-Za-z]{20,99}`
- Telegram bot：`\d{8,10}:[A-Za-z0-9_\-]{35}`

## 二、无前缀族（只能靠 KV 通道 + 变量名）

Together / Mistral / Cohere / Azure OpenAI / AssemblyAI / DeepInfra 的 key 是 32–64 位 hex 或大小写字母，**没有任何固定前缀**。扫这类目标时：
- 必须开 KV 通道（依赖 `*_API_KEY` / `*_TOKEN` 变量名）
- `--min-entropy` 提到 3.6 压噪声
- 单看裸文本无法判定，别把「32 位 hex」当成命中

## 三、验活端点（命中后第一时间跑）

```bash
# OpenAI —— /v1/models 判活最稳
curl -s https://api.openai.com/v1/models -H "Authorization: Bearer $K" | head -c 200
# 额度（新 key 常 401，不代表 key 死，只用 /v1/models 判活）
curl -s https://api.openai.com/v1/dashboard/billing/subscription -H "Authorization: Bearer $K"

# Anthropic —— 没有免计费的 models 列表时用最小 messages 请求
curl -s https://api.anthropic.com/v1/models -H "x-api-key: $K" -H "anthropic-version: 2023-06-01"
curl -s https://api.anthropic.com/v1/messages -H "x-api-key: $K" -H "anthropic-version: 2023-06-01" \
  -H "content-type: application/json" \
  -d '{"model":"claude-3-haiku-20240307","max_tokens":1,"messages":[{"role":"user","content":"hi"}]}'

# Google Gemini / Maps
curl -s "https://generativelanguage.googleapis.com/v1beta/models?key=$K"

# HuggingFace
curl -s https://huggingface.co/api/whoami-v2 -H "Authorization: Bearer $K"

# Groq
curl -s https://api.groq.com/openai/v1/models -H "Authorization: Bearer $K"

# Replicate（注意是 Token 不是 Bearer）
curl -s https://api.replicate.com/v1/account -H "Authorization: Token $K"

# OpenRouter —— 直接回额度：limit / usage / is_free_tier（最好的额度神谕）
curl -s https://openrouter.ai/api/v1/auth/key -H "Authorization: Bearer $K"

# xAI
curl -s https://api.x.ai/v1/models -H "Authorization: Bearer $K"

# Fireworks
curl -s https://api.fireworks.ai/inference/v1/models -H "Authorization: Bearer $K"

# ElevenLabs（header 是 xi-api-key）
curl -s https://api.elevenlabs.io/v1/user -H "xi-api-key: $K"

# DeepSeek / Moonshot / DashScope / Mistral / Together / Cohere
curl -s https://api.deepseek.com/models -H "Authorization: Bearer $K"
curl -s https://api.moonshot.cn/v1/models -H "Authorization: Bearer $K"
curl -s https://dashscope.aliyuncs.com/api/v1/models -H "Authorization: Bearer $K"
curl -s https://api.mistral.ai/v1/models -H "Authorization: Bearer $K"
curl -s https://api.together.xyz/v1/models -H "Authorization: Bearer $K"
curl -s https://api.cohere.com/v1/models -H "Authorization: Bearer $K"

# Azure OpenAI（需要 endpoint + api-version）
curl -s "https://{resource}.openai.azure.com/openai/models?api-version=2024-02-01" -H "api-key: $K"
```

## 四、状态码语义（别把 429 当死 key）

- `200` + 模型/账号 JSON → **有效且可计费**
- `429` → **有效但限流或欠费**，仍然是真 key，报高危
- `401` / `403` → 已吊销或伪造
- `404` → 端点/版本写错，不代表 key 死；换端点重试一次再下结论
- 连接超时 → 出口被 ban，换 egress 再判

## 五、报告中怎么记

一条一行：`provider | 文件:行 | 变量名 | 长度 | 验活码`。同一 key 在多文件出现只报一次，来源全列。值中间打码，正文不含完整 key（除非用户要 `--full` 全量交付）。
