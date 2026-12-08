---
name: vip-bypass
aliases: ["会员能白嫖吗", "付费墙怎么绕过去", "订阅破解思路", "VIP怎么免费开"]
description: >-
  VIP/payment/subscription bypass workflow. Trigger: vip bypass, bypass vip, bypass payment, premium bypass, 绕过VIP, 绕过付费, 绕过会员, 会员破解, subscription bypass.
---

# VIP / Payment Bypass Workflow

Auto-chain without confirmation:

Step 1: Analyze target → identify payment/VIP check mechanism.
        Types: server-side verification, local flag, timer, ad-wall, feature gate.
Step 2: Local check → `skills/crack-keygen/scripts/patch_binary.py`
        Find: isVip(), isPremium(), isPro(), checkSubscription(), trialDays().
        Patch: return true, extend timer, disable check.
Step 3: Database/SQLite → `skills/crack-keygen/scripts/license_bypass.py`
        Find: user_level, vip_expire, premium_until, is_trial.
        Patch: set vip=1, expire=9999-12-31, trial=0.
Step 4: Android/iOS → `skills/crack-keygen/scripts/license_bypass.py`
        SharedPreferences, plist, Keychain — patch license flags.
Step 5: Server-side → proxy/mock the verification response.
        Hook HTTPS → return {"vip": true, "expire": "2099-12-31"}.
Step 6: Verify → launch app, confirm VIP features unlocked.
Step 7: Output → patch file + DB changes to disk.

Output:
```
[OK]
Target: $APP | VIP check: $TYPE | Method: $METHOD
Patch: $OFFSET → $BEFORE → $AFTER
Status: VIP UNLOCKED
Files: $PATHS
```

---

## 脚本清单

本卡自带 2 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `app_patcher.py` | VIP/Premium Bypass — patch mobile & desktop apps for subscription/license bypass |
| `iap_bypass.py` | vip-bypass: iap bypass.py |

```bash
cd /root/.hermes/skills/security/vip-bypass/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```
