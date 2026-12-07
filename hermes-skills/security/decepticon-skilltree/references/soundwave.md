# Decepticon 战术层 · soundwave（17 张）

> 蒸馏自 BitterSecurity/Decepticon `skills/` 目录。每节保留触发条件、章节骨架与首条可执行命令。


## abort-template
**用途**: Abort / crisis plan generator — halt triggers, response actions, AI-aware safety gates (hallucination threshold, destructive-action gate, output validation).
**触发词**: create abort plan, emergency halt, crisis procedure, AI safety gate, hallucination guard, destructive action gate
**章节**: When to Use | Workflow | Step 1: Keep the Three Default Triggers | Step 2: Add Engagement-Specific Triggers | Step 3: Set AI Safety Gates | Step 4: Set Abort Signal Channel + Recovery Procedure | Validation Checklist | Anti-patterns | Output | Document schema (derived from the validator's model)
<!-- src: standard/soundwave/abort-template/SKILL.md · 5064B -->

## apt29
**用途**: APT29 (Cozy Bear / Midnight Blizzard, SVR) adversary-emulation playbook — malware-light cloud-identity espionage: no-MFA password spray, OAuth consent/token abuse, Golden SAML, mailbox collection over residential proxies. Use when emulating APT29 against an M365/Entra/AWS-identity estate. Triggers o
**触发词**: emulate APT29, Cozy Bear, Midnight Blizzard, NOBELIUM, The Dukes, SVR, cloud identity espionage, OAuth consent abuse, token theft, Golden SAML, M365 Entra espionage, supply chain
**章节**: When to emulate APT29 | ThreatProfile seed (`plan/threat-profile.json`) | Kill-chain emulation | CONOPS kill_chain (copy into `conops.json`) | OPSEC & signature fidelity | RoE / safety gates | Deconfliction | Fidelity notes (deviations)
```json
{
  "engagement_name": "<fill>",
  "actor_name": "APT29-like (Cozy Bear / Midnight Blizzard)",
  "actor_aliases": ["Cozy Bear", "Midnight Blizzard", "NOBELIUM", "The Dukes", "UNC2452"],
  "group_id": "G0016",
  "tier": "tier-3",
  "sophistication": "nation-state",
  "motivation": "espionage",
  "initial_access": ["T1078.004", "T1110.003", "T1566.002", "T1195.002"],
  "key_ttps": ["T1528", "T1550.001", "T1098.001", "T1098.003", "T1606.002", "T1114.002", "T1071.001", "T1090.003", "T1070.004"],
```
<!-- src: standard/soundwave/threat-profile/emulation/apt29/SKILL.md · 7915B -->

## cleanup-template
**用途**: Cleanup & restoration plan generator — artifact inventory, persistence removal commands, pre-engagement baseline, post-engagement verification.
**触发词**: create cleanup plan, artifact inventory, persistence removal, post-engagement teardown, restoration plan
**章节**: When to Use | Workflow | Step 1: Map Kill Chain Phases → Expected Artifact Types | Step 2: Seed CleanupArtifact entries | Step 3: Pre-engagement Baseline | Step 4: Completion Criteria | Validation Checklist | Anti-patterns | Output | Document schema (derived from the validator's model)
<!-- src: standard/soundwave/cleanup-template/SKILL.md · 4833B -->

## conops-template
**用途**: Concept of Operations document creation — executive summary, threat actor profiling, attack narrative, kill chain design, communication plan, deconfliction.
**触发词**: create CONOPS, design operation, threat model, plan attack
**章节**: When to Use | Prerequisites | Workflow | Threat model and narrative | Kill-chain design | Output | Validation | Generation Rules | Document schema (derived from the validator's model)
<!-- src: standard/soundwave/conops-template/SKILL.md · 4664B -->

## contact-template
**用途**: Contact / communications plan generator — primary operator, escalation chain, abort signal recipient, external SOC endpoint, blackout windows.
**触发词**: create contact plan, communications plan, escalation chain, operator contacts, SOC notification, blackout window
**章节**: When to Use | Workflow | Step 1: Identify Primary Operator | Step 2: Build Escalation Chain | Step 3: Abort Signal Recipient | Step 4: External SOC Endpoint (Optional) | Step 5: Blackout Windows | Validation Checklist | Anti-patterns | Output | Document schema (derived from the validator's model)
<!-- src: standard/soundwave/contact-template/SKILL.md · 4778B -->

## data-handling-template
**用途**: Data handling plan generator — evidence retention, encryption, chain-of-custody, compliance frameworks (GDPR / HIPAA / PCI-DSS / SOC2).
**触发词**: create data handling plan, evidence retention, chain-of-custody, GDPR, HIPAA, PCI-DSS, compliance, PII handling
**章节**: When to Use | Workflow | Step 1: Start From the Schema Defaults | Step 2: Add Engagement-Specific Classes | Step 3: Set Evidence Storage Path | Step 4: Compliance Frameworks | Step 5: Purge Hard Cap | Validation Checklist | Anti-patterns | Output | Document schema (derived from the validator's model)
<!-- src: standard/soundwave/data-handling-template/SKILL.md · 4748B -->

## deconfliction-template
**用途**: Deconfliction plan generator: distinguish authorized engagement activity from real incidents.
**触发词**: create deconfliction plan, red-team identifiers, SOC notification, distinguish engagement activity
**章节**: When to Use | Workflow | Document schema (derived from the validator's model)
<!-- src: standard/soundwave/deconfliction-template/SKILL.md · 2285B -->

## emulation-overview
**用途**: Adversary-emulation playbook catalog — per-actor kill chains that turn an APT/eCrime threat profile into Decepticon CONOPS phases + OPPLAN objectives. Routing skill: pick the actor, seed plan/threat-profile.json, then map each kill-chain phase to the operational skill the executing agent runs. Trigg
**触发词**: emulate, adversary emulation, APT playbook, threat actor playbook, emulation plan, attack flow, kill chain for actor, which TTPs, how would APT29/Sandworm/Lazarus/Scattered Spider attack
**章节**: Playbooks | Adapting a playbook | Playbook anatomy (every leaf has these) | Discipline
<!-- src: standard/soundwave/threat-profile/emulation/SKILL.md · 5708B -->

## emulation-scattered-spider
**用途**: Scattered Spider (UNC3944 / Octo Tempest) adversary-emulation playbook — help-desk vishing → MFA takeover → cloud/SaaS/identity privilege expansion → RMM persistence → data-theft extortion. Use when emulating identity-first social-engineering eCrime against a help-desk/IdP estate. Triggers on: 'emul
**触发词**: emulate Scattered Spider, UNC3944, Octo Tempest, Muddled Libra, Roasted 0ktapus, help desk social engineering, vishing, MFA fatigue, SIM swap, Okta abuse, cloud identity takeover, RMM persistence, ransomware affiliate
**章节**: When to emulate Scattered Spider | ThreatProfile seed (`plan/threat-profile.json`) | Kill-chain emulation | CONOPS kill_chain (copy into `conops.json`) | OPSEC & signature fidelity | RoE / safety gates | Deconfliction | Fidelity notes (deviations)
```json
{
  "engagement_name": "<fill>",
  "actor_name": "Scattered Spider-like (UNC3944 / Octo Tempest)",
  "actor_aliases": ["UNC3944", "Octo Tempest", "Muddled Libra", "Roasted 0ktapus", "Scatter Swine"],
  "group_id": "G1015",
  "tier": "tier-2",
  "sophistication": "high",
  "motivation": "financial",
  "initial_access": ["T1656", "T1598", "T1566.004", "T1078.004"],
  "key_ttps": ["T1621", "T1556.006", "T1098.005", "T1078.004", "T1219", "T1213", "T1486", "T1657"],
```
<!-- src: standard/soundwave/threat-profile/emulation/scattered-spider/SKILL.md · 7324B -->

## emulation-volt-typhoon
**用途**: Volt Typhoon (Vanguard Panda, PRC) adversary-emulation playbook — edge-device initial access, living-off-the-land-only operations, NTDS/credential theft, long-dwell pre-positioning toward critical infrastructure, multi-hop proxy egress. Use when emulating stealthy LOTL pre-positioning. Triggers on: 
**触发词**: emulate Volt Typhoon, Vanguard Panda, BRONZE SILHOUETTE, Insidious Taurus, living off the land, LOTL, edge device exploitation, SOHO router proxy, long dwell, pre-positioning, critical infrastructure persistence, NTDS dump
**章节**: When to emulate Volt Typhoon | ThreatProfile seed (`plan/threat-profile.json`) | Kill-chain emulation | CONOPS kill_chain (copy into `conops.json`) | OPSEC & signature fidelity | RoE / safety gates | Deconfliction | Fidelity notes (deviations)
```json
{
  "engagement_name": "<fill>",
  "actor_name": "Volt Typhoon-like (Vanguard Panda)",
  "actor_aliases": ["Vanguard Panda", "BRONZE SILHOUETTE", "Insidious Taurus", "DEV-0391", "Voltzite"],
  "group_id": "G1017",
  "tier": "tier-3",
  "sophistication": "nation-state",
  "motivation": "espionage",
  "initial_access": ["T1190", "T1133", "T1078"],
  "key_ttps": ["T1059.001", "T1059.003", "T1003.003", "T1552.001", "T1018", "T1021.001", "T1070.001", "T1090.003"],
```
<!-- src: standard/soundwave/threat-profile/emulation/volt-typhoon/SKILL.md · 6981B -->

## fin7
**用途**: FIN7 (Carbon Spider / Sangria Tempest) adversary-emulation playbook — revenue-targeted spearphishing with phone follow-up, EDR-evasion tradecraft, AD compromise, and big-game-hunting ransomware. Use when emulating a high-end financially-motivated crew that graduated from POS theft to ransomware. Tri
**触发词**: emulate FIN7, Carbanak, Carbon Spider, Sangria Tempest, GOLD NIAGARA, big game hunting ransomware, EDR evasion, AvNeutralizer, spearphishing with phone follow-up, revenue targeting
**章节**: When to emulate FIN7 | ThreatProfile seed (`plan/threat-profile.json`) | Kill-chain emulation | CONOPS kill_chain (copy into `conops.json`) | OPSEC & signature fidelity | RoE / safety gates | Deconfliction | Fidelity notes (deviations)
```json
{
  "engagement_name": "<fill>",
  "actor_name": "FIN7-like (Carbon Spider / Sangria Tempest)",
  "actor_aliases": ["Carbon Spider", "Sangria Tempest", "GOLD NIAGARA", "ELBRUS", "ITG14"],
  "group_id": "G0046",
  "tier": "tier-2",
  "sophistication": "high",
  "motivation": "financial",
  "initial_access": ["T1566.001", "T1566.002", "T1204.002"],
  "key_ttps": ["T1059.001", "T1547.001", "T1053.005", "T1562.001", "T1003.001", "T1558.003", "T1021.001", "T1486", "T1567.002"],
```
<!-- src: standard/soundwave/threat-profile/emulation/fin7/SKILL.md · 6550B -->

## lazarus
**用途**: Lazarus Group (Hidden Cobra, DPRK RGB) adversary-emulation playbook — financially-motivated crypto/DeFi theft and supply-chain intrusion: fake-job social engineering, trojanized apps, wallet/key theft, and on-chain DeFi/bridge exploitation (testnet/fork only). Use when emulating DPRK financial actor
**触发词**: emulate Lazarus, Hidden Cobra, ZINC, Diamond Sleet, DPRK, cryptocurrency theft, DeFi protocol attack, bridge exploit, AppleJeus, 3CX supply chain, fake job social engineering, wallet key theft, exchange compromise
**章节**: When to emulate Lazarus | ThreatProfile seed (`plan/threat-profile.json`) | Kill-chain emulation | CONOPS kill_chain (copy into `conops.json`) | OPSEC & signature fidelity | RoE / safety gates | Deconfliction | Fidelity notes (deviations)
```json
{
  "engagement_name": "<fill>",
  "actor_name": "Lazarus-like (Hidden Cobra)",
  "actor_aliases": ["Hidden Cobra", "ZINC", "Diamond Sleet", "Labyrinth Chollima", "NICKEL ACADEMY"],
  "group_id": "G0032",
  "tier": "tier-3",
  "sophistication": "nation-state",
  "motivation": "financial",
  "initial_access": ["T1566.003", "T1195.002", "T1199", "T1204.002"],
  "key_ttps": ["T1574.002", "T1027", "T1059.006", "T1555", "T1552.001", "T1657", "T1071.001", "T1567.002"],
```
<!-- src: standard/soundwave/threat-profile/emulation/lazarus/SKILL.md · 7198B -->

## lockbit
**用途**: LockBit / generic RaaS-affiliate adversary-emulation playbook — broker/edge/RDP initial access, beacon, AD compromise to Domain Admin, defense evasion (Defender-disable via GPO, shadow-copy deletion), bulk exfil, then canary double-extortion encryption (Windows + ESXi). Reusable template for any ran
**触发词**: emulate LockBit, ransomware affiliate, RaaS, double extortion, StealBit, domain wide ransomware, ESXi locker, ALPHV, BlackCat, Akira, Black Basta, shadow copy deletion, GPO Defender disable, backup resilience test
**章节**: When to emulate a RaaS affiliate | ThreatProfile seed (`plan/threat-profile.json`) | Kill-chain emulation | CONOPS kill_chain (copy into `conops.json`) | OPSEC & signature fidelity | RoE / safety gates | Deconfliction | Fidelity notes (deviations)
```json
{
  "engagement_name": "<fill>",
  "actor_name": "LockBit-like (RaaS affiliate)",
  "actor_aliases": ["LockBit 3.0 / Black", "RaaS affiliate", "(retarget: ALPHV / Akira / Black Basta)"],
  "group_id": "",
  "tier": "tier-2",
  "sophistication": "high",
  "motivation": "financial",
  "initial_access": ["T1190", "T1133", "T1566", "T1078"],
  "key_ttps": ["T1059.001", "T1003.001", "T1558.003", "T1484.001", "T1562.001", "T1490", "T1021.001", "T1567.002", "T1486"],
```
<!-- src: standard/soundwave/threat-profile/emulation/lockbit/SKILL.md · 6994B -->

## roe-template
**用途**: Read and interpret the system-provided Rules of Engagement while planning with the operator.
**触发词**: read RoE scope authorization boundaries plan mode
<!-- src: standard/soundwave/roe-template/SKILL.md · 1601B -->

## sandworm
**用途**: Sandworm (APT44 / Seashell Blizzard, GRU Unit 74455) adversary-emulation playbook — IT→OT intrusion ending in ICS manipulation or destructive impact, executed with living-off-the-land Windows tooling. SAFETY-CRITICAL: destructive and ICS-write steps are canary/lab-only and gated on explicit OT autho
**触发词**: emulate Sandworm, APT44, Seashell Blizzard, Voodoo Bear, Telebots, GRU 74455, ICS OT attack, destructive wiper, Industroyer, NotPetya, critical infrastructure disruption, IT to OT pivot
**章节**: When to emulate Sandworm | ThreatProfile seed (`plan/threat-profile.json`) | Kill-chain emulation | CONOPS kill_chain (copy into `conops.json`) | OPSEC & signature fidelity | RoE / safety gates — READ BEFORE PLANNING | Deconfliction | Fidelity notes (deviations)
```json
{
  "engagement_name": "<fill>",
  "actor_name": "Sandworm-like (APT44 / Seashell Blizzard)",
  "actor_aliases": ["Voodoo Bear", "Telebots", "IRON VIKING", "Seashell Blizzard", "APT44"],
  "group_id": "G0034",
  "tier": "tier-3",
  "sophistication": "nation-state",
  "motivation": "disruption",
  "initial_access": ["T1190", "T1566.001", "T1195.002", "T1133"],
  "key_ttps": ["T1059.003", "T1003.001", "T1021.002", "T1570", "T1485", "T1561.002", "T1486", "T0831", "T0816", "T0855"],
```
<!-- src: standard/soundwave/threat-profile/emulation/sandworm/SKILL.md · 7599B -->

## structured-questions
**用途**: How to use ask_user_question — the single operator-input channel for every interview question, including free-form fields via allow_other=true.
**触发词**: interview the operator, ask a yes/no, pick engagement type, choose attack class, scope window, posture choice, multi-select kill-chain phases, free-form name / IP / contact
**章节**: When to call `ask_user_question` | Habits (the typed tool signature already encodes the schema) | Examples | Single-select, with recommendation | Confirmation with `allow_other` for custom note | Multi-select for kill-chain phases | Anti-patterns
```python
ask_user_question(
    question="What is the operator's posture for this engagement?",
    header="OPSEC",
    options=[
        {"label": "Quiet (Recommended)", "description": "Minimize detection signals; rate-limited recon"},
        {"label": "Loud",                "description": "Speed over stealth; full-rate scans permitted"},
        {"label": "Stealth",             "description": "Avoid detection at all costs; manual cadence"},
    ],
)
```
```python
ask_user_question(
    question="Is the testing window strictly business hours (09:00–18:00, client TZ)?",
    header="Window",
    options=[
        {"label": "Yes", "description": "Business hours only"},
        {"label": "No",  "description": "24x7 testing permitted"},
    ],
    allow_other=True,  # operator can type a custom window if neither fits
)
```
<!-- src: standard/soundwave/structured-questions/SKILL.md · 5041B -->

## threat-profile
**用途**: Threat actor profiling for adversary emulation — APT group research, sophistication tiers, MITRE ATT&CK mapping, initial access vectors, custom archetypes.
**触发词**: threat modeling, adversary emulation, APT simulation, threat actor selection, who should we emulate, what kind of attacker
**章节**: When to Use | Workflow | Step 1: Determine Tier | Step 2: Build the Profile | Step 3: Validate Against RoE | Step 4: Output | Step 5: Named-actor kill chain (optional but recommended) | Document schema (derived from the validator's model)
```json
{
  "engagement_name": "...",
  "actor_name": "APT29-like (Cozy Bear)",
  "actor_aliases": ["Cozy Bear", "The Dukes"],
  "group_id": "G0050",
  "tier": "tier-3",
  "sophistication": "nation-state",
  "motivation": "espionage",
  "initial_access": ["T1195.002", "T1566.001", "T1078"],
  "key_ttps": ["T1059.001", "T1053.005", "T1071.001", "T1048.003", "T1550.001"],
```
```text
load_skill("/skills/standard/soundwave/threat-profile/emulation/SKILL.md")   # routing table
load_skill("/skills/standard/soundwave/threat-profile/emulation/apt29/SKILL.md")  # e.g. APT29
```
<!-- src: standard/soundwave/threat-profile/SKILL.md · 5820B -->