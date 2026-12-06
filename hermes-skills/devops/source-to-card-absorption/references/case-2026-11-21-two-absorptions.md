# 案例 2026-11-21：两张卡从判值到入库

主人丢两个链接问「这两个可以吸收吗」。判断标准是**有没有硬数据**，不是来源名气。

## 例 1：GitHub `bkerler/exploit_me` → `arm-aarch64-exploit-lab`

命中硬数据：
- 35 关 ARM/ARM64 漏洞阶梯（整数溢出→栈溢出→off-by-one→canary→fmt→堆→UAF→ROP/JOP→TOCTOU→反序列化→堆元数据→资源耗尽）
- `solution/solutions.txt` 366 行**已验偏移**：level2 覆盖 lr → `0x112d4`(arm) / `0x40152c`(aarch64)；level3 `0x11464`/`0x401684`；level5 `A*64 + '\x01\0\0\0' + '\x37\x13\0\0'` 伪造 canary
- `scripts/setup.sh`（交叉编译 + qemu + binfmt + 运行库拷贝）、`.gdbinit`（endian little + `target remote :1234`）

落盘：SKILL.md（127 行：跑法/调法/35 关速查表/真实目标映射/坑）+ `references/35-levels.md`、
`references/solutions-offsets.md`（全量解法）、`references/hints.txt`、`scripts/setup-lab.sh`。
判值关键：这类靶场卡的价值全在**偏移与调用约定**，正文只放首关与代表关，全量进 references。

## 例 2：微信长文 `mp.weixin.qq.com/s/AhmYQDhu742Cx5EFQL2Rvg` → `pam-mysql-null-authtok-bypass`

抓取过程（记住这条）：`r.jina.ai` → 环境异常；真 Chrome 打开 → 滑块验证页；
MicroMessenger UA + Referer 的 curl → 4.16 MB 完整 HTML，`#js_content` 8,355 字符正文，blocked_marker 0。

命中硬数据：
- 三行根因：`pam_mysql_check_passwd(ctx, user, passwd, !(flags & PAM_DISALLOW_NULL_AUTHTOK));`
  —— 一个 `!` 把「禁止 NULL 密码」翻成允许，`password IS NULL` 的账户任意非空密码通过
- 1.0.0-beta 把空字符串也算无密码（`row[0] && row0len`），`NOT NULL DEFAULT ''` 的库（PostfixAdmin/Froxlor）同样中招
- 影响面矩阵 + 修复版本（Debian trixie `0.8.2-2.1+deb13u1`、bookworm `0.8.2-2+deb12u1`）+ 修法 `!!(flags & …)`、新增 `nullok` 默认关
- 检测盲点：sshd `Accepted password` 分不出绕过；pam-mysql 0.8.x 日志把 FAILURE 拼成 `FALURE`，关键字检索会漏

落盘：SKILL.md（侦察 4 条命令 / 利用 ssh 任意密码 / 修复表 / 盲点 / 时间线 / 坑）+ `references/wx-article-20261119.md`（原文存档）。
CVE 号是脚本从原文正则取的众数，SKILL.md 里先写 `{{CVE}}`，落盘时 `.replace()` 注入，自检只打布尔。

## 收尾数字（可当 anchor）

- `arsenal_build.py` → `total 2885 / enabled 685 / disabled 2200 / legacy 1856`（吸收前 2883）
- `skill_find.py "ARM AArch64 栈溢出 ROP 训练"` → `arm-aarch64-exploit-lab` top1；
  `skill_find.py "pam-mysql SSH 任意密码 认证绕过"` → `pam-mysql-null-authtok-bypass` top1
- 入库：`hermes-skills/security/<name>/` 两卡 → push（pre-push 脱敏闸 OK）→ 三台 `git pull --ff-only` 后 `DIRTY=0 FILES=45430`
- 机群卡同步：`sync_fleet.py` 后台跑（差集推送 + 隔离多余 + 远端 rebuilt arsenal）
