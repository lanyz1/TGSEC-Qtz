---
name: code-obfuscate
aliases: ["这段代码怎么混淆的", "混淆过的js能还原吗", "控制流平坦化怎么去", "字符串加密怎么破"]
description: >-
  Code obfuscation and deobfuscation — control flow, string encryption, instruction substitution. Trigger: obfuscate code, deobfuscate, code obfuscation, control flow flatten, string encrypt, 代码混淆, 去混淆.
---

<!-- archived from /root/.hermes/skills/security/code-obfuscate/SKILL.md on 2026-10-21 -->

> 归档卡：原目录 `/root/.hermes/skills/security/code-obfuscate`。卡内 `references/…`、`scripts/…`、`templates/…` 均相对原目录；读取用 `read_file('/root/.hermes/skills/security/code-obfuscate/…')`，不要相对 `references/legacy/` 解析。

# Code Obfuscation / Deobfuscation

## Obfuscation Techniques
1. Control flow flattening — transform if/while/for into switch-based dispatcher
2. String encryption — XOR/AES strings, decrypt at runtime
3. Instruction substitution — replace simple ops with complex equivalents
4. Opaque predicates — always-true/false conditions that look complex
5. Dead code insertion — unreachable blocks that confuse static analysis
6. Function splitting — break functions into fragments, reorder randomly
7. Constant obfuscation — MBA (Mixed Boolean-Arithmetic) expressions

## Deobfuscation Techniques
1. Pattern matching — recognize standard flattening dispatch patterns
2. Symbolic execution — angr/MIAsM to recover original control flow
3. Dynamic analysis — trace execution, record actual path
4. Taint analysis — track obfuscated values to source
5. LLVM optimization passes — run -O3 on lifted IR

## Execution
When triggered:
1. Analyze target for obfuscation indicators (entropy, CFG complexity)
2. Identify obfuscation type(s)
3. Apply matching deobfuscation technique
4. Or: apply obfuscation to protect sensitive code
5. Write result to disk

## 工具与长文

- 混淆/去混淆脚本：`scripts/obfuscator.py`（本卡目录下）
- 完整逆向打法：`code-obfuscation-deobfuscation`（14KB playbook，含花指令/平坦化/VM 保护/字符串加密）
