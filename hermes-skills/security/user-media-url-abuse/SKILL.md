---
name: user-media-url-abuse
aliases: ["头像地址能填外部链接", "用户填的图片地址可控", "改个图片地址打到内网", "媒体链接能换成内网地址"]
description: "Use when an app stores user-supplied media URLs."
version: 1.0.0
tags: [pentest, upload, kyc, oss, sts, beacon, phishing, ssrf]
---

# 用户可控媒体 URL 面（KYC / 头像 / 附件）

适用于任何把「用户提交的图片/文件 URL」存进库、再由前台或审核端加载的应用：
国产会员盘、KYC 实名、工单附件、头像、营业执照、聊天图片。

## 先判两件事（决定整条打法）

1. **服务端会不会去拉这个 URL** —— 填 `https://<你自己的落地>` 后看有没有**服务端出口**的请求（无 referer、UA 是 HTTP 库）。
   会拉 = SSRF/元数据/内网，走 SSRF 卡；**不拉 = 只存字符串**，别在 SSRF 上投轮次。
   实测多数 PHP/TP5 会员盘的 `setUserInfo` 只做 `trim` 后入库，不做 URL 校验、不发请求。
2. **谁会打开这个 URL** —— 审核端/运营端页面一渲染，`<img>` 就把请求打出来，**referer 直接是后台面板域名**，附带审核人 IP/UA/时区。这是找后台最快的一条线，比子域爆破和被动 DNS 都快。

## 信标：把媒体字段变成后台发现器

- `setUserInfo`、`avatar`、`attachment`、`idCardFront` 这类字段**常不做 URL 白名单**，任意 `https://` 都能存。
- 填 `https://webhook.site/token/<id>` 或自建 HTTP 落地，等审核/运营页加载 → 读 `referer`、`x-forwarded-for`、`user-agent`。
- **判据**：`referer` 出现一个不在资产清单里的域名 = 后台/审核端入口；再对该域做被动 DNS、证书透明、CF 绕行。
- 审核通过与否**不影响信标**：很多盘提交即过审或定时自动过审，`is_verified` 变 1 不代表有人看过。**以 webhook 命中为准**，不要把「提交成功」写成「已被人看过」。
- 面板若在 Cloudflare 后，用 **referer 暴露的那个国家/运营商的住宅出口**去访问，命中率高于本地直连。

## 上传侧：客户端拿到的 STS 就是攻击面

接口常形如 `POST /<prefix>/oss/sts`、`getSts`、`upload-sign`、`presign`，响应里直接给
`accessKeyId / accessKeySecret / securityToken / bucket / region / dir / publicHost / expiration`。

1. **先用官方 SDK 实测，别手写签名。** 手写 OSS V1 签名在 STS 场景经常 `SignatureDoesNotMatch`
   （`x-oss-security-token` 要不要进 CanonicalizedOSSHeaders 各版本不一致），那是算法错不是权限不足。
2. **端点选错会假失败** —— 响应带 `publicHost` 时必须走 CNAME：

| 端点 | 实测响应 | 含义 |
|---|---|---|
| `oss-accelerate.aliyuncs.com` / `oss-<region>.aliyuncs.com` | `400 PublicEndpointForbidden` | 桶禁公网直连端点 |
| 其它区域 `oss-cn-*` | `403 AccessDenied` | 区域不符 |
| `oss2.Bucket(auth, "<publicHost>", bucket)` | 连接层失败（SDK 拼出 `<bucket>.<publicHost>`） | 少了 `is_cname` |
| `oss2.Bucket(auth, "<publicHost>", bucket, is_cname=True)` | 200，GET 回读一致 | ✅ 正确姿势 |

3. **能力矩阵逐项实测**：LIST / GET 已知键 / PUT 探针 / DELETE 复原。
   写权限必须「PUT → GET 回读内容一致 → DELETE → HEAD 404」闭环；探针 key 自说明（`pentest-probe/delete-me.txt`），报告只写「已验证并复原」，不声称「无残留」。
4. **列桶被拒 ≠ 桶不可读**：公网可读的桶对**已知键**免凭据直取；先拿自己刚上传的键做基线（应 200 且字节数一致）。
5. **键名格式决定能不能枚举**：`<毫秒时间戳>-<8位随机>.<ext>` 不可枚举，别烧轮次；
   `<md5>.<ext>`、自增、日期目录、`<userid>/<file>` 才值得横向。

## Content-Type 走私：存储域 = 品牌域上的免费网页托管

对象的 `Content-Type` 是 **PUT 时写入的元数据**，URL 后缀不参与解析：

```python
b.put_object("path/x.png", html_bytes, headers={"Content-Type": "text/html; charset=utf-8"})
# curl -I 回 Content-Type: text/html —— .png 后缀照样按网页渲染
```

- **价值**：KYC/附件的公网读域往往是运营方自有域名，HTML 挂上去 = 品牌域上的钓鱼页/伪造登录页，可信度远高于外部域名。
- **限制**：`<img src>` 里**不执行** HTML（浏览器按图片解码，只显示裂图）→ 需要一次「查看原图 / 下载后打开 / 新标签页打开」。
  按「需一次点击」定级，**别写成零点击**。
- 上传后 `curl -I` 核对 Content-Type；若 CDN 强改 `application/octet-stream`，换 key 后缀或改用 `publicHost` 直连再试。
- **策略只给 PutObject 时的正确定位**：列桶必 403，随机键不可枚举 —— 不要在列举上继续投轮次；价值在（1）写 HTML 到自有域，（2）已知键免凭据读，（3）转去找同桶读代理或服务端凭据。

## 定级与交付口径

| 结论 | 证据 |
|---|---|
| STS 下发 | 响应原文（AK/SK 脱敏） |
| 可写 | PUT 回读一致 + DELETE 后 404 |
| 可读他人对象 | 已知键 + 免凭据 GET |
| 不可枚举 | LIST 403 + 键名随机格式 |
| 后台域名 | webhook 的 referer |

报告分开写「接口可达 / 有权限 / 已生效」；**不要把「拿到 STS」写成「拿到全桶」**。

脚本：`scripts/sts_upload_probe.py` —— 端点矩阵 + PUT/GET/DELETE 闭环，一次跑完给出每个端点的判定。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `sts_upload_probe.py` | Probe a cloud-storage STS credential across endpoint variants. |

```bash
cd /root/.hermes/skills/security/user-media-url-abuse/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
