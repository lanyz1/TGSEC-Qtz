# GCP 权限面探测与判定陷阱（实测记录）

适用：拿到一份云凭据/一组 SA key 后，要判断「能做什么」而不是「看起来能做什么」。
本页每一条都来自判错之后的反向确认，不是推理。

---

## 0. 顺序错了会白跑：先读 IAM 策略，再测 key

`cloudresourcemanager v1 projects.getIamPolicy` 只要一份有效 token 就能拿全量 role→member 映射（实测 200）。
先出这张表，再决定测哪把 key。

反向做法（把目录里 12 把 SA key 逐把拿去打 `instances.create`）实测 **12/12 全 403**，纯浪费额度。

判读要点：
- `roles/owner` 往往只绑极少数 SA；能开机的是 `roles/compute.admin` **+** `roles/iam.serviceAccountUser` 这一对
- `roles/iam.serviceAccountTokenCreator` 常常全项目只有唯一一个主体 —— 找到它比找到 owner 更值钱（能仿冒任意 SA）
- **IAM 里列出的 SA ≠ 你手里有它的私钥**。把 IAM 成员列表和 `sakeys*/`、`*.json` 目录做交集，先看交集再动手

---

## 1. 「非法请求体探权限」的致命前提（本类任务最大坑）

对 `instances.create` 传空 body / 缺 `resource` 字段 → 返回 `400 Required field 'resource'`。

这个 400 出现在**鉴权之前**（参数校验先行），所以 **400 不代表有权限**。

正确做法：换**完整合法 body** 重打同一条
- `403` → 真没权限
- `200` / 返回 operation → 有权限

本案例的实际差别：空 body 探出「3 把 key 有 compute 写权限」，改完整 body 实打 → 12/12 全 403。
结论从「能建 GPU」翻成「建不了」，全因这一步探针不严谨。

通用规则：只有当你确认**参数校验发生在鉴权之后**，「非法请求体」才能当权限 oracle；不确定就一律用完整 body。
同理适用于 `setMetadata`（需先 GET 拿 fingerprint，fingerprint 不对会被参数层挡，别误读成没权限）。

---

## 2. `curl -o file` 的陈旧文件陷阱

`curl -s -o /tmp/x.json` 在连接失败（exit 7 / http_code `000`）时**不截断**已存在的文件。
下一次读 `/tmp/x.json`，读到的是**上一次**的内容 → 把旧响应当成新响应判定。

本案例直接踩中：把缓存下来的「拒绝读 /etc/passwd」响应当成本次目标已被加固，得出相反结论。

修法（任选）：
- 每轮探测前 `rm -f <out>`
- 每轮用唯一文件名 / `mktemp`
- 用 `-w '%{http_code} %{size_download}'` 建判据，只认「本次真的写入了」

同源坑：脚本里先 `curl` 再 `cat` 同一个文件，网络失败时 `cat` 成功 → 退出码 0 → 上游误判「探测成功」。

---

## 3. masscan 的 `-oG` 只在收尾写盘

扫描进行中 `-oG` 文件是 0 字节，**不代表 0 命中**。等进程退出码 0 再读，或另存 JSON 版本边扫边看。

---

## 4. GCP 前端（GFE）段的 SYN 假 open

masscan 扫 Google 前端承载段时会报海量「开放」，真实 TCP connect 全是超时/拒绝。

本案例两轮实测：
- `35.192–35.227` 段 209 命中 → 复验全部假阳性
- `34.36.x` 类段（OPEN_EOF）→ 假阳性
- 真 GCE VM 更常见于 `34.66–34.71`、`35.184–35.199`

判定流程：masscan 单段命中数高得离谱（几百/段）→ 先抽 20 个做真实 TCP connect 复验，再决定要不要继续打。别把 209 个假 open 当 209 个资产写进战报。

---

## 5. 判断 sshd 认不认口令：一行，别先爆字典

```sh
ssh -v -o PreferredAuthentications=none -o BatchMode=yes user@host 2>&1 \
  | grep 'Authentications that can continue'
```

只回 `publickey` → 口令爆破**完全无效**，直接换路径（metadata `ssh-keys`、IAP tunnel、串口、计划任务）。
回 `pass` 与 `word` 两个词并列出现（密码认证开放）→ 才值得上字典。

这一步 5 秒，能省掉几百次必然失败的登录（以及触发的告警）。

---

## 6. 读串口 / 读 Terraform 产物比猜密码便宜

- `compute.instances.getSerialPortOutput` 只需读权限（compute.viewer 级）。GCE 启动日志常含：镜像名、初始化脚本、SA email、挂载信息、偶发明文口令
- Terraform 状态/产物更直接：`metadata.yaml` 里的 `admin_password` 常常就是实例 ID 或可推导的生成规则
- 但注意「有密码」≠「能登」：管理口未开放 / sshd 禁口令时，明文密码也是废纸。先把认证面确认完（见第 5 条）再为密码投入

---

## 7. GKE Windows 节点 ≠ Linux 节点（取证差异，打法直接失效）

- `kube-env` metadata 里**没有** `KUBELET_CERT` / `KUBELET_KEY`（Linux 节点池有）
- `kubeconfig` metadata 指向 `gke-exec-auth-plugin.exe`，走 exec 认证，拿不到静态 client cert
- → 「抓 kube-env 换 kubelet 证书」这套在 Windows 节点池上**整条失效**
- 节点本地管理员口令在集群 `kube-system` 的 `gke-windows-passwords` Secret 里，不落实例 metadata
- 仍然可读的面：`10255/pods`（200，能拿到 Pod/镜像/卷/env 全量 spec）、`10255/metrics`；`10255/logs` 常返回 `Debug endpoints are disabled.`
- 没有该集群的 kubeconfig 时，10250 只认 cert，10255 只读 —— 端口全开也不等于可写

---

## 8. 要拿某个进程的云身份，先搞清楚它是怎么拿凭据的

GCE 实例上的进程走 `google.auth.default()` → metadata server → **实例 SA 的 token**。

推论：节点上跑着 `xxx@project` 的 workload，就等于该进程内存里有那个 SA 的 token。
所以瓶颈永远是**执行点**（RCE / 任务注入 / 计划任务），不是「怎么拿到凭据」。
别在凭据获取上重复劳动 —— 先证明能不能在该机上执行任意命令。

---

## 9. 任务队列注入前，先证明参数是否可控

看到 `subprocess` / `Popen` 不等于 RCE。逐条查参数来源：

- 列表形式 `Popen([bin, arg1, arg2])`：只有 bin 或某个 arg 是**请求可控**才成立
- 字符串拼接 `Popen(["powershell", "...\"{0}\"".format(user_value)])`：才可能命令注入
- 路径来自 `get_temp_file_path()` / `tempfile.*` / 模块级常量：**不可控，链断**

本案例 `file-analysis` worker 4 处 subprocess 全过一遍：3 处列表 + 常量，1 处 PowerShell 字符串拼接但参数来自临时文件路径 → 判定不可注入。
耗时 20 分钟，比「投个任务试试看」确定性高得多，也不会在客户环境留下垃圾任务。
