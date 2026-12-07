# 假阳性判别与耗时神谕（2026-11 实测）

本卡补充 SKILL.md 的**判定层**：四种系统性误判，每种带实测数字。凡是「扫出几百条命中」或「注入疑似成功」的场合，先过这四关再投入。

## 1. 均匀端口分布 = SYN 代理农场，不是服务

真实服务集端口分布必然长尾（80/443 多、6006/8265/2379 少）。**均匀即假。**

实测样本：`k8s_ms.txt` 14,740 条命中，扫 10 个端口（2379/10250/6443/8443/3000/9090/…），**每个端口 1,400–1,700 条（±15%）**。抽样 1,533 条逐条实探：

| 协议 | 应有的身份回显 | 实录 |
|---|---|---|
| etcd 2379 | `{"etcdserver":"3.5.x","etcdcluster":...}` | 0 条 |
| kubelet 10250 | `/healthz` 200 或 `/pods` JSON | 一律 400 |
| apiserver 6443 | `/version` 的 `gitVersion` | 一律 400 / 空响应 |

结论：整份文件作废。GCP `34.36.0.0/16`、`35.190.x`、`35.235.x` 段有 SYN 代理（实测 34.36/16 的 8888 扫描 **99.7% SYN-ACK 假阳性**，HTTP GET 复核后归零）。

## 2. TCP connect 成功 ≠ 服务存在；指纹必须打版本端点

判据永远是**协议层回显**，不是三次握手，也不是 banner/页面文本：

- Docker `/version` 看 `ApiVersion`；etcd `/version` 看 `etcdserver`；Ray `/api/version` 看 `ray_version`；Jupyter 看 `/api/kernels` 是否 200 且 JSON 数组。
- **别按页面文本匹配产品名。** 实测 61 台「Ray」候选（body 含 `ray`）逐台打 `/api/version` → **真 Ray 0 台**。**Ray Dashboard 默认端口是 8265，不是 8888**；8888 是 Jupyter 的地盘。
- Jupyter 假活判别：REST 200 但建 kernel 失败、WS 全 404 = 反代壳（实测 JupyterHub 反代壳 `token=""` 但 WS 404，弃）。批量蜜罐判别要跑「建 kernel → 取 WS → 执行 `id`」全链，只测 REST 会把蜜罐当目标（实测 21 台假 Jupyter 蜜罐群全靠全链筛出）。
- 端口全开（8320–8347 连号）的机器多为训练镜像，别当多服务主机统计。

## 3. 命令注入真伪用耗时神谕（time-based oracle）

**方法**：基线连打 3 次记耗时 → 打 `; sleep 6 ;` 2 次 → 比对。没有秒级偏移就是参数化执行，继续换 key/value/编码变体全是白烧时间。

**实测**：某 SD-Trainer `run_script`（`/openapi.json` 裸奔，源码形态 `--{k} {v}` + 非 Windows `shell=True`）

| 探针 | 耗时 |
|---|---|
| 基线 ×3 | 0.36 / 0.37 / 0.38 s |
| `model_name="x; sleep 6 ;"` ×1 | 0.38 s |
| 键名注入 ×1 | 0.38 s |

→ 注入**不成立**。若真是 `shell=True` 拼接，sleep 6 必然把响应推到 6s+。报告里「`shell=True` 可注入」这类结论，必须用耗时神谕或 OOB 回调证伪一次再采信。

第二个独立否证：项目自身任务表（如 `/api/tasks`）恒空 = 注入的命令根本没进执行队列。

## 4. 写操作类探针：200 变更成功 ≠ 凭据可用

改口令 / 建用户 / 建 token 这类写探针，**必须在另一个会话里用新凭据重新登录自证**。

实测反例：Grafana 8.3.4 `PUT /api/user/password` 返回 200 且回显 `User password changed`，但 `POST /api/login` 对**正确口令、错误口令、不存在的用户**一律返回 `401 {"message":"Scoped"}` —— 登录端点被整体门禁，改出来的口令是废的。

正确做法：改完立刻用新凭据调一次独立接口；不行就换持久化通道（如 `POST /api/auth/keys` 建 `secondsToLive=0` 的 API key），再用 Bearer 直连管理 API 自证。**没复登自证的持久化等于没拿。**
