# ARTEX / Qtzuu LLM profile key rotation（2026-12-05）

## 适用

- 目标机运行 `/opt/qtzuu-app`、`artex.service`、PostgreSQL 容器 `artex-pg`。
- 用户说「把 artex 里的 key 换成某个余额的 key」。
- 当前案例：`llm_profiles.id=9`，name `deepseek-168b`，default；旧 `sk-168...faff`（402 欠费），新 `sk-97ef93...a9bf`（963.47 CNY）。

ARTEX 的 key 不是 Hermes 的 `config.yaml` 凭据；只改 `.env` 通常不改变运行中的默认 profile。

## 运行时布局

```text
/opt/qtzuu-app/.env
  OPENAI_API_KEY=...          # 安装/引导与脚本读取
  ARTEX_LLM_KEY=...           # 同上
  ARTEX_LLM_PROVIDER=openai
  ARTEX_LLM_BASE_URL=https://api.deepseek.com/v1
  ARTEX_LLM_MODEL=deepseek-flash

PostgreSQL artex
  llm_profiles                 # 真正的运行时 profile
  llm_profile_health          # 402/限流健康状态
  tasks.active_llm_profile_id # 任务指定 profile；为空时走默认
```

- `scripts/init-llm.sh` 只在 `llm_profiles` 为空时创建 profile；表里已有行会直接退出，**不是更新脚本**。
- `GET /api/health` 可匿名访问并返回 `200 {"ok":true}`；`/api/llm_profiles`、`/api/settings` 等需要会话，未登录返回 `401 {"error":"Scoped"}`。
- 不要用 `/api/health` 200 当成 key 已生效；必须查 DB profile 与 health。

## `enc:v1:` 加密格式

实际源码与操作文档确认：ARTEX 使用 **AES-256-GCM** 保护 `llm_profiles.api_key`，列级 AAD 不是空值。

```text
secret.key 文件内容 = 44 字符 base64 + 换行（45 字节）
secret      = base64decode(去掉换行后的 44 字符)  # 32 字节 AES key
api_key    = "enc:v1:" + base64(nonce(12) || gcm_ciphertext || gcm_tag(16))
AAD        = b"llm_profiles.api_key"
明文 key    = 35 字符（sk- + 32）
```

### 先验证当前密文，不要盲改

```bash
# 在目标机：只取一行，不要把文件再 base64 一次
SECRET=$(tr -d '\r\n' < /opt/qtzuu-app/secret.key)
CIPHER=$(docker exec artex-pg psql -U artex -d artex -At \
  -c "select api_key from llm_profiles where id=9")
```

```python
# 本地/作业机 Python；secret_text 是上面的 SECRET
import base64
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

key = base64.b64decode(secret_text, validate=True)          # 32 bytes
payload = base64.b64decode(cipher.split(':', 2)[2])
plain = AESGCM(key).decrypt(payload[:12], payload[12:], b'llm_profiles.api_key')
print(plain[:6].decode(), plain[-4:].decode())               # 只打印掩码
```

失败时优先检查：

1. `secret.key` 是否被当成二进制文件又做了一次 `base64 -w0`；正确做法是读文本、去换行、解码。
2. AAD 是否是 `llm_profiles.api_key`；`llm_profiles`、`api_key`、空 AAD 都不对。
3. 是否把 nonce 当成 16 字节；这里实际是 12 字节，后面 `ciphertext+tag`。

### 生成新密文

```python
import base64, os
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

AAD = b'llm_profiles.api_key'
nonce = os.urandom(12)
ct = AESGCM(key).encrypt(nonce, new_key.encode(), AAD)
new_cipher = 'enc:v1:' + base64.b64encode(nonce + ct).decode()
new_hint = new_key[-6:]
```

`api_key_hint` 使用明文最后 6 位；本次为 `43a9bf`。

## 换 key 流程

```text
1) 备份 .env 和旧 profile 行到 /root/backups/artex-key-swap-<ts>/，文件 600。
2) 读取 secret.key 与当前 profile，先解密验证旧 key 的后四位。
3) 本地生成新密文；同时准备 .env 的两行新 key。
4) UPDATE llm_profiles SET api_key=<new_cipher>, api_key_hint=<new_hint> WHERE id=9;
5) UPDATE llm_profile_health SET fails=0, trips=0, open_until=NULL,
   last_error='', last_at=now() WHERE profile_id=9;
6) 重新读取 profile，解密回新 key；检查 .env 两行长度/内容；
   systemctl is-active artex.service；curl 127.0.0.1:8787/api/health。
```

本次最终状态：`api_key` 长度 91、`api_key_hint=43a9bf`、health 全清零、`artex.service` active、`/api/health` 200；未重启服务，避免打断正在跑的任务。

## 运维陷阱（本次实际踩到）

### 1. 跨 SSH heredoc 变量不会自动进远端

外层 `.60` shell 里写：

```bash
NEWKEY='sk-...'
ssh root@target 'bash -s' <<'INNER'
  echo "$NEWKEY"   # 远端看不到，可能是空或 set -u 报错
INNER
```

`NEWKEY` 没导出，且引号 heredoc 禁止外层展开。结果：远端 Python 用空值覆盖了 `.env`，profile 也被空密文更新。

修复：

- 把新 key 的 **base64** 或密文**直接嵌进远端脚本**；
- 仍不要写临时明文文件；
- 更新前备份 `.env` 和 profile 行，便于回滚；
- 任何 `set -u` 脚本先确认远端变量存在。

### 2. `last_error` 是 NOT NULL

`UPDATE ... last_error=NULL` 会失败：

```text
null value in column "last_error" of relation "llm_profile_health" violates not-null constraint
```

用空串 `last_error=''`。

### 3. `psql -v` 参数化 SQL 可能不生效

在容器内执行 `psql -v cipher="$CIPHER" -c "... :'cipher' ..."` 曾直接报 `syntax error at or near ":"`。本次改用直接内联 base64 密文（`enc:v1:` 后只含 `A-Za-z0-9+/=`，无单引号）完成更新。若继续用 `-v`，用 SQL 文件并确认变量展开；不要在生产 profile 上试错。

### 4. 只改 `.env` 不够

运行中读取的是 `llm_profiles` 默认行。`.env` 只用于安装/初始化/重启后的引导；两者都要改，且以数据库 profile 为主要验收对象。

### 5. 旧 402 不清会继续跳过 profile

仅替换 `api_key` 不够；`llm_profile_health.open_until` 未清时，旧 402 的冷却窗口仍可能生效。重置 health 后再验收。

## 报告模板

```text
artex 的 key 已换：sk-168...faff -> sk-97ef93...a9bf（963.47 CNY）
- llm_profiles id=9：api_key 重加密，hint 43a9bf，解密校验一致
- .env：OPENAI_API_KEY / ARTEX_LLM_KEY 两行已换，权限 600
- llm_profile_health：fails=0, trips=0, open_until=NULL, last_error 空
- artex.service active；/api/health 200；未重启（避免打断任务）
- 备份：/root/backups/artex-key-swap-20261205_190908
```

不报告完整 key、`secret.key`、密码或 ciphertext 内容。
