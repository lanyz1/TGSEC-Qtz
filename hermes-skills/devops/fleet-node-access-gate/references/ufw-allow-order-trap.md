# UFW allow-order trap (fleet SSH allowlist)

## Symptom

A source IP was added with plain `ufw allow from <SRC> to any port 22 proto tcp`, but the rule sat **after** an existing blanket `22/tcp DENY IN Anywhere`. The source stayed blocked even though `ufw status` showed the allow.

## Observed failure shape

`ufw status numbered` after the naive add:

```text
[5] 22/tcp ALLOW IN <EXISTING_SOURCE> # fleet-ssh-<existing>
[6] 22/tcp DENY IN Anywhere
...
[16] 22/tcp ALLOW IN <SRC> # fleet-ssh-<tag>
```

The allow is numbered after the deny. `iptables -S ufw-user-input` shows the same order:

```text
-A ufw-user-input -p tcp -m tcp --dport 22 -j DROP
-A ufw-user-input -s <SRC>/32 -p tcp -m tcp --dport 22 -j ACCEPT
```

A packet from `<SRC>` matches `DROP` first. The rule is present but useless.

## Fix

1. Record and back up:

```bash
TS=$(date +%Y%m%d-%H%M%S)
mkdir -p /root/backups/ufw-$TS
cp -a /etc/ufw /root/backups/ufw-$TS/
ufw status numbered > /root/backups/ufw-$TS/status.before.txt
```

2. Remove the misplaced rule by its current number, then insert above the deny. Deleting shifts later numbers, so re-read the list before choosing the insert position.

```bash
ufw --force delete <CURRENT_RULE_NUMBER>
ufw insert <DENY_NUMBER> allow from <SRC> to any port 22 proto tcp comment 'fleet-ssh-<tag>'
```

3. Verify both the policy and packet-path views:

```bash
ufw status numbered | sed -n '1,25p'
iptables -S ufw-user-input | nl -ba | grep -E '<SRC>|--dport 22'
```

Correct result:

```text
[6] 22/tcp ALLOW IN <SRC> # fleet-ssh-<tag>
[7] 22/tcp DENY IN Anywhere
```

and in `iptables`, the `ACCEPT` line for `<SRC>` is above the `--dport 22 ... DROP` line.

## Scope checks

- UFW `inactive` on a host: adding an allow does not enforce anything; leave it alone.
- `22/tcp LIMIT IN Anywhere` already allows the source (with rate limiting); no explicit allow is needed unless the operator wants to exempt that source from the limit.
- A source-IP allow cannot fix a **source** host whose own SSH port is closed. Test the source independently.
- Host UFW is one layer. If the source still times out after the rule order is fixed, check the provider/cloud firewall and any upstream security group.
