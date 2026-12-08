---
name: macos-reverse
aliases: ["苹果二进制怎么逆向", "苹果App反编译", "签名校验怎么过", "Swift写的程序怎么调"]
description: >-
  macOS / Mach-O 逆向。触发：Mach-O、.app bundle、codesign、
  LaunchAgent、Objective-C/Swift、dylib、Hardened Runtime、TCC。
  iOS IPA 走 mobile-reverse，不要和本卡混。
---

<!-- archived from /root/.hermes/skills/security/macos-reverse/SKILL.md on 2026-10-21 -->

> 归档卡：原目录 `/root/.hermes/skills/security/macos-reverse`。卡内 `references/…`、`scripts/…`、`templates/…` 均相对原目录；读取用 `read_file('/root/.hermes/skills/security/macos-reverse/…')`，不要相对 `references/legacy/` 解析。

# macOS / Mach-O 逆向（Cursor Skill）

## 真源

1. `docs/playbooks/测绘引擎逆向作业手法.md` §5
2. `docs/playbooks/逆向技能缺口与路由手法.md`
3. 分诊：`python3 tools/ops/re_sample_triage.py --path <Mach-O>`
4. 指路：`python3 tools/ops/reverse_skill_route.py --hint Mach-O`
5. 反编译：`ghidra-reverse` / `ida-reverse`

## 强制

1. 先记签名 / Hardened Runtime / 依赖，再反编译。
2. iOS 包立刻切 `mobile-reverse`。
3. 动态用副本；不要在本机登录态里跑未知 .app。

## 分诊命令（本机 macOS）

```bash
file <目标>
codesign -dv --verbose=4 <目标> 2>&1 | head
otool -L <目标> | head
strings <目标> | rg -i 'xpc|keychain|tcc|http'
```

| 下一步 | 走 |
|--------|----|
| 反编译算法 | Ghidra / IDA |
| ObjC 类 | class-dump / dsdump |
| 动态 | lldb / Frida |
| 网络帧 | `protocol-reverse` |
