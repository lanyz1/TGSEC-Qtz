---
name: spring-elmatcher-spel-injection
aliases: ["表达式注入能执行命令", "安全框架版本有注入", "外部输入拼表达式"]
description: "Use when Spring Security 5.7–7.1.2 且应用把外部输入绑到 RequestMatcher：ELRequestMatcher 走 StandardEvaluationContext → SpEL 注入到 RCE。"
version: 1.0.0
revision_date: 2026-11-24
license: MIT
category: redteam
tags: [spring, spring-security, spel, injection, elmatcher, requestmatcher, cve-2026-59273, java, databinding, rce, abraxas]
---

# Spring Security ELRequestMatcher — SpEL 注入（CVE-2026-59273）

CVSS 3.1 **9.8** `AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H`，CWE-94/95/470。影响 **7.1.0–7.1.2、7.0.0–7.0.8、6.5.0–6.5.12、6.4.0–6.4.19、5.8.0–5.8.28、5.7.26 及更早**；修在 **7.1.3 / 7.0.9**（6.x/5.x 只有商业补丁 6.5.13/6.4.20/5.8.29/5.7.27）。Spring Boot 4.1.3 / 4.0.10 起带对应版本。

## 一、机理

`ELRequestMatcher` 用 `StandardEvaluationContext` 求值（允许 `T(...)` 类型引用与静态方法）。Spring 的类型转换会把一个**字符串**变成 `ELRequestMatcher`（构造函数 `ELRequestMatcher(String)`），所以只要应用把外部输入绑定到 `RequestMatcher` 类型的属性，表达式就是攻击者的。

补丁差分（javap 字节码，lab 实录）：

```text
7.1.2 createELContext: new  StandardEvaluationContext
7.1.3 createELContext: invokestatic SimpleEvaluationContext.forReadOnlyDataBinding
                       invokevirtual ...Builder.withInstanceMethods
```

`withInstanceMethods()` 保留 → 实例方法仍可用；**只有 `T(...)` 被拒**，所以探测必须用类型引用，不能用 `.toUpperCase()` 之类。

## 二、可达性条件（唯一的门槛）

应用侧必须存在「外部输入 → `RequestMatcher` 属性」的绑定，例如：

```java
public class Settings {
    private RequestMatcher matcher;   // 有 setter
}
@PostMapping("/settings")
public void save(@ModelAttribute Settings s) { ... }   // BeanWrapperImpl 绑字符串
```

`BeanWrapperImpl#setPropertyValue` → 类型转换找到 `ELRequestMatcher(String)` 构造 → 存入。请求匹配时 `ELRequestMatcher#matches` 求值。

## 三、探测 payload（三行差分）

| 表达式 | 7.1.2 | 7.1.3 | 含义 |
|---|---|---|---|
| `1 + 1 == 2` | 匹配 | 匹配 | 算术两边都过（对照） |
| `'witness'.toUpperCase() == 'WITNESS'` | 匹配 | 匹配 | 实例方法两边都过（**不能当判据**） |
| `T(java.lang.Math).abs(-1) == 1` | 匹配 | `SpelEvaluationException` | **唯一可靠判据** |

确认 `T()` 能解析后再上真实链（这一步 lab 没做，属推断，按现场版本自测）：

```text
T(java.lang.Runtime).getRuntime().exec("id")
T(java.lang.ProcessBuilder).new(...)  # 或用 ProcessBuilder 数组构造
T(org.springframework.util.StreamUtils).copy(...)  # 读文件/回显
```

回显受限时走 DNS/HTTP OOB，或 `exec` 后写 web 目录。

## 四、判据

- **L1**：响应行为（403→200、路由命中变化）随表达式改变。
- **L2**：`T(java.lang.Math)` 在目标版本上生效（对比 `T(...)` 报错 = 已修）。
- **L3**：`T(java.lang.Runtime)` 起进程；OOB 或落文件确认。

拿不到绑定点时，jar 版本再老也打不到 —— 这条的 reach 是"应用绑定"，不是"库自身"。

## 五、坑

- 只有实例方法的回归测试在两个版本都通过 → 会误判"已修"。必须用 `T()`。
- `PropertyEditor` 注册与否不影响：lab 里 `editor=none`，绑定照样走 `ELRequestMatcher(String)` 构造。
- 版本区间按 **7.1.2 / 7.0.8 / 6.5.12 …** 对，不要只记大版本；商业线 6.x/5.x 没补丁。
- 绑定入口可能是 JSON（Jackson 反序列化到 `RequestMatcher` 子类型）也可能表单；先看 DTO 字段类型。
- WAF 常拦 `T(`、`Runtime`；用 `T(java.lang.Math)` 做无害探测，成功后再变形。

## 六、审计方法

1. `grep -rn "RequestMatcher" src/` 找字段/setter。
2. 看这些字段是否出现在 `@ModelAttribute`/`@RequestParam`/Jackson DTO 里。
3. 对应 controller 是否匿名可达。
4. 版本核对（`mvn dependency:tree | grep spring-security-web`），再回 L2 探测。

## 七、修

升 7.1.3 / 7.0.9；不能升就不要把外部输入绑到 `RequestMatcher`。没有任何配置级 workaround。

## 八、相关卡

`spring-actuator-cloud-takeover`（Spring 面另一条链）、`java-audit-pipeline`（源码审计）、`deser-miss-pack-2026`（Java 反序列化）。
