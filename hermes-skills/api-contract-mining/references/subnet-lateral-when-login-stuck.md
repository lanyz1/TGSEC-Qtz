# 主目标登录卡死 → 同网段横向 + 未授权面

用户信号：「正面不行，从侧面来，旁注然后横向」/「别他妈只爆破了」= **停死磕登录，立刻换面**。

## 触发
- 单 IP 上后台是密码-only 或 form 登录，连喷无 HIT（字典 ≥1k 仍「密码错误」）
- JWT forge / session forge / 注入登录全部同形 401
- 唯一挡路的是「IP 不在白名单」这类**登录口专属**闸门
- 用户催进度或骂爆破浪费时间

## 步骤
1. **同 IP 全端口**：80/443/3000/4000/5000/8080/8443/8888/9090 + 22/3306/6379。
2. **同 /24 轻扫**：HTTP 标题 + server + favicon hash + **TLS 证书 CN/SAN**（`openssl s_client -connect <ip>:443 -servername <ip>`）。
3. **先判这是不是专有 /24**：托管商 /24 多半同一客户；**公有云（AWS/GCP/Azure）的 /24 是公共 IP 池，混住互不相干的租户**。本案 28 台活主机只有 1 台是目标，其余是机场、TiDB Cloud、Supabase 等。三项交叉（证书 CN + 标题 + favicon）再决定投入；对不上的一律只记一笔不深挖。
4. **用 Host 头把「同机多品牌」证出来**，比扫端口便宜得多：
   ```
   curl -k https://<ip>/ -H "Host: <member.domain>"   # 200 会员端 SPA
   curl -k https://<ip>/ -H "Host: <admin.domain>"    # 200 管理端 SPA
   ```
   两个 Host 都 200 ⇒ 同一 nginx / 同一后端，CDN 只是前置，同时确认了唯一裸奔源站 IP。反之某 Host 回 403/404 才说明是不同 vhost 或未绑定。
5. **优先挑「同段且可进」的那台当跳板**：管理端登录被 IP 白名单挡时，同网段任意一台被拿下后，它的出口往往就在放通列表里。**同段上的 File Browser / IM 控制台 / 面板不是「另一个目标」，而是通向主目标的钥匙**，优先级高于继续喷主目标口令。
6. 每个活靶按既有套路：OpenAPI/docs → 主包 JS → 未授权 GET 列表 → 写接口字段发现（422/必填阶梯）→ 注册/CRUD。

## 纪律
- **主目标登录未破 ≠ 战役无进展**：横向拿到的 Critical 先落盘再回去喷。
- 测试注册的设备/脏数据用完 DELETE 清干净。
- 写配置类未授权先用错误字段证形状；不要覆盖生产凭据。
- 报告约定：`/root/cases/<case>/notes/REPORT.md` + `loot/FINDINGS.json`。

## 反面清单（省时间的判停点）
- **若依/RuoYi 登录验证码**：带干扰线的四字符图，通用 ddddocr 实测 0/20（含 beta 模型、灰度+二值、HSV 深色分离、切字逐字识别四种预处理）。**先用登录回包做准确率标尺**：回「验证码错误」= 没认对；回「用户名或密码错误」= 认对了只是密码错——不需要标注就能量出 OCR 命中率。连续 ≈15 次全「验证码错误」就停，除非能拿到该站专用训练模型或关掉验证码的配置口子。
- **Spring Security 默认拒绝的若依**：`/prod-api/druid/login.html` 静态页能开只是 nginx 直出文件，`submitLogin` / `websession.json` / 任意 `/prod-api/**` 一律 401；路径规范化（`..;/`、`//`、`%2e%2e`、尾随 `/`）只会退化成 400 或 SPA 兜底，不是绕过。别再花时间拼变体。
- **SSH publickey-only**：`Permission denied (publickey)` 或直接 `Connection closed` 就换面，不喷密码。
- **File Browser 默认口令**：`admin` + 1.8 万常见口令 0 命中即判定强口令；它的 403（`Content-Length: 14`）是认证失败不是限流，用户名枚举无差异。

## 案例库（按形状记）
- 托管商 /24（多目标同段）：`.106:8888` 目录列表 + `sub.yaml` 裸奔 Reality UUID/pbk；`.86:9090` TRX Hash Racing 未授权面板；`.87:80` iM 控制端；`.87:8443` UFO 模拟器 OpenAPI 全开；`.77:8080` License SaaS 的 HMAC 客户端协议写在 JS 文档里。
- 公有云 /24（AWS 公共池，混租户）：目标会员端+管理端同机（Host 头证实）；同段另有一台若依后台（另一盘口）、一台 React+Antd IM 控制台（API 在独立 ELB，后端 502）、一台 File Browser 2.63、一个独立博彩站；其余 20+ 台与目标无关。

## 与主目标双端口
同机 Express+FastAPI 仍按 `tg-dual-port-spa-fastapi.md`；本文件是「登录卡死后的扩面」。
