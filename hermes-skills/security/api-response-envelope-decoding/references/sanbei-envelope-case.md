# 三北案：包络前缀长度不定的实录与假阴性回扫

## 1. 形态

响应：`{"code":200,"data":"<base64>"}`。`data` 是字符串 → 一定有包络。

解开一层后拿到的是 **ASCII 文本**，两种结构同时存在：

```
xWxJ82eItzkEnNnFrRGxDS2dBUno0PHz{"abcSwitch":true,"agentId":"1",...}
LlGF3w9SsOprcY0RvMEZ6aDhLTFBrS3siYWJjU3dpdGNoIjp0cnVlLCJhZ2VudElkIjoiMSIs...
```

- 第一种：`<随机前缀>` + **明文 JSON**（`{` 直接出现）
- 第二种：`<随机前缀>` + **base64(JSON)**（`S3siYWJj...` 解出 `K{"abc...`）

前缀长度逐发不同：实测 **0 / 1 / 25 / 28** 都出现过。

## 2. 错误的解码器（造成假阴性）

```python
# ❌ 按「1 字节前缀」切
b = base64.b64decode(data)
json.loads(b[1:])          # 前缀 28 字节时直接失败
```

后果：135 条接口的全量扫描报「明文手机号 0 命中 / 身份证 0 命中 / 未打码真名 0 命中」，
结论写成「服务端序列化层脱敏」——**结论本身对，但当时的证据是无效的**。

## 3. 正确做法

```python
b = base64.b64decode(data + "=" * (-len(data) % 4))
for off in range(49):
    seg = b[off:]
    try:
        t = base64.b64decode(seg + b"=" * (-len(seg) % 4))
    except Exception:
        continue
    i = t.find(b'{"')
    if i >= 0:
        return json.loads(t[i:])
# 也兼容 b 里直接就是明文 JSON（找 b'{'）
```

用 `scripts/decode_envelope.py` 的 `decode_data()`，命中偏移会返回（同接口偏移恒定，可当指纹）。

## 4. 校准点（字段数对不上 = 解码器错）

- `GET /v1/user` 应解出 **61 个字段**，含 `userId` / `username` / `agentId` / `invitationCode`
- `GET /v1/notice` 应解出 `{data:[...],total:N}`
- `GET /v1/bank-user` 应解出 `{data:[],total:0}`

## 5. 重跑后的真结论（别重复劳动）

换正确解码器重跑同一批接口，明文依然 **0 命中**：

- `username` 恒为 `139****2028` 形态（3+4 掩码）
- 同一响应里 `showUsername` 对 token 本人返回全号 `13973002028`
- JWT 内也是全号 → **全号在库，按鉴权序列化**

⇒ 业务脱敏，不是解码错误。判据：**`showUsername`（全号）与 `username`（打码）在同一响应里并存**，
出现即停掉解码/加密方向，换攻击面。

## 6. 附带的基址发现

H5 主 bundle 里 `VITE_API_DISCOVERY=true`，从 COS 拉 `snananaip.json`，内容是**三层 base64** 包着的基址数组：

```
base64 → base64 → base64 → ["https://<ip>:<port>", "https://<api-domain>", "https://<backup-domain>"]
```

⇒ 遇「接口 404」先确认是不是打错基址：同一套业务在多个基址上，路由表可以不一致
（实测代理相关接口在三个基址上全 404）。
