# t-io / tio-im 线格式（源码重建）

来源：gitee `BaiFenZhiSan/tio-im` + `tywo45/t-io`（2017 版源码）。

## 帧格式（TCP）

| 偏移 | 长度 | 内容 |
|---|---|---|
| 0 | 1 | version，固定 `1` |
| 1 | 1 | maskByte：bit7 加密 / bit6 压缩 / bit5 带 synSeq / bit4 4字节长度 / **低4位 = command** |
| 2 | 4 | bodyLen（int32，按 `groupContext.byteOrder`，默认大端） |
| 6 | n | body |

- `TcpServerEncoder.encode` 默认 isEncrypt / isCompress / is4ByteLength = true
- `TcpServerDecoder.decode` **只校验 version 与 command**，不解密不解压 → 明文可直接发

## 命令表（Command 枚举）

| 值 | 命令 |
|---|---|
| 1 | HANDSHAKE_REQ（resp=2，body 为单字节 `-127`） |
| 3 / 4 | AUTH_REQ / AUTH_RESP |
| 5 / 6 | LOGIN_REQ / LOGIN_RESP |
| 7 / 8 / 9 | JOIN_GROUP_REQ / RESP / NOTIFY |
| 11 / 12 | CHAT_REQ / CHAT_RESP |
| 13 | HEARTBEAT_REQ |
| 17 / 18 | GET_USER_REQ / GET_USER_RESP |

## 登录

body = JSON `{"loginname":"<账号>","password":"<口令>","token":""}`

`LoginReqHandler` 只用账号口令或 token 校验，**没有 IP 白名单**（白名单在 HTTP 层）——
理论上说对协议即可绕开 HTTP 层的 IP 限制。

## 实测警告（必读）

对目标 `18.167.105.217:9325/9326` 按上述格式发 handshake `01 01 00 00 00 00`：

```
无响应 / 超时（9326 发完被断）
```

说明该部署是商业版「谭聊」，帧格式或命令表已被改动。下一步必须拿厂商客户端或目标 APK 做差分，
**不要对外宣称"已构造可用登录包"**。本文件只作为格式基线，不是可直接复用的 exploit。
