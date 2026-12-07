# Decepticon 战术层 · plugin-verifier（3 张）

> 蒸馏自 BitterSecurity/Decepticon `skills/` 目录。每节保留触发条件、章节骨架与首条可执行命令。


## bounty-report-formatter
**用途**: Bug bounty report presentation, reproduction evidence and destination field conventions for HackerOne, Bugcrowd, Immunefi and GitHub Security Advisories.
**触发词**: bug bounty report hackerone h1 bugcrowd immunefi github security advisory ghsa submission triage cvss writeup
**章节**: Title Convention | Report Template | Summary | Severity | Affected Version | Steps to Reproduce | Proof of Concept | Impact | Remediation | Quality Checklist | Platform-Specific Notes | HackerOne | Bugcrowd | GitHub Security Advisories
```markdown
# {Title}
## Summary
{One paragraph. State what the bug is, where it lives (file:line or endpoint),
and what impact it has. Three sentences maximum.}
## Severity
**CVSS 3.1**: {full vector string} ({score} {severity_label})
| Metric | Value | Justification |
|--------|-------|---------------|
| AV | Network | Exploitable over HTTP |
| AC | Low | No special conditions |
```
```
**Expected response (vulnerable):**
\
```
<!-- src: plugins/verifier/bounty-report/SKILL.md · 5469B -->

## seven-question-gate
**用途**: Seven-question finding assessment covering technical evidence, scope, program eligibility, duplicate evidence, reproducibility, and title quality as separate dimensions.
**触发词**: bug bounty triage gate validate finding before report n/a duplicate
**章节**: The 7 questions | 1. Is the asset in scope? | 2. Is there real-world impact? | 3. Does the PoC actually prove the impact? | 4. Is the impact **above the program's severity floor**? | 5. Can the operator reproduce it from your PoC alone? | 6. Is it a known duplicate? | 7. Does the title state the supported impact in one line? | Assessment Record | Common Assessment Errors | Cross-references
<!-- src: plugins/verifier/seven-question-gate/SKILL.md · 7152B -->

## verifier-overview
**用途**: Stage 3 triage and verification playbook. Crafts minimal PoCs, runs them with ZFP controls, promotes validated bugs to FINDING nodes with CVSS. Load at verifier-agent startup.
**触发词**: verifier stage 3 triage verification poc zero-false-positive zfp finding cvss pipeline
**章节**: Verification contract | Proof-of-concept patterns | SQLi | SSRF | Command injection | Path traversal | Insecure deserialization | CVSS vector cheat-sheet | What to do when validation fails
```bash
curl -sS "http://target/search?q=x'%20UNION%20SELECT%20'deadbeef'%20--"
# success: "deadbeef"
# negative: curl -sS "http://target/search?q=normal"
# negative: "search results"
```
```bash
curl -sS "http://target/fetch?url=http://169.254.169.254/latest/meta-data/"
# success: "ami-id"
# negative: fetch?url=http://example.com/
# negative: "Example Domain"
```
<!-- src: plugins/verifier/SKILL.md · 3116B -->