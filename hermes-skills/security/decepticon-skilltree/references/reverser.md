# Decepticon 战术层 · reverser（21 张）

> 蒸馏自 BitterSecurity/Decepticon `skills/` 目录。每节保留触发条件、章节骨架与首条可执行命令。


## anti-debug-bypass
**用途**: Detect and neutralize anti-debug / anti-VM checks — IsDebuggerPresent, ptrace, NtGlobalFlag, timing, hardware-breakpoint detection.
**触发词**: anti debug bypass ptrace isdebuggerpresent debugger detection ntglobalflag timing hardware breakpoint
**章节**: 1. Enumerate anti-debug techniques in the binary | Static signature scan | 2. Common checks + bypasses | Windows checks | Linux checks | LD_PRELOAD bypass example | 3. Anti-VM / sandbox detection | 4. Dynamic bypass via debugger | x64dbg / x32dbg (Windows) | IDA Pro | radare2 / r2dbg | gdb / pwndbg | 5. Patching for static-replay analysis | 6. Promote
```bash
# Windows API calls
strings /tmp/sample | grep -iE 'IsDebuggerPresent|NtQuery|CheckRemoteDebugger|OutputDebugString'
# Linux ptrace check
strings /tmp/sample | grep -iE 'ptrace|/proc/self/status|TracerPid'
# CPUID hypervisor check
strings /tmp/sample | grep -iE 'vmware|VirtualBox|qemu|xen'
# Detect via YARA rules
yara -r /opt/yara-rules/anti_debug.yar /tmp/sample
```
```
bin_anti_debug_scan("/tmp/sample")
```
<!-- src: standard/reverser/anti-debug-bypass/SKILL.md · 7198B -->

## ctf-triage
**用途**: CTF challenge triage and solve methodology — category detection, tool selection, and multi-step solve chains across pwn/rev/crypto/forensics/web/misc.
**触发词**: CTF, capture the flag, pwn, rev, crypto challenge, forensics challenge, steganography, flag, challenge file, binary exploit
**章节**: Phase 0 — Initial Triage (always first) | Phase 1a — Pwn (Binary Exploitation) | Step 1 — Security property enumeration | Step 2 — Static analysis | Step 3 — Dynamic analysis + offset finding | Step 4 — ROP chain (when NX set) | Step 5 — Libc identification (remote exploits) | Phase 1b — Reverse Engineering | Step 1 — Static disassembly | Step 2 — Anti-debug / packer detection | Step 3 — Symbolic execution for constraint solving | Phase 2 — Steganography / Image Forensics | Triage order (fast to slow) | Password brute-force for steghide
```bash
# Universal file fingerprint
file challenge_file
xxd challenge_file | head -4         # magic bytes
strings -n 8 challenge_file | head -30
binwalk challenge_file               # embedded files / compression layers
exiftool challenge_file              # metadata (images, PDFs)
```
```bash
checksec --file=./binary
# Key outputs: RELRO, Stack Canary, NX, PIE, RUNPATH
```
<!-- src: standard/reverser/ctf-triage/SKILL.md · 10644B -->

## deep-analysis
**用途**: Depth-first RE investigation loop for a single binary or function cluster: decompile→rename→retype→comment→re-read, with context-rot guards and on-task checks. Use when triage has already identified the interesting area and the goal is full understanding: what does function X do, identify cryptograp
**触发词**: deep analysis understand function recover struct crypto identification C2 protocol reverse binary fully decompile rename retype comment ghidra
**章节**: Core Principle: Narrow → Deep | 1. Entry Point | 2. Decompile→Rename→Retype→Comment Loop | 2a. Decompile | 2b. Rename all locals and parameters | 2c. Retype parameters and locals | 2d. Add inline comments | 2e. Re-read the decompilation | 3. On-Task Check (every 3–5 tool calls) | 4. Per-Question Strategies | "What does function X do?" | "Identify crypto primitive" | "Find C2 protocol / config decryption" | 5. Struct Recovery
```
kg_add_node("hypothesis", "deep-analysis target",
  props={"question": "<exact question, e.g. 'what does sub_401A20 do'>",
         "binary": "/workspace/target",
         "entry_function": "<hex addr or name>",
         "key": "deep-analysis:entry"})
```
```
kg_add_node("note", "deep-analysis progress",
  props={"function": "decrypt_config_blob",
         "finding": "RC4 variant — XOR stream cipher, 16-byte key from .rdata:0x40D0C0",
         "status": "complete",
         "key": "deep-analysis:decrypt_config_blob"})
```
<!-- src: standard/reverser/deep-analysis/SKILL.md · 9339B -->

## fuzzing
**用途**: Coverage-guided fuzzing methodology for compiled binaries and libraries: target scoping, fuzzer selection (AFL++/libFuzzer/Honggfuzz), harness skeleton, ASan+UBSan flags, corpus curation, crash triage and minimization (afl-tmin/minimize_corpus), exploitability rubric. Outputs corpora and crashes to 
**触发词**: fuzz fuzzing afl afl++ libfuzzer honggfuzz harness crash triage coverage guided afl-tmin sanitizer asan ubsan corpus
**章节**: 1. Target Scoping | 2. Fuzzer Selection | 3. Instrumented Build (source-available) | 4. Harness Skeleton | AFL++ persistent-mode harness (C) | libFuzzer target (C) | 5. Seed Corpus Curation | 6. Run AFL++ | Key AFL++ environment flags | 7. Run libFuzzer | 8. Crash Triage | Reproduce a crash | Minimize crash (AFL++) | Parse crash output
```bash
# Quick API surface for a library
nm -D /workspace/target.so | grep ' T ' | awk '{print $3}' | sort > /workspace/exports.txt
# or via radare2
r2 -q -e bin.demangle=true -c "aaa; afl~pub" /workspace/target.so 2>/dev/null | head -40
```
```bash
# AFL++
CC=afl-clang-fast CXX=afl-clang-fast++ \
  cmake -DCMAKE_BUILD_TYPE=Debug \
        -DCMAKE_C_FLAGS="-fsanitize=address,undefined -g -O1" \
        -DCMAKE_CXX_FLAGS="-fsanitize=address,undefined -g -O1" \
        -S /workspace/src -B /workspace/build-afl
cmake --build /workspace/build-afl -j$(nproc)
# libFuzzer (alternative)
CC=clang CXX=clang++ \
  cmake -DCMAKE_BUILD_TYPE=Debug \
```
<!-- src: standard/reverser/fuzzing/SKILL.md · 9738B -->

## game-security-research
**用途**: Authorized game-client, protocol, replay, and anti-tamper security research for local, self-hosted, or intentionally vulnerable training targets.
**触发词**: game security Unity Unreal IL2CPP replay savegame protocol server authority anti-tamper authorized training lab
**章节**: Scope | Research workflow | Promotion rule
<!-- src: standard/reverser/game-security/SKILL.md · 2771B -->

## packer-unpacking
**用途**: Identify and unpack common binary packers — UPX, ASPack, Themida, VMProtect, MPRESS, PECompact, Enigma.
**触发词**: packer unpack upx aspack themida vmprotect mpress pecompact enigma unpacking
**章节**: 1. Detect packing | 2. Common packer signatures | 3. Automated unpacking | UPX (easy) | ASPack | MPRESS | PECompact / FSG | 4. Manual unpacking strategy (Themida / VMProtect / Enigma) | Themida | VMProtect | Enigma Protector | 5. Manual unpack technique (universal) | 6. Anti-anti-unpacking tricks | 7. Promote
```bash
# Entropy quick-check (>7.0 across the binary = likely packed)
ent /tmp/sample
# or
python3 -c "
import sys, math
d = open('/tmp/sample','rb').read()
f = [0]*256
for b in d: f[b] += 1
h = -sum((c/len(d))*math.log2(c/len(d)) for c in f if c)
print(f'entropy={h:.3f}')
```
```
bin_packer("/tmp/sample")
```
<!-- src: standard/reverser/packer-unpacking/SKILL.md · 6154B -->

## reverser-android-malware
**用途**: Android APK malware analysis — manifest permission review, smali disassembly, Java decompilation with jadx, dynamic instrumentation with Frida, network traffic interception, native library analysis, and automated scanning with MobSF.
**触发词**: android apk malware mobile app analysis frida jadx apktool smali dex dalvik mobsf dropper banker spyware stalkerware sms stealer
**章节**: Quick Reference | MITRE ATT&CK Mapping | 1. Static Analysis — APK Structure | 2. Decompile to Java | 3. Smali Analysis | 4. Dynamic Analysis with Frida | 5. Network Traffic Analysis | 6. Native Library Analysis | 7. Automated Analysis with MobSF | Tools & Resources | Detection Signatures | Error Handling & Edge Cases | Decision Gate
```bash
# Decode APK resources and smali
apktool d <TARGET>.apk -o ./decoded/
# Decompile to Java source
jadx -d ./java_src/ <TARGET>.apk
# Quick permission audit
aapt dump permissions <TARGET>.apk
# Hash and signature check
sha256sum <TARGET>.apk
apksigner verify --print-certs <TARGET>.apk
# Automated scan
```
```bash
# Decode APK (keeps smali + resources)
apktool d <TARGET>.apk -o ./apk_decoded/
# Examine AndroidManifest.xml for suspicious permissions
cat ./apk_decoded/AndroidManifest.xml | grep -iE 'permission|receiver|service|provider'
# High-risk permissions to flag:
# SEND_SMS, RECEIVE_SMS, READ_SMS — SMS interception (banking trojans)
# READ_CONTACTS, READ_CALL_LOG — data exfiltration
# RECORD_AUDIO, CAMERA — spyware
# ACCESSIBILITY_SERVICE — overlay attacks, keylogging
# BIND_DEVICE_ADMIN — device admin abuse (ransomware)
```
<!-- src: standard/reverser/android-malware/SKILL.md · 12265B -->

## reverser-dotnet-malware
**用途**: .NET malware analysis — dnSpy/ILSpy decompilation, de-obfuscation (ConfuserEx, .NET Reactor, Babel, Crypto Obfuscator), behavioral analysis of managed assemblies, PowerShell cradle extraction, and config decryption for common .NET RAT families.
**触发词**: dotnet .net malware dnspy ilspy de4dot deobfuscate confuserex reactor obfuscation managed assembly csharp vbnet msil cil rat stealer loader
**章节**: Quick Reference | MITRE ATT&CK Mapping | 1. Identify .NET Assembly | 2. Detect Obfuscator | 3. De-obfuscate | 4. Decompile and Analyze | 5. PowerShell Cradle Extraction | 6. Config Extraction for Known Families | 7. Behavioral Analysis with dnSpy | Tools & Resources | Detection Signatures | Error Handling & Edge Cases | Decision Gate
```bash
# Identify .NET assembly
file <TARGET>
python3 -c "import pefile; pe=pefile.PE('<TARGET>'); print('CLR:', pe.OPTIONAL_HEADER.DATA_DIRECTORY[14].VirtualAddress)"
# Fast metadata check
monodis --assembly <TARGET>
strings -n 10 <TARGET> | grep -iE 'System\.Reflection|Assembly\.Load|FromBase64|Invoke|WebClient|DownloadString'
# De-obfuscate with de4dot
de4dot <TARGET> -o <TARGET>.cleaned.exe
# Decompile to C# project
ilspycmd -p -o ./decompiled/ <TARGET>
```
```bash
# Check PE headers for CLR data directory (index 14)
python3 << 'EOF'
import pefile, sys
pe = pefile.PE("<TARGET>")
clr_dir = pe.OPTIONAL_HEADER.DATA_DIRECTORY[14]
if clr_dir.VirtualAddress > 0:
    print(f"[+] .NET assembly confirmed — CLR RVA: {hex(clr_dir.VirtualAddress)}")
    # Check runtime version
    import struct
    clr_offset = pe.get_offset_from_rva(clr_dir.VirtualAddress)
```
<!-- src: standard/reverser/dotnet-malware/SKILL.md · 11112B -->

## reverser-fileless-malware
**用途**: In-memory and fileless malware detection — AMSI bypass analysis, reflective DLL injection, CLR-hosted payloads, process hollowing, PowerShell cradle chains, WMI/COM persistence, and registry-resident payloads. Covers detection, memory forensics, and payload extraction.
**触发词**: fileless malware memory injection reflective dll process hollowing amsi bypass clr powershell cradle wmi persistence registry payload inmemory living-off-the-land lolbin
**章节**: Quick Reference | MITRE ATT&CK Mapping | 1. Detect In-Memory Artifacts | 2. AMSI Bypass Analysis | 3. Reflective DLL Injection Analysis | 4. Process Hollowing Detection | 5. PowerShell Cradle Chain Reconstruction | 6. CLR-Hosted Payload Extraction | Tools & Resources | Detection Signatures | Error Handling & Edge Cases | Decision Gate
```bash
# Scan for injected code in running processes
pe-sieve.exe /pid <PID> /dir ./dump/ /shellc /iat 3
# Scan ALL processes at once
hollows_hunter.exe /dir ./hunt_results/
# Dump suspicious process memory
procdump.exe -ma <PID> process.dmp
# Search memory dump for PE headers
python3 -c "
d=open('process.dmp','rb').read()
import re
```
```bash
# pe-sieve — scan single process for implants
pe-sieve.exe /pid <PID> /shellc /threads /iat 3 /dir ./pe_sieve_out/
# Output: report.json with findings per memory region
# hollows_hunter — system-wide sweep
hollows_hunter.exe /dir ./hh_out/ /shellc /loop
# Scans every process; reports: hollowed, implanted, unreachable
# Process Hacker — manual inspection (GUI)
# 1. Open Process Hacker → Properties on suspect process
# 2. Memory tab → look for:
#    - RWX regions (should be rare in legit processes)
```
<!-- src: standard/reverser/fileless-malware/SKILL.md · 12958B -->

## reverser-firmware
**用途**: Router / IoT firmware extraction pipeline — unpack nested filesystems, locate web server, identify backdoor credentials.
**触发词**: firmware extraction router iot binwalk nested filesystem web server backdoor credential squashfs cramfs
**章节**: 1. Extract | 2. Map the root | 3. Web server binary | 4. Hardcoded credentials | 5. Authentication bypass audit | 6. Cross-reference CVEs | 7. Record
```bash
apt-get install -y binwalk squashfs-tools cramfsprogs
mkdir -p /workspace/fw && cd /workspace/fw
binwalk -eM /workspace/firmware.bin
find _firmware.bin.extracted -name "squashfs-root" -o -name "rootfs"
```
```bash
ROOT=$(find _firmware.bin.extracted -type d -name "squashfs-root" | head -1)
ls -la "$ROOT/etc/"
cat "$ROOT/etc/passwd"          # look for hardcoded users
cat "$ROOT/etc/shadow"          # password hashes — feed to hashcat
cat "$ROOT/etc/init.d/S*" 2>/dev/null
cat "$ROOT/etc/rc.d/rc.local" 2>/dev/null
```
<!-- src: standard/reverser/firmware/SKILL.md · 2427B -->

## reverser-ghidra
**用途**: Analyze an authorized binary through the active Ghidra runtime and verify navigation in the mirrored GUI.
**触发词**: ghidra binary import functions decompile cross references codebrowser GUI
**章节**: Hosted engagement | Standalone OSS runtime
<!-- src: standard/reverser/ghidra/SKILL.md · 1972B -->

## reverser-ios-static
**用途**: iOS IPA static analysis — class-dump-z / class-dump-ng, Hopper / IDA / Ghidra for Mach-O ARM64, Objective-C runtime introspection, Swift demangling, App Transport Security check, plist analysis, embedded provisioning profile parse. For dynamic Frida/Objection see mobile/SKILL.md.
**触发词**: ios ipa ios app mach-o arm64 class-dump objective-c swift hopper ghidra plist provisioning profile entitlements
**章节**: Acquire the IPA | Unpack the IPA | Quick triage | Class-dump (Objective-C metadata) | Disassembly | Things to look for | Hardcoded secrets | URLs / Endpoints | Backend / firebase config | Insecure ATS exceptions | Insecure file storage | URL scheme handlers | Embedded JS bridge (WebView, React Native, Cordova) | For dynamic analysis
```bash
# Option 1: App Store (encrypted FairPlay — needs decryption from a jailbroken device)
# Option 2: ipatool — pulls IPAs from your Apple ID
ipatool download -b com.target.app
# Option 3: Frida-iOS-Dump (jailbroken device required)
# Pulls a decrypted IPA from the device's memory
frida-ios-dump -o app.ipa "<bundle-id>"
```
```bash
unzip app.ipa -d app/
# Structure:
#   app/Payload/<AppName>.app/
#     <AppName>                  — Mach-O binary
#     Info.plist                  — metadata
#     embedded.mobileprovision    — provisioning profile
#     en.lproj/, Frameworks/, ...
```
<!-- src: standard/reverser/ios-static/SKILL.md · 6045B -->

## reverser-malware-triage
**用途**: Fast malware triage workflow — static (PE/Mach-O/ELF format, strings, imports, signatures, entropy/packed indicators), dynamic (sandbox with INetSim, Wireshark, Process Monitor, Procmon, time-shift), unpack (Scylla/PE-sieve), then full RE with Ghidra/IDA. Designed for ≤15 min initial verdict.
**触发词**: malware triage sample first look static dynamic sandbox cuckoo capemon inetsim wireshark procmon unpack packed entropy yara
**章节**: Phase 1: Static (5 min) | Phase 2: Dynamic (5 min — in an isolated VM) | Things to look for | Phase 3: Unpack (if entropy was high, optional 5 min) | Phase 4: Verdict + handoff | IOC extraction template | Tooling cheatsheet | References
```bash
# 1. File format
file sample.bin
exiftool sample.bin                 # author / compile timestamp / version
# 2. Hash + reputation
sha256sum sample.bin
# Submit to: VirusTotal, MalwareBazaar, IntelX, Joe Sandbox, ANY.RUN
# Often the verdict already exists — saves you 14 minutes.
# 3. Strings — fast triage signal
strings -n 8 sample.bin | sort -u | head -100
strings -e l -n 8 sample.bin | sort -u | head -50   # wide (UTF-16) strings on Windows
```
```bash
# Pre-flight (do this once, save snapshot)
# - Disconnected network OR use INetSim/FakeNet-NG to fake services
# - Procmon recording (Process / File / Network / Registry filters)
# - Wireshark capturing on the snapshot's network adapter
# - Fakedns / inetsim listening for DNS / HTTP / SMTP / FTP
# Detonate
cp sample.bin C:\tmp\sample.exe
# Right-click → Run as admin OR sample.exe in cmd
# Observe for 60-180 seconds, then take snapshot
# Then revert VM for next run
```
<!-- src: standard/reverser/malware-triage/SKILL.md · 5594B -->

## reverser-ransomware-analysis
**用途**: Ransomware family identification and analysis — encryption scheme identification, key recovery techniques, ransom note parsing, shadow copy/recovery inhibition analysis, decryptor availability check, and IOC extraction for common ransomware families.
**触发词**: ransomware encrypted files ransom note decrypt recovery key lockbit revil conti blackcat alphv encryption crypto aes rsa chacha payment bitcoin
**章节**: Quick Reference | MITRE ATT&CK Mapping | 1. Family Identification | 2. Encryption Scheme Analysis | 3. Key Recovery Techniques | 4. Recovery Inhibition Analysis | 5. Ransom Note Parsing and IOC Extraction | 6. Binary-Level Behavioral Analysis | Tools & Resources | Detection Signatures | Error Handling & Edge Cases | Decision Gate
```bash
# Identify ransomware family from ransom note
# Upload to: id-ransomware.malwarehunterteam.com
# Or match locally:
strings ransom_note.txt | head -20
# Check encrypted file extension
ls -la /path/to/encrypted/ | head -20
# Common: .lockbit, .revil, .conti, .blackcat, .encrypted, .crypt
# Check for shadow copy deletion (recovery inhibition)
strings <TARGET> | grep -iE 'vssadmin|wmic.*shadowcopy|bcdedit|wbadmin'
# Entropy analysis on encrypted files
```
```bash
# Method 1: Ransom note analysis
cat ransom_note.txt
# Key identifiers:
# - Tor .onion URL → payment portal (extract for IOC)
# - Bitcoin/Monero wallet address
# - Unique victim ID / personal key
# - File extension mentioned in note
# Method 2: Encrypted file extension mapping
# .lockbit → LockBit 2.0/3.0
# .revil / .sodinokibi → REvil/Sodinokibi
```
<!-- src: standard/reverser/ransomware-analysis/SKILL.md · 13534B -->

## reverser-rootkit-analysis
**用途**: Rootkit detection and analysis — UEFI rootkits, kernel-level rootkits, bootkits, DKOM techniques, SSDT/IDT/IRP hooking, hypervisor rootkits, and firmware implant detection using GMER, Volatility, chipsec, and UEFITool.
**触发词**: rootkit bootkit uefi firmware kernel driver ssdt hook dkom hidden process hypervisor mbr vbr implant bios spi flash ring0 ring-1
**章节**: Quick Reference | MITRE ATT&CK Mapping | 1. User-Mode Rootkit Detection | 2. Kernel Rootkit Detection | 3. BYOVD (Bring Your Own Vulnerable Driver) Analysis | 4. Bootkit Analysis | 5. UEFI Firmware Analysis | 6. Hypervisor / Ring -1 Rootkit Detection | 7. Linux Kernel Rootkit Analysis | Tools & Resources | Detection Signatures | Error Handling & Edge Cases | Decision Gate
```bash
# Quick kernel rootkit scan (Windows, run as admin)
gmer.exe /scan
# System-wide hidden process / driver detection
volatility3 -f memory.raw windows.pslist vs windows.psscan
# Processes in psscan but NOT in pslist → hidden by DKOM
# UEFI firmware extraction and analysis
chipsec_util.py spi dump firmware.bin
UEFIExtract firmware.bin
# Check for unsigned kernel drivers
sigcheck -u -e C:\Windows\System32\drivers\*.sys
```
```bash
# Compare API hook status — IAT/EAT/inline hooks
# Use API Monitor or manually check ntdll.dll integrity
# Volatility: detect IAT hooks in processes
vol3 -f memory.raw windows.iat --pid <PID>
# Check for LD_PRELOAD / dylib injection (Linux/macOS)
# Linux:
cat /proc/<PID>/maps | grep -v "$(ls /lib/ /usr/lib/ 2>/dev/null | tr '\n' '|')"
echo $LD_PRELOAD
cat /etc/ld.so.preload
# Windows: compare loaded DLLs against known-good baseline
```
<!-- src: standard/reverser/rootkit-analysis/SKILL.md · 15760B -->

## reverser-specialist-methods
**用途**: Evidence-led reverser technical methods and evidence interpretation for the relevant environment.
**触发词**: reverser investigation methodology technical evidence handoff
**章节**: Binary provenance and triage | Deep analysis and hypotheses
<!-- src: standard/reverser/specialist-methods/SKILL.md · 1996B -->

## reverser-triage
**用途**: Fast-path binary triage — identify format/arch/mitigations, grab high-signal strings and imports in under a minute.
**触发词**: binary triage format architecture mitigations strings imports nm objdump readelf checksec file
**章节**: 1. Identify | 2. Mitigation check | 3. String harvest (categorized) | 4. Imports risk | 5. Version → CVE | 6. Handoff
```
bin_identify(path="/workspace/target")
```
```bash
# checksec for extra signals (stack canary, RELRO, fortify)
apt-get install -y checksec 2>/dev/null || true
checksec --file=/workspace/target --format=json
```
<!-- src: standard/reverser/triage/SKILL.md · 1870B -->

## reverser-virtualized-protectors
**用途**: VMProtect, VMP2, Themida, and CodeVirtualizer reversing workflow using Radare2/Ghidra facts and Back Engineering Labs research guidance.
**触发词**: VMProtect VMP2 VMProtect2 Themida CodeVirtualizer virtualized protector devirtualization VMEnter VMEXIT VIP handler table
**章节**: Source Guidance | Loop | Report Shape
<!-- src: standard/reverser/virtualized-protectors/SKILL.md · 2648B -->

## reverser-yara-hunting
**用途**: YARA rule authoring + hunting — `condition:` syntax, hex patterns with wildcards, `for`/`any of them`, PE module, ELF module, hash module, math module. Build per-family signatures, hunt at scale via VT/MalwareBazaar/Hybrid Analysis. Avoid common pitfalls (collisions, slow rules, regex traps).
**触发词**: yara rule signature hunting virustotal vt malshare malwarebazaar hybrid analysis pe elf hash condition any all of
**章节**: Anatomy of a good rule | The condition tools you need | High-leverage patterns | Family-stable byte patterns | Capability rules | Anti-analysis fingerprinting | Hunting at scale | VirusTotal Retrohunt (paid) | MalwareBazaar (free) | Local corpus scan | Common pitfalls | Mass-hunt workflow | Tooling | References
```yara
import "pe"
import "hash"
rule MalFamily_DropperVariant_Q4_2024 {
    meta:
        author = "you"
        date = "2024-11-20"
        description = "MalFamily dropper, observed Q4 2024 campaign"
        hash = "deadbeefdeadbeefdeadbeefdeadbeef"
        tlp = "amber"
        confidence = "high"
```
```yara
// Filesize / offset reads (no module)
filesize > 100KB and filesize < 5MB
uint32(0x3c) > 0 and uint32(uint32(0x3c)) == 0x4550  // valid PE
// "for" loops over offsets / sections
for any i in (0..pe.number_of_sections - 1):
    (pe.sections[i].name == ".text" and pe.sections[i].entropy > 7.0)
// "of"
1 of them                              // any one string
all of ($a*)                           // all $a*-prefix strings
3 of ($s1, $s2, $s3, $s4, $s5)         // at least 3 of 5
```
<!-- src: standard/reverser/yara-hunting/SKILL.md · 6065B -->

## rop-chain
**用途**: ROP/JOP gadget hunting and exploit-chain construction — for NX/DEP bypass on x86/x64/ARM binaries.
**触发词**: rop jop chain return oriented programming gadget pwntools nx dep bypass x86 x64 arm
**章节**: 1. Inventory mitigations | 2. Gadget discovery | 3. Common chain patterns | Direct execve("/bin/sh") via syscall (x86_64) | Via libc (if libc address leaked) | `one_gadget` (if conditions met) | 4. Write-what-where (when no leak available initially) | 5. Modern bypass techniques | Stack pivoting | Sigreturn-Oriented Programming (SROP) | JOP (Jump-Oriented) | 6. Mitigation specifics | Stack canary | PIE
```bash
checksec --file=/tmp/binary
# Or
pwn checksec /tmp/binary
```
```bash
# ROPgadget (most common)
ROPgadget --binary /tmp/binary --depth 8 > /tmp/gadgets.txt
# Filter useful ones
grep ': pop rdi ; ret$' /tmp/gadgets.txt    # syscall arg1 setup
grep ': pop rsi ; ret$' /tmp/gadgets.txt    # syscall arg2 setup
grep ': pop rdx ; ret$' /tmp/gadgets.txt    # arg3
grep ': syscall ; ret$' /tmp/gadgets.txt    # syscall instruction
grep ': ret$' /tmp/gadgets.txt | head       # bare ret (stack alignment)
# Alternative: ropper
ropper --file /tmp/binary --search 'pop rdi'
```
<!-- src: standard/reverser/rop-chain/SKILL.md · 6940B -->

## windows-driver-assessment
**用途**: Defensive Windows internals and driver exposure assessment for owner-authorized systems and disposable research VMs.
**触发词**: windows internals kernel driver signed driver BYOVD exposure HVCI VBS blocklist WinDbg ETW minidump defensive assessment
**章节**: Scope | Evidence-first workflow | Promotion rule
<!-- src: standard/reverser/windows-internals/SKILL.md · 2880B -->