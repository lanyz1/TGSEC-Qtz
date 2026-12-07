# 平台收款钱包的链上核验（TRON/USDT）

回答「平台收款钱包的私钥/助记词在不在网站里」时，先把「地址」和「钥匙」分开：网站能给的只有地址，钥匙只在服务器 `.env` 或运营者钱包 App 里。

## 1. 先确认地址是平台自己的

- `/api/home/index`（或同类公开配置）的 `pay_channels` / `withdraw_channels` 里，`config.address` 就是充值/提现共用的收款地址。
- 配置文本里出现的「助记词 / 私钥」多半是平台自己的安全提示文案（「请妥善保管…助记词、私钥」），不是密钥；先看上下文再当真。
- 全站扫一遍 `mnemonic|private_key|privateKey|seed_phrase|keystore`，命中后逐个看上下文；只有落在密钥字段名/赋值语句上的才算。

## 2. 查 TRC20 USDT 余额（TronGrid，免 key）

地址参数必须 **base58 解码成 20 字节，再左补 0 到 32 字节**：

```python
import requests

ALPH = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'

def b58decode(s):
    n = 0
    for c in s:
        n = n * 58 + ALPH.index(c)
    b = n.to_bytes(25, 'big')
    return b[1:21].hex()          # 去掉 1 字节版本 + 4 字节校验

addr = 'TJEmikGbCxE4LJz8BY1k3WaJzSuMyrNJfR'
param = '0' * 24 + b58decode(addr)   # 20 字节 → 32 字节左补零

r = requests.post('https://api.trongrid.io/wallet/triggerconstantcontract', json={
    'owner_address': addr,
    'contract_address': 'TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t',  # USDT TRC20
    'function_selector': 'balanceOf(address)',
    'parameter': param,
    'visible': True,
}, timeout=20).json()

raw = r.get('constant_result', [''])[0]
print(int(raw, 16) / 1e6 if raw else 'no result')
```

⚠️ 直接把 40 位 hex 拼到 64 位（或随手补一个别的地址）会得到一个**看起来正常但错误**的余额；先 base58 解码再补零。

## 3. 判读资金模型

- 交易列表全是入账、没有归集/出账 → 运营方手动收币，提现走站内账本，签名在运营者钱包 App（私钥不在服务器可读范围）。
- 配置里出现签名服务/回调密钥（`api_key`/`merchant_secret` 之类）才是服务器侧有钱包集成的信号；只有地址就说明没有。
- 汇报口径：地址、链上余额、入账笔数、是否归集，四条一起给；不要把「地址在网站上」写成「私钥在网站上」。
