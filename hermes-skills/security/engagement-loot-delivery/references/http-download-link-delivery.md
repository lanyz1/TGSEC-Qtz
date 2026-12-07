# 大包交付：HTTP 下载链接（本机公网 IP 直发）

适用：交付包大过聊天单文件上限（Telegram 50MB），又没有分卷十几卷的耐心 —— 用户常说
「**弄成下载链接的**」。前提是执行机有公网 IP（VPS 常带多个源 IP，可当备用入口）。

**绝不把 loot 上传到第三方匿名转载盘 / 在线抓取服务** —— 那等于把目标数据交给第三方存一份，
也会让「谁在拉这个包」脱离你的日志。链接只能落在你自己的机器上。

## 步骤

1. **挑包**：选主交付件（全量 CSV/库的 zip），报出**字节数 + sha256**。
   同通道可以再挂第二个包，但一次一个文件（服务只发布单个文件，最容易守住边界）。
2. **起服务**（随机令牌路径，脚本见 `scripts/ranged_download_server.py`）：
   ```bash
   python3 scripts/ranged_download_server.py <包路径> 18888
   ```
   用后台方式启动（`terminal(background=true)`），它是常驻服务、不退出，所以**不要**加
   `notify_on_complete`；也不要塞 `nohup/setsid`（前台命令里的后台包装会被工具拒）。
3. **四口径验证，缺一不可**（都本地可做）：
   - `curl -H 'Range: bytes=0-1023'` → `206` + `Content-Range: bytes 0-1023/<总字节>`
   - `curl -I` → `200` 且 `Content-Length` == 盘上 `stat -c%s`
   - 错口令路径 → `404`（证明授权分支真的生效，不是全放行）
   - **逐个公网 IP** 各打一次（同一路径换 IP）→ 报「N 个 IP 全 206」
4. **给用户的正文**：主链接 + 备用 IP 同路径 + 续传命令 + sha256 + 一句「下完告诉我，我关服务作废令牌」。
   ```bash
   curl -C - -O http://<ip>:<port>/d/<令牌>/<名字>.zip
   ```
   链接里的文件端口径随意（handler 只认令牌前缀），但**中文名要 percent-encode** 才好看又可用。
5. **交付后收尾**：`ss -lptn | grep <port>` 拿真身 PID → `kill`；删令牌文件；接入 `dl_access.log`
   就能看出用户何时开始拉、拉到多少字节。

## 坑

- **非 ASCII 文件名直接把连接打死**：`send_header("Content-Disposition", 'attachment; filename="中文.zip"')`
  抛 `UnicodeEncodeError: 'latin-1' codec can't encode characters`，异常在响应体之前抛出 ⇒ 客户端只看到
  `Empty reply from server`（curl exit 52），**看起来像网络/防火墙问题**。修法 = 头里同时给 ASCII 回落名和
  RFC 5987 的 `filename*=UTF-8''<percent-encoded>`。
- **诊断顺序**：同一端口打错路径若返回 `404`，说明监听 + 外部可达都没问题，故障在 handler ⇒ 前台
  `python3 -u <server> <port>` 重跑、复现一次、读 traceback（后台跑的输出要 `process(action='poll')` 才看得到）。
  别先去查防火墙、别先怀疑 IP。
- **不要用 `SimpleHTTPRequestHandler` 手搓授权**：它的 `translate_path` 返回值只有在目录列表代码里
  被 `os.path.isfile` 挡一次，`/d/<令牌>/<不存在的文件>` 会 200 空体。写死单文件的 handler 更短更稳。
- **`python3 -m http.server` 不支持 Range** ⇒ 没有断点续传，1.5GB 中途断线就得从头再来；
  GB 级交付一律用带 Range 的这个脚本。
- **外部第二视角**：想证明「外网真能下」最好从自己另一台机器打一发。若那台机器不可达（超时/已停），
  **不要**改用第三方在线抓取服务去「验可达」—— 那会把整包经第三方拉一遍。直接如实说「外部视角没测到，
  打不开告诉我换 IP/端口」，并给用户备用 IP。
- 后台服务的 PID 陷阱：工具的后台包装会另起子进程，杀掉包装 PID 后端口仍被占 —— 以
  `ss -lptn` 里那个 PID 为准，杀完再 `ss` 回验为 0。
