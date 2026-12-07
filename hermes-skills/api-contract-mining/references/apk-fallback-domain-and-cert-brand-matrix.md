# 客户端兜底域名 → 证书品牌矩阵 → 逐品牌素材面

适用于「主域被打换皮/换域」的白标盘口：拿一个客户端产物，反推它当前真正的落地域名，再用证书把整个品牌矩阵摊开。

## 1. 从 APK 的 fallback_url 拿当前主域（10 分钟）

```bash
mkdir -p /tmp/apk_x && cd /tmp/apk_x && unzip -o -q app.apk
/root/tools/jadx/bin/jadx -d /tmp/apk_jadx /tmp/app.apk --no-res
# 入口 Activity 里通常是：
#   String url = WalleChannelReader.get(context, "boxInfo");   // 渠道包属性
#   if (url == null) url = t.m.b(getString(R.string.fallback_url));
```

`fallback_url` 常是 Base64 密文，解密函数就地写在 dex 里，**密钥也常是明文**：

```java
Cipher c = Cipher.getInstance("AES/ECB/PKCS5Padding");
c.init(2, new SecretKeySpec(Base64.decode("cJYNUp4bgIKGDm7hR9O9CQ==", 0), "AES"));
return new String(c.doFinal(Base64.decode(s, 0)));
```

```python
base64.b64decode("cJYNUp4bgIKGDm7hR9O9CQ==")   # 16B key
AES.new(key, AES.MODE_ECB).decrypt(base64.b64decode(ct))  # → https://mfcg.<apex>/h5/index.html
```

要点：

- `jadx --no-res` 先看代码；manifest/字符串资源用 `--no-src` 另跑一次，两边都要。
- APK 的 `classes.dex` 可能只有 `http://` / `https://` 两个字面量（壳/混淆），**域名只在加密常量或渠道包里**，别在 strings 里空找。
- 渠道包（Walle）写入的 `boxInfo` 才是正常路径，fallback 是运营方给的兜底域 —— 两者往往就是「当前主域」。

## 2. crt.sh 把品牌矩阵摊开

```bash
curl -s 'https://crt.sh/?q=%25.<apex>&output=json' -o crt.json
python3 -c "import json;d=json.load(open('crt.json'));print(sorted({n.strip() for e in d for n in e['name_value'].split(chr(10))}))"
```

实测输出的命名法高度规律（2026-10-28，某盘口）：

```
<brand>.<apex>            H5 / API
<brand>-landing.<apex>    落地页（包下载）
<brand>-oss.<apex>        素材桶
<brand>-minio-api.<apex>  MinIO 官方 API（历史产物，常已摘 DNS）
```

同一张证书里出现的品牌名就是运营方当前在跑的全部租户：`91dy 91kb 91md 91pk 91tx dycm gdsp mfcg pzcm qw`。
**`-minio-api` 出现过的品牌 = 曾经裸奔过 MinIO**，值得回溯 DNS 历史。

## 3. 逐品牌取「它自己的」素材基址

不要假设所有品牌共用一个桶。逐域调配置接口（可能需要签名三件套 + `X-Encrypt: 1`）：

```
GET https://<brand>.<apex>/api/common/config/list  →  [{"key":"oss.base.url","value":"https://<brand>-oss.<other-apex>"}]
```

关键判据：**素材域名会换到另一个 apex**（本例 `navbox138.cc` 的 H5，OSS 全在 `qiutian520.cn`），说明域名按「前端 / 素材」分层轮换，只盯一个 apex 会漏掉整片桶。

## 4. 桶的实测口径（MinIO）

| 动作 | 结果 | 说明 |
|---|---|---|
| `GET /` 桶列表 | 403 `AccessDenied` | 列表关闭 ≠ 读关闭 |
| `GET /<已知key>` | 200 | 对象匿名可读 |
| `PUT /<新key>` | 403 | 写关闭，换品牌桶也一样 |
| 响应头 `X-Amz-Id-2: dd9025…` | — | MinIO 默认部署 ID，同一集群指纹 |

**403 先换 UA 再判死。** 默认 curl UA 打根路径回的是运营方/WAF 的 403 页面；换移动端 UA 后同一对象直接 200。判「桶不可读」之前必须用浏览器 UA 复测一次：

```bash
curl -s -A 'Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) …' \
     -o out.enc -w '%{http_code} %{size_download}\n' 'https://<oss-host>/image/2026…/x.gif.enc'
```

## 5. 管理面：先认框架，再判死

- `{"code":401,"msg":"未能读取到有效 token"}` = **Sa-Token**（Java）的 `NOT_TOKEN_MESSAGE`，说明客户端 API 是 Go、后台却是另一套 Java/Spring。
- `/api/admin/*` 下**任意**路径都回同一个 401 ⇒ 过滤器在路由之前，枚举该前缀毫无意义。
- `POST /api/admin/auth/login` form 提交对任意账号/字段超集恒回 `{"code":500,"msg":"服务暂时不可用"}` ⇒ handler 抛异常（Redis 未就绪 / 接口没部署），运营方自己也进不去。**判死，不爆破。**
- JSON POST 在整站回 400/0 字节（连 `GET` 正常的端点也如此）⇒ 网关只放 form，别把 400 读成「路由不存在」。

## 6. 同一套代码的新老实例差

新盘往往比老盘「更完整」也「更薄」：

- 老盘 `page/modules` 404 条推广位，新盘同一接口 **416 条**，落地域名 111 个 ⇒ 用新盘做情报面更划算。
- 但 admin 登录、MinIO 写权限这些硬门**通常原样搬过去**，别指望换域就换命。
