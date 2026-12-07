# 配置仓库字段指南（解密后怎么读）

拿到 `https://cdn.jsdelivr.net/gh/<user>/<repo>/news*.json` 后 clone 整个仓库；这类仓库同时服务多个 App，按文件类型分流：

| 文件 | 结构 | 含义 |
|---|---|---|
| `news*.json` / `news*_pc.json` | `{app, array1[], array2[]}` | `app`=产品名（如 jznm/nypc/nxt/mailian）；`array1`=CDN 镜像；`array2`=该 App 当前 API 域名池 |
| `news*test.json` | `{array2:[测试域]}` | 测试入口（常是 `api002.<平台域>`，独立库） |
| `im.json` / `im2.json` | `{array2:[im api, im file]}` | IM 的 API/文件域（常挂 `*aifacekey.com` 类中继） |
| `jylj.json` | `{ip, loginPort, gamePort, dis}` | 游戏服**裸 IP + 端口**（常与运营方其他业务同机，是内网/主机关联的硬证据） |
| `game8.json` / `web.json` | `{array2:[game/api 域]}` | 另一条业务线的 API |
| `web_new*.json` | `{array2:[...]}` | 新业务线（假交易所/下载站）域名池 |
| `debug.json` | `{iftest, ifdebug}` | 调试/测试模式开关（`yes` = 目标开了调试） |
| `config.xml` / `config2.xml` | 明文 XML | 域名轮换/更新配置 |
| `mfangtv.json` / `url.json` | 明文 | 落地页/跳转 |

## 解密

统一是 `{"__enc_binary": "<base64>"}`，信封 = `version(1)|ivlen(1)|iv|cipherlen(4 BE)|cipher`，AES-CBC/PKCS7，key = SHA256(app-service.js 里的共享密钥)。与 `_enc` 响应同一套，直接复用客户端里的 `decrypt_binary_b64`。

## 服务端下发的配置

`PHP_BOOTSTRAP_PATH`（如 `/Interfaceinfo_news.php`，H5 版带 `_H5`）返回：

```json
{"domains":["..."],"cdn_urls":["..."],"maintenance":{...},
 "app_download_url":"...","app":"jznm","verify_enable":0}
```

- `domains` = 当前域名池（可能与仓库里的 `news*.json` 不同；仓库版本会滞后/超前）
- `verify_enable: 0` = 请求签名不校验 → 明文 JSON 直发测一下
- `app_download_url` 常是 `ss.<域>/news.php` 之类 302 到网盘/OSS 的下载页

## 实测案例（2026-10，appapp8 系）

28 个文件解出 6 个产品的域名：jznm（九州农脉）、nypc、nxt、mailian（脉联）、欧亿假交易所、酒域灵境游戏。其中 `jylj.json` 的 IP 与另一个旁站（拼好Key 平台）完全一致 → 运营方多业务共用主机。

## 坑

- 域名池里的域名**大多数已经死了**（轮换后不清理），逐个探活再决定
- 同一运营方的不同产品**共用配置仓库**，别只解引导里指向的那一个文件
- 域名池里的随机子域（`xionga.<域>` 之类）是客户端随机标签 + 泛解析产物，不是特殊主机
- `verify_enable: 0` 不代表 WAF 也不管：明文 payload 能被 WAF 看见，注入类请求仍建议走加密体
