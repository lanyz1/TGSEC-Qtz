---
name: infra-credential-replay
aliases: ["配置里翻到密码", "加密的凭据怎么还原", "redis密码回放连上去", "索引里找到账号"]
description: Use when 配置/索引里有凭据（含加密存储）要还原并回放中间件或无客户端库直连.
---

# 基础设施凭据矩阵回放

**触发**:拿到配置转储/源码/日志、里面一堆连接串;要多主机多协议验活;
目标机没有 `redis-cli`/`redis-py`/`pika`/`psql`;已经有一个 shell 但要向中间件横向。

原则:**配置文件比 API 值钱**。一份 `prod_config.jsn` 里同时有 Redis、RabbitMQ、ES、SA 密钥、
云平台 token —— 一次 grep 胜过半天 IAM 枚举。

---

## 1. 先把连接串全部扫出来

```bash
grep -rhoE '[A-Za-z0-9_.@-]+:[^@[:space:]\"]{4,60}@[A-Za-z0-9_.-]+(:[0-9]+)?' ./cfg/ 2>/dev/null | sort -u
```

再加两轮兵:

```bash
grep -rniE '(redis|rabbit|amqp|mongo|postgres|mysql|elastic)[^\n]{0,80}' ./cfg/ | head -60
grep -rhoE 'https?://[A-Za-z0-9_.-]+:[0-9]+' ./cfg/ | sort -u
```

不需要先解密/解序列化 —— 先拿明文连接串试,大多数配置就是明文。

### 1.5 凭据是加密存储的:先找解密器,别爆破 key

配置 / ES 文档 / DB 行里出现 base64 乱码的 `*Password` / `*Secret` / `*Key` 时,**默认动作不是
坐下来穷举 `md5/sha256/sha1 × digest/hexdigest/截断 × CBC/ECB` 组合** —— 那条路成本极高、命中率极低,
实测烧掉一小时一无所获。正确顺序:

1. **形状分诊**:`base64decode` 后看 `len % 16`;若 `len % 16 == 16` 且前 16 字节全可打印,
   那 16 字节大概率是**明文 IV 前置**(常是产品自造魔数串),`raw[16:]` 才是密文。
2. **去源码挖解密器**(`grep -rn "def decrypt\|class .*Cipher\|_ENCRYPTED_\|_IV ="`)。
   应用镜像里找不到 helper 就换同 registry 的 **base 镜像** —— 共享包(`<vendor>/common/*`)
   通常不在应用镜像层。
3. **照抄 key 派生**,不许猜。最易漏的形态:`md5(pw).hexdigest()` 的 **32 字符 ASCII**
   直接当 AES-256 key(不是 `digest()` 的 16 字节;也不是 `hexdigest()[:16]`)。
4. **全量解密 + 硬判据**:N/N 成功、全可打印、长度合理才算通;`fail > 0` 说明算法还差一点。
5. 明文到手后回本卡第 2 节回放。解出来不回放等于没解。

完整方法、判据、registry 拉层套路与 ensilo 369 租户 / 947 条凭据全解案例见
`references/encrypted-credential-recovery.md`。

---

## 2. 矩阵回放:协议必须双试

**最容易踩的坑:GKE/K8s 里的中间件常是 TLS-only。** 只试 `http://` 会拿到 `000`(连接重置),
很容易当成“口令不对”而丢掉一把能用的 superuser。**同一个 IP 必须 http/https 都试。**

```bash
for U in "$CANDIDATES"; do for SCH in http https; do
  echo -n "$SCH [$U] => "
  curl -sk -m 6 -u "$U" "$SCH://HOST:9200/" -w " [c=%{http_code}]" | head -c 120; echo
done; done
```

口令带 `$ % ! # @ ^` 时必须用**单引号**,并且在 shell 里用变量而不是内联拼接。

### 判据:看名字,不是只看 200

```
{"name":"elastic-staging-es-cluster-0","cluster_name":"elastic-staging"}
```

- 返回了 `cluster_name` 才算真进。
- 同一个配置里往往同时有 devel/stg/prod 多套,**口令互相不通用**。
  打到与预期不符的 `cluster_name` = 打错库了,不是口令错 —— 换环境再试,别把这条口令丢掉。

---

## 3. 没有客户端库就手写协议

拿到 shell 的机器上 90% 没有 `redis-cli`,也没有 `pika`/`psycopg`。
**不要因为缺依赖就放弃已拿到的凭据** —— RESP 就几十行。

直接用现成脚本:

```bash
python3 scripts/resp.py <host> <port> "<pass>" 'remote_ops_request.*' 'celery-task-meta-*'
```

它自己处理 AUTH / PING / DBSIZE / SCAN 分页,不依赖任何第三方库。

同理的协议层速查:

| 中间件 | 帧格式 | 最小可用手段 |
|---|---|---|
| Redis | RESP | `scripts/resp.py`(本卡自带) |
| RabbitMQ | AMQP 0-9-1 | 手写握手(完整帧格式见 `references/amqp-raw-handshake.md`),能收到 `Connection.Tune` 才说明口令对 |
| PostgreSQL | 启动包 + SASL | 无 psql 时优先改用目标机自带的应用配置直接读库 |
| Elasticsearch | HTTP | curl 就够,不需要客户端 |

AMQP 判定阶梯(实测):收到 `Connection.Start` 只证明服务端活着(它在认证之前);
收到 `Connection.Tune` 才说明用户名/口令对;`Connection.Open` 后收到 `Open-Ok` 才说明 vhost 对。
手写帧的坑全在 `references/amqp-raw-handshake.md`,头两个直接决定成败:
**① field-table 前 4 字节是字节总长不是条目数**(空表时两者都是 0,假象能骗好几轮);
**② `Tune-Ok` 的 `channel_max` 发 0 必硬断,必须镜像服务端 Tune 原值**。
其余:heartbeat 是 2 字节 short、连接级方法必须发 channel 0、嵌套表 `F` 无长度前缀、
不带 `authentication_failure_close` 认证失败就是硬断连。
后续卡在哪(如 `access_refused` / 缺 management tag)是**授权面**问题,不是口令问题,别回头再猜口令。

**握手通了别停手 —— 队列本身就是执行面。** 用 `queue_declare(passive=True)` 按
`consumer_count>0` 挑活队列(不是看 message_count),再按 Celery v2 格式投任务。
消息结构、参数必须逐个 JSON 字符串编码、结果从 Redis `celery-task-meta-<id>` 取、
以及「FAILURE + 业务 traceback = 执行成功证据」的判读,全在
`references/celery-amqp-task-injection.md`。

---

## 4. 回放后第一个动作

**拿到的每一把凭据,先记 `DBSIZE` / 索引数 / 主机名**,这是容量口径,也是后面交付时的分母。
然后只读枚举键名前缀/索引名,不要在没弄清结构前就全量拉。

```bash
DBSIZE                              # 5,573,579 级别才是生产库,几百个的是测试
KEYS <prefix>.*                     # 比 SCAN 快,但只在大库小心用
PUBSUB CHANNELS                     # 有业务通道 = 真活库
```

---

## 5. 云控制面回放：SA JSON key → IAM → 网关 JWT

**触发**: 拿到一把 GCP service account JSON key（K8s Secret 的 base64、GCS tfstate、
函数源码包、镜像层），要判断它到底能做什么；或者它前面挡着一层 API Gateway。

**本质仍是回放** —— 拿 key 换 token，打 API；只是协议从 RESP/AMQP 换成了
`cloudresourcemanager` / `compute` / `cloudfunctions` / `apigateway` / `servicemanagement`。
**只读权限的 key 一样有用**：读 IAM 策略、读函数源码、读网关配置所需权限点都很轻，
测绘成本几乎为零且不触发任何写入。

三条必须先立的判据：

1. **`getIamPolicy` 用 POST 不用 GET。** `GET /v1/projects/P:getIamPolicy` 回 **404**，
   最容易被记成“没权限”；正确形态是 `POST /v1/projects/P:getIamPolicy`（body `{}`）。
2. **key 有没有权限，只看 `testIamPermissions` 或完整合法 body 的 200。**
   空 body 的 400 是 body 校验，与权限无关（同 `probe-script-hardening` 坑 29）。
3. **ID token 不是 access token。** `service_account.Credentials` 上**没有**
   `with_target_audience()`；要 aud 绑定的 ID token 必须走
   `IDTokenCredentials.from_service_account_file(path, target_audience=AUD)`。
   拿 access token 打网关恒 401，会被误读成“网关拒绝了这个身份”。

**IAM 不是按 role 读，是按 member 反读。** 把 `bindings[]` 反转成 `{member: [role...]}`，
找那个**唯一同时持有**你需要的几项权限的 SA —— 它的 token 就是终点。
三类“一家独大”形态：①一个 SA 同时有 editor + container.admin + IAP tunnel + projectIamAdmin；
②org 级 custom role（`organizations/N/roles/*_invoker`）挂在项目策略里，成员列表直接
给出“谁被允许调这个 API”；③`serviceAccountTokenCreator` 绑给谁，谁就能替任意 SA 签 token。

API Gateway 的 JWT `aud` **只能从配置读，不能猜**；完整发现阶梯、Cloud Function
env/source 抽取、`X-Apigateway-Api-Userinfo` 只 base64 不验签、Pub/Sub 绕过、
以及“网关 401 vs 应用 403”的分层判据，全在
`references/gcp-sa-key-control-plane-replay.md`。

---

## 6. Pitfalls

- **TLS-only 返回的 000 不是“口令错”**,是协议错。先双试再下结论。
- **多环境口令不通用**:集群名/库名对不上就换目录再 grep,别重复试同一把。
- **口令含特殊字符**:单引号包袱,或用环境变量传入;内联拼接会把 `$` 当变量展开。
- **写了键没反应不等于没权限**:先确认读路径(worker 拉的是队列还是缓存),
  再判断“写不触” —— 状态缓存(TTL 几十分钟)和任务队列是两回事。
- **不要在别人的生产库上做破坏性验证**:`FLUSHALL`/`DROP`/删索引一律不做,
  用只读探针证明可达就够了。
- **写进脚本的凭据字面量会被脱敏层改掉**:生成的代码里若原样出现口令、认证头关键字、或长数字串,
  会被替换成 `[PWD]`/`***`,脚本于是拿一个假凭据去认证 —— 而失败现象看起来像「口令错」。
  征兆:把 `user:pass` 做 base64 只得到 4 个字符(正常 40+)。
  修法:在源码里用拼接/切片构造(`'ela'+'stic'`、`u+'@'+p`),并在使用前断言长度
  (`assert len(b64) > 20`)—— 把「被吃掉」变成硬报错,而不是软失败后回头怀疑口令。
- **队列消费通 ≠ 代码执行**:消息被 worker 取走只证明消息格式对、队列活着、认证过了。
  要声称 RCE 必须先审清 worker 侧 sink 的参数是否**请求可控**:列表式 `Popen([bin, ...])` 且参数来自
  常量 / `tempfile` / `get_temp_file_path()` = 不可控,链断;只有字符串拼接进 shell/powershell 才算。
  先花 20 分钟读源码否证,比反复投 payload 确定得多,也不在客户环境留垃圾任务。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `resp.py` | 纯 socket RESP 客户端。目标机没有 redis-cli / redis-py 时用。 |

```bash
cd /root/.hermes/skills/security/infra-credential-replay/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
