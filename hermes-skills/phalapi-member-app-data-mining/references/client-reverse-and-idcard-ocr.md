# 客户端逆向与证件 OCR

## Flutter 包

1. `unzip` 后抽 `lib/arm64-v8a/libapp.so` + `libflutter.so`。
2. `blutter.py <libapp.so> <out>` 还原 Dart 层；重点搜 `?s=Class.Method`、`app/services/api_service.dart`。
3. Dart 层常**没有**签名算法：签名在网易易盾等原生壳（`libnp_protect_res.so`）。不要在 Dart 层硬找 sign；SMS 签名的组合爆破（md5/hmac/时间戳/设备号几百组）基本全灭，别耗。

## 原生 IM 包（Telegram 魔改）

1. `jadx -d out --no-res app.apk` 整包可能 Zip 报错 → 改 `jadx -d out --no-res classes.dex` 逐 dex 解（2k+ 类可正常出）。
2. 重点包：`com.<vendor>.newui.util`（`LogUpLoad` 里的日志上传 URL、埋点）、`BuildVars`（COMPANY_TAG/DC 配置）。
3. APK 里的后端域名大多已死（换盘常态）；死域只记关联，不恋战。日志上传接口若是第三方收集器，别当主入口。
4. `libtmessages*.so` 只含 `127.0.0.1` 之类，DC IP 不在字符串里，别指望 grep 出来。

## 证件 OCR 流水线

- 输入：`cor_id` 越权拿到的全量 URL（实测 56 万条）。
- 几何筛：横版、宽高比 1.2–1.85、文件 >60KB，先筛出候选（约 17%）。
- 下载池与 OCR 池分离；**10 个下载线程是甜点**（32 线程反而被 CDN 限流降速）。
- 亮度预筛只测**中心区域**并 autocontrast：全局亮度会把黑底/暗光证件整批误杀（实测一张黑桌面上的身份证白像素比 0.00 被丢）。
- OCR 阈值先 0.32 再降到 0.12 补暗光；两轮结果 union 去重。
- 输出：姓名/证号/地址/签发机关；18 位证号做校验位过滤，只留合法号。

## 名册 ↔ 证件匹配

- 名册（uid+姓名）与证件库（姓名+证号）按姓名分组：**双方都唯一**才连，同名多证件/多名册同名一律跳过。
- 实测 35,401 名册 × 19,199 证件 → 2,428 条 uid↔证号↔地址，误配率可控。
- 匹配结果单独建表（如 `roster_id`），不要覆盖原始 account 表。
