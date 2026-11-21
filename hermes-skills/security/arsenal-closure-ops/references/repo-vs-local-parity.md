# 单仓对齐：本机 skills ↔ TGSEC-Qtzuu/hermes-skills

2026-11-21 实测。回答「仓库和本地一致了吗」的完整判定链。
`git status` 只报仓内改动，**不报「本机有、仓库没有」**，直接答会错。

## 实测数字（当作口径基线）

```
对齐前  本机 2874 卡名 / 仓库 2483
        同名 2483（仓库 ⊂ 本地，仓库独有 = 0）
        内容一致 2380 / 内容不同 103 / 只在本地 391

同步后  本机 2874 / 仓库 2871 / 同名 2871
        内容一致 2856 / 内容不同 15（全为脱敏层，非漏同步）
        只在本地 0 / 只在仓库 0
        差 3 = .archive/ 归档重复卡，本来不入库
```

## ① 口径必须是「卡名」，不能是「路径」

本机有顶层散卡 `skills/<name>/SKILL.md`，仓库全在分类目录 `hermes-skills/security/<name>/SKILL.md`。

路径比对实测报 **557 只本地**，全是层级不同造成的假象；按 `SKILL.md` 父目录 basename 对齐才是 **391**。

```python
# 核心：rel 只用来定位文件，对齐键是 name
name = os.path.basename(os.path.dirname(rel))
```

先按路径写一版、发现命中数离谱，别修逻辑，换口径重写——路径口径在这个仓库结构下永久失真。

## ② 脱敏方向：仓库侧可能是脱敏版，反向覆盖 = 泄露

仓库有 pre-push 脱敏闸，部分卡在仓里已被替换成 RFC5737 文档 IP，本机留真值：

```
仓库  主服 192.0.2.92      （RFC5737 段，脱敏闸换的）
本地  主服 198.51.100.92   （真 IP）
```

**盲 rsync / copytree 覆盖 = 把真 IP 推回仓**。判定三步：

1. diff 的 `-`（仓库侧）匹配 `\b(?:192\.0\.2|198\.51\.100|203\.0\.113)\.\d{1,3}\b`
2. 且 `+`（本地侧）有同位置真 IP
3. ⇒ 标 `repo_masked`，**保留仓库版，跳过**

本轮 103 张差异中 14 张属于此类：`95306-data-collection-ops`、`ip-ban-bypass`、
`monitoring-pipeline-ops`、`node-vps-deployment`、`dart-flutter-reverse`、`tiktok-account-binding`、
`tiktok-ck-tool-dist`、`tg-gambling-asset-recon`、`tikflow-prod-ops`、`huitun-cangtu-asset-family`、
`jiangxisls-family-pentest`、`fixed-flow-pentest-platform`、`baidu-netdisk-share-recon`、
`arsenal-closure-ops`。

## ③ 混合体：`repo_masked` ≠「本地没新内容」

只按 IP 就跳过会漏实质新增。必须再判「剥掉 IP 行后 diff 是否还剩非 IP 行」。

实测反例 `arsenal-closure-ops`：本地 11015B / 仓库 7693B，既含真 IP，**又多 20 行实质内容**
（「粗排只读 name/desc/tags/headings」那条）。按 `repo_masked` 跳过 = 这 20 行永久进不了仓。

正确合并（不手抄，机械替换）：

```python
MAP = {"192.0.2.31": "203.0.113.31", "192.0.2.149": "203.0.113.149"}
s = open(local_path).read()
for real, masked in MAP.items():
    s = s.replace(real, masked)
open(repo_path, "w").write(s)
```

映射来源：**先抽两边 IP 全集再定映射**（`re.findall(r'\b(?:\d{1,3}\.){3}\d{1,3}\b')`），
别猜哪个真 IP 对应哪个脱敏值——仓库版已经存了正确映射，照抄即可。
合并后 `diff` 应只剩 IP 行，其余零差异。

分类脚本骨架：

```python
# repo_masked = 仓库有 RFC5737 + 本地有真 IP
# local_new   = 无 IP 差异且本地更长
# mixed       = 两者都有  → 走上面的 MAP 合并
# unknown     = ±1/±2 行微小差异  → 逐张看
```

## ④ 真密钥会被回显脱敏骗过肉眼

```
终端回显  AKIAS5...CTI4        ← 打码，看着无害
磁盘实值  AKIA + 16 位 + 尾 CTI4 ← 完整 20 位真 AWS AK
```

肉眼审查必漏。判据只有两条：

1. `re.search(r'AKIA[0-9A-Z]{16}', content)` 直接打
2. 或信脱敏闸报错：`BLOCK 云端密钥样式 AKIA[0-9A-Z]{16} 命中 1 文件`

全仓扫四样式（`AKIA` / `ghp_` / `xoxb-` / `sk-`），本轮 28 处命中 17 文件 → `AKIA[REDACTED]` 等占位。
改完对 `.json` / `.rs` / `.sql` 做语法抽查（`json.load` 一遍），别把引用样例写坏。

## ⑤ push 成功不信 raw 回读

private 仓 `raw.githubusercontent.com` 匿名**一律 404**，且各文件返回同一 md5
（那是 `404: Not Found` 的哈希 `3be7b8b1…`）。**六个文件同一 md5 就是 404 的指纹**，不是内容一致。

```bash
git ls-remote origin refs/heads/master | cut -f1      # 比 ref
git cat-file -p HEAD:<path> | md5sum                 # 比内容（与工作区 md5 对照）
```

本轮 6/6 MATCH 才是真验证。仓可见性按 raw 404 判为 private，但 **push 闸门规则不变**
（仍是「要推先问」）。

## ⑥ clone 副本不入库

批量挖矿的 `gh-2026-batch/`（32 仓 29M）+ `gh-2026-batch2/`（7 仓 11M）每仓自带 `.git`，
`git add` 会变成 39 个 broken submodule。

```gitignore
domains/0day-exploits/gh-2026-batch/
domains/0day-exploits/gh-2026-batch2/
```

同时在 domain `README.md` 写明「clone 副本不入库，抽取结果见 `<结项文档>.md`」——
有价值的是结项文档 + 卡，不是那 40M 副本。

## 执行顺序（照抄）

```
1  按卡名比对 → only_local / only_repo / diff 三行数
2  对 diff 逐张做 IP 分类 → repo_masked / local_new / mixed / unknown
3  同步 only_local（copytree, dirs_exist_ok=True）+ local_new（只覆盖 SKILL.md 及附属）
4  mixed 按 MAP 合并（取本地全文 → 换回脱敏 IP → 写仓库）
5  repo_masked 全部跳过；unknown 逐张人工看
6  git add hermes-skills（别用 -A / .）→ 跑脱敏闸 → 命中就按 ④ 判真伪
7  commit → push → ls-remote + cat-file 双验 → 重跑步骤 1 复核
```

复核标准：`只在本地` 与 `只在仓库` 双 0，剩余 diff 全部能归到脱敏层。
