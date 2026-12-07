# 注册闸错误码 / CN 出口 / 壳指纹

## 1. 注册接口错误码（判定当前卡在哪一层）

按校验顺序，出现哪条就说明前面已过：

| 响应 message | 含义 | 下一步 |
|---|---|---|
| `captcha code 不能为空。` / `验证码错误或已过期` | 图形码层 | 重取 captcha，换默认 ddddocr 模型 |
| `姓名与身份证号不匹配` | 实名层 | 换一对真实匹配的姓名+身份证 |
| `邀请码无效，请检查后重新输入` | 已过实名，卡邀请码 | 换码；不要在这个状态上盲爆 |
| `请求过于频繁，请稍后重试` | 频控 | 停 60–120s，之后每次间隔 ≥6s |
| `{"message":"您的 IP: x 已被禁止访问"}` | 该路径 IP 白名单 | 换出口或放弃该路径 |

注册 body（按 bundle 字段名，不同平台字段名有差异，以 `/assets/register-*.js` 为准）：

```json
{"name":"<真名>","phone":"<手机>","id_card":"<18位>","password":"<密码>","invite_code":"<码>","captcha_key":"<key>","captcha_code":"<4位>"}
```

图形码：`GET /api/auth/captcha` → `{captcha_key, captcha_image(data:image/png;base64,...)}`，200x70、4 位数字。

## 2. CN 出口

- 代理池：`https://api.proxyscrape.com/v2/?request=getproxies&protocol=http&country=CN&timeout=5000`（返回 `ip:port` 每行一条）。
- 验证脚本要点：`verify=False`；`timeout=12`；一次并发测完全部；判据 `status==200 and len(text)>2000` 且不是 403 WAF 页。
- 活代理命中率很低（十几条里 1 条可用是正常），拿到后复用同一 `requests.Session`（保持 cookie），别再换。

## 3. 壳（ep5/apg 型）指纹

- dex 里出现：`CFG_ASSET`、`readAsset`、`decryptV1`、`addDexPath`、`PGDX`（magic 80,71,68,88）、`XOR_MASK`。
- 配置：`assets/apg/apg.cfg` 做 XOR 90 后按行读；payload 在 `apg/ab/<n>.bin` 或单个 blob，记录格式 `PGDX + len(4) + seq(2) + segcount(2) + total(4) + iv(16) + AES-CBC 密文`。
- 解密：AES/CBC/PKCS5，key 为代码常量 `KEY`（十六进制全 0 是常见占位/诱饵，真实 key 常由 native 派生），iv 取记录头，解完再 zlib inflate。
- native 侧：`lib*.so` 导出 `ep5_decrypt(JNIEnv*, jobject, byte[] key, byte[] iv, byte[] data)`；capstone 反汇编时 **capstone 6 的架构常量是 `CS_ARCH_AARCH64`**（`CS_ARCH_ARM64` 已不存在），用 `pyelftools` 取 `.text` 的 `sh_addr/sh_offset` 做 VA→文件偏移换算。
- 诱饵特征：backup 目录下 `config_*.json` 声称 AES-256-GCM + 假 checksum，`trace_*.log` 写死假 key/iv；payload 熵 8.0。

## 4. 域名引导 JSON 形态

```json
["https://<h5-1>","https://<h5-2>","https://api.<a>","https://api.<b>","http://<ip>:<port>","https://api.<c>"]
```

- 客户端逻辑：取第一个可用 origin；失败轮换。`api.` 前缀替换 H5 主域。
- 同一份 JSON 常同时镜像在腾讯 COS、阿里 OSS、AWS S3，逐一取、取并集。
