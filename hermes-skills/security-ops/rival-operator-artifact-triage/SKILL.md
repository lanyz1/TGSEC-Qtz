---
name: rival-operator-artifact-triage
aliases: ["资产已经被别人拿下了", "撞上别人的马", "目标被同行先登了", "判断是不是同行的后门"]
description: "Use when a target asset is already owned by another actor."
version: 1.0.0
tags: [pentest, attribution, defacement, s3, oss, artex, rival-operator]
---

# Rival Operator Artifact Triage

When a target asset is already owned by someone else — a public object replaced with a `PWNED-BY-*` marker, a bucket holding another crew's dumps, an admin panel already customized — the value is attribution and scope discipline, not re-exploitation. The failure this skill prevents: reading another actor's defacement as "the client's own red team", or burning a session trying to recover an object that is already gone.

## Always-on rules

1. **A replaced public object is proof of someone else's write access, not yours.** Fetch the object and read Content-Length / Last-Modified / ETag before any exploitation claim. A 32-byte body where a multi-MB package belongs is a marker, not a payload.
2. **Attribute before you act.** Search the exact marker string and platform name; compare the epoch suffix against Last-Modified. `PWNED-BY-ARTEX-<id>-<epoch>` is the signature of **ARTEX**, an open-source Chinese multi-agent pentest platform (Go + Next.js, AGPL, many public instances) — a competing AI operator, not a client red team. One question to the client ("is <handle> your team?") settles ownership; never assume.
3. **Do not touch the other operator's infrastructure.** Their dashboard / instance / C2 is a third party. Use only public reporting for intel (vendor research, CT logs, public writeups); do not scan, log into, or "recover" their loot.
4. **Never overwrite or add objects to the affected bucket.** Uploading a test file destroys the marker, changes Last-Modified, and turns attribution into your own write operation.
5. **Separate the ledgers in the report:** "our access" vs "rival's access". A bucket already owned by another actor is a third-party compromise finding, not a result for this engagement.

## Procedure

1. **Fingerprint the artifact.** `curl -sS -D- -o /tmp/obj <url>`, then `ls -l`, `file`, `xxd | head`. Record exact bytes, Content-Length, Last-Modified, ETag, and any `x-amz-version-id`.
2. **Check recoverability.** No `x-amz-version-id` and anonymous list denied (`?list-type=2` → AccessDenied) ⇒ the original object is gone; do not promise recovery. With versioning, the version ID is not enumerable without auth — do not guess.
3. **Enumerate sibling object names only to find other public-read objects** (`backup.zip`, `db.sql`, `.env`, `www.zip`, versioned package names). A uniform `403` for every guessed key means the bucket is public-read on one key only — stop there.
4. **Attribute the marker.** Web-search the exact string; identify the platform; compare the epoch in the marker to Last-Modified. A known agentic pentest tool means a competing operator; note the platform and timestamp.
5. **Ask ownership once.** If the client says the handle is not theirs, record "third-party actor, pre-existing" with the timestamp. Do not re-ask in later sessions.
6. **Close the line.** The rival's write access does not hand you the key. Move to another surface; record marker, timestamp, asset, and that the object is unrecoverable in this engagement.

## Pitfalls

- `HEAD` may return a placeholder while `GET` returns the real object (or vice versa); always GET and inspect the bytes.
- `grep.app` / GitHub code search for a bucket URL is often blocked by a JS checkpoint or needs auth; do not burn a session on it — the marker's value is attribution, not a credential.
- A `200` on one public object and `403` on every other key is normal bucket policy, not a directory listing.
- An expired TLS cert on a panel is a provider artifact; it does not make that panel yours to attack.
- The client's own red team may leave similar markers; the ownership question is mandatory before calling it a rival.
