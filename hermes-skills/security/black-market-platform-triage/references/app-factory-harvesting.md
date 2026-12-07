# APP 工厂横向取包（打包平台 → 全部客户品牌）

黑产常用一键打包平台给每个客户开一个随机字符子域：`<tenant>.<platform>`（pdoob.com / 同类）。后端是自建 path-style S3 网关，**不是 AWS**（AWS 中国区/全球探测均 NoSuchBucket）。

## 1. 枚举全部租户

```bash
# certspotter 比 crt.sh 稳（crt.sh 常 502）
curl -sS "https://api.certspotter.com/v1/issuances?domain=pdoob.com&include_subdomains=true&expand=dns_names"
# urlscan.io 可补 certspotter 漏掉的随机子域
```

实测 pdoob.com 全量 11 个：`colei32x <租户B> gmxkoci <租户A> rsjuwns sguieu vuxniw xoc89-e ysops(管理端)`。

## 2. 一只无鉴权的 /download = 整个客户群的 APK

```bash
curl -sSI "https://<tenant>.pdoob.com/download" | grep -i location
# 302 → /packaging-platform/task_artifact/<tenantId>/<YYYY/MM/DD>/<uuid>-ATASK<ts>.apk?X-Amz-...
curl -sS -L "<该 URL>" -o t.apk    # 200，零凭据
```

- **预签名参数可整体删除**：plain `GET /packaging-platform/<key>` 同样 200（桶策略只授 GetObject）。
- **租户边界 = Host 头**：拿 A 主机读 B 的键 → 403；URL 的 tenantId 与 Host 不一致也 403。
- `HEAD` 被禁（403），只用 `GET`；`?list-type=2` → 403 AccessDenied。
- 打包任务是滚动的：每次 `/download` 生成新包，tenantId 随任务变，可周期性复拉追新端点。
- 租户 DNS 被 EdgeOne 边缘吃掉时用 `--resolve <host>:443:<ip>`（共享 IP，如 43.159.98.72 / 43.159.99.76）。

## 3. 30 秒识别品牌

```python
import zipfile,re
z=zipfile.ZipFile('t.apk'); names=z.namelist()

# --- uni-app ---
for c in [n for n in names if n.endswith('www/manifest.json')]:
    print('name =', re.search(r'"name"\s*:\s*"([^"]+)"', z.read(c).decode('utf-8','ignore')).group(1))
js=[n for n in names if n.endswith('app-service.js') and 'assets/apps' in n][0]
s=z.read(js).decode('utf-8','ignore')
print(sorted(set(re.findall(r'"(/api/[a-zA-Z0-9_/\-{}.]{3,60})"', s))))   # 全端点表
print(sorted(set(re.findall(r'https?://[a-zA-Z0-9.\-]{4,40}', s))))       # 后端域

# --- Flutter（无 assets/apps，有 assets/flutter_assets）---
# packages/<pkg>/ 的包名直接暴露业务库：openim_common = 接了 OpenIM 私聊
# 品牌名在 AndroidManifest.xml 的 UTF-16 串池：
d = z.read('AndroidManifest.xml').decode('utf-16-le', errors='ignore')
print(sorted(set(re.findall(r'[\u4e00-\u9fa5]{2,20}', d))))
```

## 4. 从页面路由判定业务性质

- `pages/product-* / product-order / topup / withdraw / team / equity / subsidy` → 投资返利盘
- `pages/dreamer-apply / offline-salon / meeting-live / team-leader-apply` → 有线下地推、讲师、直播开会
- `pages/mall/*` + `member/package` + `health-coin` → 双币商城盘（见 `dual-currency-mall-scam.md`）
- `flutter_assets/packages/openim_common` → 私聊陪伴型 IM

## 5. 归属纪律

- **打包平台不是归属证据**：同一平台并存资金盘、健康商城、健康 IM、资产盘，客户互不相干。
- 归属看：域名注册批次（同日 + 同注册商）、共用图片 CDN（如 `ysvoke.kkyfl.com`）、后台域名族（`*-ops.top`）、同一租户 ID 家族。
