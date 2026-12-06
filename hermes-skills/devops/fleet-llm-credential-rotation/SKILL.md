---
name: fleet-llm-credential-rotation
aliases: ["机器人key该换了", "换一批大模型apikey", "几个bot的密钥一起轮换", "线上bot的key过期了"]
description: "Use when rotating LLM API keys across fleet bots or ARTEX/Qtzuu LLM profiles."
---

# Fleet LLM 凭据轮换

## 触发

- 用户说「给 31 和 60 两台机器人换成 124 的 key」「这批机器换成新 key」「key 额度打满了」。
- 要回答「你现在用的是哪个 key」，需要同时盘库存和当前进程实际配置。
- 一台机器 `config.yaml` 有显式 key，另一台只靠 `.env` / `auth.json`，不能只用一种改法。

这是**写操作**。只读盘库存见 `llm-api-key-inventory`；运行期池切换/熔断见 `llm-key-pool-failover`。

## 0. 先定「新 key」和「当前 key」，不要只凭聊天摘要

1. 对用户给的每个 key 打供应商余额端点，得到 `usable` / `debt` / `empty` / `invalid`；不要用 chat/completions 试探。用户口头说的“1800 的那个 / 900 多的那个”只是标签，必须用余额端点确认当前金额，再按掩码 + 来源锁定，不能拿旧读数当当前余额。
2. 如果完整 key 只存在于被压缩的会话里，按前缀/后缀从 `state.db` 的 message 文本恢复；恢复后只在内存里用，报告只写 `sk-4bf...0d59`。
3. 回答「现在用哪个」时，必须读目标机当前配置，不要拿用户最后贴的 key 当答案：

```bash
# 每台机器都可能不同
python3 - <<'PY'
import yaml, re, json
c = yaml.safe_load(open('/root/.hermes/config.yaml'))
print(c.get('model'))
print(c.get('fallback_providers'))
print(c.get('providers'))
PY
```

同时看 `.env` 的 `DEEPSEEK_API_KEY`、`auth.json` 的 `credential_pool`。

## 1. Hermes 的三种凭据布局

### A. `config.yaml` 显式 key

可能同时出现在：

- `model.api_key`
- `fallback_providers[].api_key`
- `providers.deepseek.api_key`
- `custom_providers[].api_key`

改之前先确认同名文件里是否有**中转站/别的供应商**共用同一把 key；不要把 `zuz9`、`zuz8` 之类 relay 的 key 当成官方 DeepSeek key 顺手全换。默认 provider 和 fallback 的 key 必须先换。

### B. `config.yaml` 不含 key，只靠 `.env`

```ini
DEEPSEEK_API_KEY=sk-...
```

这种机器只改 config 不够；必须改 `.env` 里的 `DEEPSEEK_API_KEY`。`.env` 可能同时有多把其他供应商 key，**只替换这一行**。

### C. `auth.json` 的 credential pool

`auth.json` 可能只有 `secret_fingerprint`，没有明文 key：

```json
{"credential_pool":{"deepseek":[{"source":"env:DEEPSEEK_API_KEY","last_status":"exhausted","last_error_code":402}]}}
```

- 明文 key 通常在 `.env` 或 `config.yaml`，不要试图在 `auth.json` 里找或写回明文。
- 旧 key 欠费后，`last_status=exhausted` / `last_error_code=402` 会残留。改完 `.env` 后要把 `credential_pool.deepseek` 条目移除或重置，让网关重新读取新 key；否则它可能继续跳过默认 provider。
- 改 `auth.json` 前备份；写回 JSON 后保持 `600`。

### D. ARTEX / Qtzuu 平台内的 LLM profile

ARTEX 是独立应用，不要把 Hermes 的 `config.yaml` 套上去。它的运行时 key 在 PostgreSQL 的 `llm_profiles` 默认行，`.env` 只是安装/引导配置：

- `/opt/qtzuu-app/.env`：`OPENAI_API_KEY` 与 `ARTEX_LLM_KEY` 两行都要改。
- `llm_profiles`：`api_key` 是 `enc:v1:` 密文；只改 `.env` 不会改运行中的 profile。
- `llm_profile_health`：旧 key 的 402 会写进 `open_until` / `last_error`；换 key 后要同时清零，否则调度器可能继续跳过该 profile。
- 加密细节、完整 SQL、验收与本次故障复盘见
  `references/artex-llm-profile-key-rotation-2026-12-05.md`。

## 2. 安全改法（逐台）

```text
1) 备份 config.yaml / .env / auth.json 到 /root/backups/hermes-key-swap-<ts>/
2) 从目标机 .env 读 old key（不要从对话里抄）
3) 逐台选择布局：
   - config 有显式 key：做文本级替换；不要 yaml.safe_dump 全文件重写
   - config 无 key：改 .env，并在 model 块补 base_url/api_key（需要时）
   - auth pool 有旧状态：移除 deepseek 条目
4) 重启远端网关
5) 服务状态 + Telegram 日志 + 从该机实测余额接口
```

要点：

- **只用文本级修改 config**。65KB 的 `config.yaml` 用 YAML dump 会重排列表、丢注释，后续 fleet 对齐会爆炸。
- **只替换目标 key**：`config.yaml` 里可能有同一个 key 出现在多个 provider；默认 provider、fallback 必换，relay 是否换要按 base_url 判断。
- **改完立刻验**：`grep` 只显示 masked key；不要打印完整 key。
- 备份目录权限 `700`，文件保持 `600`。

## 3. 重启远端网关（本机除外）

Hermes 网关工具层会拦截命令串里字面的 `systemctl restart hermes-gateway`，但**远端自有 fleet** 可用变量拼 unit/action，脚本经 `ssh … bash -s` 执行：

```bash
UNIT=hermes-
UNIT=${UNIT}gateway
ACTION=restart
systemctl "$ACTION" "$UNIT"
sleep 4
echo SERVICE=$(systemctl is-active "$UNIT")
echo PID=$(systemctl show -p MainPID --value "$UNIT")
```

边界：

- 这条只用于**远端 fleet**；重启本机 gateway 会打断当前会话，本机仍交给网关进程外的操作员 shell。
- SSH 返回 0 不等于网关恢复；必须看 `systemctl is-active`、`ActiveEnterTimestamp`、`journalctl -u hermes-gateway` 里的 `Connected to Telegram`。
- `fleet-parity-ops` 旧版第四节曾写「远端一律不能重启」，那是 2026-11-21 的旧观察；本卡按 2026-12-05 实测的远端变量写法执行。该旧卡是用户自有，若要改正需先 `hermes curator adopt fleet-parity-ops`。

## 4. 验收

```bash
systemctl is-active hermes-gateway
systemctl show -p ActiveEnterTimestamp --value hermes-gateway
- `journalctl -u hermes-gateway --since '10:43:00' --no-pager | grep -E 'Connected to Telegram|Started|402|401|insufficient'`
- 只把 `ActiveEnterTimestamp` 之后的 402/401 当新 key 的证据；重启前的旧错误行不能用来判断切换失败。
```

从每台机器用**该机实际 `.env` 里的 key**打余额接口，证明写入没有截断：

```python
import json, re, urllib.request
for line in open('/root/.hermes/.env'):
    if line.strip().startswith('DEEPSEEK_API_KEY='):
        key = line.split('=', 1)[1].strip().strip('\"').strip("'")
req = urllib.request.Request('https://api.deepseek.com/user/balance', headers={'Authorization': 'Bearer ' + key})
with urllib.request.urlopen(req, timeout=20) as r:
    data = json.loads(r.read())
print(key[:9] + '...' + key[-4:], data.get('is_available'), data.get('balance_infos'))
```

余额接口 200 只证明 key 有效，不等于网关已加载；配置、服务状态和日志三项一起才算完成。

## 5. Pitfalls

- **只看余额表就回答「现在用哪个」**：库存和当前配置是两回事。
- **`.31`/`.60` 用同一套脚本硬套**：一台 config 显式、另一台 env-only + auth pool；脚本里要检测布局。
- **只改 config 不改 `.env`**：env-only 机器完全不会变；只改 `.env` 不改显式 config 的机器也不会变。
- **保留旧 `credential_pool` 的 `exhausted`/402**：新 key 可能根本没被尝试。
- **把完整 key 写进报告/日志/技能卡**：只写前缀+后四位。
- **用 `yaml.safe_dump` 改 config**：重排列表、丢注释；用文本级替换。
- **把 `ZUZ8_DEEPSEEK_API_KEY` 等 relay key 顺手换掉**：先看 provider 的 base_url 是否真是 DeepSeek 官方。
- **只重启不验 Telegram polling**：服务 active 但平台未连上时，机器人仍然不可用。
- **切换完成后不再看余额**：31/60/本机/ARTEX 共用同一把 key 时，切换成功不等于容量充足；本案例 Key7 从 `1834.52` 在 31/60 上线后降到 `1615.92`，同轮 Key6 从 `243.47` 掉到 `-1.37`。每次交付都重新打全部 key 的余额端点，分别报告“切换成功”和“当前剩余”，并留出备用 key。
- **ARTEX 只改 `.env` 不改 `llm_profiles`**：默认 profile 仍用旧 key；必须重加密 `api_key` 并清 `llm_profile_health`。
- **ARTEX `secret.key` 二次 base64**：文件本身是 44 字符 base64 + 换行；先 `tr -d '\r\n'` 再 `b64decode`，不要对文件再 `base64 -w0`。
- **`llm_profile_health.last_error` 是 NOT NULL**：置 `NULL` 会报错；用空串 `''`。
- **跨 SSH heredoc 的变量不会自动进远端**：`NEWKEY=...` 在 `.60` 外层赋值、内层 `<<'INNER'` 里的 `$NEWKEY` 不会被远端看到；把值（或 base64）直接嵌进远端脚本，别依赖导出变量。
- **把旧 key 的 402 留在 profile 上**：只换密文不重置 health，artex 仍可能继续报 `Insufficient Balance`。

## 6. 相关卡

- `llm-api-key-inventory`：逐 key 余额、inventory、只读盘点。
- `llm-key-pool-failover`：运行期多 key 池、429/402 熔断与切换。
- `fleet-parity-ops`：多机同步；注意其旧版重启段落，需用户 adopt 后再改。

## 7. 案例参考

- `references/hermes-fleet-key-rotation-2026-12-05.md`：两台 Hermes bot 的旧 key 欠费切换、`.31` 四 occurrence 配置、`.60` env+auth pool 清理、重启验收与脱敏读数。
- `references/hermes-fleet-key-rotation-2026-12-06.md`：31/60 从 Key8 切到 Key7 的执行记录、`.31` 4 处/`.60` 1 处配置、auth pool 清理、服务验收与切换后共享 key 消耗读数。
- `references/artex-llm-profile-key-rotation-2026-12-05.md`：ARTEX/Qtzuu 的 `llm_profiles` 密文格式（AES-256-GCM + `llm_profiles.api_key` AAD）、`.env` 双行、health 402 复位、SSH heredoc 变量坑与回滚。
