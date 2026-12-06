---
name: api-docs-delta
aliases: ["swagger页面能打开吗", "doc.html接口清单拉全", "前端bundle里接口挖不全", "knife4j分组挨个翻", "网关那种gtw路径对不对"]
description: >-
  指纹出现 swagger / knife4j / doc.html / springdoc / graphiql 时的接口面测绘工序。
  触发：只从前端 bundle 挖到几十条接口、网关 /gtw/<svc>/ 形态、一整族端点打不动要确认入口是不是
  找错了、用户问「接口清单能不能拿全」。产出：文档全量路径表（按 info.title 分套）+ 差集清单
  + GraphQL 类型树。
group: recon
chain_stage: ① 信息收集
absorbed:
  - api-docs-delta-sweep（网关分区文档、info.title 建表、差集打点）
  - api-recon-and-docs（文档路径清单、版本漂移、从文档反推参数）
  - graphql-pentest（introspection、字段建议、批量 query、mutation 面）
  - api-surface-recon（前端 bundle 端点挖掘作为差集基线）
version: 1.0.0
---

# 接口文档面测绘与差集

## 一、触发信号

- 指纹：`swagger` / `swagger-ui` / `knife4j` / `doc.html` / `springdoc` / `springfox` / `openapi` / `graphiql` / `__typename` 出现在 HTML、JS、响应头或错误页里。
- 路径：`/v3/api-docs`、`/v2/api-docs`、`/swagger-resources`、`/swagger-ui.html`、`/doc.html`、`/webjars/`。
- 架构：网关路径形如 `/gtw/<svc>/...`、`/gw/<svc>/...`、`/api/<svc>/...`，每个前缀像一套独立 API。
- 困境：从 71 个 chunk 里挖出 84 条端点后就开始「参数穷举」，而同一平台文档侧有 1200+ 条——已知面只有 6%。
- 需求：用户说「把接口拿全」「有没有接口文档」「这个参数怎么来的」。

## 二、判据（文档可读 ≠ 接口可用）

| 档位 | 门槛 | 记什么 |
|---|---|---|
| `doc-confirmed` | 响应 `Content-Type: application/json` **且** body 含 `"openapi"`/`"swagger"` **且** `paths` 非空；或 GraphQL 自省回 `data.__schema.types` 非空 | 套数 + 每套 `info.title` + 每套路径数 |
| `delta-confirmed` | 差集里某条端点不带 token 返回 `200` + 业务数据；或返回 `401` 但 body 含 `traceId`/业务错误码（已过网关鉴权、被业务层挡） | 端点 + 方法 + 原始响应 |
| `doc-unverified` | 文档可读但所有端点 401/403；自省被关（`introspection is not allowed`） | 只进台账 |
| `false-positive` | SPA 兜底对任意路径回 `index.html`（`content-type: text/html`）；`paths: {}` 空文档；`/v3/api-docs` 返回登录页；框架 Whitelabel 404 页 | 记排除原因 |

**硬门槛：只认 `application/json` + body 带 `paths`。状态码 200 一律不算——SPA 与网关兜底会把 200 发给所有路径。**

## 三、命令

### 3.1 文档端点枚举（先按 content-type 过滤，再谈命中）

```bash
for p in /v3/api-docs /v2/api-docs /api-docs /openapi.json /swagger.json /swagger-resources \
         /swagger-ui.html /swagger-ui/index.html /doc.html /swagger-resources/configuration/ui \
         /.well-known/openapi.json /api/openapi.json /actuator/mappings /v3/api-docs/swagger-config; do
  out=$(curl -sk -m 12 -o /tmp/d.txt -w '%{http_code}|%{content_type}|%{size_download}' "https://<TARGET>$p")
  printf '%-46s %s\n' "$p" "$out"
done
# 判定：一次判死/判活，不靠肉眼
curl -sk -m 12 "https://<TARGET>/v3/api-docs" -o /tmp/d.json -D /tmp/d.h
grep -qi 'application/json' /tmp/d.h && grep -q '"paths"' /tmp/d.json && jq -r '"\(.info.title) \(.paths|length)"' /tmp/d.json || echo "NOT-A-DOC"
```

### 3.2 网关按服务分区（`<svc>` 从 bundle 抠，别硬猜）

```bash
# svc 名三个来源：① bundle 里的 base 常量 ② 网关 404/401 文案里的 service id ③ 小字典整轮
for u in $(grep -oE 'src="[^"]+\.js' /tmp/p.html | cut -d'"' -f2 | head -30); do
  curl -sk "https://<TARGET>/$u" | grep -oE '"/(gtw|gw|api)/[a-z0-9_-]{2,10}"'
done | sort | uniq -c | sort -rn | head -20
```

```bash
GW=gtw; mkdir -p /tmp/docs
for svc in ply prtl mer mgr sys prv dc auth open admin cmo eai pay oms wlm user order trade game file msg; do
  for p in /v3/api-docs /v2/api-docs; do
    code=$(curl -sk -m 10 -o /tmp/s.json -w '%{http_code}' "https://<TARGET>/$GW/$svc$p")
    if [ "$code" = "200" ] && grep -q '"paths"' /tmp/s.json; then
      echo "HIT $svc$p $(jq -r '"\(.info.title) \(.paths|length)"' /tmp/s.json)"
      cp /tmp/s.json "/tmp/docs/$svc.json"
    fi
  done
done
# 按 info.title 建表，不按 URL 建表（URL 前缀不说明它是什么服务）
python3 - <<'PY'
import json, glob, os
rows = [(json.load(open(f)).get('info',{}).get('title','?'), len(json.load(open(f)).get('paths',{})), os.path.basename(f))
        for f in glob.glob('/tmp/docs/*.json')]
for t, n, f in sorted(rows, key=lambda r: -r[1]): print(f'{n:5d}  {t:30s} {f}')
PY
```

`paths` 最大的一套通常是 provider / 资金面，零归属校验概率最高，优先打它。

### 3.3 差集（两路都要做，只做一路会漏掉最肥的）

```bash
# (a) 前端挖到的端点  vs  文档全量
curl -sk "https://<TARGET>/<MAIN>.js" | grep -oE '"/(api|rest|v[0-9])/[a-zA-Z0-9_/{}-]+' | tr -d '"' | sort -u > front.txt
python3 - <<'PY'
import json, glob
doc = {p.strip('/') for f in glob.glob('/tmp/docs/*.json') for p in json.load(open(f)).get('paths', {})}
front = {l.strip().strip('/') for l in open('front.txt') if l.strip()}
kw = ('export','download','list','page','admin','user','order','tenant','file','upload','config','role','pay','report')
delta = {d for d in doc - front if any(k in d.lower() for k in kw)}
print("doc", len(doc), "front", len(front), "delta", len(doc - front), "filtered", len(delta))
open('delta.txt','w').write('\n'.join(sorted(delta)))
PY
```

```bash
# (b) 历史文档 vs 线上文档：已下线但仍活着的老端点，是最容易没人守的入口
curl -s "http://web.archive.org/cdx/search/cdx?url=<TARGET>/v3/api-docs*&output=json&collapse=urlkey&limit=300" | jq -r '.[] | .[2]' | sort -u | head -40
curl -s "http://web.archive.org/web/<TIMESTAMP>/https://<TARGET>/v2/api-docs" -o /tmp/old.json
jq -r '.paths | keys[]' /tmp/old.json | sed 's#^/##' | sort -u > old.txt
jq -r '.paths | keys[]' /tmp/docs/HIT.json | sed 's#^/##' | sort -u > now.txt
comm -23 old.txt now.txt | head -30          # 只在旧文档里出现 = 已下线但可能仍可访问
```

### 3.4 GraphQL：自省 + 关掉后的三条替代路径 + 批量

```bash
# 端点存在性（看 __typename 而不是看 200）
for p in /graphql /api/graphql /v1/graphql /query /gql /graphiql /v2/graphql; do
  printf '%-18s ' "$p"
  curl -sk -m 10 -X POST "https://<TARGET>$p" -H 'Content-Type: application/json' \
    -d '{"query":"{__typename}"}' -o /tmp/g.txt -w '%{http_code} %{content_type} '; head -c 80 /tmp/g.txt; echo
done
# 完整自省（一次拉全部类型与字段）
curl -sk -X POST "https://<TARGET>/graphql" -H 'Content-Type: application/json' \
 -d '{"query":"{__schema{queryType{name}mutationType{name}types{name kind fields{name args{name} type{name kind ofType{name kind}}}}}}"}' \
 -o /tmp/schema.json
jq -r '.data.__schema.types | length' /tmp/schema.json
jq -r '.data.__schema.types[] | select(.name|test("^(User|Account|Admin|Pay|Order|Token|Config|Secret|Key|Menu|Role)";"i"))
       | "\(.name): \([.fields[].name]|join(","))"' /tmp/schema.json
```

```bash
# 自省被关时的三条替代路径
curl -sk -X POST "https://<TARGET>/graphql" -H 'Content-Type: application/json' -d '{"query":"{ user { foe } }"}'
#   → 回 "Did you mean \"foo\"" 即字段建议器可用，可逐字爆破字段名
curl -sk -X POST "https://<TARGET>/graphql" -H 'Content-Type: application/json' -d '{"query":"{ _service { sdl } }"}'
#   → Federation 服务端常有 _service，直接吐 SDL
curl -sk "https://<TARGET>/graphql?query=%7B__typename%7D" -o /tmp/gq.txt -w '%{http_code}\n'
#   → GET query string 有时绕过 POST 侧的自省开关
# 批量：一次请求打多条（别名并发，比逐条快一个量级）
curl -sk -X POST "https://<TARGET>/graphql" -H 'Content-Type: application/json' \
 -d '[{"query":"{a:user(id:1){id email}}"},{"query":"{b:user(id:2){id email}}"}]'
curl -sk -X POST "https://<TARGET>/graphql" -H 'Content-Type: application/json' \
 -d '{"query":"{a:user(id:1){id email} b:user(id:2){id email} c:user(id:3){id email}}"}' | head -c 400
```

## 四、升级路径

| 拿到什么 | 下一步 | 交给谁 |
|---|---|---|
| 差集端点未授权 200 带数据 | 结构化导出并证明量级 | `api-data-exfil` |
| 差集含 export/download/报表 | 分页全量拉 | `paginated-api-bulk-exfil` |
| 参数含 `id` / `tenantId` / `orderId` | 越权与 BOLA | `api-authz-idor-testing` |
| GraphQL mutation 无鉴权 | 写操作面 | `graphql-pentest` |
| 文档里出现 admin 前缀 | 后台接口面 | `admin-backoffice-api-mining` |
| 文档本身要登录（有 token 但过期） | 找 token 泄露 | `js-api-extract` / `mobile-code-recon` |
| 文档全量已拿到但端点全 401/403 | 判层：网关拦还是业务拦 | `waf-id-baseline` |

## 五、常见假阴性

1. **只扫 `/swagger-ui.html` 就下结论** → springdoc 在网关下按服务分区，必须带 `<gw>/<svc>` 前缀逐套找；只看根路径永远只看到 0～1 套。
2. **文档 200 就写「文档可读」** → SPA 兜底对任意路径回 `index.html` 200，按 `content-type` + `"paths"` 双条件判。
3. **自省被关就断言「GraphQL 没面」** → 字段建议（`Did you mean`）、`_service{sdl}`、GET query string、batch 四条路都能吐 schema 片段。
4. **差集只做「前端 vs 文档」** → 漏掉「历史文档 vs 线上文档」这一路；已下线仍活着的老端点通常零监控，是最肥的一批。
5. **差集不过滤就打** → 文档里 60% 是 health/metrics/字典等无价值项，先按 `export|list|page|user|order|tenant|pay|config` 过滤再排优先级。
6. **`/v2/api-docs` 与 `/v3/api-docs` 合并计数** → springfox 老版与 springdoc 常是两套不同服务，混着数会把「已废弃」当成「在用」。
7. **401 不区分来源** → 网关 401（前缀不对 / 未过统一认证）与业务 401（token 无效 / 无权限）处置不同：前者换 svc 前缀，后者换 token。

## 六、清理与留痕

- 文档全量落 `/tmp/docs/`，**不进案卷**；报告只写套数、每套 title 与路径数、命中条目。
- 差集清单归档到 `runs/api-<target>/delta.txt`，每条注明「来源：文档 / 历史 / 前端」。
- 全程只读：本卡只发 `GET` 与 GraphQL `query`，不发 `mutation`、不写、不删。
- GraphQL 批量会放大请求量：单批 ≤10 条、同一端点总批 ≤3，且不要把 batch 用在写操作上。
- `doc-confirmed` 只说明文档可读；「接口可用」必须有 `delta-confirmed` 的原始响应，否则报告里写成「文档暴露（未验证可利用）」。

## 七、与相邻卡的分工

- `recon-pipeline`：域名/端口/服务铺面；本卡只处理已确认活着的 web 服务。
- `api-recon-and-docs`：提供文档路径清单与「从文档反推参数」的通用清单，本卡补的是**全量与差集**这一环。
- `spa-api-discovery` / `js-api-extract`：只管前端 bundle 挖掘，产出的是本卡的差集基线。
- `graphql-pentest`：本卡只到「拿到 schema 与类型树」，后续注入、mutation 越权、字段级权限交给它。
- `waf-id-baseline`：文档与差集端点都被 403 时先回那张卡判层，别在本卡反复换路径。
