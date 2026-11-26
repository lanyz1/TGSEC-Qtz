# WebSocket 握手梯度探测

不需要 socket 客户端，先用 curl 把服务端的鉴权模型问出来。

## 为什么 HTTP/2 拿不到

Cloudflare/ALB 的 WS 端点对 HTTP/2 请求统一回 `426 Upgrade Required`。必须 `--http1.1` 才会进入升级分支，然后服务端才按业务逻辑回 400 并点名下个参数。

```bash
curl -s -i -N --http1.1 \
  -H 'Connection: Upgrade' -H 'Upgrade: websocket' \
  -H 'Sec-WebSocket-Version: 13' \
  -H 'Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==' \
  -H 'Origin: https://<app-host>' \
  'https://<ws-host>/ws'
```

`Sec-WebSocket-Key` 必须是合法 base64（16 字节），随便填会先被 400 打回。

## 错误梯度 = 鉴权模型

按返回顺序补参数，每次都换一个新信息：

| 回包 body | 含义 | 下一步 |
|---|---|---|
| `426` | 用了 HTTP/2 | 加 `--http1.1` |
| `Missing roomId` | 要订阅房间 | 补 `?roomId=` |
| `Missing token` | 有房间鉴权 | 补 `?token=` 或 `tokenData`/`tokenKey` |
| `Invalid key` | key 被服务端校验 | 回到 bundle 找签发接口 |
| `101 Switching Protocols` | 进去了 | 发 join 帧 |

**别把 `Missing xxx` 当成终点**——它是服务端在替你列参数表。

## 常见的 token 拆分形状

- `?token=<jwt>` 单值
- `?tokenData=<base64(JSON)>&tokenKey=<key>`：data 里带 `{rooms:[...]}`，key 是服务端签的校验值
- socket.io：`/socket.io/?EIO=4&transport=polling` 先拿 sid，再在 `40/nsp,` 帧里带 auth

前两种都要找**签发 REST**：

```bash
grep -oE '.{200}(joinRoom|tokenData|tokenKey|initSocket|socketToken).{200}' *.js
```

典型签发调用：`POST /xxx/manage/load?tab=initSocketRooms` body `tab=initSocketRooms&businessId=<id>`。
**businessId 是调用方传的 → 立刻做 BOLA 测试**：换一个 id，看返回的 rooms 是否跟着变。

## 连上去之后

```python
# pip install websockets
import asyncio, websockets, json
async def main():
    url = 'wss://<host>/ws?roomId=bus_r_1&tokenData=...&tokenKey=...'
    async with websockets.connect(url, origin='https://<app-host>') as ws:
        await ws.send(json.dumps({'action': 'join'}))
        for _ in range(5):
            print(await asyncio.wait_for(ws.recv(), timeout=20))
asyncio.run(main())
```

先发 `{"action":"join"}`（或客户端 bundle 里 `onopen` 实际发的那一帧），再读广播。

## Pitfalls

- **`Origin` 要带。** 很多 Worker 用 Origin 做第一道；不带会得到与鉴权无关的 403。
- **`--max-time` 必设。** 握手成功后 curl 会一直挂着读帧，不设超时会卡死脚本。
- **400 的 body 是纯文本，`head -6` 会截掉正文。** 只取 header 时会误判成「什么都没说」，把 `-i` 和 body 一起看。
- **房间名可枚举不等于可订阅。** 先确认 key 是每房间签发的还是全局常量；只有全局常量才能伪造。
