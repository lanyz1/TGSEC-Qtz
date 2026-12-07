# 证据交付服务与撤场（loot delivery service + teardown）

交付大包（>1GB）给用户时的实操规则，来自 znxsbxz 线（2026-10）。

## 1. 起服务：第一发就用 nginx，不要用 Python http.server
- Python `http.server` 的 Range 并发很脆：多线程下载器（IDM/aria2 类）一发 8 个分片就会出现 `206` + `0 字节` 的空响应，用户侧表现为反复断流。
- **nginx 是正解**：装 `nginx-light`，用独立配置（`-c`）跑，别碰系统站点。
- **必须 `user root;`**：nginx worker 默认降权到 `nobody`，读不了 `/root` 下的文件 → 全站 403（`162B` 错误页）；master 为 root 时 `user root;` 生效。
- 关键配置：`sendfile on; tcp_nopush on; output_buffers 4 256k; worker_connections 2048;` + `location /d/<TOKEN>/ { alias <dir>/; autoindex on; }` + `location / { return 404; }`。
- 验证三件套：索引 200 / `Range: bytes=0-1023` → 206 且 1024B / 错令牌 → 404；再跑 8 线程并发各拉 30MB，看是否 0 失败。
- 起服务实测吞吐参考：本机 loopback 8 并发 ≈ 0.7~0.9 GB/s。
- 令牌：`secrets.token_urlsafe(16)`，存 `/root/.zn_dl_token`，**只放在 URL 路径里**（不放 query，避免日志/Referer 泄露）。

## 2. 中文文件名（要点）
- Python 自建服务：`Content-Disposition` 含中文会抛 latin-1 编码异常，表现为 Range 请求 `000`/`exit 52`。修法：RFC 5987 双写法 `filename*=UTF-8''<urlquote>` + ASCII fallback。
- nginx 无此问题。

## 3. 交付件口径（用户只认"全部"）
- 大库导出必须给**全量**并**自证**：对每个交付包给出「行数 × 列数 + 与另一独立副本（离线库/SQLite）逐表核对差 0」的结论，再给 sha256。
- 提供 `.zip` 与原始 `.csv` 两种入口（Excel 用户要 BOM+UTF-8，不装解压的要 zip），并说明尺寸差异。
- 断点续传命令必须给：`curl -C - -O <url>`。
- 备多个公网 IP 的同一令牌 URL，用户被单 IP 限速时可换前缀。

## 4. 撤场（用户说"清理完整/切换新目标"时）
顺序固定，每步都要回验：
1. **先确认没有活动传输**：`ss -tnp state established '( sport = :PORT )'`，看日志最后外部访问时间；有人在下就先别掐。
2. 关服务：nginx 用 pidfile `kill` master（不要 `pkill -f nginx` 匹配自身），Python 服务用具体 PID；`pgrep -x nginx` 清余党。
3. **令牌销毁**：`shred -u`；然后全局复扫令牌字符串。
   - 扫描**必须限定文本类型和目录**：`grep -rlI --include='*.py' --include='*.sh' --include='*.json' ... <dir> --exclude-dir=<loot_archive>`。
   - **坑**：`grep -r` 扫到多 GB 的 SQLite/压缩包会把整个调用拖到超时（实测 420s 被掐死）。
   - **坑**：Hermes 自己的 `~/.hermes/logs/process-results/*.json` 会记录带令牌的命令行，要 `sed` 脱敏，别漏。
4. **临时服务软件要卸**：`apt-get purge` + `systemctl disable --now`，否则开机自启留一个监听口。
5. 撤暂存副本：交付目录多为**硬链接**（`ln -f`）→ `rm -rf` 只删链接，归档原件无损；删前 `du -sh` 记录，删后 `ls -l` 回验归档原件字节数。
6. 交付/清理脚本归档到 `工具/<用途>_<日期>/`，并在归档根写一份「交付与清理记录」含**重新提供下载的命令**（下次不用重新推导）。
7. 终态核查一次报清：监听 0 / 相关进程 0（用 `ps | grep '[z]n_dl_server'` 方括号技巧避免匹配自身）/ 定时任务 0 / 磁盘 / 归档总量。

## 5. 验证 zip 内容完整性（"这个包是不是完整库"）
- 先看成员命名：MySQL Shell 导出的包常是 `<db>_csv/<table>.csv.zst` —— **成员是 zstd 压缩的 CSV**，按纯文本读会得到假行数。
- 核对流程：`subprocess` 起 `zstd -dc`（Python 3.12 无 zstandard 模块，用 CLI），线程把 zip 成员喂给 stdin，再用 `csv.reader` 数行（不能用 `wc -l`，字段内换行会虚高）。
- 与独立副本（SQLite 离线库）逐表比行数 + 比列数，输出 `233/233 一致 / 差 0` 才算证据。
- 结论要分层：**数据完整 ≠ 库完整**（有没有 DDL、有没有第二/第三个库、Redis 会话、快照时点落后线上多久）。
