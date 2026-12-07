# 实测：/web.zip + /admin/dist.zip 双包裸奔（rmzc 类自研后台）

目标形态：Vue 前端 + 独立 Vue 后台 + Go/PHP 后端，同一 host。

## 发现过程

1. 后台登录页 `/admin/` 能开，但接口路径未知；常规泄露面（`.env`/`.git`/备份/`error_log`）全阴。
2. 顺手打了根目录构建产物：
   - `GET /web.zip` → 200，`PK\x03\x04` 开头，数 MB → 前端整包
   - `GET /admin/dist.zip` → 200，同样 `PK` 魔数 → **后台整包**
3. `unzip` 后：`assets/index-*.js`、`admin/assets/index-*.js` 各一个主 chunk + 几十个懒加载 chunk。

## 解包后拿到了什么（价值排序）

- **完整 API 表**：主 chunk 里的字符串常量 `/api/app/...`、`/api/admin/...` → 直接当接口字典，不用 fuzz
- **后台路由表 + 权限点**：`admin/assets/*.js` 里的路由定义与 `permission` 字符串 → 找未挂中间件的端点
- **请求体字段名**：表单/调用点的对象字面量 → 提交类接口一次就对，不靠试错
- **二次验证形态**：后台用户列表列定义里带 `googleSecret` → 判「TOTP 种子是否明文随列表返回」
- **内部地址**：`http://192.168.x.x`、测试域名 → 横向与误配置线索

## 踩过的坑

- **SPA catch-all 让每个 zip 路径都回 200**：没验魔数时 `/static.zip` `/app.zip` 全部「命中」，实际都是 index.html。
  改成 `head -c4 | grep PK` 后只剩两个真包。
- 只打根 `/dist.zip` 没命中就差点放弃 —— 真包在 **`/admin/dist.zip`**。
- 后台 chunk 懒加载：只读 `index-*.js` 只看到菜单壳，必须把所有 `chunk-*.js`（文件名是 hash）全量 grep。
- 包里字段与线上有小幅时差（旧部署包），写报告前用一条 GET 复核。

## 与后续链路的衔接

- 后台包的用户列表模型暴露 TOTP 种子字段 → 转「拿管理会话后读列表」，不再继续猜口令
- `/api/admin/*` 全表 → 拿去跑「兄弟端点鉴权不对称」与未授权 GET
- 应用侧字段名 → 转 `spa-request-contract-extraction`，不用再逆 bundle
