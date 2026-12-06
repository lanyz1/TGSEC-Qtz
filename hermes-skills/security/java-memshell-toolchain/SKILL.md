---
name: java-memshell-toolchain
aliases: ["内存马用哪个生成器", "哥斯拉内存马怎么投", "马打进去连不上", "内存马怎么过检测"]
description: Use when 打 Java 内存马：生成器选型(MemShellParty/哥斯拉MCP)/探测马/投递/三判据反检测。
---

# Java 内存马工具链（2026-10 增量）

库内 `webshell-deploy/references/memory-webshell.md` 是**手写反射注册**的教科书（Filter/Servlet/Listener 三型 + 反射拿 StandardContext）。本卡补的是 2026 年实战侧：**生成器工具、探测马、MCP 化驱动、以及防守方到底怎么查**。两卡配合用：先本卡选型→再回去看注册代码。

## 0. 选型一句话

- 有文件写权限 + 目标不查马 → 直接文件马，别折腾内存马。
- 无写权限 / 有文件监控 / 要持久到进程生命周期 → 内存马。
- 目标有 RASP（冰蝎/哥斯拉特征、javaagent 名单、`/proc/self/maps` 监控）→ 用 **Agent 型 + 伪装类名 + 请求头触发**，别用 Filter 注册型。
- 要批量/自动化 → MemShellParty 的 **MCP 端点** 或 Godzilla-MCP（56 工具）直接挂给 agent 调。

## 1. 生成器矩阵

| 工具 | 形态 | 覆盖 | 什么时候用 |
|---|---|---|---|
| **MemShellParty** | Docker / GUI jar / 在线站 / **MCP** | JDK6–25；Tomcat/Jetty/WebLogic/WebSphere/Undertow/Resin/GlassFish/Apusic/BES 系；哥斯拉/冰蝎/蚁剑/Suo5/NeoreGeorg 功能 | 首选。体积比 JMG 小 30%，Agent 型 ASM 小 80%；自动化测试矩阵，生成即用 |
| 哥斯拉插件（JMG 系） | GUI 插件 | 老版本 Tomcat/中间件 | 只有老 JDK 或 MemShellParty 不适配时 |
| **Godzilla-MCP-Headless** | MCP（stdio / HTTP+SSE） | Java/PHP/C#/ASP 全系马 14 种 cryption | 已有哥斯拉 `data.db`、要 agent 直接控 shell |
| 冰蝎/蚁剑内置 | GUI | 各自生态 | 只做流量加密对接，不做生成 |

### 1.1 MemShellParty 起服务

```bash
docker run --pull=always --rm -it -d -p 8080:8080 --name memshell-party reajason/memshell-party:latest
# 或 ghcr.io/memshellparty/memshell-party:latest
# 打开 http://127.0.0.1:8080
```

**MCP 端点（关键）**：boot 服务内置 Streamable HTTP MCP，`http://127.0.0.1:8080/mcp`。可以把它挂进任何支持 MCP 的 agent，让 agent 直接生成内存马/回显马，不用点 GUI。

> 在线站 `https://party.mem.mk` 只适合试；它生成的马**可能带第三方后门**，公网目标一律本地 Docker 生成。

### 1.2 先打探测马，再生成

MemShellParty 自带**探测马**：探测出来的「服务类型」就是可生成的服务类型（不是中间件名）。例：Apusic10 探测结果是 GlassFish（二开），就按 GlassFish 生成。
流程：`探测马 → 看回显服务类型/JDK 版本 → 选同类型马 → 生成 → 投递`。跳过探测这一步，Tomcat 9 的马丢到 Tomcat 10（Jakarta 命名空间）必然 404。

### 1.3 Godzilla-MCP-Headless（56 工具）

```bash
# Releases 下 godzilla-mcp-<ver>.jar；运行时需要你自己的 godzilla.jar 当类库，不启动 GUI
java -jar godzilla-mcp-<ver>.jar            # stdio 模式，Claude Desktop/Codex 直接拉起
java -jar godzilla-mcp-<ver>.jar --http     # HTTP/SSE，端点 /mcp
```
关键能力（都是 MCP tool 名，可直接调）：
- `memory_shell_inject` / `memory_shell_list` / `memory_shell_unload` —— 内存马注入/列出/卸载
- `filter_shell_add` / `filter_shell_list` / `filter_shell_remove`
- `generate_shell`（JSP/PHP/C#/ASP，14 种 cryption）
- `php_bypass_disable_functions`（mem/env/fpm/amc 四方式）、`php_attack_fpm`（FastCGI 直打 FPM）
- `mimikatz`（内存加载）、`csharp_memory_shell`、`windows_privesc`（bad/sweet/efs/lemon）
- 与哥斯拉共用同一个 `data.db`，已存 shell 直接连

实战意义：拿到 shell 后不用来回切 GUI，agent 直接 `list_shells → exec_command → memory_shell_inject` 一条链。

## 2. 投递路径（从「已有代码执行」到「内存马」）

| 入口 | 生成什么 | 备注 |
|---|---|---|
| 反序列化（CC/Shiro/Fastjson/Jackson） | 直接打 MemShellParty 的「反序列化」载荷 | 优先，不落文件 |
| 表达式/SSTI（SpEL/OGNL/Freemarker/Velocity） | 「表达式注入」载荷 | SpEL 用 `T()` 反射；OGNL 注意 Struts 版本 |
| JNDI（Log4Shell 等） | 远程类加载 → 静态块里注入 | 目标 JDK 高版本需 `trustURLCodebase` 或本地 gadget |
| 文件上传（JSP/PHP） | 先落最小 JSP → 执行注入 → 删文件 | 最稳，但会留短暂文件痕迹 |
| 数据库/计划任务 | 写 UDF/存储过程 → 起 JVM 进程 | 慢，最后手段 |

**投递后必做**：删落地文件 → 验证马活着（发一次触发请求）→ 再谈提权。

## 3. 防守方怎么查（决定你怎么藏）

Cypewake/jvm-memshell-lab 的实测结论，分两层：

```
RASP 层（JVM 内）：Hook Runtime.exec / ClassLoader.defineClass   ← 内存马注入正面冲突在这
──────────────── JVM 边界 ────────────────
eBPF 层（内核）：看不到 defineClass（它不产生任何 syscall）；只能看到马往外连/起子进程那一刻
```

**三判据探针**（防守方 actual 检测逻辑）：
1. **注册表差集**：运行时 Filter/Servlet/Listener 注册表 vs `web.xml`/注解扫描结果，多出来的就是马。
2. **无文件类**：类加载器里存在、但磁盘上找不到同名 `.class`。
3. **字节码特征**：常量池里的 `Runtime.exec`/`ProcessBuilder`/`defineClass`/可疑字符串。

实测：伪装类名（`javax.servlet.Listener` 风格命名）的 Servlet 马、Listener 马，**三判据全部报出**——改名没用。

**对抗要点**：
- 注册表差集打不掉 → 用 **Agent 型**（Instrumentation 改已加载类，不新增注册项），代价是要 attach 权限（`tools.jar` / `jcmd` / 目标 JDK 版本匹配）。
- 无文件类打不掉 → 别用自定义类名，直接复用容器已有类的字节码位置（Agent 型天然满足）。
- 字节码特征 → 别在常量池写明文命令；用反射+参数化，触发头用无害字符串。
- 请求触发用**自定义 header**（如 `X-Requested-With: XMLHttpRequest` 之外的自定义值），别用 `?cmd=`。
- 内存马重启即失 → 需要跨重启就配 Agent 持久化（`-javaagent` 写进启动参数 / 容器 hook），那是另一件事（见 `linux-root-persistence-stealth`）。

## 4. 已知坑

- **Jakarta vs javax**：Tomcat 10+/Spring Boot 3 用 `jakarta.servlet.*`，9 及以下用 `javax.*`。拿错包 100% 不生效，还不报错。
- **Spring Boot 内嵌容器**：`StandardContext` 反射链在内嵌 Tomcat 上仍可用，但 `ServletContext` 拿法不同（`request.getServletContext()` 在 WebFlux 下没有）。
- **WebLogic/WebSphere** 有自己的 `ServletContext` 实现，别套 Tomcat 反射链，用 MemShellParty 对应类型。
- **JDK 17+ 模块限制**：`--add-opens` 缺失时反射 `setAccessible` 抛 `InaccessibleObjectException`；MemShellParty 会自动挑绕过的载荷版本。
- **多个马共存**：MemShellParty 声称不影响正常流量，但两个 Filter 马抢 `/*` 时后者可能覆盖前者，只留一个。
- **Agent 型需要 attach**：`jcmd <pid> JVMTI.agent_load` 或 `java -jar agent.jar <pid>`，目标 JDK 与 agent 编译版本要匹配（8/11/17/21 分开编）。
- **测马别用生产**：注入后先 `memory_shell_list` 确认，再发一次无害命令（`whoami`），确认能删（`memory_shell_unload`）再上真活。

## 5. 一句话链

`探测马拿服务类型 → MemShellParty 生同类型马（或 MCP 直接调）→ 反序列化/SSTI/上传投递 → 删文件 → 自定义 header 验证 → 需要跨重启再上 Agent 持久化`

---
来源：MemShellParty（2026-10，JDK6-25 矩阵）、Ch1ngg/Godzilla-MCP-Headless（56 工具）、Cypewake/jvm-memshell-lab（三判据实测）。
