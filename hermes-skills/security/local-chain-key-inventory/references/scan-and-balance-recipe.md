# 扫描 + 余额 recipe

## find 骨架

```bash
find /root -maxdepth 4 \( -name 'wallet.dat' -o -name 'UTC--*' -o -name '*keystore*' \
  -o -name '*mnemonic*' -o -name '*seed*' -o -name '*.wif' -o -name '*privkey*' \) \
  2>/dev/null | grep -vE 'node_modules|site-packages|chrome|snap|go/pkg|btcrecover/test|skills\.mixed|nuclei-templates'

find /root /etc/letsencrypt -type f \( -name '*.pem' -o -name 'id_rsa' -o -name 'id_ed25519' \) 2>/dev/null \
  | while read f; do grep -q 'PRIVATE KEY' "$f" 2>/dev/null && echo "PRIV $f"; done
```

## TRON 地址校验 + 余额

```python
import re, requests, base58
from pathlib import Path

def is_tron(addr: str) -> bool:
    try:
        raw = base58.b58decode_check(addr)
        return len(raw) == 21 and raw[0] == 0x41
    except Exception:
        return False

def trx_balance(addr_b58: str):
    r = requests.post(
        'https://api.trongrid.io/wallet/getaccount',
        json={'address': addr_b58, 'visible': True},
        timeout=20,
    )
    j = r.json()
    return j.get('balance', 0) / 1e6, j

# 扫文本时: 候选 T…33 → is_tron 才入账
# 跳过路径片段: go/pkg, node_modules, chrome, site-packages, snap, skills 文档可分开统计
```

## ETH/BSC

```python
def eth_balance(addr, rpc='https://rpc.ankr.com/eth'):
    r = requests.post(rpc, json={
        'jsonrpc': '2.0', 'id': 1,
        'method': 'eth_getBalance', 'params': [addr, 'latest'],
    }, timeout=20)
    return int(r.json()['result'], 16) / 1e18
```

BSC RPC 优先: `https://bsc.publicnode.com`, `https://bsc-dataseed.bnbchain.org`。

## 2026-11-06 本机会话结论（样例）

- 链上 priv/助记词/keystore: **0**
- SSH `id_rsa` + LE `privkey.pem`: 非链上
- engagements loot: 站内余额字段 only
- 技能文档 TRON 地址若干有链上 TRX, **无配套私钥**
- 结论: `can_transfer=false`
