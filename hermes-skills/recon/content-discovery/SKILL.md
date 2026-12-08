---
name: content-discovery
aliases: ["站活着但找不到后台", "目录爆破全是403", "有没有备份文件泄露", "robots里啥都没有", "有个upload目录"]
description: >-
  站点活着（200/302 到登录页）但入口不明时加载：把目录、后台、备份文件、配置泄露、源码与版本库暴露面扫出来。触发语：「入口在哪」「后台找不到」「有没有备份文件」「目录爆破全是 403」「robots 也没东西」「有个 upload 目录」。
  产出：命中清单（URL | 状态码 | 长度 | body hash | 判定 | curl 复现命令），403 与假 200 都带区分依据。
group: recon
chain_stage: ① 资产与接口测绘·内容发现
absorbed:
  - sensitive-dir-dump（目录与敏感文件支路）
  - dir-bruteforce（ffuf / feroxbuster / dirsearch / gobuster）
version: 1.0.0
---

# 内容发现（目录 / 后台 / 备份 / 配置泄露）

## 一、触发信号

- 站点返回 `200` 或 `302 → /login`，但首页没有任何可用入口：白板/欢迎页/默认 nginx、IIS 默认页、Tomcat 猫页。
- 「后台」找不到，`/admin`、`/manage`、`/login` 全 404 或全 403。
- 报错栈里带路径（`/www/wwwroot/xxx`、`D:\wwwroot\`），要先确认哪些路径真存在。
- 有上传点、导出点、导入点，要问「文件落在哪个目录、备份在哪」。

现场侧：

| 观测 | 取值 | 指向 |
|---|---|---|
| `robots.txt` | `Disallow: /manage/` | 白送的目录线索，先读它 |
| 任意不存在路径 | `200` 且与首页同字节 | SPA fallback 或 catch-all，先建基线 |
| 任意路径 | 全部 `403` 且 body 同字节 | catch-all 403 或 WAF，不是「有目录但没权限」 |
| 响应头 | `X-Powered-By`、`Server` | 决定用哪套定向字典 |
| 报错页 | 相对/绝对路径 | 直接反推目录结构与备份位置 |

## 二、判据

| 档 | 门槛 |
|---|---|
| `entry-confirmed` | `200/301/302` + body 与该路径语义一致（不是 SPA fallback 同字节、不是 WAF 挑战页），且换 UA / 清 Cookie **复现一致** |
| `entry-unverified` | 只有状态码差异（403 vs 404、200 vs 404），拿不到内容证据 |
| `entry-hint` | 只有 server 头、报错栈路径、`robots.txt` 条目、目录命名线索 |
| `false-positive` | historyApiFallback 的整站 200 同字节、catch-all 403、CDN 缓存命中的他站页面、WAF 正则挑战页、`config.example` 这类示例文件 |

硬门槛：**扫之前必须先建两组基线**——一个必然存在（`/`、`/index.html`）和一个必然不存在（`/随机串`）。假 200 的判据是「body hash 与基线相同或长度差 <5%」，不是状态码。

## 三、命令

```bash
U="https://<TARGET>"; OUT="$HOME/eng/$(date -u +%Y%m%d)/web"; mkdir -p "$OUT"
```

### 3.1 基线（不做这步，后面全是假 200）

```bash
for p in / /index.html /favicon.ico /robots.txt "/$(openssl rand -hex 6)" "/api/$(openssl rand -hex 6)"; do
  printf '%-24s %s\n' "$p" \
    "$(curl -sk -o "$OUT/b.bin" -w '%{http_code} %{size_download} ' "$U$p"; md5sum "$OUT/b.bin" | cut -c1-10)"
done | tee "$OUT/baseline.txt"
```

### 3.2 字典分层（L1 浅层 → L2 定向 → L3 行业词）

```bash
# L1：小词表、低噪声、几十秒出结果
ffuf -u "$U/FUZZ" -w /usr/share/seclists/Discovery/Web-Content/raft-small-words.txt \
  -mc all -fc 404 -fs <BASELINE_SIZE> -t 20 -rate 40 -o "$OUT/l1.json" -of json
# L1.5：quickhits 专收备份/配置/隐藏文件
ffuf -u "$U/FUZZ" -w /usr/share/seclists/Discovery/Web-Content/quickhits.txt \
  -mc 200,204,301,302,401,403 -fs <BASELINE_SIZE> -t 20 -o "$OUT/l2.json" -of json
# L2：按指纹定向（用 port-service-fingerprint 的 tech-detect 结果选一套）
#   nginx/php → raft-medium-directories + php 扩展；tomcat → manager/host-manager；spring → actuator/env/heapdump/v3/api-docs；wp/drupal → 各自枚举词
ffuf -u "$U/FUZZ" -w /usr/share/seclists/Discovery/Web-Content/raft-medium-directories.txt \
  -e .php,.jsp,.aspx,.asp,.do,.action -mc 200,301,302,401,403 -fs <BASELINE_SIZE> -t 30 -o "$OUT/l3.json" -of json
# L3：中文后台词 + 行业词（自建，通用字典覆盖不到）
printf '%s\n' admin manage manager console system houtai guanli login denglu backend \
  operator agent merchant settle finance withdraw upload uploads backup db sql > "$OUT/cn.txt"
ffuf -u "$U/FUZZ" -w "$OUT/cn.txt" -mc all -fc 404 -fs <BASELINE_SIZE> -t 10 -o "$OUT/l4.json" -of json
```

### 3.3 备份后缀矩阵（真文件名 → 变形）

```bash
# 先从首页/JS 里抽真实文件名，再套变形——比纯字典命中率高一个量级
curl -sk "$U/" | grep -oE '(src|href)="[^"]+"' | cut -d'"' -f2 \
  | grep -E '\.(php|jsp|aspx|asp|js|json|yml|yaml|xml|conf|ini|bak|zip)$' | sort -u > "$OUT/real_files.txt"
while read -r f; do
  b="${f#/}"
  for s in "" "~" ".bak" ".bak1" ".bak2" ".old" ".orig" ".save" ".swp" ".swo" ".tmp" ".copy" \
           ".txt" ".zip" ".tar.gz" ".tgz" ".rar" ".7z" ".sql" ".gz" ".1" ".%00.png" ".dist" ".inc"; do
    printf '%s%s\n' "$b" "$s"
  done
done < "$OUT/real_files.txt" | sort -u > "$OUT/bak_matrix.txt"
ffuf -u "$U/FUZZ" -w "$OUT/bak_matrix.txt" -mc 200,206 -fs <BASELINE_SIZE> -t 30 -o "$OUT/bak.json" -of json
# 通用备份名（不依赖真文件名）
printf '%s\n' www.zip wwwroot.zip web.zip backup.zip bak.zip db.sql backup.sql data.sql \
  www.tar.gz site.tar.gz 1.zip 2.rar wwwroot.rar www.7z dump.sql \
  .env .env.bak .env.local .env.production .env.dev config.php.bak web.config appsettings.json \
  application.yml application.properties composer.json package.json .git/HEAD .git/config \
  .svn/entries .DS_Store .idea/workspace.xml .vscode/sftp.json \
  | ffuf -u "$U/FUZZ" -w - -mc 200,206,301,302 -fs <BASELINE_SIZE> -t 20 -o "$OUT/common.json" -of json
```

### 3.4 403 与假 200 的区分

```bash
# ① 假 200：长度与基线几乎一致 = fallback，不是目录
curl -sk "$U/<HIT>" | wc -c; grep -o '<title>[^<]*' "$OUT/b.bin"
# ② 403 的真假：全站 403 同字节 = catch-all；不同字节 = 真拦（有内容）
for p in / /admin/ /manage/ "/$(openssl rand -hex 6)"; do
  printf '%-16s %s\n' "$p" "$(curl -sk -o /tmp/o -w '%{http_code} %{size_download} ' "$U$p"; md5sum /tmp/o | cut -c1-10)"
done
# ③ 同一路径换 6 种写法（路径解析差异会翻出真路由）
for v in "/admin/" "/admin" "//admin/" "/./admin/" "/%2e/admin/" "/admin/..;/" "/admin%20/" ; do
  printf '%-18s %s\n' "$v" "$(curl -sk -o /dev/null -w '%{http_code} %{size_download}' "$U$v")"
done
```

### 3.5 递进与复验

```bash
# 命中的目录做第二层（只对确认存在的目录递归，别整站递归把 WAF 招来）
feroxbuster -u "$U/<HIT>/" -w /usr/share/seclists/Discovery/Web-Content/raft-small-words.txt \
  -d 2 -t 20 --rate-limit 30 -C 404 -o "$OUT/deep_<HIT>.txt"
# 每条命中落一条可复现的 curl
curl -sk -D "$OUT/hdr_<HIT>.txt" "$U/<HIT>" -o "$OUT/body_<HIT>.bin" -w '%{http_code} %{size_download}\n'
```

## 四、升级路径

| 拿到什么 | 下一步 | 交给谁 |
|---|---|---|
| 命中后台登录页 | 登录闸与账号面 | `admin-panel-gate` |
| 命中 `/.git/`、`.env`、备份包 | 还原源码/配置 | `source-leak-git-env` |
| 命中 upload 目录且可写 | 上传拿权限 | `upload-getshell` → `memory-shell-implant` |
| 命中 `?file=` `?path=` 类参数 | 文件读取 | `path-traversal-read` |
| 命中 actuator / api-docs | 未授权接口 | `api-docs-delta` → `bfla-vertical` |
| 命中数据库管理页（phpMyAdmin/Adminer） | 弱口令与直取 | `credential-attack` |
| 大批路径全是 403 | 拦截层识别 | `waf-id-baseline` |
| 整站 200 同字节（SPA） | 前端契约 | `js-spa-api-contract` |

## 五、常见假阴性

1. **只跑一套字典就判「没有后台」**：后台路径常在 `quickhits` 与中文自建词里，通用 raft 词表命中率低。三层字典都跑完才算阴性。
2. **`-fs` 基线取错**：动态首页每次长度不同，`-fs` 会把全部结果过滤掉。先连抓 20 次看长度分布，或者改用 `-fr` 正则过滤错误页特征串。
3. **只发 GET**：只接受 POST 的路由会给 405 或 403，看起来像「不存在」。对 `admin/login` 这类路径补 `-X POST -d ''` 再判一次。
4. **WAF 挑战页伪装成 404**：全站同一段 JS 挑战页，所有路径看起来都「不存在」。先判有没有挑战响应头/JS，换 UA 与出口复测，别把它当阴性。
5. **备份文件不在站点根**：`/backup/`、`/static/`、静态资源子域、OSS 桶上常放着整包源码，根路径爆破扫不到。
6. **不递归或只递归一层**：真后台常在 `/console/manage/` 三层深；但递归要控速，否则第一时间被 WAF 封。

## 六、清理与留痕

- 每条命中存三样：`curl` 命令原文、响应头、body 前 8KB（`hdr_*.txt` / `body_*.bin`），报告里的"命中依据"直接引用。
- `baseline.txt` 必须留档：所有假 200 / catch-all 403 的判据都靠它。
- 速率参数（`-t`、`-rate`、`--rate-limit`）与起止时间写进 `scan.log`；被封时记下封禁表现（429 / 挑战页 / 直接 RST）与换的出口。
- 大字典结果只留 json + 命中 tsv，原始 HTML 压缩后归档，别把几十 MB 的 body 塞进报告目录。
- 收工删掉临时 `/tmp/o`、`b.bin`，字典自建的那份 `cn.txt` 留下来给同族站点复用。

## 七、与相邻卡的分工

- `port-service-fingerprint`：上游，负责确认「哪个口是 web」。
- `js-spa-api-contract`：整站 200 同字节、白屏一堆 JS 的场景归它，本卡不还原前端。
- `source-leak-git-env`：本卡负责把 `.git`/`.env`/备份包**扫出来**，还原与取口令归它。
- `admin-panel-gate`：本卡负责找到登录页，登录闸与账号面归它。
- `waf-id-baseline`：本卡遇到全站 403 / 挑战页时转它，识别完再回来扫。
