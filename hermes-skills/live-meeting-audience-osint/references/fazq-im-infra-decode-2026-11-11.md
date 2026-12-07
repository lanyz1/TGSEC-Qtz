# 发展圈 / fazq 白标 IM：落地页配置解码 + 节点测绘（2026-11-11 实测）

目标盘「国民经济发展」的 IM 是 Flutter 白标（`com.qzwhrdcihp.sorpflymwyc` v1.17.1，fchat + t-io + Zego）。
App 的服务器地址靠**扫描运营方二维码**输入，APK 内无兜底。本文记录从「客服落地页」逆推整个 IM 基础设施的完整链路，以及**最终拿不到 IM 后端**的负结果边界。

## 0. 入口：backData 里的 kefu 字段

会员站 `POST /appai/system/backData` 的 `setting` 里带三条客服/下载地址：

```
ios_kefu      https://ysmlk.wvedkov.cn:8443/api/c/5n6fg6bf
android_kefu  https://ccyvra.cn/fazq.html
app_download  https://dl-gmjj.cyqzo.com/download.html
image_server  https://picc.zzpazx.com          ← 伪装成图床的 App 壳，内联 Get_API_Url
```

`/api/c/<sign_id>` 里的 `5n6fg6bf` 就是 **sign_id**（租户标识），后面所有接口都带它。

## 1. 解 `data_char`：两层混淆（本 session 关键突破）

落地页 HTML 里有：

```html
<script>window.data_char = 'Ã°Â©Ã±Ã£Ã¤Ã¥Ã¬Ã¬Ã¾...'</script>
<script>window.data_ver = '1.0'</script>
```

看起来是乱码，实际是 **UTF-8 被当 Latin-1 读了一次**。解码两步：

```python
raw = data_char.encode("latin-1", errors="strict")     # 得到原始字节 f0 a9 f1 e3 e4 e5 ...
dec = bytes(x ^ 0x8b for x in raw)                     # 第一层：单字节 XOR 0x8b
# 第二层：按对读，每两个字节一组 = (标记, 数据)
out = bytearray()
for i in range(0, len(dec)-1, 2):
    mark, d = dec[i], dec[i+1]
    out.append(d ^ 0x40 if mark == 0x48 else d)         # 'H'(0x48) → XOR 0x40；'I'(0x49) → 原样
print(out.decode("utf-8"))
```

**判据速查**：解完第一层后如果看到 `H;I"H:H(H/H.H'H'H5H/...` 这种「H/I 与其他字符交替」的形态，就是标记位层没剥 —— 按对读、看标记定 XOR。

解开后是完整的节点 JSON：

```json
{
  "zhongguo":  ["esgrii.cn","mkiciq.cn","pcipoo.cn"],
  "jingwai":   ["hsegusdv.com","ysdfneeh.com"],
  "yange":     [],
  "zhongzhuan":["tbhlfi.cn","slknqq.cn"]
}
```

`zhongguo`=国内节点 / `jingwai`=境外节点 / `zhongzhuan`=中转节点。**这是落地页节点表，不是 IM 服务器地址** —— 别混淆。

## 2. 落地页二维码就是「下载页」的短链

页面渲染后有一个 200×200 的 `data:image/png;base64` 图（120×120 的是 App 图标，别拿错）。

```python
from pyzbar.pyzbar import decode
from PIL import Image
decode(Image.open("qr_0.png"))   # → https://ylbfm.ysdfneeh.com/5n6fg6bf
```

**判据：按尺寸筛**（200×200 才是码，120×120 是图标）；页面文案「请用手机相机扫」上方那张就是。

拿到的是**又一个落地页**，不是 IM 服务器 —— 解完会再走一次 `POST /api/app/getinfo`。

## 3. `getinfo` 的签名可以整包重放（关键）

```http
POST https://<节点>/api/app/getinfo
x-sign: 2321ce9dca60031f2b70debf062a75dd
x-version: 2
Content-Type: application/json

{"sign_id":"5n6fg6bf","host_path":"https://<节点>","timestamp":1794320918296}
```

- 缺 `x-sign` 或 `x-version: 2` → `422 Unprocessable Entity`（20 字节）
- **`host_path` 必须与请求的 host 完全一致**，否则 `422 请求拒绝`（4 字节）
- **抓到的 `(x-sign, timestamp)` 整对重放仍然 200 —— 没有时间窗校验**。服务端只验 sign 与 body 的绑定，不验新鲜度。所以只要抓到过一次完整请求，就能无限次重放（本次用一份 11-06 抓的 sign 在 11-11 仍返回 200）。

响应 3,672 字节 `U2FsdGVkX1...` = **CryptoJS AES-CBC（`Salted__` 头）**，解出来是伪装的「App Store 介绍页」（评分 4.9 / 99万+ 评分 / 版本 1.17.1）——**不是 IM 配置**。

解密口令不在 80KB 的 SPA bundle 里（grep `decrypt` / `CryptoJS` / `Salted` 全 0），真正的解密代码在页面末尾那段 **20KB `function a0b(a,b){...}` 混淆块**（obfuscator.io 字符串数组）。
**结论：getinfo 拿到的是营销页，不值得为它逆混淆。**

## 4. 节点测绘：哪些是 API、哪些是中转

| 目标 | 现象 | 判读 |
|---|---|---|
| `www.esgrii.cn` / `www.mkiciq.cn` / `www.tbhlfi.cn` | `Server: ESA`，`/` 900+ 字节诱饵页（内联 `atob` 假 onerror） | 落地页节点 |
| `www.pcipoo.cn` / `www.slknqq.cn` | `/` 直接 404 | 中转/空节点 |
| `eanbj.ysdfneeh.com` | `/api/app/getinfo` 200（带重放 sign） | 落地页 API 节点 |
| `65.75.211.227/228:1443` | HTTPS，**必须正确 SNI**（默认 IP 打会 `TLSV1_ALERT_INTERNAL_ERROR`） | 同一个落地页 API（同 403 WAF 文案） |
| `65.75.211.227/228:8001,8100,8200` | **任意路径都回 912 字节 base64**，解码是 684 字节随机流 | **加密中转代理**，不是 HTTP API，别在这上面找接口 |
| `45.158.20.241` | 22/80/111/443 | 普通落地页主机 |

**判据：`/v2/*` 契约（`login_req`/`register_req`/`sms_code_send_req`…）打在所有已知节点上全是 404 —— 说明这些节点只跑落地页，不跑 IM。**

## 5. 负结果：IM 服务器只能靠运营方二维码

APK `libapp.so`（13MB Dart AOT）里：

```
b'?g='        0 命中
b'applyuid'   0 命中
b'ws://'      0 命中
b't-io'       0 命中
b'serverConnect' 34 命中，其中 pages.serverConnect.form.scan.field.name / scan.field.en
```

→ **只有「扫码」入口，没有硬编码服务器，没有默认地址，没有配置文件兜底。**

t-io 白标 IM 的标准部署形态（同一个 APK 服务任意运营方）：二维码内容 = `http://<IP>:<port>/?g=<群号>&applyuid=&invitecode=`。

**这张二维码只出现在客服聊天/群组里。** 用户明确禁止社工 ⇒ 这条路封死在「拿不到那张图」。

## 6. 本层的方法论沉淀

1. **白标 IM 的落地页是一条独立的、可解码的链**，它给出节点表和下载短链，但**永远不给出 IM 服务器**。别把节点表当 IM 地址去试 `/v2/*`，会白跑。
2. **混淆配置先用「编码往返」试**：`latin-1 encode → utf-8 decode` 能还原被双重编码的中文/JSON；再试单字节 XOR（0x00–0xFF 全扫，判据 = 解出 `{` 或 `[`）；最后才看「标记位 + 数据位」的成对结构。
3. **抓到的签名整对重放，先试一次再说**。很多白标 API 不校验时间戳新鲜度，一份旧签名能用很久。
4. **`x-version` / `x-sign` 这类自定义头是白标 API 的固定门槛**，缺了就是 422（不是 401/403），判据很干净。
5. **`Server: ESA` + 900 字节诱饵页 = 落地页节点**，和「共享边缘节点」是两回事（后者见 `target-origin-cdn-and-apk-triage-2026-11-11.md`）。
