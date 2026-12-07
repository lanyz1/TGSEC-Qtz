# 源码层暴露面探针（.git 被拦时怎么继续）—— 2026-11-16 xx6 实测

适用：SPA + PHP 后端的目标站，API 面已穷尽（无整表、无 IDOR、无管理端），需要判断「源码/配置是不是就在 web 根」。
核心结论：**.git 被 nginx 硬拦不等于源码不可达——先读 `.gitignore` 确认仓库根和配置文件名，再去找任意文件读/RCE 原语。**

## 1. 三步定生死（5 分钟）

```bash
B=https://www.<目标>
curl -s -o /dev/null -w '%{http_code} %{size_download}\n' $B/.gitignore    # 200 + 小体积真内容 = 仓库根
curl -s $B/.gitignore                                                     # 例：env.php env.system.php
curl -s -o /dev/null -w '%{http_code} %{size_download}\n' $B/.git/config  # 403 = 被规则拦；404 = 真没有
curl -s -o /dev/null -w '%{http_code} %{size_download}\n' $B/env.php      # 200 + 0 字节 = 文件存在且被 PHP 执行
```

判据：
- `.gitignore` 200 且内容是真实文本（几十字节）⇒ **web 根就是 git 仓库根**；内容还直接告诉你配置文件叫什么（本例 `env.php env.system.php`）。
- `.git/*` 403 而 `.gitignore` 200 ⇒ nginx 有 `location ~ /\.git` 之类规则，**不是文件不存在**（真不存在会 404）。
- `<配置>.php` 200 + 0 字节 ⇒ 文件在、被 PHP-FPM 执行、输出为空。DB 凭据就在里面。

## 2. .git 绕过：13 域全试过，全 403（别重复）

已实测无效的变体：`/.git/HEAD`、`/.git/`、`/.git/index`、`/.git/logs/HEAD`、`%2e%67it`、`.%67it`、`%2Egit`、`.GIT`、`.Git`、`/.git//config`、`/.git/./config`、`//.git/config`、`/.git/config?x=1`、`/.git/config%00`、`/static/../.git/config`、`/.git/config/`、`/.git/info/refs?service=git-upload-pack`。
13 个入口域（主域 / api / CF 前置 / 8 个镜像 / center）返回**同一 403 页面** ⇒ 同一套 nginx 模板，换域绕不过去，**不要再刷**。

备份/SQL 变体同样全灭（全部 SPA fallback，或被 `.php` 规则吞）：`env.php.bak|~|.swp|.txt|.old|.save|.orig`、`/data.sql`、`/dump.sql`、`/backup.sql`、`/xx6.sql`、`/backup/`、`/bak/`、`/temp/`、`/www.zip`、`/dist.zip`、`/.env`。

## 3. 拿到读原语后才有意义的三条路（按价值排）

1. `env.php` / `env.system.php` → DB host/user/pass → 直连拖库（本案唯一能拿 100% 的路径）。
2. `.git` → 源码 + 历史提交里的旧密钥/硬编码 key。
3. 上传点：`/api/product/uploadvideo` 之类。**字段名从 `pages-product` / `pages-mine-*` chunk 里取**，别猜——xx6 试了 `file/video/image/upload/images/files/media/img/video_file/upfile/upload_file` 共 12 个字段名，全回「请上传宣传视频/图片」。

## 4. KYC 图与对象存储桶：没有列表就没有枚举

- `authinfo` 回 `sfzz_image`/`sfzf_image` = `/uploads/<16hex>/<md5>.jpg` —— **16 位 hex 目录 + 32 位 md5 文件名，与 uid 无任何映射**，无法按 uid 推算。
- CDN（`xx6.cloud-static.net`）：根 404、`?list-type=2` / `?prefix=uploads/` 全 404（非 S3 语义）、`/uploads/` 直接 **403**（目录列表禁用）。
- ⇒ 「按 uid 枚举全站证件照」不成立；证件照只能逐账号 `authinfo` 取（能取的账号本来就已经有档案）。

## 5. 裸 IP:port → 站点归属：用 center 配置反查

`center_all_sites.json`（每站 `center_domain` + `site_domain` 两组域名单）里就带裸 `IP:port`：

```bash
python3 - <<'EOF'
import json
d = json.load(open('center_all_sites.json'))
for site, cfg in d.items():
    for k, v in cfg.items():
        for x in v:
            if '38.182.151.6' in str(x): print(site, k, x)
EOF
# -> xx1 site_domain 38.182.151.6:8088
```

本轮实测映射：`38.182.151.6:8088` = **xx1** site_domain；`38.182.151.3:8088` = xx4；`38.182.151.7:8088` = 全族 center。
**先认站再用该站账号登**，比拿全族账号盲试 100 次省得多。

## 6. 一句话

`.gitignore` 能读 + `.git` 403 + `env.php` 存在但执行 —— 说明「万事俱备，只差一个读原语」。
此时正确预算分配：80% 找读原语（上传点、storage proxy、SSRF 类接口），20% 验证它；
继续刷 .git 编码变体或 SQL 备份名 = 0 收益。
