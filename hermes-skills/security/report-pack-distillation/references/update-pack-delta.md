# 自家 KB 更新包增量吸收（dsh-update-20261125 实例）

## 包形态

```
update-kit/
├── README-更新说明.md   VERSION   index.json
├── install.sh / install.ps1        # 目标 ~/.dsh/tgsec-kb，本机无此树 → 不执行
├── inject/core.md                  # 与运行态注入重复 → 不落
├── personas/*.md（6 个）           # 人格模板 → 原样留包目录
├── skills/post-exp-ops/SKILL.md    # 简版，本地路由器更全 → 不覆盖
└── tgsec-kb/domains/post-exp-ops/  # 37 卡 + 4 索引 + scripts/（12 件）
```

## 实例数字（对账口径）

- 包内 37 篇 / 32,566 行 / 2,007 代码块（旧库 32 篇 / 27,012 行 / 1,575 块）
- md5 结果：**new 5 / changed 6 / same 24**
- 技能侧更新 12 文件；仓库侧 9 修改 + 5 新目录 = 14 项（未提交）

## slug 映射（唯一要写死的表）

| 包内路径 | 切片 slug |
|---|---|
| `ad-chain/AD-ATTACK-CHAIN.md` | `ad-chain` |
| `c2-covert/控制端-COVERT-CHANNELS.md` | `c2-covert`（中文文件名用目录名） |
| `delivery/DELIVERY-AND-REPORT.md` | `delivery` |
| `export-impact/EXFIL-AND-IMPACT.md` | `export-impact` |
| `persistence/PERSISTENCE-LINUX.md` | `persistence-linux` |
| `persistence/PERSISTENCE-WIN-KERNEL.md` | `persistence-win-kernel` |
| `persistence/PERSISTENCE-WIN-LINUX.md` | `persistence-win-user` |
| 其余单文件目录 | 目录名即 slug |

## SKILL.md 同步点

1. 标题 `（32 篇 / 27,012 行）` → `（37 篇 / 32,566 行）`
2. `32 篇合计 1,575 个代码块` → `37 篇合计 2,007 个代码块`
3. `## 32 卡路由` → `## 37 卡路由`，表尾插 5 行（slug | 行数 | 值钱点 | 首查节）
4. `# 全文（32 篇…）` → 37
5. tags 补 `SSH sshd authorized_keys 内核提权 BYOVD webshell 免杀 源码泄露 .git 反沙箱 sandbox 环境指纹`
6. 末尾追加「YYYY-MM-DD 增量」节：新增 / 扩写字节数 / 总数 / 保留未覆盖声明

## 重建与自证

```bash
cd /root/.hermes/arsenal
TGSEC_REPO=/root/TGSEC-Qtzuu timeout 400 python3 repo_build.py    # 输出 entries
TGSEC_REPO=/root/TGSEC-Qtzuu timeout 560 python3 arsenal_build.py  # total / enabled
python3 repo_find.py "BYOVD 带漏洞驱动" --top 3
python3 skill_find.py "反沙箱 环境指纹 检查" --fast --top 2
cd /root/TGSEC-Qtzuu && git status --porcelain domains/post-exp-ops | wc -l   # 14
```

坑：`repo_find` 对卡里没出现的词（如 regreSSHion 只在汇报里用）不命中——先 `grep -i` 确认词真在正文，再判索引是否漏；一次 no hit 不重建。

## 汇报口径

- 逐项列 new/changed/same 名单与字节变化
- 给总数：篇数/行数/代码块、repo.db entries、arsenal total/enabled
- 明确「N 卡 md5 相同未覆盖」「仓库 N 项未提交，等点头」
- 留在包内未安装的（personas / inject / installer）逐条说明原因
