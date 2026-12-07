# 从压缩 bundle 反查调用点（上传契约 / 后台接口 / token 键）

适用于 Vite/Rollup 构建的 Vue 后台（chunk 名形如 `功能名-hash.js`）与 uni-app H5 主包。

## 1. 按功能名定位 chunk

构建产物的 chunk 名保留了页面语义，直接按业务词 grep 文件列表：

```bash
grep -l "登录凭证" ach/*.js          # → ach/UserList-TuPzE6KP.js
grep -l "openUrl" ach/*.js
```

45 个后台 chunk 里定位一个功能，比一个个读快一个数量级。

## 2. 压缩别名两级反查（拿到真实 API 路径）

chunk 头部是 import 映射：

```js
import{...,a0 as Xl,...} from "./index-D82VXa43.js";
```

意思是：本 chunk 里的 `Xl`，在 index 包里导出名是 `a0`。

在 index 包尾部找导出对应的**本地函数名**：

```bash
grep -oE '[A-Za-z_$][A-Za-z0-9_$]{0,20} as a0[,}]' ach/index.js
# → vte as a0,
```

再找定义（minified 单行文件用 python 开窗，不要用 `grep -oE '.{0,300}...'`，会超时）：

```python
import re
s=open('ach/index.js',encoding='utf-8',errors='replace').read()
for m in re.finditer(r'\bvte\b',s):
    print(s[max(0,m.start()-120):m.start()+200])
# → function vte(e){return be.post("/admin/user/login-as-app",e)}
```

三步拿到真实路径 + 方法。

★ **不要对着 chunk grep `"/admin/"` 找路径** —— 路径常量全在 index 包里，调用点只有别名。
★ 大文件上 `grep -oE '.{0,400}关键词.{0,80}'` 会因回溯超时（120s+）；一律改 python 按 offset 开窗。

## 3. form 模型 ≠ 提交体（注册/登录字段踩坑）

组件里的表单声明只是 UI 模型：

```js
const I=e({phone:"",loginPassword:"",confirmPassword:"",inviteCode:""})   // ← 表单模型
```

真请求体是提交函数里**另一个对象字面量**：

```js
await F({nickname:`用户${phone.slice(-4)}`, phone, loginPassword, confirmPassword,
         tradePassword:loginPassword, inviteCode, deviceType, deviceCode,
         deviceFingerprint, deviceBindId:"", riskClone:false, riskScript:false})
```

⇒ **永远读提交函数那一行**。少 `nickname` 服务端回「请输入用户名」，
拿 `username`/`name`/`userName` 猜一辈子都不对；同理「两次密码不一致」说明
`confirmPassword` 在位而**主密码键名错了**（实测主键是 `loginPassword` 不是 `password`）。

本地校验顺序也能读出来：`if(!phone)… if(密码<6)… if(a!==confirm)…` 挨个 return，
所以「两次密码不一致」出现在短信码校验之前 ⇒ 可据此判断表单根本没做短信码。

## 4. 常用抓取正则

```bash
grep -oE '"/[a-zA-Z0-9_/${}.-]{4,60}"' chunk.js | sort -u     # 绝对路径常量
grep -oE 'url:"[^"]{2,60}"' chunk.js | sort -u               # axios 封装键
grep -oE 'localStorage\.(get|set)Item\("[^"]+"' *.js | sort -u # token / 状态键
grep -oE '[A-Za-z_$][A-Za-z0-9_$]{0,20} as [A-Za-z0-9_$]{1,4}[,}]' index.js  # 导出映射
```

## 5. 找到后台写接口后，同时找"客户端读"接口

外带通道靠配对：后台 chunk 里拿到 `POST /admin/xxx`，
主包/H5 包里 grep `"/app/xxx"` 找同一实体在用户侧的读接口。
两边字段名往往不同（后台 `popupImage` vs 客户端 `image`），以各自请求体为准。

## 6. 验证顺序（别跳过）

1. 用真实用户 token 调用户侧接口 → 拿到正常响应
2. 用无 token / 用户 token 调后台接口 → 应回 `未登录` / `登录已失效` 两种不同文案
   （两者有差异说明中间件先看 token 存在性再看签名，可作为探测信号）
3. 只有在拿到同源执行后，才去用后台写接口做外带
