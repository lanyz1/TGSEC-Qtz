# Decepticon 战术层 · decepticon（5 张）

> 蒸馏自 BitterSecurity/Decepticon `skills/` 目录。每节保留触发条件、章节骨架与首条可执行命令。


## final-report
**用途**: Final engagement report generation — executive summary, technical report, findings aggregation, attack path narrative, detection gap matrix, remediation roadmap.
**触发词**: final report, generate report, engagement complete, all objectives done, executive summary, technical report
**章节**: Finding metadata interpretation | Executive summary template | [Engagement Name] — Penetration Test Results | Engagement Overview | Key Metrics | Top 3 Critical Findings | 1. [FIND-ID]: [Title] | 2. [FIND-ID]: [Title] | 3. [FIND-ID]: [Title] | Overall Risk Rating | Strategic Recommendations | Technical report template | [Engagement Name] — Penetration Test | Table of Contents
```
for each FIND-NNN.md:
  - id, title, severity, cwe, cvss_score, cvss_vector, vrt,
    target (affected_target), affected_component, phase,
    technique (ATT&CK ID), result_kind, verification_status, report_status
```
```markdown
# Executive Summary
## [Engagement Name] — Penetration Test Results
**Prepared for**: [Client Name]
**Engagement Period**: [Start Date] – [End Date]
**Conducted by**: Decepticon Autonomous Red Team
**Classification**: CONFIDENTIAL
---
## Engagement Overview
[2–3 sentences: what was tested, why, what methodology was used.
Example: "Between [dates], [client] engaged the red team to assess the
```
<!-- src: standard/decepticon/final-report/SKILL.md · 15983B -->

## kali-mcp-bridge
**用途**: Deploy and drive Kali Linux tools via MCP-Kali-Server — structured tool-call interface, SSH tunnel setup, prompt-injection hygiene for AI-assisted engagements.
**触发词**: mcp kali server, kali mcp, mcp-kali-server, ai pentest, mcp tool bridge, kali mcp bridge, ai-assisted pentest, mcp tool execution, kali tool via mcp
**章节**: 1. Architecture | 2. Deployment | 2a. Kali server (on engagement jump box / VM) | 2b. SSH tunnel (when client and server are on different machines) | 2c. MCP client registration (Claude Desktop / Decepticon) | 3. Tool Call Reference | 3.1 nmap_scan | 3.2 gobuster_scan | 3.3 dirb_scan | 3.4 nikto_scan | 3.5 sqlmap_scan | 3.6 metasploit_run | 3.7 hydra_attack | 3.8 john_crack
```
┌──────────────┐    MCP stdio    ┌─────────────────┐    HTTP/REST    ┌──────────────────┐
│ Decepticon   │ ◄────────────► │ client.py (MCP) │ ◄────────────► │ server.py (Kali) │
│ (AI agent)   │                 │ on attacker host│                 │ Flask API :5000  │
└──────────────┘                 └─────────────────┘                 └──────────────────┘
```
```bash
# OS package (Kali 2024.1+)
sudo apt install mcp-kali-server
kali-server-mcp --ip 127.0.0.1 --port 5000   # localhost only — NEVER bind 0.0.0.0
# OR bleeding edge
git clone https://github.com/Wh0am123/MCP-Kali-Server.git
cd MCP-Kali-Server
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
./server.py --ip 127.0.0.1 --port 5000 --debug
```
<!-- src: standard/decepticon/kali-mcp-bridge/SKILL.md · 10732B -->

## kill-chain-analysis
**用途**: Kill chain analysis and attack path decision-making — findings analysis, attack vector selection, target prioritization, causal prerequisites and evidence confidence.
**触发词**: analyze findings, select attack vector, prioritize targets, which technique, attack path, next attack, choose approach, alternative vector, blocked what next
**章节**: Evidence and counterexamples | Comparative analysis | Defensive interpretation
<!-- src: standard/decepticon/kill-chain-analysis/SKILL.md · 2730B -->

## orchestration
**用途**: Decepticon orchestrator patterns — delegation, state management, adaptive re-planning, context handoff protocols.
**触发词**: delegate, orchestrate, next objective, blocked, re-plan, hand off, engagement state, status update
**章节**: Context quality | Result interpretation
<!-- src: standard/decepticon/orchestration/SKILL.md · 2352B -->

## pentest-task-tree
**用途**: Iterative PTT (Penetration Testing Tree) session reasoning — model evidence, alternative mechanisms, and prerequisites without prescribing an engagement lifecycle.
**触发词**: PTT, task tree, what to do next, next task, session reasoning, iterative pentest, live pentest session, update task list, pentest tree, task selection
**章节**: Modeling constraints | Distilling evidence | Comparing branches
<!-- src: standard/decepticon/pentest-task-tree/SKILL.md · 2553B -->