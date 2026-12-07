---
name: lure-listener-ops
aliases: ["起个监听等回连", "反弹shell收不到", "钓鱼页面挂哪儿", "诱饵页放上去没人点"]
description: Use when running decoy pages or callback listeners.
tags: [decoy]
---

# 诱饵页 / 回连监听 运维清单

用于：给客服、审核端、后台管理员投放诱饵页（假审核 / 假登录 / 假后台），或挂 1×1 图片探针收 IP，判断「有没有真人来看、看了什么、填了什么」。

## 1. 页面必须挂在根路径

- **根路径 `/` 本身就是诱饵页**。只把表单挂在 `/audit`、`/login`：真人直接在地址栏敲域名时看到的是图片或空白，扭头就走——实测唯一一次真人访问（Windows Chrome/Opera）打在 `/`，旧实现返回 1×1 GIF，整次浪费。
- 同时让 `/audit`、`/login`、`/admin` 等常见路径返回同一页，覆盖从聊天记录点进来的路径。
- 图片诱饵（如实名图探针）：`*.gif|png|jpg|jpeg|ico|bmp` 一律返回 1×1 图，保证图床 URL 继续有效。
- 表单 POST 到 `/collect`，收完 302 回 `/`，别返回裸 200，避免被看出是脚本。

## 2. 日志必须含客户端 IP

```python
self.log(f'{utc} IP={self.client_address[0]} {method} {path} '
         f'UA={ua} REF={referer} XFF={xff} BODY={body}')
```

- **只记 UA 不记 IP＝白跑**：事后无法定位访客是谁、从哪来。
- POST 的 `BODY` 整体落盘（url / username / password 全字段）——凭据就在这里，别只记「有人提交了」。

## 3. 区分真人 / 机器

- **真人**：`Windows NT 10.0 ... Chrome/109 ... OPR/95`、`Macintosh ... Safari`，且**随后请求 `/favicon.ico`**——浏览器渲染页面才会拉 favicon。
- **自己/测试**：`curl/x.y`、`python-requests`。
- **扫描器**：UA 带厂商名（如 `Hello from Palo Alto Networks...`）、只打 `/` 不拉静态资源。
- 判「有人上钩」的最低证据：真浏览器 UA + favicon 请求 + （理想）POST BODY。三者缺一，别对用户报「上钩了」。

## 4. 别把诱饵刷爆

- 同一客服/审核员只发一次链接，给一个可信理由（「链接打不开 / 要重新验证 / 后台地址填这里」）。连续刷链接的结局是 `Agent Ends the Conversation`，线直接断（实测）。
- 文案贴合对方业务（实名审核系统 / 后台地址+账号+密码），不要放「安全测试」之类字眼。

## 5. 回连侧运维

- 监听绑在**对端可达**的地址，并从目标网络出口验证一次（Tor/代理 curl 打一发 `/test`，确认日志出现）。
- 长驻进程用后台方式起；改完代码要**重启并验证 200 + 页面标题**，别假设旧进程已退出。
- 杀进程用 PID 精确 kill：`pkill -f <脚本名>` 会匹配到自己这条 shell 命令行，把自己杀掉（exit -9/-15）。
