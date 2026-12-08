---
name: flutter-web-reverse
aliases: ["main.dart.js还原接口", "网页版客户端扒后端接口", "编译后的js看不懂", "从dart转的js找地址"]
description: "Use when 目标是 Flutter Web：从 main.dart.js 还原 API。"
version: 1.0.0
tags: [pentest, web, flutter, dart2js, api, recon, contract-recovery]
---

# Flutter Web（Dart2JS）API 契约还原

来源：2026-11 知聊/LIVEHUB 案例。Flutter Web 编译产物是 `main.dart.js`（Dart2JS 压缩后 JS），**与 APK 的 `libapp.so` 是两套完全不同的东西**：不要装 blutter，不要找 `libflutter.so`，不要按 AOT 快照的思路做。

## 脚本清单

本卡的可执行件在 `scripts/`，直接调，不用自己拼：

- `scripts/dart_paths.py`（945B）— python3 dart_paths.py ./main.dart.js python3 dart_paths.py https://target/assets/main.dart.js
  `python3 scripts/dart_paths.py` ｜ 位置参数，见上面用法

占位符 `<host>` / `<token>` 按现场替换；带 `-h` 的先跑一遍看全参。

## 认页（三个特征同时满足即是）

- `<title>` 为空，页面 HTML 只有 2–3KB 外壳
- 引 `flutter_bootstrap.js` / `flutter.js` / `main.dart.js` / `canvaskit/`
- 页面源码里几乎没有任何业务文本（内容全在 canvas 上渲染）

→ curl 拿到的是壳，浏览器里看到的内容抓不到 DOM。**直接去读 JS，不要在 HTML 上浪费时间。**

## 顺序

### 1. `manifest.json` 先读

`name` / `short_name` 是应用名；`description` / `background_color` / `theme_color` 常顺手泄露定位。实测把 `background_color` 写成「#0175控制端」，一句话就把这个 App 定性成控制端。

### 2. 拉 `main.dart.js` 提路径

Dart2JS 不加密字符串。`/"\/api\/[A-Za-z0-9_\/{}$.\-]+"/g` 一把梭，去重排序即得接口清单（实测 98 条，含 `/api/v1/auth/register`、`/users/search`、`/media/files/`、`/conversations`、`/messages/sync`）。

批量跑：`scripts/dart_paths.py <main.dart.js 路径或 URL>`。

### 3. 请求体字段名 + 类型

字段名藏在压缩后的构建调用里，形如 `n.k(0,"field",value)`（字段名是**第 2 个参数**），或直接是对象字面量 `{device_id:...,platform:3,device_name:...}`。

**类型比名字更容易出错**：空 body 打回去的报错只能验证「字段存不存在」，验证不了类型。实测 `device.platform` 是**数字 `3` 而不是字符串 `"3"`**，类型错就恒回「参数错误」，连试三轮都是同一个错，看起来像字段名全错。

找类型的办法：定位构造该对象的工厂方法（本例 `It()`），把它整段打出来看返回的字面量。

### 4. 先拉开关接口，再动提交

`register-config` / `login-setting` 这类接口直接给 `enabled` / `invite_required` / 功能开关 / 验证码要求，比盲提交省一轮会话。有 `invite_required:false` 就先注册一个测试号拿 token，再谈别的。

### 5. 多域名同壳判定

几个域名回**字节数完全一致**的壳（实测都是 2,857B）= 同一套 SPA 镜像，不是多套系统。真 API base 写在 `main.dart.js` 的明文常量里，去那里读，不要在域名之间猜。镜像节点上的 `/endpoints.json` 之类配置分发接口的 payload 常是 **base64 明文 JSON**，解出来就是完整域名池。

## 坑

- **别拿 blutter**：那是 APK `libapp.so` 的工具，对 `main.dart.js` 无效。
- **别指望 DOM 抓取**：内容在 canvas，`innerText` 永远是空。要抽文本只能读 API 响应。
- **字符串是明文但不是原样**：Dart2JS 会把字符串拆成多段拼接，单条正则要足够宽（允许 `+` 拼接、允许转义）。
- **`platform`/`gender`/`type` 这类枚举字段优先试数字**，Dart 的 int 序列化不会带引号。
- **注册成功不等于能用**：拿 token 后打一次 `/users/me` 类接口确认角色位（`is_customer_service`、`can_broadcast`），再决定往哪条线走。

## 产出

1. 完整路径清单（去重）
2. 每个写接口的字段表 + 类型
3. 至少一个真实可用的测试账号 token
4. 镜像域名池与真 API base
