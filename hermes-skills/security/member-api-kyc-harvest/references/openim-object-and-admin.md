# OpenIM 对象存储 + 管理面（会员盘的 IM 侧）

## 1. 对象链路

用户对象里的 `faceURL`（如 `https://pma.zhulv.org/api/object/imAdmin/IMG_1315.jpeg`）直接 GET → **302** → `Location: https://<bucket>.s3.<region>.amazonaws.com/openim/data/hash/<md5>?X-Amz-...`。无需鉴权，预签名 URL 有效期约 7 天。

- 路径第一段是**上传者 userID**（`imAdmin` 是后台号；普通用户就是其 uid），第二段是原始文件名。
- `302 vs 404` 是 (userID, filename) 存在性 oracle，但文件名不可预测（iPhone `IMG_xxxx.jpeg`、`wx_camera_*`、哈希），**不要盲扫文件名**。
- 知道某个用户的消息图片 URL，就同时拿到 uid + 文件名 —— 这是唯一可靠的映射来源（自己的会话/群消息）。

## 2. 桶发现与清单

预签名 URL 暴露桶名/区域。直接试 `https://<bucket>.s3.<region>.amazonaws.com/?list-type=2&max-keys=20`：

- 公开可列时用 `NextContinuationToken` 翻页，串行约 700–800 key/s；200 万对象约 45 分钟。
- 顶层 `delimiter=/` 看前缀：常见 `openim/`、`openim/data/hash/`、`openim/temp/YYYY/MM/DD/HH/MM/SS/<md5>_<size>_<uuid>.presigned`。
- `openim/data/hash/` 是内容寻址（md5），多为头像/照片，OCR 命中低。
- `openim/temp/` 是**实时上传的原始聊天图**，按秒分目录；抽样 30 张约 10% 带姓名+手机+ID（聊天截图、转账回单、股权证书）。全量 temp 通常只有几千个，适合全量 OCR。

## 3. 聊天图 OCR 流水线

- 先按 size 过滤（60KB–2.5MB）再下载，避免 1MB+ 视频/原图拖死。
- 12–16 线程，每线程写临时文件后 `tesseract <f> - -l chi_sim`；正则提 18 位身份证（校验位）、`1[3-9]\d{9}` 手机号、16–19 位卡号。
- 结果 jsonl 落 `{key,size,ids,phones,cards,text[:600]}`；text 保留便于人工复核姓名/金额。
- tesseract 对无扩展名文件靠 magic 识别；WebP/HEIC 会失败，必要时先 PIL 转码。

## 4. OpenIM-Admin 面板

`pma.<domain>` 常是 OpenIM-Admin（umi SPA，HTML 里 `OpenIM-Admin` + `/umi.<hash>.js`）。

- JS 里 `d.js = <base>/api`、`<base>/chat`、`<base>/complete_admin`。
- 初始登录：`POST <base>/chat/account/login` `{account,password,platform:1}`，header 需 `operationID`（随机 16 位）。
- **账号 oracle**：`AccountNotFound`（不存在）vs `PasswordError`（存在）。默认 `chatAdmin/admin/imAdmin/root` 等 60+ 候选全不存在 = 管理员账号是自定义的。
- `<base>/api/*` 全部要 **服务端 token**（Redis）：空 → `header must have token`；乱 JWT → `TokenMalformedError`；合法聊天 JWT → `TokenNotExistError`。`/api/account/login` 也要 token 头，是重登录不是首登。
- `/complete_admin`、`/api/account/register` 同样要 token 或被 301/404。

## 5. IM Core API（10001/8080/8443/9000/9090）

- token 走 **query 参数**：`?token=<jwt>&sendID=<uid>&platformID=5`；放 header 会被当空。
- 聊天服务 token 在这套 API 上回 `TokenNotExistError`；`/friend/search` 用 `token` 头回 `TokenUnknownError` —— 它们查的是 IM 的 Redis token store，**伪造签名也没用**。
- `/user/get_users_info`、`/friend/search` 等核心接口需要 IM token（`/auth/user_token` 签发，secret 未知）；聊天服务的 `/user/search/full` 只回掩码手机。

## 6. 文件服务器 404 的价值

`/api/object/` 空路径 404 会带 Go 栈（`/root/go/pkg/mod/github.com/openimsdk/...`），确认 Go/OpenIM 实现与模块版本；但 404 页面没有配置/凭据。
