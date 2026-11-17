# 13 · 2026-11 仓库吸收增量（马体 / 检测规则 / 伪装）

源：cvebird 频道 2026-10→11 批次里判 merge 的 webshell 仓（`k0e1y/-webshell`、`sixenn45/webshell`、`VinzSecurity1337/WebShell`、`tjut-lfl/webshell-watch`、`ZackSecurity/Zack-BypassWeb`）。只收可迁移的工程细节。

## 1. 四个马体构造技巧

| 技巧 | 做法 | 为什么有效 |
|---|---|---|
| **docblock 藏函数名** | 把 `base64_decode`／`assert` 之类的函数名拆成 base64 塞进 `/** ... */` 注释块，运行时从注释里读回来再 `call_user_func` | 静态扫描按「函数调用点」抓，注释块不在 AST 调用图上；PHP 侧 `getDocComment` 或正则自取即可 |
| **hashCode 匹配方法名** | 不写方法名，写 `crc32('exec')` 这样的整数，运行时遍历类方法算哈希再匹配 | 字符串特征全灭；对 JSP/Java 马有效，绕过按方法名字典匹配的检测 |
| **子加载器绕 LinkageError** | 第二次注入同一个类会 `LinkageError: duplicate class definition`；先用子 ClassLoader（`new URLClassLoader` 或自定义）加载一份新的，再从子加载器反射调用 | 同一 JVM 内可以反复拿到「新类」，内存马热更新不再要求卸载 |
| **goto 平坦化 / 十六进制函数数组** | 把控制流拆成 label + `goto`，把函数名数组全部写成 `"\x65\x78\x65\x63"` 形式 | 破坏 CFG 可读性 + 灭字符串特征；两类在 PHP 马上都实测可用 |

## 2. 冰蝎 4.1 的伪装思路（比多态混淆更值）

不给马做变形，而是**让它直接访问时回显 8 家 WAF 厂商的拦截页**（阿里云/腾讯云/Cloudflare/Imperva/SafeDog/长亭/安恒/360 的 403 页面模板）。防守方手工访问只看到「已被拦截」，扫描器指纹库对上的是 WAF 而不是马。

判据：请求缺自定义头/缺正确 session 时返回对应的 WAF 拦截页 HTML；带对了才进正常逻辑。落地时把 WAF 页面模板随马一起存，按 `User-Agent` 或 `Accept-Language` 选模板。

## 3. 检测规则集（当回归测试用）

`tjut-lfl/webshell-watch` 的 77 条规则可直接当**免杀回归测试集**：

- 哥斯拉：`16hex + Base64 + 16hex` 三段结构、`pass=` 参数名、特定 `User-Agent` 池、JA3 指纹
- 冰蝎：AES 固定头、`Content-Length` 与 body 长度关系、心跳间隔
- 蚁剑：`@ini_set("display_errors","0")` 前置、base64 参数名特征

用法：每生成一个新马，先跑这 77 条规则，命中的逐条改；比只丢 VT 更有针对性（VT 是黑盒，规则集是白盒）。

## 4. 一过性马的两个补充

- **PHP `register_shutdown_function` + `unlink(__FILE__)`**：请求结束即自删，日志里只剩一次 200
- **JSP 编译产物残留**：Tomcat 的 `work/Catalina/localhost/<app>/org/apache/jsp/*.java` 会留源码副本；打完记得清 `work` 目录，否则取证方直接读源码
