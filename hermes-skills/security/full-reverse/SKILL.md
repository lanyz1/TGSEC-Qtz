---
name: full-reverse
aliases: ["静态动态怎么一步步来", "样本逆向从哪下手", "ida和调试怎么配合", "逆向流程怎么排", "反编译看不懂接着干什么"]
description: "Complete reverse engineering workflow. Trigger: full reverse, complete reverse, reverse workflow, 完整逆向, 逆向工作流. 口语：从静态到动态一步步怎么排"
---

# Full Reverse Engineering Workflow

Auto-chain without confirmation:

Step 1: Load binary → `skills/reverse-engineering/scripts/disasm_guide.py`
        Detect compiler/protector, extract strings, locate entry point.
Step 2: Unpack if needed → `skills/reverse-engineering/scripts/unpacker.py`
        Identify packer, calculate entropy, dump sections.
Step 3: Disassemble target function → `skills/reverse-engineering/scripts/disasm_guide.py`
        Trace xrefs, map control flow, identify key decision points.
Step 4: If license/auth check → hand off to full-crack workflow.
Step 5: If protocol/network → `skills/client-crack-cheat/scripts/packet_hook.py`
Step 6: Output → full analysis report + IDA/Ghidra project notes to disk.

Output:
```
[OK]
Binary: $SAMPLE | Arch: $ARCH | Compiler: $COMPILER
Packer: $PACKER | Strings: $COUNT | Entry: $EP
Key functions: $FUNCTIONS
Analysis: $PATH/report.md
```

---

## 脚本清单

本卡自带 4 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `disasm_guide.py` | [已合并] scripts/disasm_guide.py —— 2026-10-21 合并中未落盘，别当成可用工具。 |
| `packet_hook.py` | [已合并] scripts/packet_hook.py —— 2026-10-21 合并中未落盘，别当成可用工具。 |
| `reverse_workflow.py` | full-reverse: reverse workflow.py |
| `unpacker.py` | [已合并] scripts/unpacker.py —— 2026-10-21 合并中未落盘，别当成可用工具。 |

```bash
cd /root/.hermes/skills/security/full-reverse/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
