# Access-gate evidence — 2026-11-26

Sanitized case: a newly named node (`203.0.113.87`, same /24 as the operator host) had a known fleet password but no verified management access.

## Observations

| Probe | Result | Interpretation |
|---|---|---|
| ICMP / ARP | replies; MAC visible | host online at L2 |
| Full TCP scan (`-p-`) | only `8080/tcp` | no SSH/management port exposed on IPv4 |
| SSH 22/2222/22022 from local + 3 fleet exits | all `filtered` | policy DROP / source allowlist |
| IPv6 link-local EUI-64 | ping works; TCP 22 `filtered` | L2 reachable; policy blocks both stacks |
| 8080 GET any path | `200`, fixed 72-byte malformed PNG | decoy / health probe |
| 8080 POST any path | `200`, `{"ok":true}` | input discarded; no login/API |
| UDP 500 IKE | `NO_PROPOSAL_CHOSEN` | IKE daemon present; no matching proposal |
| UDP 1701 L2TP SCCRQ | `No Authorization` | no usable L2TP path without operator data |

A password supplied for SSH produced TCP timeout, with no authentication prompt. That is a reachability result, not a password result.

## Decision

No successful SSH login means the node stays out of the parity queue. No tar, no skill copy, no `arsenal_build.py`, no "consistent" claim.

## Operator handoff

One request: allow the management port to the named source IP, or provide a panel/VNC/jump host. Do not list unrelated attack options as a menu.

## Cleanup

Temporary local VPN client config was restored to its backups and the temporary listener stopped. No credential was written into the case notes.
