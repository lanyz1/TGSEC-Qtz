---
name: card-key
aliases: ["卡密怎么批量生成", "卡密生成规则是啥", "激活码能猜到吗", "卡密校验能不能绕"]
description: >-
  Card/key/cdkey generation and verification workflow. Trigger: card key, cdkey, generate key, card gen, 卡密, 生成卡密, 卡密生成, 序列号生成, activation code.
---

# Card / Key Generation Workflow

Auto-chain without confirmation:

Step 1: Analyze target key format → `skills/crack-keygen/scripts/keygen.py`
        Collect valid samples, run recover_serial_format().
        Identify: length, charset, separator, checksum algorithm.
Step 2: If RSA-signed → `skills/crack-keygen/scripts/keygen.py`
        Extract public key, analyze signature scheme.
        If weak key → factor modulus. If no key → skip verification.
Step 3: If XOR/timed/HWID → `skills/crack-keygen/scripts/keygen.py`
        xor_keygen() to recover key stream.
        timed_license() to generate valid date-range keys.
        hwid_serial() to generate machine-bound keys.
Step 4: Batch generate → loop keygen with random seeds.
        Output: 100+ valid keys/卡密 to file.
Step 5: Verify → test 3 random keys against target.
Step 6: Output → keys file + generation script to disk.

Output:
```
[OK]
Format: $PATTERN | Length: $LEN | Charset: $CHARSET
Algorithm: $ALGO | Checksum: $CHECK
Generated: $COUNT keys → $PATH/keys.txt
Verified: $VERIFIED/$TESTED valid
```

---

## 脚本清单

本卡自带 2 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `cdkey_gen.py` | card-key: cdkey gen.py |
| `key_validator.py` | card-key: key validator.py |

```bash
cd /root/.hermes/skills/security/card-key/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
