---
name: windows-docker-compose-deployment
aliases: ["compose起不来怎么查", "docker在win上跑不动", "WSL2又挂了怎么办", "镜像一直拉不下来"]
description: >-
  测绘引擎·Deploy multi-container Docker Compose applications on Windows. Covers WSL2
  diagnosis and repair, Docker Desktop lifecycle management, .env configuration, image
  pull troubleshooting, and service health verification. --- # Windows Docker Compose
  Deployment Deploying multi-service Docker Compose stacks (pentAGI, similar tools) on
  Windows has a distinct failure profile vs Linux/macOS. The Docker Desktop + WSL2 backend
  introduces dependencies on Windows features, BIOS sett…
owned: true
tier: general
pack: survey-skill
---

# windows-docker-compose-deployment（测绘引擎）

本卡已收编为测绘引擎通用技能。打站 / 假支付 / Actuator / 芋道代付仍走专卡。

全文与脚本目录：`docs/learning/skill-store/skills/windows-docker-compose-deployment/`

溯源（仅标记）：`hermes/software-development`

---

# Windows Docker Compose Deployment

Deploying multi-service Docker Compose stacks (pentAGI, similar tools) on Windows
has a distinct failure profile vs Linux/macOS. The Docker Desktop + WSL2 backend
introduces dependencies on Windows features, BIOS settings, and first-boot
initialization that must be checked before the standard `docker compose up -d`
flow works.

## Prerequisite Checks (in order)

### 1. WSL2 Status

```bash
wsl -l -v
```

Expected: one or more distros listed, `Default Version: 2`.

**If "Windows Subsystem for Linux has no installed distributions":**
```bash
# Install Ubuntu 24.04 LTS
wsl --install -d Ubuntu-24.04
```
This may return "The requested operation is successful. Changes will not be effective until the system is rebooted." — if so, **reboot is required**.

**If "WSL is not installed" persists even though the feature shows enabled:**
Check Windows Optional Features:
```powershell
Get-WindowsOptionalFeature -Online -FeatureName Microsoft-Windows-Subsystem-Linux
Get-WindowsOptionalFeature -Online -FeatureName VirtualMachinePlatform
```
Both must be `State: Enabled`. If not, enable via:
```powershell
dism.exe /online /enable-feature /featurename:Microsoft-Windows-Subsystem-Linux /all /norestart
dism.exe /online /enable-feature /featurename:VirtualMachinePlatform /all /norestart
```
Then reboot.

### 2. Hardware Virtualization

```powershell
Get-CimInstance -ClassName Win32_Processor | Select-Object VirtualizationFirmwareEnabled
```
If `False`, the user must enable virtualization (Intel VT-x / AMD SVM) in BIOS/UEFI.
This cannot be fixed from software.

### 3. Docker Desktop

**Check if running:**
```bash
docker info 2>&1 | grep "Server Version"
```

**If Server Version not shown (only Client info):**
Start Docker Desktop in background:
```bash
"/c/Program Files/Docker/Docker/Docker Desktop.exe"
```
Wait 30-60 seconds for first boot.

**On first boot after WSL install, Docker Desktop may take longer** as it initializes
the WSL2 backend for the first time. Wait up to 2 minutes.

Verify with:
```bash
docker info 2>&1 | grep -E "Server Version|Containers|Running"
docker ps
```

### 4. Verify docker compose

```bash
docker compose version
```
Expected: v2.x+ (included with Docker Desktop on Windows under
`C:\Program Files\Docker\cli-plugins\docker-compose.exe`).

## Deployment Flow

### 1. Clone repo

```bash
cd ~/Desktop
git clone <repo-url> <dir-name>
```

### 2. Configure .env

Copy from template and fill in at minimum:
- Database credentials (defaults usually work for local dev)
- At least one LLM provider API key
- Security salts (generate random strings — never ship defaults)

Key .env sections:
```bash
# Required
<PROVIDER>_API_KEY=sk-...
PENTAGI_POSTGRES_PASSWORD=postgres
COOKIE_SIGNING_SALT=<random-32-chars>

# Optional but recommended
DUCKDUCKGO_ENABLED=true
```

### 3. Download images and start

```bash
cd <project-dir>
docker compose up -d
```

**First run behavior:**
- Pulls all required images (may be 1-2 GB total across all services)
- Progress shown as `Downloading` lines with MB sizes, then `Extracting`, then `Pull complete`
- After images are ready: network/volume creation, container create, container start
- May appear stuck on `Extracting` for large layers — this is normal

### 4. Verify all services

```bash
docker compose ps
docker compose logs --tail=20 <service-name>  # e.g. pentagi, pgvector
```

Key signals per service:
- **Database**: `Started`, then `Healthy` (health check passes)
- **Application server**: `"API server listening on 0.0.0.0:8443"` or similar
- **Database migrations**: `"successfully migrated database to version X"`

### 5. Web UI access

The application should be reachable at the configured `PUBLIC_URL` (default:
`https://localhost:8443`). Verify with curl:

```bash
curl -sk https://localhost:8443 | head -5
```

Should return HTML with the web app's `<title>` tag.

## Common Pitfalls

| Symptom | Likely Cause | Fix |
|---------|-------------|-----|
| `docker info` only shows Client, no Server | Docker Desktop not running | Start Docker Desktop UI |
| `wsl --install` says "operation successful" but no distro listed | Need reboot | Reboot Windows |
| Docker compose hangs at `Extracting` | Large layer decompression, first boot HDD pressure | Wait — can take 5+ minutes |
| `context deadline exceeded` in docker | Docker daemon not ready yet | Wait and retry |
| Container exits immediately | Bad .env config or missing required env vars | Check `docker compose logs <svc>` |
| Docker compose commands hang/lock | Background compose process holds the lock | Kill background compose, wait for lock release |
| "Port already allocated" | Previous container run left port bound | `docker compose down` then `up -d` |

## Docker Hub Accessibility Issues (China / GFW)

Docker Hub may be blocked or severely throttled from China. Symptoms include:
- `docker pull` stuck on `Pulling fs layer` indefinitely (no download progress)
- `unexpected EOF` after partial download
- All registry mirrors timeout

### Detection

```bash
# Check if Docker Hub is reachable
curl -s --connect-timeout 10 https://registry-1.docker.io/v2/
# Expected: {"errors":[{"code":"UNAUTHORIZED"...}]} (auth required = reachable)
# Timeout or connection refused = blocked

# Test with a tiny image
docker pull alpine:latest
# If alpine fails, ALL Docker Hub pulls are blocked
```

### Fixes (try in order)

#### 1. Registry Mirrors

Configure in `C:\ProgramData\Docker\config\daemon.json`:

```json
{
  "registry-mirrors": [
    "https://docker.1ms.run",
    "https://docker.xuanyuan.me",
    "https://hub.rat.dev",
    "https://docker.m.daocloud.io",
    "https://dockerhub.timeweb.cloud"
  ]
}
```

Then **restart Docker Desktop** (dockerd restart alone is insufficient on Windows).

#### 2. System Proxy for Docker Daemon

If a local proxy/VPN is running (common ports: 10808 for SOCKS5, 7890 for Clash):

```bash
# Detect proxy
powershell -Command "Get-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings' -Name ProxyServer" 2>/dev/null

# Test proxy
curl -sx http://127.0.0.1:10808 --connect-timeout 10 https://www.google.com -o /dev/null -w "%{http_code}"
# 200 = proxy works
```

Configure Docker daemon proxy in `C:\ProgramData\Docker\config\daemon.json`:

```json
{
  "proxies": {
    "default": {
      "httpProxy": "http://127.0.0.1:10808",
      "httpsProxy": "http://127.0.0.1:10808",
      "noProxy": "localhost,127.0.0.1"
    }
  }
}
```

After writing config, fully restart Docker Desktop:
```bash
taskkill /F /IM "Docker Desktop.exe"
taskkill /F /IM dockerd.exe
"C:\Program Files\Docker\Docker\Docker Desktop.exe"
# Wait 30-60s
```

**Important**: `~/.docker/config.json` proxies apply to the CLI only. The daemon reads from `C:\ProgramData\Docker\config\daemon.json` or env vars. Docker Desktop also has its own internal proxy chain (`http.docker.internal:3128 → hubproxy.docker.internal:5555`) which may not forward to external registries.

#### 3. Pass Proxy to Application Containers

For containerized apps that need proxy for outbound requests, add to `docker-compose.yml`:

```yaml
environment:
  - HTTP_PROXY=${HTTP_PROXY:-}
  - HTTPS_PROXY=${HTTPS_PROXY:-}
  - NO_PROXY=${NO_PROXY:-}
```

Set in `.env`:
```bash
HTTP_PROXY=http://127.0.0.1:10808
HTTPS_PROXY=http://127.0.0.1:10808
NO_PROXY=localhost,127.0.0.1,api.deepseek.com,.deepseek.com
```

**⚠️ Always add LLM provider domains to NO_PROXY** — otherwise LLM API calls route through the proxy and fail.

#### 4. Alternative Image (Tag Workaround)

If the exact image cannot be pulled, use an equivalent image and re-tag:

```bash
docker pull kalilinux/kali-rolling:latest
docker tag kalilinux/kali-rolling:latest vxcontrol/kali-linux:latest
```

This satisfies the application's image-name check while using a different source.

### Notes

- `docker compose restart` does **not** reload .env or daemon config. Use `--force-recreate`.
- `docker pull` stuck on `Pulling fs layer` for 30+ seconds = registry unreachable. Kill and retry with proxy/mirror.
- Some mirrors return `unknown: ...` for images not in their cache — try multiple mirrors.

## Monitoring

```bash
# Resource usage
docker stats --no-stream

# Live logs for a specific service
docker compose logs -f <service-name>
```
