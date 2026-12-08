---
name: password-hash-scheme-recovery
aliases: ["这串哈希是哪个算法", "加盐认不出什么类型", "拿到密文要反推算法", "salt怎么对上哈希种类"]
description: Use when a hash+salt must yield its algorithm.
---

# Password Hash Scheme Recovery

Class: the target stores `passWord` + `passwordSalt` (or an equivalent pair) and you need to (a) identify the algorithm, (b) crack the whole user set offline, (c) turn cracked plaintexts into more valid sessions. Applies to any credential store where you can register your own account and read the stored entity back.

## 脚本清单

本卡的可执行件在 `scripts/`，直接调，不用自己拼：

- `scripts/hash_scheme_sweep.py`（2908B）— Identify a password hash scheme from one known plaintext pair. python3 hash_scheme_sweep.py \ --plaintext 'abc
  `python3 scripts/hash_scheme_sweep.py` ｜ 参数 --plaintext --hash --salt

占位符 `<host>` / `<token>` 按现场替换；带 `-h` 的先跑一遍看全参。

## Step 0 — obtain one known plaintext pair

Register an account through the normal flow with a password you choose, then read the raw entity back. Look for endpoints that return the stored row rather than a DTO: profile, team/subordinate list, export, admin list.

A list endpoint returning `passWord`, `passwordSalt`, `payPassword`, `payPasswordSalt` next to `idCardNumber` is returning the raw row — that is itself a finding, and it hands you the pair plus every other user's pair.

Two outputs to capture per account: the ciphertext and the salt, in whatever encoding the API returns them.

## Step 1 — let ciphertext length pick the family

| length | likely |
|---|---|
| 16 bytes | MD5 family, `md5(salt+pw)`, or AES over one block |
| 20 bytes | SHA-1 |
| 32 bytes | SHA-256, HMAC-SHA256, `PBKDF2(dklen=32)`, or AES-CBC over two blocks |

32 bytes with a separate 16-byte salt is the common Chinese Java stack signature: PBKDF2, or an AES-wrapped credential. Do not default to MD5 because the hash "looks base64".

## Step 2 — sweep, do not guess

Run the matrix in one script (`scripts/hash_scheme_sweep.py`):

1. bare `md5/sha1/sha256/sha512(pw)`
2. salt concatenation in both orders, with the salt in raw / hex-string / base64-string form
3. `hmac(algo, salt, pw)` and `hmac(algo, pw, salt)`
4. `pbkdf2_hmac(algo, pw, salt, iters, dklen)` over {md5, sha1, sha256, sha512} x {1, 10, 100, 1000, 1024, 4096, 10000, 16384, 65536, 100000}
5. AES-CBC decrypt with `key=iv=salt`, `key=md5(salt)`, `iv=zero`

PBKDF2-HMAC-SHA1 at 10000 iterations is the single most common default in this class — put it early, but sweep anyway; the cost is seconds and the wrong guess costs a whole engagement.

## Step 3 — verify on a second account

Confirm against a different user whose plaintext you also know. One match can be a coincidence; two independent matches is the scheme. Record the exact parameters (`algorithm`, `iterations`, `dklen`) before moving on.

## Step 4 — crack offline, then feed the result back into authentication

PBKDF2-SHA1 at 10k iterations runs roughly 2e4 guesses/second/core — a 14M-word list is minutes, not hours. Crack every hash you hold.

Then the part that actually expands access: **offline cracking surfaces password populations that online spraying missed.** A site routinely has separate clusters — e.g. one group on `123456` and another on `Aa123456` — and spraying only the first leaves the second locked out. Count the cracked plaintexts, rank them, and re-run the login loop with the top few patterns against every phone number / username you already hold. Each newly authenticated account yields another subordinate list, which yields more phone numbers and more hashes.

Keep the cracked plaintext in the same row as the user id so merged user sets carry `cracked_pw` into the next expansion round.

## Pitfalls

- Do not spray a large dictionary online first. Crack offline against the hash you already hold, then authenticate with only the patterns that actually occur. Online attempts trip rate limits you then have to wait out.
- Login throttling is usually keyed on source IP, not account. Pace the re-auth loop and back off on the rate-limit message instead of retrying through it — retries extend the block.
- Registration throttling is a separate, shorter window on the same IP; do not interleave registration bursts with the auth loop or you block both.
- If the ciphertext decodes to a length that does not match any KDF output for your known plaintext, consider that the stored value may be AES over `pw+salt` (32 bytes = two blocks) rather than a digest.
- Hash+salt read from a subordinate-list endpoint proves the endpoint returns the raw entity. Note it as a finding in its own right; it is usually a bigger deal than the cracked passwords.
