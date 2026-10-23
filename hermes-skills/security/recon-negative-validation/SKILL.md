---
name: recon-negative-validation
description: "Use when a scan returns 0 hits: validate the probe first."
version: 1.0.0
license: MIT
---

# 假阴性闸：拿到「0 命中」先证伪探针

## When to Use

任一条命中就进来：

- 批量枚举/目录扫描/路由 fuzz 输出 **总计 0**、**无命中**
- 扫出来的端口/路径数量远低于直觉（比如“唯一洞口是宝塔面板”）
- 准备把「不存在 / 全关着 / 无路可走」写进报告之前
- 上一次批量扫描跑到一半被目标拉黑、超时、换过出口
- 代理/relay/边缘回「200+完整正文」，要判它是**活窗**还是**缓存复读旧窗口**（→ §K2）

**核心纪律：一个假阴性会让你换目标、写错结论、再回头改口。**
假阳性最多多花几个请求，假阴性会直接毁掉整条路径。

---


## 全文导航（已拆分）

主卡保留前 1 节；其余 9 节在 `references/full.md`：

- 1. 三类假阴性源（全部实测）
- 2. 纪律：每批枚举都塞「已知阳性自检」
- 3. ground truth 优先：能拿源码就拿
- 4. 顺带：路径签名拦截下的路由存在性 oracle
- 5. 节流（throttle）key 判定与出口轮换
- Response and Error-Page Discriminators
- Pitfalls
- 关联
- References

加载：`skill_view(name='recon-negative-validation', file_path='references/full.md')`

> 全文较大（24986 字符），已分 2 片：`references/parts/index.md`（每片约 12KB）。整包仍可读 `references/full.md`。
