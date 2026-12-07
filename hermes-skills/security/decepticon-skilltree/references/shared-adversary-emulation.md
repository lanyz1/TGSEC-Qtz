# Decepticon 战术层 · shared-adversary-emulation（23 张）

> 蒸馏自 BitterSecurity/Decepticon `skills/` 目录。每节保留触发条件、章节骨架与首条可执行命令。


## adversary-emulation
**用途**: Actor-profile taxonomy, ATT&CK technique fidelity, technical prerequisites and detection interpretation for authorized adversary emulation.
**触发词**: adversary emulation, emulate APT, threat actor, threat-informed, mimic adversary, APT29 APT28 APT33 APT34 APT41 Lazarus FIN7 Sandworm Volt Typhoon Scattered Spider Salt Typhoon Turla MuddyWater APT36 APT37 Mustang Panda Dark Caracal Patchwork Pink Sandstorm AP
**章节**: When to use this | Profile interpretation | Actor catalog
<!-- src: shared/adversary-emulation/SKILL.md · 6677B -->

## apt10-stone-panda
**用途**: Adversary-emulation profile for APT10 (G0045 / Stone Panda / menuPass / POTASSIUM / Red Apollo / CVNX), China's MSS Tianjin State Security Bureau cyber-espionage actor.
**触发词**: APT10, Stone Panda, menuPass, POTASSIUM, Red Apollo, CVNX, HOGFISH, Cicada, BRONZE RIVERSIDE, G0045, Chinese MSS espionage emulation, Cloud Hopper MSP supply-chain, Operation Soft Cell telecom, PlugX, QuasarRAT, Poison Ivy, ChChes, UPPERCUT/ANEL, RedLeaves, DL
**章节**: Attribution & motivation | Targeting | Notable campaigns | TTPs by ATT&CK tactic | Resource Development | Initial Access | Execution | Persistence | Privilege Escalation | Defense Evasion | Credential Access | Discovery | Lateral Movement | Collection
<!-- src: shared/adversary-emulation/apt10-stone-panda/SKILL.md · 26244B -->

## apt28-fancy-bear
**用途**: Adversary-emulation profile for APT28 (G0007 / Fancy Bear / Forest Blizzard / Sofacy / STRONTIUM), Russia's GRU Unit 26165 cyber-espionage actor.
**触发词**: APT28, Fancy Bear, Forest Blizzard, Sofacy, Sednit, STRONTIUM, Pawn Storm, GRU 26165, G0007, Russian GRU espionage emulation, NTLM relay / CVE-2023-23397 Outlook, GooseEgg print spooler, password spraying, credential harvesting, NATO/Ukraine logistics targetin
**章节**: Attribution & motivation | Targeting | Notable campaigns | TTPs by ATT&CK tactic | Initial Access | Execution | Persistence | Privilege Escalation | Defense Evasion | Credential Access | Discovery | Lateral Movement | Collection | Command & Control
<!-- src: shared/adversary-emulation/apt28-fancy-bear/SKILL.md · 21213B -->

## apt29-cozy-bear
**用途**: Adversary-emulation profile for APT29 (Cozy Bear / Midnight Blizzard / NOBELIUM / The Dukes), Russia's SVR-attributed cyber-espionage group, mapping its ATT&CK TTPs to Decepticon emulation tooling.
**触发词**: APT29, Cozy Bear, Midnight Blizzard, NOBELIUM, The Dukes, CozyDuke, UNC2452, Dark Halo, SVR, Russian state-sponsored espionage, SolarWinds emulation, golden SAML, OAuth abuse, password spray cloud access, supply chain compromise emulation, stealthy long-dwell 
**章节**: Attribution & motivation | Targeting | Notable campaigns | TTPs by ATT&CK tactic | Initial Access | Execution | Persistence | Privilege Escalation | Defense Evasion | Credential Access | Discovery | Lateral Movement | Collection | Command & Control
<!-- src: shared/adversary-emulation/apt29-cozy-bear/SKILL.md · 19344B -->

## apt33-elfin
**用途**: Adversary-emulation profile for APT33 (Elfin, Peach Sandstorm, HOLMIUM), a suspected Iranian state-sponsored espionage group, mapped to MITRE ATT&CK G0064 with Decepticon emulation guidance.
**触发词**: APT33, Elfin, Peach Sandstorm, HOLMIUM, Refined Kitten, Iran, Iranian APT, G0064, aviation, energy, petrochemical, defense industrial base, satellite, password spray, FalseFont, Tickler, StoneDrill, Shamoon, .hta spearphishing, Azure abuse, AzureHound, Roadtoo
**章节**: Attribution & motivation | Targeting | Notable campaigns | TTPs by ATT&CK tactic | Signature tooling & malware | Emulation guidance (Decepticon) | Detection & defense | Sources
<!-- src: shared/adversary-emulation/apt33-elfin/SKILL.md · 16655B -->

## apt34-oilrig
**用途**: Adversary-emulation profile for APT34 / OilRig (G0049), an Iranian state-sponsored espionage group, mapping its ATT&CK TTPs to Decepticon tooling for authorized red-team emulation.
**触发词**: APT34, OilRig, Helix Kitten, Hazel Sandstorm, Earth Simnavaz, Crambus, Cobalt Gypsy, Evasive Serpens, Iranian APT, MOIS, Middle East espionage, DNS tunneling, BONDUPDATER, POWRUNER, SideTwist, STEALHOOK, Outlook Home Page persistence, Exchange exfiltration, pa
**章节**: Attribution & motivation | Targeting | Notable campaigns | TTPs by ATT&CK tactic | Initial Access | Execution | Persistence | Privilege Escalation | Defense Evasion | Credential Access | Discovery | Lateral Movement | Collection | Command and Control
<!-- src: shared/adversary-emulation/apt34-oilrig/SKILL.md · 19152B -->

## apt36-transparent-tribe
**用途**: Adversary-emulation profile for APT36 (G0134 / Transparent Tribe / Mythic Leopard / ProjectM / COPPER FIELDSTONE), a Pakistan-linked cyber-espionage actor targeting Indian government, defense, and diplomatic entities.
**触发词**: APT36, Transparent Tribe, Mythic Leopard, ProjectM, COPPER FIELDSTONE, Earth Karkaddan, G0134, Pakistan ISI espionage emulation, CrimsonRAT, ObliqueRAT, CapraRAT, Peppy, Operation C-Major, India military targeting, spearphishing with weaponized Office document
**章节**: Attribution & motivation | Targeting | Notable campaigns | TTPs by ATT&CK tactic | Resource Development | Initial Access | Execution | Persistence | Defense Evasion | Credential Access | Discovery | Lateral Movement | Collection | Command & Control
<!-- src: shared/adversary-emulation/apt36-transparent-tribe/SKILL.md · 24476B -->

## apt37-reaper
**用途**: Adversary-emulation profile for APT37 (G0067 / Reaper / ScarCruft / Ricochet Chollima / InkySquid / Group123), North Korea's RGB cyber-espionage actor.
**触发词**: APT37, Reaper, ScarCruft, Ricochet Chollima, InkySquid, Group123, TEMP.Reaper, G0067, North Korean RGB espionage emulation, RoKRAT, BLUELIGHT, Chinotto, Konni, DOGCALL, HWP spearphishing, Flash/IE zero-day, watering hole, strategic web compromise, Bluetooth ha
**章节**: Attribution & motivation | Targeting | Notable campaigns | TTPs by ATT&CK tactic | Initial Access | Execution | Persistence | Privilege Escalation | Defense Evasion | Credential Access | Discovery | Collection | Command & Control | Exfiltration
<!-- src: shared/adversary-emulation/apt37-reaper/SKILL.md · 24365B -->

## apt41-double-dragon
**用途**: Adversary-emulation profile for APT41 (Double Dragon / Wicked Panda / BARIUM / Brass Typhoon, ATT&CK G0096), a Chinese dual-mandate espionage-and-cybercrime actor.
**触发词**: APT41, Double Dragon, Wicked Panda, BARIUM, Brass Typhoon, Winnti, G0096, Chinese state-sponsored, dual espionage and cybercrime, supply chain compromise, ShadowPad, PlugX, KEYPLUG, DUSTTRAP, Cobalt Strike, web shell, code-signing certificate theft, video game
**章节**: Attribution & motivation | Targeting | Notable campaigns | TTPs by ATT&CK tactic | Reconnaissance | Resource Development | Initial Access | Execution | Persistence | Privilege Escalation | Defense Evasion | Credential Access | Discovery | Lateral Movement
<!-- src: shared/adversary-emulation/apt41-double-dragon/SKILL.md · 20653B -->

## dark-caracal
**用途**: Adversary-emulation profile for Dark Caracal (G0070), a Lebanese state-linked cyber-espionage and surveillance actor attributed to the General Directorate of General Security (GDGS), operating since at least 2012.
**触发词**: Dark Caracal, G0070, Lebanese GDGS, General Directorate of General Security, Bandook RAT, CrossRAT, Pallas, Poco RAT, Operation Manul, Lebanon espionage, mobile surveillance, Android trojan, multi-platform RAT, Latin America targeting, watering hole, trojanize
**章节**: Attribution & motivation | Targeting | Notable campaigns | TTPs by ATT&CK tactic | Initial Access | Execution | Persistence | Privilege Escalation | Defense Evasion | Credential Access | Discovery | Collection | Command and Control | Exfiltration
<!-- src: shared/adversary-emulation/dark-caracal/SKILL.md · 23747B -->

## fin7-carbanak
**用途**: Adversary-emulation profile for FIN7 (G0046; aka Carbanak, Carbon Spider, Sangria Tempest, GOLD NIAGARA, ELBRUS) \u2014 a financially motivated Russian-speaking crime group, mapping its TTPs to Decepticon tooling for authorized red-team emulation.
**触发词**: FIN7, Carbanak, Carbon Spider, Sangria Tempest, GOLD NIAGARA, ELBRUS, ITG14, financially motivated, POS / payment-card theft, big game hunting, ransomware affiliate (Darkside, BlackMatter, Cl0p, Black Basta, REvil, ALPHV/BlackCat, LockBit), spearphishing with 
**章节**: Attribution & motivation | Targeting | Notable campaigns | TTPs by ATT&CK tactic | Initial Access | Execution | Persistence | Privilege Escalation | Defense Evasion | Credential Access | Discovery | Lateral Movement | Collection | Command and Control
<!-- src: shared/adversary-emulation/fin7-carbanak/SKILL.md · 22138B -->

## kimsuky-velvet-chollima
**用途**: Adversary-emulation profile for Kimsuky (G0094 / Velvet Chollima / Emerald Sleet / THALLIUM / Black Banshee / APT43 / TA427), North Korea's RGB 63rd Research Center cyber-espionage actor.
**触发词**: Kimsuky, Velvet Chollima, Emerald Sleet, THALLIUM, Black Banshee, APT43, TA427, Springtail, Earth Kumiho, G0094, North Korean espionage emulation, BabyShark, AppleSeed, Gold Dragon, KONNI, FlowerPower, credential phishing think tanks/academia, social engineeri
**章节**: Attribution & motivation | Targeting | Notable campaigns | TTPs by ATT&CK tactic | Resource Development | Initial Access | Execution | Persistence | Privilege Escalation | Defense Evasion | Credential Access | Discovery | Lateral Movement | Collection
<!-- src: shared/adversary-emulation/kimsuky/SKILL.md · 32577B -->

## lazarus-group
**用途**: Adversary-emulation profile for Lazarus Group (G0032, aka Hidden Cobra / Diamond Sleet / Labyrinth Chollima), a North Korean RGB-linked actor conducting espionage, destructive, and financially motivated operations.
**触发词**: lazarus, lazarus group, hidden cobra, diamond sleet, labyrinth chollima, zinc, guardians of peace, nickel academy, north korea, dprk, rgb, applejeus, tradertraitor, operation dream job, 3cx, fastcash, wannacry, bangladesh bank swift, cryptocurrency theft, fake
**章节**: Attribution & motivation | Targeting | Notable campaigns | TTPs by ATT&CK tactic | Signature tooling & malware | Emulation guidance (Decepticon) | Detection & defense | Sources
<!-- src: shared/adversary-emulation/lazarus-group/SKILL.md · 19405B -->

## muddywater-mango-sandstorm
**用途**: Adversary-emulation profile for MuddyWater (G0069 / Mercury / Mango Sandstorm / Static Kitten / TEMP.Zagros / Seedworm), Iran's MOIS cyber-espionage actor.
**触发词**: MuddyWater, Mercury, Mango Sandstorm, Static Kitten, Seedworm, TEMP.Zagros, Earth Vetala, TA450, MuddyKrill, G0069, Iranian MOIS espionage emulation, POWERSTATS PowerShell RAT, MuddyC2Go, PhonyC2, PowGoop, Small Sieve, Mori DNS tunneling, RMM tool abuse Atera 
**章节**: Attribution & motivation | Targeting | Notable campaigns | TTPs by ATT&CK tactic | Resource Development | Initial Access | Execution | Persistence | Privilege Escalation | Defense Evasion | Credential Access | Discovery | Lateral Movement | Collection
<!-- src: shared/adversary-emulation/muddywater/SKILL.md · 34194B -->

## mustang-panda-bronze-president
**用途**: Adversary-emulation profile for Mustang Panda (G0129 / Bronze President / Stately Taurus / RedDelta / TA416 / TEMP.Hex), a China-based state-sponsored cyber-espionage actor operating since at least 2012.
**触发词**: Mustang Panda, Bronze President, Stately Taurus, RedDelta, TA416, TEMP.Hex, Earth Preta, Camaro Dragon, HIVE0154, Twill Typhoon, G0129, Chinese espionage emulation, PlugX / Korplug RAT, TONESHELL loader, DLL side-loading, USB worm propagation, spearphishing wi
**章节**: Attribution & motivation | Targeting | Notable campaigns | TTPs by ATT&CK tactic | Resource Development | Initial Access | Execution | Persistence | Privilege Escalation | Defense Evasion | Credential Access | Discovery | Lateral Movement | Collection
<!-- src: shared/adversary-emulation/mustang-panda/SKILL.md · 33651B -->

## patchwork-dropping-elephant
**用途**: Adversary-emulation profile for Patchwork (G0040 / Dropping Elephant / Chinastrats / MONSOON / Hangover Group / Operation Hangover), an India-linked cyber-espionage actor.
**触发词**: Patchwork, Dropping Elephant, Chinastrats, MONSOON, Hangover Group, Operation Hangover, Quilted Tiger, Zinc Emerson, APT-C-09, APT-Q-43, G0040, India espionage emulation, BADNEWS RAT, Ragnatela RAT, QuasarRAT, VajraSpy, DLL side-loading, copy-paste APT, RTF ex
**章节**: Attribution & motivation | Targeting | Notable campaigns | TTPs by ATT&CK tactic | Resource Development | Initial Access | Execution | Persistence | Privilege Escalation | Defense Evasion | Credential Access | Discovery | Lateral Movement | Collection
<!-- src: shared/adversary-emulation/patchwork/SKILL.md · 26932B -->

## pink-sandstorm-agrius
**用途**: Adversary-emulation profile for Pink Sandstorm (G1030 / Agrius / Agonizing Serpens / AMERICIUM / BlackShadow / DEV-0227), Iran's MOIS-linked destructive wiper and pseudo-ransomware operator.
**触发词**: Pink Sandstorm, Agrius, Agonizing Serpens, AMERICIUM, BlackShadow, DEV-0227, Marshtreader, G1030, Iranian MOIS destructive operations, Apostle wiper, Fantasy wiper, DEADWOOD wiper, MultiLayer wiper, BFG Agonizer, Moneybird ransomware, IPsec Helper backdoor, AS
**章节**: Attribution & motivation | Targeting | Notable campaigns | TTPs by ATT&CK tactic | Initial Access | Execution | Persistence | Privilege Escalation | Defense Evasion | Credential Access | Discovery | Lateral Movement | Collection | Command & Control
<!-- src: shared/adversary-emulation/pink-sandstorm/SKILL.md · 21966B -->

## salt-typhoon-earth-estries
**用途**: Adversary-emulation profile for Salt Typhoon (G1045 / Earth Estries / GhostEmperor / FamousSparrow / UNC2286 / RedMike / OPERATOR PANDA), a PRC state-sponsored cyber-espionage actor targeting telecommunications and critical infrastructure worldwide.
**触发词**: Salt Typhoon, Earth Estries, GhostEmperor, FamousSparrow, UNC2286, UNC5807, RedMike, OPERATOR PANDA, G1045, Chinese MSS espionage emulation, telecom compromise, Cisco IOS XE CVE-2023-20198, edge device exploitation, DEMODEX rootkit, GhostSpider backdoor, Snapp
**章节**: Attribution & motivation | Targeting | Notable campaigns | TTPs by ATT&CK tactic | Reconnaissance | Resource Development | Initial Access | Execution | Persistence | Privilege Escalation | Defense Evasion | Credential Access | Discovery | Lateral Movement
<!-- src: shared/adversary-emulation/salt-typhoon/SKILL.md · 31134B -->

## sandworm-team
**用途**: Adversary-emulation profile for Sandworm Team (Voodoo Bear / Seashell Blizzard / APT44 / ELECTRUM), Russia's GRU Unit 74455 destructive ICS/OT and influence actor (ATT&CK G0034).
**触发词**: sandworm, voodoo bear, seashell blizzard, apt44, electrum, telebots, iron viking, iridium, frozenbarents, gru unit 74455, G0034, industroyer, notpetya, olympic destroyer, blackenergy, killdisk, caddywiper, prestige, badpilot, ukraine power grid, ics ot destruc
**章节**: Attribution & motivation | Targeting | Notable campaigns | TTPs by ATT&CK tactic | Reconnaissance & Resource Development | Initial Access | Execution | Persistence | Privilege Escalation / Defense Evasion | Credential Access | Discovery | Lateral Movement | Command & Control | Collection & Exfiltration
<!-- src: shared/adversary-emulation/sandworm-team/SKILL.md · 19760B -->

## scattered-spider
**用途**: Adversary-emulation profile for Scattered Spider (UNC3944/Octo Tempest), a financially motivated social-engineering-led intrusion group, mapped to ATT&CK G1015 and Decepticon tooling.
**触发词**: scattered spider, unc3944, octo tempest, muddled libra, star fraud, 0ktapus, storm-0875, scatter swine, help desk social engineering, sim swap, mfa fatigue, mfa bypass, vishing, smishing, okta phishing, entra id federation abuse, esxi ransomware, dragonforce, 
**章节**: Attribution & motivation | Targeting | Notable campaigns | TTPs by ATT&CK tactic | Resource Development | Initial Access | Execution | Persistence | Privilege Escalation | Defense Evasion | Credential Access | Discovery | Lateral Movement | Collection
<!-- src: shared/adversary-emulation/scattered-spider/SKILL.md · 19851B -->

## sidewinder-rattlesnake
**用途**: Adversary-emulation profile for SideWinder (G0121 / Rattlesnake / T-APT-04 / Razor Tiger), India's suspected state-sponsored cyber-espionage actor.
**触发词**: SideWinder, Rattlesnake, T-APT-04, Razor Tiger, G0121, Indian APT espionage emulation, LNK execution chains, HTA JavaScript downloaders, StealerBot, WarHawk, DLL side-loading, CVE-2017-11882 Equation Editor, spearphishing government-themed lures, Pakistan mili
**章节**: Attribution & motivation | Targeting | Notable campaigns | TTPs by ATT&CK tactic | Initial Access | Execution | Persistence | Privilege Escalation | Defense Evasion | Credential Access | Discovery | Lateral Movement | Collection | Command & Control
<!-- src: shared/adversary-emulation/sidewinder/SKILL.md · 21922B -->

## turla-venomous-bear
**用途**: Adversary-emulation profile for Turla (G0010 / Venomous Bear / Secret Blizzard / Waterbug / KRYPTON / Snake), Russia's FSB Center 16 cyber-espionage actor.
**触发词**: Turla, Venomous Bear, Secret Blizzard, Waterbug, KRYPTON, Snake, IRON HUNTER, BELUGASTURGEON, WhiteBear, FSB Center 16, G0010, Russian FSB espionage emulation, Snake rootkit, Uroburos, ComRAT, Carbon framework, Kazuar backdoor, LightNeuron Exchange, Penquin Li
**章节**: Attribution & motivation | Targeting | Notable campaigns | TTPs by ATT&CK tactic | Resource Development | Initial Access | Execution | Persistence | Privilege Escalation | Defense Evasion | Credential Access | Discovery | Lateral Movement | Collection
<!-- src: shared/adversary-emulation/turla/SKILL.md · 40496B -->

## volt-typhoon
**用途**: Adversary-emulation profile for Volt Typhoon (G1017), a PRC state-sponsored actor pre-positioning in US critical infrastructure via living-off-the-land TTPs.
**触发词**: volt typhoon, bronze silhouette, vanguard panda, insidious taurus, voltzite, dev-0391, unc3236, G1017, PRC critical infrastructure, living off the land, LOTL, LOLBins, SOHO router botnet, KV botnet, OT pre-positioning, China state-sponsored stealth espionage e
**章节**: Attribution & motivation | Targeting | Notable campaigns | TTPs by ATT&CK tactic | Reconnaissance | Resource Development | Initial Access | Execution | Persistence | Privilege Escalation | Defense Evasion | Credential Access | Discovery | Lateral Movement
<!-- src: shared/adversary-emulation/volt-typhoon/SKILL.md · 18737B -->