# Decepticon 战术层 · shared-finding-protocol（1 张）

> 蒸馏自 BitterSecurity/Decepticon `skills/` 目录。每节保留触发条件、章节骨架与首条可执行命令。


## finding-protocol
**用途**: Canonical finding schema, evidence references, verification semantics, and report quality.
**触发词**: write finding, record finding, create finding, document vulnerability, FIND-, findings/, severity
**章节**: File Naming Convention | Initial Template | Description | Evidence | Verification | Next | Severity Guide (operational, principle-only) | Classification fields (CWE + VRT) | Location | Evidence and Event References | Rules | Verification and Report Status Semantics
```markdown
---
id: FIND-001
severity: critical
severity_rationale: "Why this severity applies to this target and observed impact"
result_kind: vulnerability # vulnerability | negative_result | observation | hypothesis
verification_status: unverified # verified | false_positive | unverified
report_status: draft # draft | complete; report quality, separate from verification
title: <one-line summary>
cwe: CWE-89               # optional; only if evidence supports classification
vrt: server-side-injection/sql-injection/blind   # optional Bugcrowd VRT path (category/sub-category/variant)
```
<!-- src: shared/finding-protocol/SKILL.md · 8423B -->