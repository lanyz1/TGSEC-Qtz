---
name: fleet-node-access-gate
aliases: ["新加的节点同步连不上", "节点进不来集群", "新机器同步一直转圈", "远程节点ssh打不通"]
description: Use when a new fleet node is not reachable for sync.
---

# Fleet node access gate

Use before any skill-library or plugin sync to a **newly named** host: "this box also has to match", a new worker IP, or a replacement node.

The gate is binary: **no successful login, no parity work.** Liveness probes, a web port, and a VPN banner do not authorize a sync.

## 0. Hard gate

```bash
set -a; . /root/.deploy_env; set +a
sshpass -p "$FLEET_PASS" ssh -o ConnectTimeout=8 \
  -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
  root@"$H" 'hostname; id -u'
```

Pass = a real shell result (`hostname`, `id -u`). Timeout, a 72-byte image, or an HTTP JSON ACK is not a pass.

If the gate fails:

- do not run `skill_find`, diff, tar, `arsenal_build.py`, or any write on the target;
- do not report "synced" or "consistent";
- collect the evidence in sections 1-3 and return one access request.

## 1. Reachability from several sources

```bash
ping -c 2 -W 2 "$H"
nmap -Pn -n -p- --min-rate 3000 --max-retries 0 \
  --host-timeout 120s -oG - "$H" | grep -E 'Status:|Ports:'
```

Repeat the SSH port test from at least two other fleet exits. Results:

| Result | Meaning |
|---|---|
| `open` | service listening |
| `closed` (RST) | host alive, no listener on that port |
| `filtered` | packet dropped by policy / source-IP allowlist |
| timeout from every exit | policy block or host-side DROP; not proof the host is down |

`filtered` is never "service stopped". Multiple independent source IPs all timing out points to an allowlist or a management plane that is not exposed to this network.

## 2. IPv6 link-local as a second-path check

When IPv4 is filtered but the host is on the same L2 segment, derive its EUI-64 link-local address from the MAC seen in `ip neigh` / nmap:

```text
MAC 24:bc:16:00:00:34
  -> flip U/L bit of first octet: 24 ^ 02 = 26
  -> insert fffe in the middle: 26bc:16ff:fe00:0034
  -> fe80::26bc:16ff:fe00:34
```

```bash
ip neigh show "$H"
ping6 -c 2 "fe80::26bc:16ff:fe00:34%$IFACE"
nmap -6 -Pn -n -p22,2222,8080 "fe80::26bc:16ff:fe00:34%$IFACE"
```

Ping success proves L2 reachability, not access. If IPv6 TCP is also `filtered`, the policy block applies to both stacks.

## 3. Classify decoy surfaces before calling it an entry

### Fixed-pixel HTTP

```bash
curl -sS -i --max-time 8 "http://$H:8080/" | head -20
curl -sS -i --max-time 8 -X POST -d '{}' "http://$H:8080/" | head -20
```

Signature: `BaseHTTP/0.6 Python/...`, GET any path returns a fixed malformed 72-byte PNG, POST any path returns `{"ok":true}`. This is a health/collection probe, not a management UI. Treat the port as **not an entry** unless a real login page or documented API answers.

### IKE / L2TP banners

```bash
nmap -Pn -sU -p500,1701 -sV --version-light "$H"
```

A UDP response only proves the daemon exists. If IKE returns `NO_PROPOSAL_CHOSEN` for standard suites and L2TP SCCRQ returns `No Authorization`, there is no usable access path without operator-supplied PSK/username. Do not build a VPN client as a first move and do not treat an open VPN port as authorized access.

## 4. Report only actionable access requests

```text
Host: <ip>
State: host online; management login not established; sync not started.
Evidence: full TCP scan = <ports>; SSH <ports> filtered from <N> exits;
          IPv6 link-local ping=<yes/no>, SSH=<filtered/open>;
          8080=<signature>; UDP 500/1701=<signature>.
Need: allow <port> from <this source IP>, or provide panel/VNC/jump host.
```

Do not offer a menu of attack paths. One concrete request: open the management port to the named source IP, or provide a console.

## 5. Adding the allow: UFW rule order is the trap

Once the operator names the source IP, grant only the management port, then prove the rule is before any blanket deny.

```bash
TS=$(date +%Y%m%d-%H%M%S)
mkdir -p /root/backups/ufw-$TS
cp -a /etc/ufw /root/backups/ufw-$TS/
ufw status numbered > /root/backups/ufw-$TS/status.before.txt
```

`ufw allow from <SRC> to any port 22 proto tcp` appends at the **bottom** of the user chain. If `22/tcp DENY IN Anywhere` already exists, the new allow sits below the deny and has no effect. Find the deny's number and insert above it:

```bash
ufw insert <DENY_NUMBER> allow from <SRC> to any port 22 proto tcp comment 'fleet-ssh-<tag>'
```

Verify both views, because `ufw status numbered` is the policy view and `iptables` is the packet path:

```bash
ufw status numbered | sed -n '1,25p'
iptables -S ufw-user-input | nl -ba | grep -E '<SRC>|--dport 22'
```

Pass: the `ACCEPT` line for `<SRC>` is above the `--dport 22 ... DROP` line in **both** outputs. If a wrong rule was appended after the deny, delete it by its current number (`ufw --force delete <N>`) and re-insert; deleting shifts all later numbers, so re-read the numbered list.

Do not add a rule to a host whose UFW is **inactive**; it will not be enforced. Do not add a redundant rule where the policy is already `22/tcp LIMIT IN Anywhere` (or UFW inactive) — there is no host-side gate to open. A host with an explicit source allowlist plus a blanket deny is the only host that needs the insert.

## Pitfalls

- ICMP up + 8080 up + VPN banner != login. Do not start parity.
- `ufw allow` after a blanket `DENY` is a silent no-op; always check order.
- Passing `ufw status` alone is not proof; verify `iptables -S ufw-user-input`.
- A source-IP rule cannot fix a source host whose own SSH port is closed; test source reachability separately.
- If the source still times out after the host allow, check the provider/cloud firewall — host UFW is only one layer.
- A 72-byte PNG returned for every path is a decoy/health probe, not a web app.
- `filtered` from one exit can be an allowlist; test a second exit before writing "down".
- Do not leave temporary VPN client config or credentials on the local host; restore the files you backed up.
- Do not put the fleet password into a script, report, or skill file.

Session evidence: `references/access-gate-evidence-2026-11-26.md`.

UFW allow-order detail: `references/ufw-allow-order-trap.md`.
