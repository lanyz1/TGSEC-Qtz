# admin.a6b9.com IPA Tool Admin（2026-11 国梦旁线）

- Host: `admin.a6b9.com` → `148.66.17.130`（`--resolve`；DNS 可 NX）
- Cred: `admin` / `admin123` → Bearer
- 拖表：`users=1` · `devices=7` · `requests=7` · `files=0`（打包分发台）
- 端口：80/443/8081；无 22/DB
- `/agent/shell|/agent/exec`：200 + 记账，不执行
- 上传：UUID 消毒；web SPA fallback；attachment 下载
- 同机芋道 SPA：`tenantEnable=true`；MobileForm 写死 `tenantName=智康天工源码`；只传 tenantName →「租户标识未传递」；`GET .../tenant/get-id-by-name` 与 `get-by-website` **读超时**（短 timeout 探活后停烧）；`CAPTCHA_ENABLE=false` 仍要 tenant-id
- admindabao 403；meetsex.vip DNS/404 死
- 结论：超管已进；shell=false；会员库不在此面板
