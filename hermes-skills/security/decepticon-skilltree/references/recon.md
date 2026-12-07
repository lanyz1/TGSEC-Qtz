# Decepticon 战术层 · recon（18 张）

> 蒸馏自 BitterSecurity/Decepticon `skills/` 目录。每节保留触发条件、章节骨架与首条可执行命令。


## active-recon
**用途**: Active target probing — port scanning, service detection, vulnerability scanning, banner grabbing, web directory fuzzing, SSL/TLS analysis.
**触发词**: port scan, nmap, active scan, service detection, banner grab, vulnerability scan, nuclei, nikto, SSL analysis, network sweep, testssl
**章节**: Quick Reference — Common Scan Patterns | 1. OPSEC Principles for Active Scanning | Detection Avoidance | Scan Justification | 2. Port Scanning with Nmap | Stealth SYN Scan (Default for Recon) | Service Version Detection | Scan Types Reference | Timing Templates | Nmap Output Formats | 3. Service-Specific Enumeration | Web Services (80/443) | SSH (22) | DNS (53)
```bash
# Stealth SYN scan with version detection (recommended starting point)
nmap -sS -sV -p 22,80,443,8080,8443 <TARGET> -oN nmap_<TARGET>.txt -oX nmap_<TARGET>.xml
# Full top-1000 port scan
nmap -sS -sV --top-ports 1000 -T2 <TARGET> -oN nmap_full_<TARGET>.txt
# Script enumeration on discovered ports
nmap -sC -sV -p <PORTS> <TARGET> -oN nmap_scripts_<TARGET>.txt
# UDP scan (DNS, SNMP, NTP)
nmap -sU -p 53,161,123 <TARGET> -oN nmap_udp_<TARGET>.txt
# Web directory fuzzing
ffuf -u https://<TARGET>/FUZZ -w /usr/share/wordlists/dirb/common.txt -mc 200,301,302,403 -o ffuf_<TARGET>.json
```
```bash
# Targeted port scan — specific ports from passive findings
nmap -sS -p 22,80,443,8080,8443 <target_ip>
# Top 1000 ports with service detection
nmap -sS -sV --top-ports 1000 <target_ip>
# Full 65535 port scan (slow, use only when justified)
nmap -sS -p- --min-rate 1000 <target_ip>
# Save results
nmap -sS -sV -p 22,80,443 <target_ip> -oN nmap_scan.txt -oX nmap_scan.xml
```
<!-- src: standard/recon/active-recon/SKILL.md · 12980B -->

## cloud-recon
**用途**: Cloud infrastructure enumeration — AWS S3 buckets, Azure blob storage, GCP buckets, cloud metadata endpoints, IAM misconfigurations, CDN origin detection.
**触发词**: cloud recon, S3 bucket, Azure blob, GCP bucket, cloud enum, CDN origin, bucket discovery, cloud infrastructure, serverless, container registry
**章节**: 1. Cloud Provider Detection | Fingerprinting via DNS/Headers | Cloud Service Indicators | 2. AWS Enumeration | S3 Bucket Discovery | S3 Bucket Takeover Detection | AWS Service Enumeration | 3. Azure Enumeration | Azure Blob Storage | Azure Service Discovery | Azure Subdomain Patterns | 4. GCP Enumeration | GCP Storage Buckets | GCP Service Discovery
```bash
# Check CNAME records for cloud indicators
dig <target> CNAME +short
# Common cloud CNAME patterns:
# AWS:       *.amazonaws.com, *.cloudfront.net, *.elasticbeanstalk.com
# Azure:     *.azurewebsites.net, *.blob.core.windows.net, *.azure-api.net
# GCP:       *.googleapis.com, *.appspot.com, *.run.app, *.cloudfunctions.net
# Cloudflare: *.cdn.cloudflare.net
# Check IP ranges (AWS)
curl -s https://ip-ranges.amazonaws.com/ip-ranges.json | python3 -c "
import sys, json, ipaddress
```
```bash
# Common naming patterns
for prefix in <target> <target>-backup <target>-dev <target>-staging \
    <target>-prod <target>-assets <target>-uploads <target>-logs \
    <target>-data <target>-media www.<target> cdn.<target>; do
    # Check if bucket exists
    code=$(curl -s -o /dev/null -w "%{http_code}" "https://$prefix.s3.amazonaws.com/")
    echo "$code $prefix.s3.amazonaws.com"
done
# Check bucket ACL (if accessible)
curl -s "https://<bucket>.s3.amazonaws.com/?acl"
```
<!-- src: standard/recon/cloud-recon/SKILL.md · 8490B -->

## iot-security
**用途**: IoT device security reconnaissance — firmware extraction, embedded analysis, protocol identification, default credential checking, vulnerability scanning, device fingerprinting.
**触发词**: IoT security, firmware analysis, embedded devices, protocol identification, default credentials, vulnerability scan, device fingerprinting, MQTT, CoAP, Modbus
**章节**: 1. Device Discovery and Identification | Network Scanning | Protocol Identification | Device Fingerprinting | 2. Firmware Extraction | From Device | From Manufacturer | Firmware Archive Sources | 3. Firmware Analysis | File System Extraction | Binary Analysis | 4. Default Credential Checking | Common Default Credentials | Vendor-Specific Credentials
```bash
# Discover IoT devices on network
nmap -sn 192.168.1.0/24
# Identify IoT-specific ports and services
nmap -sV --script=iot* -p- <target_ip>
# Shodan search for IoT devices
shodan search "device_type:iot"
```
```bash
# Check common IoT ports
nmap -sV -p 1883,5683,5684,61613,61614,61616,102,502,8080,8443 <target_ip>
# MQTT protocol detection
nc -zv <target_ip> 1883
# CoAP protocol detection
nc -zv -u <target_ip> 5683
# Modbus TCP detection
nc -zv <target_ip> 502
```
<!-- src: standard/recon/iot-security/SKILL.md · 8979B -->

## mobile-security
**用途**: Mobile application security reconnaissance — APK/IPA analysis, permission enumeration, certificate validation, hardcoded secret detection, insecure storage identification, network security analysis.
**触发词**: mobile security, APK analysis, IPA analysis, Android manifest, iOS Info.plist, certificate validation, hardcoded secrets, insecure storage, network security config, WebView security
**章节**: 1. APK Analysis | Package Information Extraction | Decompilation | Resource Extraction | 2. iOS IPA Analysis | Package Information | Binary Analysis | 3. Certificate and Signature Validation | Android | iOS | 4. Hardcoded Secret Detection | String Extraction | Common Secret Patterns | 5. Insecure Storage Identification
```bash
# Extract APK package information
aapt dump badging {apk_path}
# Extract full APK details
aapt dump all {apk_path}
```
```bash
# Decompile APK with apktool
apktool d {apk_path} -o output_dir
# Decompile with jadx (to Java source)
jadx {apk_path} -d output_dir
# Convert DEX to JAR for Java analysis
dex2jar {apk_path} -o output.jar
```
<!-- src: standard/recon/mobile-security/SKILL.md · 6327B -->

## open-web
**用途**: Resilient public-page reading and OSINT keyword search — web_search (allowlisted-provider OSINT) and web_fetch (curl_cffi TLS-impersonation grid + headless-browser fallback that gets past WAF/403/anti-bot). Use when a fetch is blocked, a page is JS-rendered, or you need open-web OSINT about a target
**触发词**: blocked page, 403/402, WAF, cloudflare, akamai, datadome, captcha, JS-rendered page, open-web OSINT, read public page, reddit, x/twitter, youtube, search the web, third-party intel
**章节**: How web_fetch escalates (you do NOT drive this — the engine does) | R2 — HTTP 200 is NOT success | R6 — a give-up is NOT exhaustion (the discipline that matters) | RoE & OSINT boundary | Platform fast-paths (handled by Phase 0 — just pass the URL)
<!-- src: standard/recon/open-web/SKILL.md · 5745B -->

## osint
**用途**: Open-source intelligence gathering — email harvesting, social media profiling, breach data checking, employee enumeration, GitHub secret scanning, organizational mapping.
**触发词**: OSINT, email harvest, employee enumeration, breach check, GitHub secrets, social media recon, Google dork, organizational mapping, theHarvester
**章节**: 1. Email Harvesting | theHarvester | Manual Email Pattern Discovery | Email Analysis Points | 2. Employee & Organization Enumeration | LinkedIn Intelligence | Organizational Mapping | Tech Stack from Job Postings | 3. GitHub & Code Repository OSINT | Organization Discovery | Secret Detection Patterns | Key Findings from Code Repos | 4. Domain & IP Intelligence | Threat Intelligence
```bash
# Comprehensive email harvesting
theHarvester -d <target> -b all -l 500 -f theharvester_<target>.html
# Specific sources
theHarvester -d <target> -b google,bing,linkedin,twitter -l 200
# Output formats
theHarvester -d <target> -b all -f theharvester_<target> --screenshot screenshots/
```
```bash
# Common email formats to test
# firstname.lastname@target.com
# firstnamelastname@target.com
# f.lastname@target.com
# firstname@target.com
# Verify email format via MX + SMTP (if in scope)
dig <target> MX +short
```
<!-- src: standard/recon/osint/SKILL.md · 8822B -->

## passive-recon
**用途**: Passive intelligence gathering without touching the target — DNS, WHOIS, subdomain enumeration, Certificate Transparency, technology fingerprinting, ASN mapping.
**触发词**: passive recon, WHOIS, DNS lookup, subdomain, subfinder, amass, crt.sh, certificate transparency, ASN, httpx, tech fingerprint
**章节**: Quick Reference — Copy-Paste Commands | 1. WHOIS Intelligence | Domain WHOIS | IP WHOIS (ASN Mapping) | BGP/ASN Enumeration | Key Analysis Points | 2. DNS Reconnaissance | Comprehensive Record Queries | DNS Zone Transfer Attempt | DNS Analysis Patterns | 3. Subdomain Enumeration | subfinder (Primary Tool) | amass (Comprehensive) | DNS Brute Force (Secondary)
```bash
# Full passive workflow for <TARGET>
whois <TARGET>
dig <TARGET> ANY +noall +answer
subfinder -d <TARGET> -o subdomains.txt
amass enum -passive -d <TARGET> -o amass_subs.txt
curl -s "https://crt.sh/?q=%25.<TARGET>&output=json" | python3 -c "import sys,json; [print(x['name_value']) for x in json.load(sys.stdin)]" | sort -u
httpx -l subdomains.txt -sc -cl -ct -title -tech-detect -o httpx_<TARGET>.txt
curl -sI https://<TARGET>
```
```bash
whois example.com
```
<!-- src: standard/recon/passive-recon/SKILL.md · 12065B -->

## recon-reporting
**用途**: Recon output formatting — report structure, CVSS v4.0 scoring (primary), MITRE ATT&CK mapping, finding prioritization, Markdown output, detection gap tracking, evidence coverage references.
**触发词**: generate report, write report, summarize findings, CVSS score, prioritize findings, recon report, final report, handoff
**章节**: 1. Report Structure | Executive Summary | Target Overview | 2. Finding Document Template | Description | Steps to Reproduce | Impact | Evidence | Detection Gap Analysis | Remediation | References | 3. Finding Categories | A. Domain & Subdomain Inventory | B. DNS & Infrastructure Map
```markdown
---
id: FIND-001
severity: CRITICAL
cvss_score: 9.3
cvss_vector: "CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N"
cwe: CWE-306
mitre: T1595.001
affected_target: api.example.com:3306
confidence: confirmed
objective_id: <server-issued-objective-id>
```
```
2. Observe that port 3306 is open and the MySQL 5.7.42 banner is returned.
3. Attempt connection with no credentials:
```
<!-- src: standard/recon/reporting/SKILL.md · 19246B -->

## recon-specialist-methods
**用途**: Evidence-led recon technical methods and evidence interpretation for the relevant environment.
**触发词**: recon investigation methodology technical evidence handoff
**章节**: Surface inventory semantics | Authentication, data flow and proxy evidence | Collector limitations
<!-- src: standard/recon/specialist-methods/SKILL.md · 2561B -->

## web-api-enumeration
**用途**: REST API discovery, GraphQL detection, parameter fuzzing.
**触发词**: API enumeration, swagger, openapi, GraphQL, introspection, parameter fuzzing, REST endpoints
**章节**: 1. API Endpoint Enumeration | REST API Discovery | GraphQL Detection | API Key/Token Patterns | 2. Parameter Discovery
```bash
# Common API paths
ffuf -u https://<target>/api/FUZZ -w /usr/share/wordlists/api-endpoints.txt -mc 200,201,401,403,405
# Version enumeration
for v in v1 v2 v3; do
    ffuf -u "https://<target>/api/$v/FUZZ" -w api-wordlist.txt -mc 200,201,401,403
done
# Check for Swagger/OpenAPI docs
for doc in swagger.json openapi.json api-docs docs/api swagger/v1/swagger.json; do
    code=$(curl -s -o /dev/null -w "%{http_code}" "https://<target>/$doc")
    echo "$code $doc"
```
```bash
# Common GraphQL endpoints
for path in graphql graphiql playground api/graphql; do
    # Introspection query
    curl -s -X POST "https://<target>/$path" \
        -H "Content-Type: application/json" \
        -d '{"query":"{__schema{types{name}}}"}' | head -c 200
    echo " → $path"
done
```
<!-- src: standard/recon/web-recon/api-enumeration/SKILL.md · 2147B -->

## web-auth-mapping
**用途**: Authentication surface — login endpoints, JWT/OAuth/SAML/SSO/API-key mechanism identification.
**触发词**: auth surface, login endpoints, JWT, OAuth, SAML, SSO, API key, authentication mechanism
**章节**: 1. Login Endpoint Discovery | 2. Auth Mechanism Identification | 3. Output for Handoff
```bash
# Common auth paths
for path in login signin auth authenticate oauth/authorize \
    api/auth api/login admin/login wp-login.php; do
    code=$(curl -s -o /dev/null -w "%{http_code}" "https://<target>/$path")
    [ "$code" != "404" ] && echo "$code https://<target>/$path"
done
```
<!-- src: standard/recon/web-recon/auth-mapping/SKILL.md · 1826B -->

## web-cms-scanning
**用途**: CMS-specific scans — WordPress (wpscan), Joomla, Drupal version detection.
**触发词**: WordPress, wpscan, Joomla, Drupal, CMS scan, CMS detection
**章节**: WordPress | Joomla | Drupal
```bash
# wpscan (comprehensive)
wpscan --url https://<target> --enumerate vp,vt,u,be --api-token <WP_API_TOKEN>
# Quick checks
curl -s "https://<target>/wp-json/wp/v2/users" | python3 -m json.tool
curl -s "https://<target>/xmlrpc.php" -d '<methodCall><methodName>system.listMethods</methodName></methodCall>'
curl -s "https://<target>/?author=1" -I | grep Location
```
```bash
# Version detection
curl -s "https://<target>/administrator/manifests/files/joomla.xml" | grep -oP '<version>\K[^<]+'
```
<!-- src: standard/recon/web-recon/cms-scanning/SKILL.md · 1132B -->

## web-cookie-audit
**用途**: Cookie-conditional sink discovery — bisect required cookies per sink, session-write timeline for race-condition challenges.
**触发词**: cookie audit, session cookies, sink preconditions, gating cookies, session mutation, session-write timeline, race-condition recon, TOCTOU recon
**章节**: Procedure
```
Required session state: cookies=[session, auth_tier=user]; obtained via POST /login (creds: user@example.com / hunter2)
```
<!-- src: standard/recon/web-recon/cookie-audit/SKILL.md · 3078B -->

## web-discovery
**用途**: Web app discovery — directory/file fuzzing, vhost discovery, JavaScript endpoint extraction.
**触发词**: directory fuzzing, ffuf, gobuster, vhost discovery, host header, JavaScript analysis, source map, JS endpoint extraction
**章节**: 1. Directory & File Discovery | ffuf (Recommended — Fast, Flexible) | Sensitive Files to Check | 2. Virtual Host (vHost) Discovery | 3. Nginx/Apache Alias Off-By-One Probe | 4. JavaScript Analysis | Endpoint Extraction from JS | Source Map Detection
```bash
# Basic directory fuzzing
ffuf -u https://<target>/FUZZ -w /usr/share/wordlists/dirb/common.txt -mc 200,301,302,403
# With file extensions
ffuf -u https://<target>/FUZZ -w /usr/share/wordlists/dirb/common.txt \
    -e .php,.asp,.aspx,.jsp,.html,.js,.json,.xml,.txt,.bak,.old,.sql,.zip,.tar.gz
# Filter by response size (exclude default pages)
ffuf -u https://<target>/FUZZ -w wordlist.txt -fs <default_size>
# Recursive scanning (depth 2)
ffuf -u https://<target>/FUZZ -w wordlist.txt -recursion -recursion-depth 2
# Throttled for stealth
```
```bash
# Common sensitive paths
for path in .env .git/config .htaccess robots.txt sitemap.xml \
    wp-config.php web.config server-status .DS_Store \
    backup.sql dump.sql database.sql .svn/entries \
    crossdomain.xml clientaccesspolicy.xml; do
    code=$(curl -s -o /dev/null -w "%{http_code}" "https://<target>/$path")
    echo "$code $path"
done
```
<!-- src: standard/recon/web-recon/discovery/SKILL.md · 4661B -->

## web-recon
**用途**: Web application enumeration hub — directory/file fuzzing, vhost discovery, API enumeration, CMS scanning, WAF detection, auth surface mapping, cookie audit.
**触发词**: web recon, web application enumeration, web app fingerprint
**章节**: Tag-Driven Fast Paths | HTTP Request Deduplication Pattern | Output files
```bash
URL="http://<TARGET>/api/resource/$ID"
if grep -Fxq "$URL" recon/probed.txt 2>/dev/null; then
  echo "SKIP: $URL"
else
  echo "$URL" >> recon/probed.txt
  curl -sS "$URL" -o /tmp/probe.html -w '%{http_code}\n'
  head -10 /tmp/probe.html
fi
```
```
./
├── ffuf_<target>_dirs.json         # Directory fuzzing results
├── ffuf_<target>_vhosts.json       # Virtual host discovery
├── ffuf_<target>_api.json          # API endpoint fuzzing
├── web_sensitive_<target>.txt      # Sensitive file check results
├── js_endpoints_<target>.txt       # Extracted JS endpoints
├── wpscan_<target>.json            # WordPress scan (if applicable)
└── web_recon_<target>_summary.md   # Consolidated web findings
```
<!-- src: standard/recon/web-recon/SKILL.md · 3313B -->

## web-subdomain-takeover
**用途**: Subdomain takeover via dangling DNS/CNAME — GitHub Pages, Heroku, Azure, Fastly, Shopify, Netlify, Surge, Tumblr, Beanstalk, Zendesk, etc.
**触发词**: subdomain takeover, dangling CNAME, dangling DNS, NXDOMAIN provider, can-i-take-over-xyz, subjack, subzy, nuclei takeover, orphaned subdomain
**章节**: 1. Asset surface — enumerate every subdomain | 2. CNAME → provider fingerprints | 3. Detection — body fingerprint | 4. Mass detection | 5. Claim / PoC | 6. Chains — why this is rarely "informational" | 7. Detection signatures (for defenders) | 8. Decision gate | Cross-references
```bash
# Passive (no traffic to target)
subfinder -d <TARGET> -all -silent -o subs.txt
amass enum -passive -d <TARGET> -o subs.amass.txt
assetfinder --subs-only <TARGET> >> subs.txt
findomain -t <TARGET> -q >> subs.txt
curl -s "https://crt.sh/?q=%25.<TARGET>&output=json" | jq -r '.[].name_value' | tr '\n' '\n' | sort -u >> subs.txt
sort -u subs.txt -o subs.txt
# Active resolution + CNAME extraction
dnsx -l subs.txt -cname -resp -silent -o subs.cname.txt
# subs.cname.txt format:  app.<TARGET>  [cname.provider.net]
```
```bash
while read sub; do
  cname=$(dig +short CNAME "$sub" | head -n1)
  [ -z "$cname" ] && continue
  echo "$sub -> $cname"
done < subs.txt | tee cname.map
```
<!-- src: standard/recon/web-recon/subdomain-takeover/SKILL.md · 8864B -->

## web-waf-detection
**用途**: Web Application Firewall fingerprinting — Cloudflare, AWS WAF, Akamai, Imperva, etc.
**触发词**: WAF detection, wafw00f, Cloudflare, AWS WAF, Akamai, Imperva, web shield
**章节**: Tooling | Known WAF Indicators | Multi-Proxy / Smuggling Signal
```bash
# wafw00f
wafw00f https://<target>
# Manual detection via response patterns
curl -s "https://<target>/?id=1' OR '1'='1" -I | grep -iE '(server|x-cdn|cf-ray|x-sucuri|x-aws)'
```
<!-- src: standard/recon/web-recon/waf-detection/SKILL.md · 1482B -->

## wireless-security
**用途**: Wireless network security reconnaissance — WiFi analysis, Bluetooth assessment, RFID/NFC evaluation, signal capture, protocol analysis, encryption testing, rogue device detection.
**触发词**: wireless security, WiFi analysis, Bluetooth assessment, RFID, NFC, signal capture, protocol analysis, encryption testing, rogue device detection, wardriving, packet capture
**章节**: 1. WiFi Network Reconnaissance | Network Discovery | Target Identification | Client Identification | 2. WiFi Encryption Analysis | Encryption Type Detection | Vulnerability Assessment | Key Cracking | 3. Bluetooth Reconnaissance | Device Discovery | Service Discovery | Connection Attempts | 4. BLE (Bluetooth Low Energy) Analysis | BLE Device Discovery
```bash
# Scan for WiFi networks
airodump-ng wlan0
# Scan specific channel
airodump-ng -c 6 --bssid <BSSID> wlan0
# Scan all channels
wash -i wlan0 -C
```
```bash
# Identify target network
airolump-ng wlan0
# Get network information
airodump-ng -c <channel> --bssid <BSSID> -w capture wlan0
```
<!-- src: standard/recon/wireless-security/SKILL.md · 8284B -->