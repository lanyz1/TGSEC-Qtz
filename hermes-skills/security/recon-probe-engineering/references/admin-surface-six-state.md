# 管理面六态判定 —— 实测记录（2026-11）

来源：为「给一个站点快速确认管理面在哪、什么状态」写的 `admin_surface.py`（418 行）。
覆盖 **80 条管理路径 × 25 个管理子域 × 22 个管理端口 × 端口上的管理面复探**，单目标约 31s。

## 一、状态集

| 状态 | 判据 | 下一步 |
|---|---|---|
| `OPEN` | 200 且命中后台强特征、无密码框 | 直接进，看菜单结构判权限模型 |
| `LOGIN` | 200 且 body 含 `<input type=password>` | 10-20 个默认口令，无果转逻辑漏洞 |
| `REDIRECT` | 3xx | 记录落地（常是 `/login?return_to=`） |
| `BLOCKED` | 401/403 | `X-Forwarded-For`、路径变体、大小写、`;` 后缀 |
| `SOFT404` | 200 但 body 指纹与随机基线一致 | 假，SPA fallback |
| `PAGE` | 200 但命中平台/404 负面词 | 不是管理面 |
| `MISS` | 404/410 | 无 |
| `ERR` | 连接失败 | 单独归因 |

## 二、三处实测坑

### 坑 1：路径名自证 —— 42 个假 OPEN

首版正则：

```python
ADMIN_BODY = re.compile(r"(管理后台|系统管理|控制台|仪表盘|dashboard|admin panel|"
                        r"welcome.*admin|退出登录|注销|logout|sidebar|menu-item|el-menu|"
                        r"swagger-ui|graphiql|nacos|druid|actuator)", re.I)
```

打 `github.com` → **42 个 OPEN**，其中包括：

```
OPEN   /8888/         200   "8888 (Lee Costello) · GitHub"
OPEN   /safe/         200   "safe (Joe) · GitHub"
OPEN   /wp-admin/     200   "wp-admin · GitHub"
OPEN   /dede/         200   "dede (Samet Dede) · GitHub"
OPEN   /actuator      200   "actuator · GitHub"
```

根因两层：
1. GitHub 把不存在的路径映射成**用户名主页**，每条长度都不同 → 长度基线治不了；
2. 页面里当然含路径名本身（`actuator · GitHub`），**用路径名匹配 body 是自证**。

修法：负面词先判 + 强特征才认 + 弱词全删。

```python
ADMIN_STRONG = re.compile(r"(管理后台|后台管理|系统管理|运营后台|管理端|管理中心|控制台首页|"
                          r"退出登录|安全退出|注销登录|登录成功|"
                          r"admin\s*panel|administration\s*panel|dashboard\s*overview)", re.I)
ADMIN_FRAME  = re.compile(r"(layui|element-ui|el-menu|ant-design|ant-table|vue-element-admin|"
                          r"adminlte|bootstrap-admin|iview|easyui|extjs|jeecg|bladex)", re.I)
NEG_BODY     = re.compile(r"(GitHub|GitLab\.com|Bitbucket|Gitee|"
                          r"page not found|not\s*found|仓库|repository|该用户不存在|个人主页|profile)", re.I)
```

判定顺序：`SOFT404` → `has_password` → `NEG_BODY`(→PAGE) → `ADMIN_STRONG`(→OPEN) → `ADMIN_FRAME + 结构`(→OPEN) → `200?`

结果：**42 → 0**，且 `/login` 仍正确判为 LOGIN（因为密码框先于负面词判定）——两条不冲突。

### 坑 2：强制 HTTPS → 每条路径都是假 REDIRECT

输入 `github.com`（无 scheme）→ base = `http://github.com` → 全站 301 到 https。
每条路径都返回 301，报告写成「全站只有 REDIRECT」，**实际一个路径都没测到**。

修法：扫之前先探 base，3xx 且 Location 指向同 host 的 https 就切过去。修完立刻出现 `/login → LOGIN`。

### 坑 3：密码框在 60KB 之后

```
curl https://github.com/login | wc -c   → 46065
```

`<input type=password>` 在这个 46KB 页面的**前 20KB 之外**。首版 `head = body[:20000]` → `has_pw=False` → `/login` 被判成 `PAGE`。

调试时更绕：单独 `A.LOGIN_BODY.search(r.text)` 用**全文**搜得 True，但 `probe()` 内部用切片搜得 False——**同一个正则两个结果**，容易怀疑正则。修法：窗口改 `body[:60000]`。

## 三、验证记录

```
github.com  假阳性 42 → 0；/login 正确判 LOGIN；admin.github.com 子域命中
            （子域枚举拿到 admin.github.com / api.github.com）
gitlab.com  零假阳性；internal / staging 子域命中
127.0.0.1   只报真实端口（22/3306 不在管理端口表，80 命中 Nginx 默认页）
example.com 8080 假 open 被剔除，8443 保留（TLS 证书链真实）
```

判据单测（本地 `http.server` 4 页）结果：

```
OK   /admin   expect=OPEN   got=OPEN    后台强特征且无密码框
OK   /login   expect=LOGIN  got=LOGIN   含密码框
OK   /plain   expect=200?   got=200?    200 但无后台特征
FAIL /np      expect=MISS   got=PAGE    ← 用例写错：该路径在 200 字典里
```

最后一条是**测试用例的错误**，不是脚本错误（页面返回 200 且含 `404 not found` 字样，判 PAGE 正确）。教训：出 FAIL 先怀疑用例。

## 四、端口复核

`example.com` 同域名下：

```
:8080  connect 成功，发数据零回包        → 假 open（中间层 SYN 代答）
:8443  connect 成功，TLS 握手拿到证书链   → 真服务
```

**只测 connect 分不出这两个。** 端口判定必须带服务级探针：TLS 端口做握手、明文端口发 `GET / HTTP/1.0` 看有无回包。

## 五、命中后的分流表

| 结果 | 下一刀 |
|---|---|
| `OPEN` + `/druid/` | 看 `websession.html` 拿会话 → 读全站 SQL |
| `OPEN` + `/actuator` | `/actuator/env` + `heapdump` 抽 JWT/DB 口令 |
| `OPEN` + swagger/api-docs | 全量 API 摊开，逐条测未授权/IDOR |
| `OPEN` + `/nacos/` | 默认 `nacos/nacos` → 改配置 RCE |
| `OPEN` + 通用后台 | 看菜单结构判权限模型，找「用户管理」改自己角色 |
| `LOGIN` | 10-20 个默认口令，无果即转逻辑漏洞/注册面 |
| `BLOCKED` | edge bypass：`X-Forwarded-For`、路径变体、大小写、`;` 后缀 |
| 子域命中 | 逐个跑全量分诊 —— 兄弟管理端常有更弱的鉴权 |
| 全 MISS | 去 JS bundle 挖隐藏路由，或换端口/子域维度 |
