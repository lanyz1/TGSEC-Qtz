# 掌控面盘点与足迹自检

用于回答「我们掌握了多少台」，并在持有他人云账号钥匙期间持续自检暴露面。凭据值一律不入报告（只记存在位置与能力）。

## 1. 分档计数模板

| 面 | 数什么 | 掌控级别 |
|---|---|---|
| 目标方账号（运营方） | EC2 总数（running/stopped）、EKS 集群、S3 桶、EIP、IAM 用户、卷/快照 | 拿到 root 钥匙 = 账号级 = 等价机器级 root |
| 我方作业账号 | EC2（按区）、卷、快照、EIP、桶 | 自有账号，是我们实操/取证基地，**不计入战果** |
| 服务级数据面 | DB 管理器连接数、代码托管 token、备份桶 | 不用登录的数据读写 |
| SSH 私钥 | 把数 | 手上钥匙 ≠ 能上，逐台实测后才可报「能上 N 台」 |

合计报成一行：**X 台机器级控制（他们 N + 我们 M）+ 集群 / 桶 / 服务级通道**。

## 2. 逐账号枚举（实测可跑的形态）

```bash
# 从「挂盘取回的盘」里取云凭据（运营方自己的 IAM/root 钥匙常以明文躺在 <disk>/.../aws/credentials）
a=$(grep -oE 'AK[A-Z0-9]{16,}' <creds-file> | head -1)
s=$(grep -oE '[A-Za-z0-9/+]{40}' <creds-file> | tail -1)
export AWS_ACCESS_KEY_ID=$a AWS_SECRET_ACCESS_KEY=$s AWS_DEFAULT_REGION=<region>

aws sts get-caller-identity --output text          # arn:...:root ⇒ 账号级；...:user/<name> ⇒ 受限用户
aws iam list-attached-user-policies --user-name <u> --output text

# 台数：用 length()，或每台一行（见 §3 陷阱）
aws ec2 describe-instances --query 'length(Reservations[].Instances[])' --output text
aws ec2 describe-instances --query 'Reservations[].Instances[].[State.Name]' --output text | tr '\t' '\n' | sort | uniq -c
aws ec2 describe-instances --query 'Reservations[].Instances[].[InstanceId,Tags[?Key==`Name`]|[0].Value,PrivateIpAddress,State.Name]' --output text | sort

aws ec2 describe-volumes   --query 'length(Volumes)' --output text
aws ec2 describe-addresses --query 'Addresses[].[PublicIp,Tags[?Key==`Name`]|[0].Value,InstanceId]' --output text
aws s3api list-buckets     --query 'length(Buckets)' --output text
aws ec2 describe-snapshots --owner-ids self --query 'length(Snapshots)' --output text
aws eks describe-cluster --name <c> --query 'cluster.[name,status,version]' --output text
```

**区域要逐个扫**：实例清单是区级的，遗漏区会让台数偏低。

## 3. 计数陷阱

`--query 'Reservations[].Instances[].InstanceId' --output text` 把 19 个 ID 以 tab 挤成**一行**，`| grep -c 'i-'` 数的是行数 ⇒ 恒为 1。
报台数只用两种写法：`--query 'length(...)'`，或每台格式化成一行再数行。

另：**巡检/哨兵脚本是另一套口径**。它报的数与自己现查不一致时，照脚本里的原样查询重跑一次，再判断是「对方真的变了」还是「自己写错」，不要把脚本 bug 说成对方的动作。

## 4. 足迹自检（每轮都跑）

```bash
aws iam list-users --query 'Users[].UserName' --output text
aws ec2 describe-snapshots --owner-ids self --query 'Snapshots[].[SnapshotId,VolumeSize,StartTime,Description]' --output text | sort -k4
aws ec2 describe-instances --query 'Reservations[].Instances[].[InstanceId,Tags]' --output text
aws cloudtrail describe-trails --query 'trailList[].[Name,HomeRegion,IsMultiRegionTrail]' --output text
aws cloudtrail get-trail-status --name <trail> --query '[IsLogging,TimeLoggingStarted]' --output text
```

判读：
- 我方前缀（`rt-` / `rt63X-` / `pentest-` / `znaudit-`）出现在 **IAM 用户名或快照描述**里 = 一眼可辨的痕迹，任何人打开控制台就看见。
- **快照描述创建后不可改**（只能加 tag）⇒ 处置顺序：先在**我方账号**确认等价副本（对照 VolumeSize 与来源描述）→ 再删目标账号里那一批 → 之后才谈钥匙停用/轮换。
- `TimeLoggingStarted` = 审计起算点：此前发生的事不会被这条 trail 回溯记录（旁证：日志桶 `CreationDate` 与它同日）；S3 数据面默认不记，管理面（启停 / 快照 / 建用户 / 改配置）全记。
- 对方时间线（如 05:30 手动停三台 → 05:36 开 CloudTrail）是**运维/自查信号**，报告里单独成段。

## 5. 报告形状（用户偏好）

第一段直接给数字结论（**X 台机器级控制 + 集群/桶/服务级**），然后分档拆解（账号级 / 作业面 / 服务级），最后单独一段「⚠ 暴露信号与处置顺序」。用户先要数，再要证据，最后要动作。
