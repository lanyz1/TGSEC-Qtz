# Reversing a webpack-computed request-signature header

Use when a SPA attaches a custom header (`abcCode`, `X-Sign`, `X-Timestamp`, `sign`, `ts`) and every call
without it answers a *misleading* error — `当前前端应用版本不一致`, `链接不正确`, `请求超时`, `认证失败`.
Treat the message as "header missing/invalid", never as a version problem to fix.

## 1. Locate the call site, then the module chain

Grep the lazy chunks for the endpoint path, then read ~250 chars around the URL:

```js
Object(o["b"])({url:"/api/x/getAccountChat", method:"post", params:t,
  headers:{"abcCode":Object(a["b"])(), ab:Math.floor(1e9*Math.random())}})
```

`a`/`o` is `t("<moduleId>")`. The module you land on is usually only a **re-export**:

```js
"61f7":function(e,a,t){ t.d(a,"b",(function(){return n["b"]})); var n=t("c38a3"); ... }
```

Follow the chain to the last id. Definitions live in the **app bundle** (`chunk.app.<build>.js`), not in the
lazy `chunk-*.js` you already have — pull it from the login page's script list (or `performance.getEntries()`
inside the browser) and save it locally before grepping.

## 2. Decode the obfuscated constants

The generator is control-flow-flattened and hides strings as number arrays:

```js
function i(e){for(var a="",t=0;t<e.length;t++)a+=String.fromCharCode(e[t]^t%5+1);return a}
var o=[[99,118,108,101],[116,108,102,119,102,96,114,102],...];
... window[i(o[0])](m)   // window["btoa"](m)
```

Python equivalent for any such array:

```python
def unx(a): return ''.join(chr(c ^ (i % 5 + 1)) for i, c in enumerate(a))
```

Typical yield: `btoa`, `unescape`, `encodeURIComponent`, `encodeURI`.

## 3. Evaluate the constant — literally

The salt is written as an intimidating arithmetic expression inside a guard function, e.g.
`4294967296*(79^94) + ((1162260758^2813575637)>>>0)`. Compute it in Python with the same operators
(`^` is XOR, `>>>0` is `& 0xFFFFFFFF`); hand-copying an 11-digit value one digit off reproduces the exact
symptom (`请求超时` / `链接不正确`) that makes you blame the algorithm.

The final shape is almost always:

```python
abc = base64.b64encode(str(int(time.time()*1000) + CONST).encode()).decode()
```

(`unescape(encodeURIComponent(String(n)))` is the identity for a decimal string — no need to emulate it.)

## 4. Verification ladder — three formats, three distinct answers

| payload | expected when cracked | meaning |
|---|---|---|
| no header | version/link error, 500 | header never supplied |
| `base64(str(now))` | `请求超时` | format accepted, window offset wrong |
| `base64(str(now+CONST))` | business JSON | correct |

Calibrate the clock from a response `Date` header only if the third form still times out; the server compares
against its own clock, and the window is short (~10 s), so **recompute per request** — a long sweep whose later
half reuses one stale code returns all-timeout false negatives.

## 5. What the signature gate does and does not unlock

The header is transport-level. Behind it sit separate data-level checks that the signature does nothing about:

- list/message endpoints still resolve the table from the **caller's tenant shard** → `200` + `total=0`;
- object endpoints still enforce `该对象不属于你` / `已退出该群`;
- some handlers exist only on one deployment (`404` on the sibling host even with a valid code).

So grade it as "client-side signing bypassed", and only claim content access once rows containing *foreign*
identifiers come back. A `200` with an empty `rows` is the miss, not the win.

## 6. Reuse the same code path for POST

POST probes through a CDN edge rewrite are 403'd even with a valid signature. Issue them from inside a page
on the same origin so the clearance cookie rides along:

```python
pg.evaluate("""async(a)=>{const[tok,body]=a;
  const abc=btoa(unescape(encodeURIComponent(String(Date.now()+CONST))));
  const r=await fetch('/api/x',{method:'POST',headers:{'Authorization':'Bearer '+tok,
    'Content-Type':'application/json',abcCode:abc},body:body});
  return r.status+' '+(await r.text()).slice(0,300)} """, [tok, body])
```

## 7. 签名不是唯一的门：身份头 + 随机数

同一个 `版本不一致` / `链接不正确` 报错，可能是**三件套缺任意一件**，不只是签名：

```http
GET /<prefix>/x/getAccountChats?csId=<id>&chatsType=0&ab=<rand10>
abcCode: base64(str(now_ms + CONST))
username: <当前登录名>
```

`ab` 是查询参数里的随机 10 位整数；`username` 是**当前登录账号自己的用户名**（不是对象 id、不是租户号）。前端每次请求都带，服务端用它判定「请求来自真实登录前端」，发空串等价于没带。签名算法早就对了，缺的是身份头 —— 继续给算法调参是纯浪费。

**定位方法：别再读 bundle，去 diff 一条真请求。** 在已登录页面里拦 `/biz/*` 的 fetch（或从 `performance.getEntries()` 挑一条），打印完整 headers + query，和自己复现的请求逐字段比；差异字段就是缺口（本例只差一个空 `username`）。

**token 在 localStorage 时靠「点 UI 抓包」往往零流量** —— 页面没真正发请求，你只抓到几个首屏接口。要么让页面自己走到会发目标请求的那一步，要么在 console 里用页面自己的 fetch 包装重放，别据此断定「该接口不由前端调用」。

补齐后的校验顺序：先打一个无参、不落库的探针接口，回业务 `200` 证明三件套被接受；再打真接口，报错形态变了才是身份头生效的证据。
