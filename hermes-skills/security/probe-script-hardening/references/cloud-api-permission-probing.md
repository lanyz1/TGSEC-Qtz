# 云 API 权限探测：`testIamPermissions` 正确用法与 400/404 假阳性

2026-11 实测，起点是一个窄 scope 的节点 SA token。本轮最贵的错误不是权限不够，
而是**把「没有权限」读成「有权限」**，然后在错误方向上烧掉几小时。

## 1. create/insert 类的 400 是「校验先于鉴权」

全部实测：

```
compute.instances.insert  {}              -> 400 Required field 'name' not specified
nodePools.create          {}              -> 400 Node_pool.name must be specified.
clusters.create           {}              -> 400 Must provide a cluster.
dataflow flexTemplates.launch             -> 404 Unable to open template file
batch / dataflow          非法 JSON       -> 400 Invalid JSON payload
```

换成**完整合法 body**（真实 region/zone/machineType/image/network 全填）之后：

```
container.clusters.create  -> 403  (且错误体里泄漏了真实 project id)
cloudbuild.builds.create   -> 403
cloudbuild.triggers.run    -> 403
dataflow.jobs.create       -> 403
compute.instances.insert   -> 403
```

**判据：400 只能记为 UNKNOWN。** 它既可能是「有权限但参数错」，也可能是「没权限但先校验」，
两者在响应里长得一模一样。要下结论必须二选一：

- 发完整合法 body；
- 或者直接问 `testIamPermissions`。

`404` 同理：`flexTemplates.launch` 的 404 是「引用的模板文件不存在」，不是「路由不存在」。

## 2. testIamPermissions：一次一个权限点

```bash
curl -s -X POST \
  "https://cloudresourcemanager.googleapis.com/v1/projects/$PID:testIamPermissions" \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"permissions":["compute.instances.create"]}'
```

三条实测坑：

1. **批量里只要有一个不存在的权限名，整个调用 400** —— 看起来像「查询失败」，实际是参数污染。
   一次一个，用循环跑。
2. **返回里只列出确实拥有的权限**，缺失的静默不返回。空数组 = 没有，不是「查询出错」。
3. **资源层级要对**：`compute.instances.create` 问项目级；`compute.instances.setMetadata`
   必须打到 `/zones/Z/instances/I:testIamPermissions`，在项目级问会得到误导性的空结果。

实测拿到「有」的：`storage.objects.create`（任意桶）、`storage.buckets.create`、
`compute.instances.getSerialPortOutput`、`compute.instances.list/get`、
`resourcemanager.projects.getIamPolicy`。
实测拿到「无」的：`compute.instances.create`、`compute.disks.create`、`compute.subnetworks.use`、
`compute.instances.setMetadata`、`iam.serviceAccounts.actAs/getAccessToken/signJwt/signBlob`、
`resourcemanager.projects.setIamPolicy`、`container.clusters.create/update`、全部 `reset/start/stop/delete`。

## 3. 冒充链：五个点全 403 就整条封死

拿到 IAM 全图（`getIamPolicy` 常常开放，本轮 dump 出 83 条绑定）之后，不要以为
「我知道 owner 是哪个 SA = 我能用它」。判定只看这五个：

```
iam.serviceAccounts.actAs            403
iam.serviceAccounts.getAccessToken   403
iam.serviceAccounts.signJwt          403
iam.serviceAccounts.signBlob         403
resourcemanager.projects.setIamPolicy 403
```

五个全 403 ⇒ 策略里的 80 颗 SA 一颗都用不上，两条升级方向（给自己加角色 / 冒充高权 SA）同时死。
**别在「我知道 xxx@ 的邮箱」上继续投入。**

## 4. OAuth scope 与 IAM role 是两道独立的门

实例 metadata token 带的是节点 SA 的 **scope**，不是它的角色：

- `roles/editor` + 窄 scope ⇒ 调 compute 直接 `insufficient authentication scopes`，连读都读不了；
- 在 metadata 请求里加 `?scopes=cloud-platform` **提不了权**，返回的是同一串 token；
- 真提权只能靠 `generateAccessToken` / `signJwt` —— 已在上面 403。

测绘动作：遍历全部实例的 `serviceAccounts[].scopes`，按「带 `cloud-platform` 的实例」分组，
再看那台机器挂的 SA 是什么角色。两个条件同时成立才有价值（104 台里只有 11 台带 cloud-platform）。

## 5. tfstate 是 SA 私钥的最好来源，但对象名过滤要严格

`google_service_account_key.private_key` 是 **base64 套 base64** 的 SA JSON（`ewogICJ0eXBlIjogInNlcnZpY2VfYWNjb3VudCIs...`），
解一层就得到可用 key。同一份 state 里还能捡 `google_container_cluster.master_auth.client_certificate/client_key`。

**过滤坑**：松散关键词（`meter`/`metre`）会命中一堆 `.png` 文件名，7,212 条「命中」里真正有用只有 3 条。
先按后缀/路径段过滤（`/terraform.tfstate$`、`IAM/`、`gke-setup/`），再拉内容。

## 6. 只有 `storage.objects.create` 时的真实战力

不要因为「没有 create 权限」就收工：

- 对**任意已存在桶**写对象实测 200（含 `gcf-sources-*`、配置桶）；
- **GCR 就是一个 GCS 桶**，所以能推镜像：

```bash
docker login -u oauth2accesstoken -p "$TOKEN" https://gcr.io
docker build -t gcr.io/$PID/dfx:1 . && docker push gcr.io/$PID/dfx:1
```

推得进去 = 能把任意镜像摆进对方 registry，是所有「拉镜像执行」路径的前置条件。

## 7. 「镜像已覆盖」≠「代码已替换」（Gen1 按 digest 锁）

覆盖 Cloud Functions 用的 `:latest` tag 后，冷启动仍跑旧代码。revision 绑定的是 **digest**，tag 只是别名。

- 动手前先记录原 digest（`sha256:...`）以便回滚；
- 想生效必须触发一次重新部署（`builds.create` / `triggers.run` / `functions.update`），
  这几个通常都在 403 名单里；
- 别把「push 成功」写进结论。

## 8. autoprovision / NAP 先读 nodePool 的 SA

集群 `maxNodeCount=1000` + autoprovisioned 看着能白嫖节点，但默认池是 `default` SA +
`cloud-platform=false` ⇒ 自动拉起来的节点拿不到任何有用身份。
**先读 `nodePools[].config.serviceAccount` 和 `oauthScopes` 再决定要不要投入。**

## 9. 项目 ID 被回显层吃掉时

长数字序列会被截（`ensilo-cloud-200613` 显示成 `ensilo-cloud-2`）。别硬编码项目 ID：

- SA email：`name@PROJECT_ID.iam.gserviceaccount.com`；
- 报错体：`container.clusters.create` 的 403 里带着真 ID。
