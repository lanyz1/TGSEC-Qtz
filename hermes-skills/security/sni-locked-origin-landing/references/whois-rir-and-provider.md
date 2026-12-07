# WHOIS RIR swap + provider portal (after origin lands)

Use when the origin IP is a rented VPS and the user wants **host root**, not another member-API pass.

## WHOIS

- `whois.apnic.net` on `191.0.0.0/8` (and other IANA stubs) returns `IANA-NETBLOCK-*`. That is **not** the operator. Retry ARIN / RIPE / LACNIC until `netname` is a real org.
- Trust `netname` + customer reassignment over PTR. `Host-By.DMIT.com` plus ARIN `OL-DMIT-4` / `DMIT-CUSTOMER-HK` = DMIT Hong Kong customer box.
- Shared `/20` customer ranges are mixed housing. Neighbor `:3306` is out of scope unless health JSON / SPA headers match. See `cloud-subnet-sibling-recon`.

## After `-p-` is only 22/80/443 and SSH is pubkey-only

Stop grinding the tenant API. Provider customer portal is the remaining **host** path:

| Provider | Portal | Reset-root? |
|---|---|---|
| DMIT | `www.dmit.io/clientarea.php` (WHMCS, often CF 403 from datacenter IPs); `dmit.myportallogin.com` (ConnectWise SSO). `user.dmit.io` / `panel.dmit.io` have **no DNS**. | Docs: customer control panel can reset VPS root. Missing piece is the **operator's DMIT registration mailbox**, not another nmap of the box. |
| JTTI / Laravel `user.<brand>` | `vps-provider-panel-pentest` | `showPwd` after mailbox control |

Do not spray the provider panel. Fingerprint, then stop until the mailbox exists.

## nginx version vs Rift

HTTPS often strips `Server` to `nginx`. Read the version from **`:80` HTTP**. `nginx/1.28.x` sits in CVE-2026-42945 window `0.6.27`–`1.30.0`. `nginx_rift_probe.py` has **no** `detect` subcommand; flags are `--url --scope --case --insecure`. Its `affected_hint` uses `< 1.27` and **disagrees** with the window — ignore a false `affected_hint` on 1.28. Long query / `/$1` 200 is SPA fallback, not L2. No `nginx.conf` = no L3 DoS.
