# Decepticon 战术层 · shared-stealth-infra（1 张）

> 蒸馏自 BitterSecurity/Decepticon `skills/` 目录。每节保留触发条件、章节骨架与首条可执行命令。


## stealth-infra
**用途**: Anti-bot evasion, proxy rotation, credential retrieval from password managers, and stealth HTTP tooling for covert web operations.
**触发词**: stealth, anti-bot, captcha, Cloudflare bypass, WAF evasion, proxy rotation, cookie injection, password manager, keyring, 1Password, GNOME Keyring, OPSEC quiet, anti-detection, TLS fingerprint, browser impersonation
**章节**: Available Libraries (Pre-Installed) | 1. Scrapling — Primary Anti-Bot Bypass | With proxy rotation: | Session persistence (cookies survive across requests): | 2. curl_cffi — TLS Fingerprint Impersonation | With proxy: | Available impersonation profiles: | 3. Proxy Infrastructure | Proxychains (route any CLI tool through proxy) | Free proxy rotation (Proxifly) | Custom proxy chain (edit /etc/proxychains4.conf) | 4. Credential Retrieval from Password Managers | Python keyring (generic — works with GNOME Keyring, macOS Keychain, KWallet) | Store credentials for the engagement:
```python
# Stealthy fetch — bypasses Cloudflare Turnstile and most anti-bot
timeout 60 python3 -u -c '
from scrapling.fetchers import StealthyFetcher
page = StealthyFetcher.fetch(
    "https://<TARGET>",
    headless=True,
    network_idle=True,
    disable_resources=True,  # skip images/fonts for speed
)
print(f"Status: {page.status}")
```
```python
timeout 60 python3 -u -c '
from scrapling.fetchers import StealthyFetcher
page = StealthyFetcher.fetch(
    "https://<TARGET>",
    headless=True,
    network_idle=True,
    proxy={"server": "socks5://127.0.0.1:9050"},  # Tor
)
print(page.status, page.css("title::text").get())
'
```
<!-- src: shared/stealth-infra/SKILL.md · 10202B -->