---
name: recon-probe-engineering
aliases: ["写个脚本先分诊", "怎么判断扫出来是真的", "批量探测脚本怎么写", "对照组怎么加"]
description: "Use when 写一次性侦察分诊脚本：状态集、基线、对照组、自测。"
version: 1.0.0
tags: [recon, triage, probe, scripting, false-positive, state-machine]
---

# 侦察探针工程：让脚本不撒谎

写的是 `site_triage.py` / `admin_surface.py` 这一类「一条命令把域名变成结论」的脚本。
**这类脚本最大的风险不是漏扫，是自信地报出错误结论**——一个假 open、一个假后台，会让后面三小时打在空气上。

与 `recon-discriminators`（怎么**读**探测结果）互补：那张卡是判官，本卡是**怎么造一个不会骗人的探针**。

## 一、先定状态集，再写代码

不要一上来就 `requests.get` 然后 `if 200: print('found')`。先写死一组**有限、互斥、每个都能直接对应下一刀**的状态：

```
OPEN      命中且未鉴权        -> 直接进
LOGIN     有认证面            -> 默认口令 10-20 个，无果转逻辑
REDIRECT  3xx                -> 记录落地，别当结论
BLOCKED   401/403            -> edge bypass
SOFT404   200 但与基线同指纹  -> 假，丢弃
PAGE      200 但是通用/平台页 -> 不是目标面
MISS      404                -> 无
ERR       连接失败            -> 单独归因，别混进 MISS
```

端口同理要三态以上：`open`(有回包) / `synack-only`(连上但零回包) / `closed` / `filtered`。

**验收标准**：拿任何一个状态问「下一步做什么」，如果答不出来，说明状态切错了。

## 二、三个必备控件

### 2.1 基线控件（治 catch-all / 软 404）

扫之前先打一个**保证不存在的路径**，拿它的 `len` 和 body 结构指纹做基线。之后只有**与基线不同**的响应才是候选。
SPA、多租户模板站、反代会对任意路径返回同一个 200；不设基线，报告里全是假命中。

### 2.2 对照组控件（治出口在代答）

同时探两个**几乎不可能有服务**的高位端口（如 49151 / 60123）。它们也「连得上」⇒ **本次所有 synack-only 结论作废**，出口中间层在 SYN 代答，端口扫描整体不可信。
历史案例：高防 IP `43.159.x` 对任意端口回 SYN-ACK。

### 2.3 窗口控件（治系统性漏判）

特征匹配的截断位置是**结论级**参数，不是性能优化。
实测：GitHub 登录页 46KB，`<input type=password>` 在前 20KB 之外；只搜 `body[:20000]` 会把登录页判成普通页，而且**看起来像「目标没有登录页」而不是「我没扫到」**。
规则：登录/后台类页面给 **60KB**，或直接全文搜。

## 三、特征设计：别让目标自己证明自己

**路径名、页面标题、URL 片段都会回显进 body。** 打 `/actuator` 拿到的页面里当然有 `actuator` 这个词——拿它当特征等于自证。

实测代价：管理面探测脚本用 `sidebar` / `el-menu` / `actuator` / `dashboard` 这类弱词做特征，把 GitHub 的用户主页（`/cms/`、`/wp-admin/`、`/debug/`）判成 **42 个「未授权后台」**。

三层修法：

1. **负面词先判**：`GitHub|GitLab|Bitbucket|Gitee|page not found|仓库|repository|该用户不存在|个人主页` → 归「平台页」，不进目标判定分支。
2. **强特征才认**：`管理后台|系统管理|运营后台|退出登录|注销登录|admin panel` 这类语义强特征；弱词一律剔除。
3. **结构证据**（UI 框架 + 导航/表单）作次级判据。

修完同一目标假阳性 42 → 0，且 `/login` 仍能正确判成登录面——**强特征与负面词两条不冲突**。

## 四、先校正入口再扫

输入不带 scheme 时，base 默认是 `http://`。打一个强制 HTTPS 的全站，**每条路径都 301**——首版会把「全站只有 REDIRECT」当结论写进报告，实际一个路径都没测到。

```python
# 扫之前：探 base，若 3xx 且 Location 指向同 host 的 https，切过去再扫
r0 = sess.get(base, allow_redirects=False)
if r0.status_code in (301, 302, 307, 308):
    loc = r0.headers.get("Location", "")
    if loc.startswith("https://") and host in loc:
        base = loc.rstrip("/")
```

同样的道理适用于端口：80 与 443 指纹不同 = 两个不同后端，分别打。

## 五、自测：用已知输入当 oracle

脚本没跑过就不算交付。自测必须覆盖**每个状态至少一例**，而且不能拿目标站当测试集（不可复现）。

最轻的做法是本地 `http.server` 起 4 个已知页面，直接调判定函数比对期望状态：

```python
PAGES = {
 "/admin": ('<html><title>运营后台</title><body>管理后台 退出登录', 'OPEN'),
 "/login": ('<html><form><input type="password"></form>',             'LOGIN'),
 "/plain": ('<html><title>hello</title><p>just a page</p>',            '200?'),
}
for p,(html,exp) in PAGES.items():
    got = probe(sess, f'http://127.0.0.1:18101{p}', None)['state']
    print('OK' if got==exp else 'FAIL', p, exp, got)
```

注意：**测试用例本身也会写错**。把期望 `MISS` 的路径放进返回 200 的字典里，会得到假 FAIL——先怀疑用例，再怀疑脚本。

真实目标验证只用来测**误报率**：找一个明确没有管理面的知名站（`example.com`）和一个明确有登录面的（`github.com`），前者必须 0 命中，后者必须判出 LOGIN。

## 六、交付形态

报告必须三列齐全，缺一列就退回：**状态 | 判据(为什么是这个状态) | 下一刀(具体卡名或命令)**。
只有「200」没有「为什么是 200」等于没判。

## Pitfalls

1. **200 不等于命中**。catch-all、软 404、托管平台用户主页，三种都会给你「内容不同、长度也不同」的 200。
2. **弱特征满屏误报**。`sidebar` / `menu-item` / `dashboard` 这种词在任何现代页面上都有。
3. **截断窗口是结论级参数**（§2.3），随手 `[:2000]` 会造成系统性漏判且看不出来。
4. **不带 scheme 先校正**（§4），否则报告结论直接反掉。
5. **超时/连接错误必须单独成态**，不要混进 MISS——否则「目标没有」和「我连不上」分不开。
6. **`password` 等敏感词在工具回显里会被打码成 `[PWD]`**（`patch` 的 diff、`write_file` 回执、`terminal` 的 stdout 都打）。写含 `password` 的正则时，**别拿回显判断文件是否正确**——只打数字：`grep -c "password" <file>` 应等于预期处数，`grep -c '\[PWD\]' <file>` 应为 0。用 Python 自查 `src.count(...)` 也会被打码，同样不可读。
7. **端口 open 必须服务级复核**：同一域名下 `8080` 可以是假 open、`8443` 可以是真的（TLS 握手拿得到证书链）。只测 connect 分不出这两个。

## References

- `references/admin-surface-six-state.md` —— 管理面六态判定完整实测记录：42 个假 OPEN 的成因与修法、强制 HTTPS、60KB 窗口，含 GitHub/GitLab/本地单测三组验证数字。
