---
name: opnsense-pfsense-vuln-matrix
aliases: ["防火墙面板怎么拿到shell", "防火墙web面板能写文件吗", "面板上有没有能提权的洞", "配置注入在面板上好使吗", "CRLF注入能不能写配置"]
description: "Use when 打 OPNsense/pfSense 防火墙面板：60 条 RCE/提权/配置注入/CRLF/文件写。"
---

# OPNsense / pfSense 漏洞矩阵（60 条，abraxas 2026-10/11 批次）

## 一句话
`github.com/abraxas` 在 OPNsense / pfSense 上产出 **60 个独立漏洞**（opnsense 7 + pfsense CE 53），每条都有 PoC + README（Class / Reach / 精确 commit / 所需权限页）。**这批全是「拿到 WebGUI 某个模块权限后，越出该模块 ACL」的权限残留**，不是预认证洞 —— 定位是**后台提权到 root / 跨模块越权**。

受影响版本：**pfSense CE `2.9.0-DEVELOPMENT` (`9363ac5`)**、**pfSense Plus MIM API toolkit `b4acd7ca`**、**OPNsense 25.x**。

## 一条命令取全量
```bash
for r in $(curl -s "https://api.github.com/users/abraxas/repos?per_page=100" | grep -o '"name": "pfsense-[^"]*"' | cut -d'"' -f4); do
  echo "=== $r"; curl -sL "https://raw.githubusercontent.com/abraxas/$r/main/README.md" | head -40
done
```

## 打点顺序（pfSense 后台已登录）
1. **先看自己是哪个模块的 ACL** → 下表「所需权限页」列直接对上 `page-services-*` / `page-system-*`
2. **RCE 优先走配置注入**（20 条）：写 `config.xml` 的字段在下次服务重启时被拼进 shell / rc 脚本 → 不需要上传文件
3. **权限残留（13 条）**：ACL 禁了 UI 但没禁 handler → 直接 POST `.cgi`/`.php` 端点
4. **文件写（2 条）**：写到 `/usr/local/www/` 或 cron 目录 = 直接落地
5. 每条 README 里 `Lab` 段给了 sink 的 PHP gadget，可直接对着目标版本 diff

## RCE（18 条）

| 仓 | Class | CVSS | 所需权限 / 前置 | 机理 |
|---|---|---|---|---|
| `pfsense-assign-if-add` | RCE | H 8.8 | page-interfaces-assignnetworkports then GET interfaces.php?if=optN | interfaces_assign.php Add stores $_POST['if_add'] without $portlist membership. Submit remaps only ports in $portlist. wireless_regex is /^(ath|...)[0-9]+/ with no $. ath |
| `pfsense-carp-vhid` | RCE | H 8.8 | VIP edit + apply (status/widget is a later trigger) | Virtual IP edit stores CARP VHID from POST with no 1-255 check. Form_Select options are HTML only. CARP apply escapeshellargs the VHID. Stacked IP Alias apply interpolate |
| `pfsense-cp-ha-pfctl` | RCE | H 8.8 | page-services-captiveportal-hasync | captiveportal_load_pfctl runs mwexec("/usr/bin/printf \"{$rules}\" | /sbin/pfctl -a {$anchor}/{$host} -f-") with $host unquoted. backwardsyncip is not is_ipaddr. |
| `pfsense-gw-ipv6-zone` | RCE | H 8.8 | page-system-gateways-editgateway then apply | is_ipaddrv6() strips %zone for Net_IPv6::checkIPv6 and never charset-checks the zone. start_dpinger interpolates {$gateway['monitor']} into mwexec with no escapeshellarg. |
| `pfsense-ipsec-login-banner` | RCE | H 8.8 | page-vpn-ipsec-mobile | IPsec Mobile login banner is stored with a length check only, then dumped unquoted into strongswan.conf as charon.plugins.attr.28672. strongSwan ends an unquoted value on |
| `pfsense-l2tp-radius-mpd` | RCE | H 8.8 | page-vpn-vpnl2tp (sibling page-services-pppoeserver-edit) | vpn.inc interpolates "{$radiussecret}" quoted but unescaped. PPP client uses get_mpd_str(); servers do not. Extra set iface up-script wins. #16128 is client-only. |
| `pfsense-limiter-number` | RCE | H 8.8 | page-firewall-trafficshaper-limiter | Traffic Shaper Limiters emit a hidden number field on edit. Create overwrites that number with dnpipe_find_nextnumber(). Edit does not. validate_input never checks number |
| `pfsense-openvpn-wizard-crlf` | RCE | H 8.8 | page-pfsensewizardsubsystem | OpenVPN wizard copies Default Domain / NetBIOS scope into dns_domain / netbios_scope with no is_domain() check, then openvpn_add_dhcpopts() writes them into a server conf |
| `pfsense-ovpn-connect-eval` | RCE | H 8.8 | OpenVPN server_user / server_tls_user client (RADIUS/LDAP username) | openvpn.connect_async.sh eval "/sbin/pfctl -a '${anchorname}' ..." with anchorname=openvpn/${dev}_${username}_${trusted_port}. Single quotes do not contain the username a |
| `pfsense-ovpn-learn-cn` | RCE | H 8.1 | OpenVPN cert client CN when Unbound Register OpenVPN clients is on | openvpn.learn-address.sh interpolates CN into su -m unbound -c "... local_data ${CN}.${DOMAIN} ..." unquoted. Gated on unbound/regovpnclients. A CN without a shell char s |
| `pfsense-pppoe-cron` | RCE | H 8.8 | page-interfaces-ppps-edit | handle_pppoe_reset uses hidden ptpid without is_numericint. Custom hour/minute validation is AND where it needed OR. configure_cron writes fields raw. Sibling of SA-26_06 |
| `pfsense-pppoe-secret-bang` | RCE | H 8.8 | page-services-pppoeserver-edit | Username charset allows CR/LF. Password ! strip (#10275) ltrims a leading ! off the password only. mpd runs ! as an external password helper as root. Direct POST keeps ne |
| `pfsense-qinq-parent-if` | RCE | H 8.8 | page-interfaces-qinq-edit | QinQ edit stores a parent interface name with no does_interface_exist check. VLAN edit already rejects a parent that is not a live iface. Form_Select does not re-validate |
| `pfsense-sshguard-crlf` | RCE | H 8.8 | page-system-advanced-admin | sshguard_threshold / blocktime / detection_time are not is_numericint. system_sshguard_start writes THRESHOLD=<value> raw. Extra BACKEND= is the executable sshguard runs. |
| `pfsense-timezone-phpini` | RCE | H 8.8 | page-system-generalsetup | system.php writes $_POST['timezone'] with no in_array against system_get_timezone_list(). is_timezone() only rejects a trailing slash. system_timezone_configure writes /v |
| `pfsense-unbound-acl-crlf` | RCE | H 8.8 | page-services-dnsresolver-acls | ACL name/action go into access_lists.conf with no checkconf. Same include: class as sock-queue-timeout, different typed field. |
| `pfsense-unbound-sock-timeout` | RCE | H 8.8 | page-services-dnsresolver-advanced | sock_queue_timeout is stored raw. unbound.inc emits sock-queue-timeout: {$sock_queue_timeout} with no test_unbound_config on this page. CRLF adds include: / logfile: / py |
| `pfsense-wireless-clone` | RCE | H 8.8 | page-interfaces-wireless-edit | interfaces_wireless_edit.php stores $_POST['if'] with no allowlist. interface_wireless_clone interpolates interface_get_wireless_base($wlcfg['if']) into exec("/sbin/ifcon |

## Privilege leftover（11 条）

| 仓 | Class | CVSS | 所需权限 / 前置 | 机理 |
|---|---|---|---|---|
| `pfsense-acb-restore-priv` | Privilege leftover | H 8.8 | page-services-acb | newver downloads, decrypts with the stored ACB password, config_restore. Optional userkey is another device's backup set. Local backup/history pages are warn-root. |
| `pfsense-api-acme-key-dump` | Privilege leftover | H 6.5 | Controller JWT from POST /login. Examples send Bearer. Spec has no securitySchem | GET /services/acme (GetACMEConfig) returns ACMEConfig with no write-only or redacted flag. The 200 schema includes the ACME account private key, every issued leaf private |
| `pfsense-api-enroll-autoadd` | Privilege leftover | H 8.1 | Operator runs the official sample; attacker is on-path to device SSH | example-add-devices.py is the documented way to register the Nexus controller to each pfSense device. It never load_system_host_keys(). It sets paramiko.AutoAddPolicy() t |
| `pfsense-api-enroll-json-ssh` | Privilege leftover | H 8.1 | operator runs the documented sample. Attacker is on-path, or can write summary s | example-add-devices.py is the documented way to register the Nexus controller on each pfSense Plus device over SSH. It json.dumpss GET /mim/controller/identity, replaces  |
| `pfsense-api-example-ssl-verify` | Privilege leftover | M 6.8 | operator copies and runs a sample against the controller; no extra controller ro | Generated Client / AuthenticatedClient default verify_ssl=True and pass that into httpx. Docs already call verify_ssl=False a security risk and show a PEM bundle path fir |
| `pfsense-api-export-key-get` | Privilege leftover | H 8.1 | Documented Nexus JWT (POST /login, Bearer). Lab is the public OpenAPI plus gener | GET /system/certauth/{refid}/export-key is documented as "Download the CA certificate signing key". GET /system/certificates/{refid}/export-key is "Download the certifica |
| `pfsense-api-unix-sock-noauth` | Privilege leftover | H 7.8 | none on the official unix-socket enroll curls | github.com/Netgate/pfsense-api is the public OpenAPI plus generated Python for pfSense Plus Nexus Multi-instance Management. It is not the CE REST package. The official e |
| `pfsense-config-readonly-restore` | Privilege leftover | H 7.1 | a page that can call config_install / config_restore while Deny Config Write is  | write_config honors user-config-readonly. config_install and config_restore replace config.xml without that check. |
| `pfsense-ldap-name-collision` | Privilege leftover | H 8.8 | remote WebGUI login when authmode != Local; passwordmg is not warn-root | getUserEntry($name) returns the local row on name match. isAdminUID() then sees uid 0 and isAllowedPage allows every page. passwordmg treats the session as local and writ |
| `pfsense-uploadconfig` | Privilege leftover | H 8.8 | page-hidden-uploadconfiguration | uploadconfig.php POST config= calls config_install() then system_reboot(). IDENT has no warn-root. diag_backup.php is warn-root for the same class. |
| `pfsense-wizard-uid0` | Privilege leftover | H 8.8 | page-pfsensewizardsubsystem | wizard.php?xml=setup_wizard.xml step 7 getUserEntryByUID(0) plus local_user_set_password(). Privilege MATCH wizard.php* has no warn-root. xml= is realpath-prefixed under  |

## Config injection（6 条）

| 仓 | Class | CVSS | 所需权限 / 前置 | 机理 |
|---|---|---|---|---|
| `pfsense-bsnmpd-conf` | Config injection | M 5.4 | page-services-snmp | services_snmpd_configure interpolates location := "{$snmpdcfg['syslocation']}". GUI still only rejects #. Extra read := community line. No include/exec without a planted  |
| `pfsense-cp-maxprocperip` | Config injection | H 7.1 | plant with page-services-captiveportal; then unauth on the portal listener | Integer check is on unused POST maxproc. maxprocperip is stored raw and emitted as limit_conn addr $maxprocperip; inside server{}. Extra location/alias is accepted. |
| `pfsense-dhcpd-conf` | Config injection | M 5.4 | page-services-dhcpserver-editstaticmapping | services_dhcpdv4_configure interpolates filename "{$sm['filename']}"; with no addslashes. GUI stores $_POST['filename'] with no quote/newline gate. Kea JSON is SA-26_20 s |
| `pfsense-igmp-type` | Config injection | M 5.4 | page-services-igmpproxy-edit | services_igmpproxy_edit.php stores POST type with no enum check. configure interpolates phyint {$realif} {$igmpcf['type']} ... into igmpproxy.conf. |
| `pfsense-limiter-aqm` | Config injection | M 5.4 | page-firewall-trafficshaper-limiter | FormatParameters / vsprintf of AQM params into /tmp/rules.limiter, then mwexec("/sbin/dnctl {$g['tmp_path']}/rules.limiter"). Apply argv is the file path. Hidden-number d |
| `pfsense-ntp-gps-fudge` | Config injection | M 5.4 | page-services-ntpd-gps / page-services-ntpd-pps | system.inc concatenates GPS/PPS fudge/refid/stratum into ntpd.conf. mwexec is ntpd -c of that path. |

## XSS（7 条）

| 仓 | Class | CVSS | 所需权限 / 前置 | 机理 |
|---|---|---|---|---|
| `pfsense-auth-username-xss` | XSS | M 5.4 | LDAP/RADIUS WebGUI session | head.inc logout title interpolates $_SESSION['Username'] raw. passwordmg Form_StaticText is also raw. Local charset rejects the trigger; LDAP names skip it. |
| `pfsense-cp-filename-xss` | XSS | M 6.1 | plant with page-services-captiveportal-filemanager; victim is an unauth portal c | Filename interpolates into <img src> / CSS url(...) on default login HTML with no encode. Portal origin is not the GUI origin. SA-26_05 is the GUI widget. |
| `pfsense-crash-reporter-xss` | XSS | M 5.4 | page-diagnostics-crash-reporter | /tmp/PHP_errors.log goes through htmlspecialchars. /var/crash/* is file_get_contents into <textarea><?=$crash_reports?></textarea> with no encode. |
| `pfsense-logs-filter-xss` | XSS | M 5.4 | page-diagnostics-logs-firewall | status_logs_filter.php POST resolve= json_encode with no JSON_HEX_TAG and default Content-Type text/html. |
| `pfsense-rss-body-xss` | XSS | M 5.4 | page-all / dashboard widgets | 26_04 encodes the title. Body is strip_tags only. Permalink is raw href. |
| `pfsense-rules-if-xss` | XSS | M 5.4 | page-firewall-rules | firewall_rules.php GET if= interpolates into value="<?=$if?>" and iface = "<?=strtolower($if)?>" when requirefirewallinterface is on. Unknown if is replaced with lan when |
| `pfsense-separator-color-xss` | XSS | M 5.4 | page-firewall-rules or page-firewall-nat-portforward order-store | display_separator() concatenates $separator['color'] into class="..." with no encode. order-store copies POST separator with no color whitelist. Text is htmlspecialchars. |

## File read / write（5 条）

| 仓 | Class | CVSS | 所需权限 / 前置 | 机理 |
|---|---|---|---|---|
| `pfsense-api-snort-file-join` | File read | H 6.5 | Examples send a controller JWT after POST /login. OpenAPI has no securitySchemes | GET /services/snort/rules/{name}/{file} takes two path parameters, both type: string, no pattern. Description: inspect a file in the ruleset. SnortRuleFileContents.filena |
| `pfsense-cp-filemanager-write` | File write | H 8.8 | page-services-captiveportal-filemanager | Upload name is not basename(). A name that already contains captiveportal- skips the prefix. file_put_contents("{$g['captiveportal_element_path']}/{$data['name']}") with  |
| `pfsense-dyndns-cache-path` | File write | M 5.4 | page-services-dynamicdnsclient | Custom host skips is_domain(). updatedns builds the cache path as /conf/dyndns_{if}{type} plus escapeshellarg($FQDN) plus {id}.cache. Quotes are filename bytes; / still s |
| `pfsense-dyndns-file` | File read | M 6.5 | page-services-dynamicdnsclient and/or page-services-checkipedit | Custom updateurl has no is_URL(). Check IP uses is_URL() with $httponly default false. Neither curl sets CURLOPT_PROTOCOLS. Result Match miss logs the body. HTTP(S) to an |
| `pfsense-rss-file-redirect` | File read | M 6.5 | page-dashboard-all / widgets MATCH | is_URL() is not HTTP-only. SimplePie fix_protocol() rewrites direct file:// to http. Recursive 3xx Location: file:/// does not call fix_protocol() and file_get_contents t |

## SQLi（1 条）

| 仓 | Class | CVSS | 所需权限 / 前置 | 机理 |
|---|---|---|---|---|
| `pfsense-voucher-expire-sqli` | SQLi | M 6.5 | page-status-captiveportal-expire / page-services-captiveportal-vouchers | voucher.inc captiveportal_read_db("WHERE username = '{$voucher}'") then first-row sessionid into captiveportal_remove_entries. Unauth login INSERT uses SQLite3::escapeStr |

## CSRF（1 条）

| 仓 | Class | CVSS | 所需权限 / 前置 | 机理 |
|---|---|---|---|---|
| `pfsense-wol-get-all` | CSRF | M 4.3 | page-services-wakeonlan (session; GET mutator) | services_wol.php still has $_REQUEST['wakeall'] and href="services_wol.php?wakeall=true" without usepost. #16961 is notes-only on this public tree. |

## IDOR（2 条）

| 仓 | Class | CVSS | 所需权限 / 前置 | 机理 |
|---|---|---|---|---|
| `pfsense-api-acb-userkey` | IDOR | H 7.5 | Spec: none (securitySchemes absent). userkey is the query secret. Plus JWT/RBAC  | GET /services/acb and GET /services/acb/bkp take userkey as an unconstrained query parameter. The generated Python client puts that key on the query string. The YAML has  |
| `pfsense-api-fleet-jwt` | IDOR | H 8.1 | controller JWT from POST /login. Guessing device_id is not required if GET /mim/ | One POST /login Bearer is reused for every enrolled device_id. Official examples copy that token onto /api/device/pfsense/{device_id}/api for every id from GET /mim/devic |

## Other（2 条）

| 仓 | Class | CVSS | 所需权限 / 前置 | 机理 |
|---|---|---|---|---|
| `pfsense-https-host-redirect` | Open redirect | M 4.7 | unauth client that can hit the WebGUI HTTP listener | system.inc emits a port-80 server{} with return 301 https://$http_host$redirectport$request_uri; and no server_name. nginx returns 301 before php-fpm, so auth.inc DNS-reb |
| `pfsense-vlan-parent-ioctl` | ioctl leftover | M 4.3 | page-interfaces-vlan-edit | interfaces_vlan_edit.php builds $portlist for Form_Select only. Save checks does_interface_exist($_POST['if']) and calls interface_vlan_configure. No $portlist membership |

## OPNsense 7 条（同批，独立产品）

| 仓 | 类型 | 要点 |
|---|---|---|
| `opnsense-captive-lastseen-roam` | Network-access bypass | captive portal lastseen 漫游 |
| `opnsense-firmware-mirror-sed` | Privilege leftover | 自定义固件镜像 sed 跳过 pkg 指纹校验 |
| `opnsense-lockout-factory-ip` | Privilege leftover | factory 锁定 IP 绕过 |
| `opnsense-ntp-gps-fudge` | Config line injection | NTP GPS fudge 行注入 |
| `opnsense-tunables-loader` | Config line injection | tunables loader 行注入 |
| `opnsense-uidfield-system-uid0` | Privilege leftover | UidField 直填 uid 0 |
| `opnsense-wlan-wpa-line` | Config line injection | WLAN WPA identity 行注入 |

## 判定与坑

- **这批不是预认证**：全部要 WebGUI 会话 + 对应模块 ACL。所以前置是口令/会话，不是绕登录。
- **版本钉死**：`2.9.0-DEVELOPMENT` 是 master 快照，正式版 2.8.x 未必有这些 sink —— 打之前 `curl -sk https://TARGET/ | grep -o "pfSense[^<]*"` 对版本。
- **Plus 与 CE 分叉**：`pfsense-api-*` 8 条打的是 Netgate 官方的 **MIM API toolkit**（`pfapi_openapi.yml`）与其示例脚本，不是 CE 本体。
- **配置注入类（Config injection）的共同形态**：一个字符串字段被写进 `config.xml`，随后被 `rc` 脚本 `eval` 或直接拼进 `sh -c` → 要等对应服务重启（`filter_configure()` / `services_*_configure()`）才触发。
- **XSS 7 条多为存储型**：入口在日志/规则/RSS/告警，看日志的管理员就是受害者 → 配合 CSRF 打管理面。

## 怎么用
1. **先定版本**：失败最常见的原因就是版本不对（这批绑 commit）。
2. **取原文**：`curl -sL https://raw.githubusercontent.com/abraxas/<仓名>/main/README.md`
3. **按可达性分流**：Remote 先打；API 类要 JWT；`Local` 留到有 shell 后。
4. **一条一条验**：同产品平行洞，前置条件各不相同，别把一个的结论套到另一个上。

## 相关卡
`pfsense-virtualbox-leftovers`（同批 write-up 提炼）、`hypervisor-appliance-pentest`、`selfhosted-panel-takeover`、`abraxas-labs-cve-corpus`（全库索引）
