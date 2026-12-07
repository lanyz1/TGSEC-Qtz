# 会员 SPA bundle 侦察：完整性 / 登录 chunk / 上传字段

会员 API 的路径、加密和上传契约都在前端 bundle 里。先保证 bundle 是完整的，再谈"没有路由"。

## 1. 先校验完整性，别把截断当"没有路由"

- HTML 通常只引一个 `assets/index.<hash>.js`。先 `HEAD` 取 `Content-Length`，再比对落盘大小。
- 慢链路下 `curl -o` 会只下到一部分（本案 868,522 / 3,319,800）。截断文件里 grep 不到 `.js`、`assets/`、`import(`、`url:"`，看起来像"这个 SPA 根本没有路由和 API"——实际是没下完。
- 续传：`curl -C - -o bundle.js <url>` 循环到 `stat -c%s` 等于 `Content-Length`。不要重下一次指望它变快。
- 完整后再 grep：`import("./`、`assets/`、`path:"`、`url:"`、`baseURL`。

## 2. 登录页是独立 chunk，用真实浏览器抓

- 用 Playwright 打开 `/login`，记录 network：会看到 `assets/login.<hash>.js`、`login.<hash>.css`、背景图。主 bundle 不会以字面量引用它们，靠运行时 `import()` 加载。
- 登录 chunk 常带硬编码前端加密密钥（本案 `guomeng123456789`，AES-ECB、16 字节截断），以及 `P()/H()` 加解密函数和 `/register` 跳转。
- 主 bundle 末尾的 export 表 `export{... as t, ... as q}` 能把 login chunk 里的别名映射回真正的函数，读出 key 的截断/补齐规则。
- 前端加密不等于服务端校验：多数登录只把密文当传输层，抓包重放明文仍可能被接受；先用一个已知好账号校准。

## 3. 后台路由也在 bundle 里

- `views/**` 字符串加 `import("./index.<hash>.js")` 给出每个页面 chunk；`views/member/userlist`、`system/user`、`tool/gen`、`monitor/job` 这些名字直接暴露后台能力面。
- 会员域 401（`Exception in obtaining user account`）不代表控制器不存在，它们属于另一个后端（本案 `/agent`）。判断后台是否存在看 bundle 路由，不看会员 API 的 401。

## 4. 上传字段名从调用点取

- `uni.uploadFile` / FormData 的 `name` 才是服务端要的 multipart 字段名（本案 `avatarfile`）。传 `file` 会回 `服务异常` 500，不是参数校验错误，容易误判为"上传被禁"。
- 抓法：`grep -oE ".{80}uploadMinio.{160}" chunks/*.js`，找 `'name':'avatarfile'`。
- 上传返回的 CDN URL 是平台自己的可信域名，可托管 HTML 页面（登录克隆 / 备用入口页）。

## 5. 判断"后台进程死了"而不是"被封"

- 静态资源 200、同机另一个 API 200、只有后台路径 502，且 502 的 `time_total` 与静态资源几乎相同（本案 0.316s vs 0.315s）⇒ 反代拿到 `ECONNREFUSED`，后台进程没监听。
- 这种 502 换任何出口都一样（可用第三方抓取器验证），轮换代理无用；只能等运营方重启或找另一条数据路径。

## 6. chunk 清单只能从页面 HTML 取，绝不能猜 hash

白标 SPA 的构建产物文件名是 `<name>~<hash8>.<hash8>.chunk.js`，**两个 hash 互相独立**。凭印象补一个 hash 全是 404：

```bash
# 错：猜第二个 hash
curl .../static/js/main~06837ae4.7f5237fe.chunk.js   → 404
# 对：从页面 src= 里取
curl -sk https://<host>/ | grep -oE 'src="[^"]+\.js[^"]*"'
```

页面只列 20 个 `<script>`，其中 12 个是 `main~*`——**业务代码全在这 12 个里，`vendor.*`/`DESKTOP~*`/`MOBILE~*` 只当索引用**。一次 `while read u; do curl -o $(basename $u) $u; done` 拉全（本案 12 个 main chunk 共 1.4MB，164 条 `/api/` 路径）。

## 7. 资源在第四方 CDN 时，目标主机上的 `/static/` 全部 404

本案前端资源不在目标主机，而在 `https://media-hash.trafficmanager.net`（Azure Traffic Manager）：

- `https://<target>:8888/static/js/main.js` → 404 150 字节
- `https://media-hash.trafficmanager.net/static/js/<真实文件名>` → 200

所以"目录爆破 `/static/js/` 全 404"不代表资源不存在，只代表你打错了主机。**从 HTML 的 `src=` 直接取绝对 URL**，不要对相对路径做拼接假设。`trafficmanager.net`、`cloudfront.net`、`alicdn.com` 这几个出现在 JS 引用里时，直接把整个资源域当独立目标提指纹（它自己可能就是一台可枚举的存储/加速面）。

同理：`main~x` 404 时先确认是不是打在了目标主机而不是 CDN 主机上——这是本次白白多花的一轮。
