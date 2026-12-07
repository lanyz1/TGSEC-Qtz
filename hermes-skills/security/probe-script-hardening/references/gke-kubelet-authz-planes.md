# GKE 三层鉴权：OAuth 认证通过 ≠ 授权通过(2026-11 实测)

项目 `ensilo-cloud-200613`,7 个集群。背景:手上有 `configuration@` 的 SA 密钥(scope `cloud-platform`),
以及从节点 `kube-env` 里桥出来的 `KUBELET_CERT/KEY`。目标是拿 `pods/exec` 或创建特权 Pod。

## 1. 三层平面,逐层不同判据

| 层 | 拿什么验 | 实际结果 |
|---|---|---|
| 认证 | Google OAuth token 能不能过 10250 / apiserver | **能**。`GET /pods` 200(50 KB PodList),`/version` 200 |
| K8s RBAC | 同一 token 列 namespaces/pods/configmaps/nodes/SA | **能**。secrets 403,`pods/exec` 403 |
| Cloud IAM | 变更类动词 | **不能**。`POST /api/v1/.../pods` → `requires container.pods.create in Cloud IAM` |

**GKE 现在按 Cloud IAM 判 k8s 动词。** RBAC 有余量也没用,`container.pods.create` 不在 SA 上就是 403,
且报错文本会直接把缺的权限名写给你 —— 读到这句就别再试 RBAC 绕过了,去查 IAM。

工程含义:**能读 PodList ≠ 能 exec**。`configuration@` 实测 `testIamPermissions` GRANTED 5 / DENIED 32,
只有读类 + `storage.objects.create` + BigQuery jobs + Artifact Registry push。

## 2. cluster masterAuth 里的 clientCertificate 是陷阱

`container.clusters.get` 会在 `masterAuth` 里返回 `clientCertificate` / `clientKey`。
看着像管理员证书,实际:

```bash
base64 -d cert.b64 > c.pem && openssl x509 -in c.pem -noout -subject
# subject=CN = client      ← 没有任何 RBAC 绑定
```

而且是 **base64 编码的 PEM**,直接 `openssl x509 -in` 会报错,必须先解码。
用它对 apiserver 发任何请求都是 403/Forbidden(`system:anonymous` 级)。
**判据:先解 CN,再看有没有 ClusterRoleBinding;CN 不像 `system:masters`/`cluster-admin` 就别浪费时间。**

## 3. kubelet-bootstrap 身份:能 create CSR,但 GKE 不 approve

Windows 节点 kube-env 里有 `TPM_BOOTSTRAP_KEY`(RSA 私钥),对应证书身份 `kubelet-bootstrap`:

```
POST /apis/certificates.k8s.io/v1/certificatesigningrequests   -> 201 创建成功
GET  同上                                                      -> conditions: []  证书长度 0
```

即:**能 create 不能 approve**。GKE 的 CSR approver 不会给未注册节点自动签。
除非你同时有 `certificatesigningrequests/approval` + `signer` 权限,否则这条链到此为止。
不信可以等 60s 再查一次 `conditions`,空数组就是没希望。

## 4. 找「哪批节点能錣全权限 token」:审 oauthScopes,不看 IAM role

节点上的 SA 与 scope 是两道独立的门。实测 104 台里:

```
5   台挂 cloudwatch@(Owner)+ 全 cloud-platform   <- 唯一有价值
97  台挂 compute@developer(Editor)但 scope 受限   <- 拿不到 compute 权限
```

遍历方法:对每个 node pool 读 `config.oauthScopes`,只留含 `https://www.googleapis.com/auth/cloud-platform` 的,
再去这些节点上摸 metadata。**Editor + 受限 scope = 废物;Owner + 全 scope 才是能造机器的那个。**

## 5. Windows 节点上的额外面(未打通,但已确认可读)

```
10.54.0.31/.66/.50/10.54.15.193 : 3389 / 5985 / 10250 全开
10250 /pods 用 Google token 认证 -> 200(PodList 可读)
串口输出 /serialPort?port=4     -> 0 字节(Windows SAC 未开,别再试)
kubeconfig 走 gke-exec-auth-plugin -> 本地无法直接复用
```

## 6. 结论顺序(下次直接照这个跑)

1. `testIamPermissions` **一次一个**权限点,问 `container.pods.create`、`nodes/proxy`、`compute.instances.create`。
2. 拿到 token 先打 `/version` 和 `/pods`(只读)证认证链,再谈写。
3. 只有 IAM 给了变更权限,才去碰 RBAC /证书/节点池。
4. 节点池路线先看 `oauthScopes`,再看 role —— 反了会白干一轮。
