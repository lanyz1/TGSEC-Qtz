---
name: adversary-file-dump-mining
aliases: ["拿到对手文件服务器备份", "对面备份包怎么挖", "文件服务器打包下来看啥", "备份包里翻密码"]
description: Use when mining a dumped adversary file server. 口语：拿到对手一台文件服务器的打包备份
version: 1.0.0
---

# Adversary file dump mining

Trigger: you hold a directory listing or bulk dump from an adversary's file
server, C2 panel, payload host, or operator VPS, and need the credentials, relay
topology, tool inventory, and target list out of it.

A dumped operator directory is the highest-yield artifact you will ever get from
infrastructure. It contains the flat-network map, working credentials for hosts
you have not reached, and the operator's own notes on what they were doing. Read
it as structured data, not as a pile of files.

## What the dump looks like

One flat directory (or a shallow two-level tree), hundreds to a few thousand
files, no naming convention. Expect this mix:

| Shape | What it is |
|---|---|
| `.ps1` with `$ErrorActionPreference` at the top | operator script — the intent |
| `.cmd` / `.bat` one-liners | operator convenience wrappers |
| `*_N.txt`, all exactly 4000 bytes | **chunked transfer**, not separate results |
| `*.gz.b64`, `*.b64` | staged payload or compressed output |
| `.exe`, ELF, `.dll` | operator tooling, often renamed |
| short-name `.txt` (`rt4_5.txt`, `dp6_5.txt`) | prior run output, numbered per host |

Filenames are operator shorthand, not descriptions. Sort by extension first,
then by size — the script family that names the targets is almost always the
smallest set of files.

## Procedure

### 1. Read the operator scripts before anything else

`.ps1` files carry the whole picture: which internal hosts they touch, what
credential set they assume, what they read once inside, and where they post the
result. The upload URL inside the script is a two-way gift — it tells you the
exfil endpoint *and* the HOST the script was staged on, which is often a machine
you have not located yet.

### 2. Hunt the relay / forward table first

The single highest-value file in any operator dump is the port-forward map.
Look for an array of `(target_ip, target_port, listen_port)` tuples:

```
@('128.100.20.208', 445, 22101),
@('128.100.20.208', 1433, 22102),
@('128.100.20.211', 5985, 22106),
```

That one file gives you the flat network, the pivot list, and the port-to-host
mapping you would otherwise need weeks of scanning to build. Extract every row.

### 3. Grep credentials with operator-shaped patterns

Operators write credentials in a handful of fixed shapes. Match those, not the
word "password":

- PowerShell tuple arrays: `@('<user>','<pass>')` — the dominant pattern for
  credential lists meant to be looped over.
- Connection strings: `User ID=<u>;Password=<p>` and `Server=<host>;User ID=`.
- Assignments: `Password=`, `Pwd=`, `Pass=` followed by a literal.
- Saved-credential enumeration: `cmdkey /list`, `net use`, `Get-Credential`.
- Domain-qualified service accounts: `<DOMAIN>\<user>` with a nearby literal.

Deduplicate by `(user, pass)` and tag each pair with the file it came from — the
file tells you which host it is valid on.

### 4. Rebuild the target list

Collect every internal IP that appears anywhere in the dump and rank by (a) raw
frequency and (b) how many distinct scripts reference it. The top of that list
is the operator's actual objective; the rest is background. Pair each IP with
the ports any script probes it on — that is a ready-made scan list.

### 5. Identify the tooling statically

Binaries and base64 assemblies tell you the privilege level the operator was
working at. `EfsPotato` / `PrintSpoofer` / `SweetPotato` → they were running as
a service account and needed local privesc. `chisel` / `frp` / `ligolo` →
tunnel stage. `mimikatz` / `procdump` → credential extraction stage. Read the
string table; you do not need to execute anything to know what a tool does.

### 6. Reassemble chunked output

Files at an exact round size (4000, 8000, 1024×N bytes) covering the same stem
are one payload split for upload. Sort numerically, concatenate, then base64 or
gzip decode. Decoding in the wrong order, or treating one chunk as a result,
yields garbage that reads like a failed transfer.

## Pitfalls

- **A relay table is a historical artifact, not a live map.** The public
  listener keeps accepting connections long after the far end goes away. A bare
  `connect()` succeeding proves only that the listener exists; prove the backend
  at the application layer (SMB protocol negotiation, SQL pre-login handshake,
  TLS to the far service). Report liveness separately from reachability.
- **Never execute the operator's tooling.** `.cmd` one-liners, base64 assemblies,
  and renamed binaries arrive with unknown configuration and outbound callbacks
  aimed at the operator. Identify statically and stop. Running them also tells
  the operator their box was touched.
- **Credentials out of a dump are frequently for hosts you cannot route to.**
  Establish the path before investing in a credential — a valid `sa` password is
  worthless if the only route to that host has died.
- **`grep -i password` alone misses most of it.** Operator credential lists are
  tuple arrays and connection strings with no standalone "password" token. The
  `@('u','p')` and `User ID=x;Password=y` patterns are what actually hit.
- **Text outputs named per host are per-host, not per-run.** `p211.ps1` output is
  about one IP; do not aggregate across stems and assume a single picture.

## Pivot after mining

Once you have the credential set, the relay table, and the target list, the work
moves to *reachability*: test each relay at the application layer, and treat
"listener open, backend silent" as a dead pivot rather than a working one. Keep
this step separate from the mining step so a dead network does not erase the
findings — the credentials and topology remain valid against any future path in.
