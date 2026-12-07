# 分发链形态与分诊

三种形态按出现频率排列；拿到新域名先做形态判定，再决定投入。

## 形态 A：下载页 → IM 后端（无独立 H5）

```
<下载页>  (Vite SPA, 唯一外链 = APK 直链 + /<name>.mobileconfig)
  → APK (<随机或模板包名>)  jadx:
      AppConfig.BOOTSTRAP_URLS = [COS/OSS 上的 <name>-im-domain.json ×2]
      prodFallback = api.<域> / wss://ws.<域>/ws / dl.<域>
  → IM API 未鉴权面: /api/im/app-configs, /api/im/discover, /api/im/legal, /api/ping
      discover 里常是占位 https://www.baidu.com，不是真站
      会员/群/钱包接口需登录；注册要邀请码 register(phone,code,nickname,inviteCode)
```

判据：只找到 IM 后端 + 占位 discover ⇒ 该 App 只承担通讯，资金盘在别的域；继续走形态 B 的描述文件。

## 形态 B：描述文件 → S3/OSS 跳板 → H5 盘

```
<下载页>/<name>.mobileconfig  (plist, PayloadContent[0].URL)
  → https://<bucket>.s3.<region>.amazonaws.com/index.html   (loader 页)
      源码: const TARGET_URL = 'https://www.<真站>/';
  → https://www.<真站>/             (Vue H5，常被 CDN/WAF 按地区拦)
  → api.<真站> / ws.<真站>          (CT 证书可见，同 api/ws 双域架构)
```

判据：plist 的 URL 直接给跳板或真站；真站与下载页品牌可以完全不同（同一 App 复用到多个盘）。

## 形态 C：短域 302 → 随机路径 → 每访客打包壳

```
<短域>/任意路径 → 302 https://<随机>.<xyz>/<随机 4 字母>
  → application/vnd.android.package-archive（不同 UA/Referer 拿到不同 md5）
  → 壳包: 随机 assets 目录 + 小 .so (ep5_decrypt) + 加密载荷
      assets/bankinfo/bank.json + 22 家银行 logo  → 假银行/转账/资金盘 UI
      assets/backup/config_*.json + trace_*.log   → 伪造 AES 元数据（诱饵）
```

判据：纯跳转、无落地页、按访客发不同壳 ⇒ 静态止损，转真机抓包（TLS SNI）。

## 分诊表

| 观察 | 结论 | 下一步 |
|---|---|---|
| 所有路径 302 到同一地址 | 纯跳转域 | 跟 302，不要在跳转域上做攻击面 |
| JS 引用 `*.mobileconfig` | iOS OTA 描述文件 | 直接拉 plist 取 URL（最快） |
| S3/OSS 上「系统加载中」页 | loader 跳板 | 读 TARGET_URL；试同桶其他对象名 |
| APK 里 `AppConfig`/`BOOTSTRAP_URLS` | 自研 IM 模板 | 拉 bootstrap JSON 得 api/ws/dl |
| strings.xml 示例 `api.<模板域>` | 模板默认值 | 不作归属证据 |
| 同 URL 不同 UA 的包 md5 不同 | 按访客打包/水印 | 静态止损，转动态 |
| 字节盾/CF 全 403、empty reply | 按地区 WAF | 记录实测，CN 出口复核 |

## 归属证据优先级

1. CT 证书同一 SAN 覆盖两个域（IM 与 H5 同证书）。
2. `api.`/`ws.` 子域同时存在，且两侧结构一致。
3. 注册商、建站时间、NS 服务商聚类（同一批一次性域）。
4. 页面模板字符串互指（同一 App 名/同一 loader 代码）。
