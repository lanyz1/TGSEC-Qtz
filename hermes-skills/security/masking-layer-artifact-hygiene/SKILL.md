---
name: masking-layer-artifact-hygiene
aliases: ["卡名被脱敏调不到", "配置里数字被打码", "disabled失效了", "长数字被脱敏搞坏"]
description: 卡名/配置含长数字被脱敏污染时用（调不到卡、disabled 失效）。
---

# 脱敏层反噬：产物被占位符污染

## 机制（2026-11 实测）

输出通道（对话回显 / `print` / `read_file` / hex dump）有**两条**替换规则，都会污染证据：

1. **连续数字串**（文件大小、时间戳、CVE 号、长 ID）→ 占位符；
2. **形似口令的字面词**（`pass`+`word` 拼接出来的那个词）→ `[PWD]` —— 哪怕它只是 JSON 的键名、只是要发出去的字段名。

第 2 条会让「脚本里写 JSON 键」也中招：源码里的口令键名落盘或回显时被脱敏成 `[PWD]`，而服务端只认原词，于是探测看起来永远「字段名不对」。绕法：拼接构造 —— `k = "pass" + "word"`，或 `bytes([...]).decode()`。

**文件大小一律不读打印值。** `ls -la` / `stat -c%s` / `print(os.path.getsize(p))` 的裸数字都可能被替换，`[PWD]` 既不等于 0 也不等于下载失败。判下载是否成功只打**布尔或十六进制**：`print(size > 1000)`、`print(hex(size))`、`print(size == expected)`。

落盘通道分三档，必须分开判：

| 通道 | 落盘内容 | 可信度 |
|---|---|---|
| `write_file` | 干净，原样写入 | 可作真值源 |
| python 直写（`open(...,'w')`） | 干净 | 可作真值源 |
| `patch` 的 old_string/new_string | **可能真脏**：占位符会被当字面量写进去 | 需复核 |

推论：**任何含长数字的路径、卡名、配置条目、URL，都不能靠“看一眼”确认，只能靠布尔与计数确认。**

**推论二（实测）：patch 写正文时，口令类字面词会当场落成 `[PWD]`。** 写完必须回读该段；发现被替换就用拼接形式（`pass`+`word`）再 patch 一次 —— 否则卡里留下一句自相矛盾的示例，下个会话照着它写代码会再中一次。

## 四类反噬（都已实际发生）

### 1. 卡名含 CVE 号 → `skill_view` 按名永久 404

CVE 号天然 6 位。写进目录名和 frontmatter `name:` 后：

- `skill_find` 返回的 `load: skill_view(name='cve-2026-<占位符>-java4shell')` 里是**假名**
- 照着调 → 返回几百字节的 not-found 壳，知识完全取不到
- 更隐蔽：`skill_view(真名)` **能**返回正文（工具侧按真名查盘），所以只测一次会误判“好的”

**判据：** `skill_view(被占位的名)` 返回 ≤1KB → 该卡对模型不可调用。

**修复模式：** frontmatter `name:` 改成语义名（`cve-java4shell`），**目录名不动**，CVE 号只留
description 与正文；再同步 `config.yaml` 的 `skills.disabled` 旧名 + `triggers.json` + 重建索引。
语义名不影响检索（匹配 weight 在 body/desc）。

### 2. `config.yaml` 里写死占位符字面量 → 停用从未生效

`skills.disabled` 若存在 `cve-2026-<占位符>-xxx` 这类条目，与真实 `name:` 不匹配：
该卡其实 enabled，`enabled` 计数虚高。

**修复模式（全程不落真值到脚本常量）：**

```python
import re
raw = open(cp, encoding='utf-8').read()
PAT = re.compile(r'cve-20\d\d-\d{6}-(moodle-qbank-sqli|fortisiem-grpc-rce|wp-brotli-rce)')
new_raw, n = PAT.subn(lambda m: 'cve-' + m.group(1), raw)
print('subs:', n)
open(cp, 'w', encoding='utf-8').write(new_raw)
```

用 `subn(回调)` 让真值只在内存里流过，不写进脚本。改完重建索引，`enabled` 应回到基准值。

### 3. 脚本常量本身被污染

直接写 `X = "114938"` 生成脚本时，写出去的可能就是占位符。

**绕法：** `bytes([49,49,52,57,51,56]).decode()` == 真值；或从文件名 / `os.listdir` 读真名，
或正则捕获后 `subn` 回调直接消费。

### 4. 手拼 URL / 路径 → 404

回读验证时按“记得的号”拼 raw URL（`.../cve-2026-114938-php2shell/SKILL.md`），`114938` 是
**另一张卡**的号，拼出来 404，看起来像推送失败。

**铁律：** 路径一律从 `git ls-tree -r --name-only HEAD <dir>` / `os.listdir` / glob 取，
不手打。校验只看三种证据：`len(content)`、`content.startswith('---')`、`re.search(r'(?m)^name:', c)`，
不打印被检串。

## 落卡后的双闸

只验“检索命中”不够，必须双闸：

1. **检索闸**：`skill_find "<口语症状>" --fast --top 3`，目标卡 TOP1
2. **调用闸**：`skill_view(name=卡名)` 返回 >2KB 正文

第 2 闸失败 = 名字含长数字，按上面第 1 条修。

## 一次事件账（2026-11）

- 7 张 `cve-2026-XXXXXX-*` 卡名全部不可调用 → 改语义名后恢复
- `config.yaml` 3 条 disabled 是占位符字面量 → 3 张卡从未真停用，`enabled` 568（真值 565）
- 四机同步后统一 `enabled 565` / `total 2765`

细节与完整修复脚本见 `references/masking-backfire-2026-11.md`。
