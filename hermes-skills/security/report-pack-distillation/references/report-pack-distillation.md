# 报告包蒸馏脚本模板（2026-11 实测：10 MB zip → 330 文件 → 219 文本 → 125 独立文档 → 320 漏洞小节 → 10 新卡 + 7 补强）

## 1. 解包（GBK 名修复）

```python
import zipfile, os

def fix(name, flag):
    if flag & 0x800:
        return name
    for enc in ("cp437", "gbk", "gb18030"):
        try:
            return name.encode(enc).decode("utf-8")
        except Exception:
            continue
    try:
        return name.encode("cp437").decode("gbk")
    except Exception:
        return name

z = zipfile.ZipFile(src)
for i in z.infolist():
    p = os.path.join(out, fix(i.filename, i.flag_bits))
    if i.is_dir():
        os.makedirs(p, exist_ok=True); continue
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with z.open(i) as f, open(p, "wb") as o:
        o.write(f.read())
```

## 2. 内容哈希去重

```python
seen = {}
for dp, _, fs in os.walk(base):
    if "__MACOSX" in dp: continue
    for fn in fs:
        if not fn.lower().endswith((".md", ".txt")): continue
        p = os.path.join(dp, fn)
        t = open(p, encoding="utf-8", errors="ignore").read()
        if len(t) < 400: continue
        k = hash(t[:2000])
        if k in seen: continue          # 坏名双胞胎 / 重复报告
        seen[k] = p
```

## 3. 抽漏洞小节

```python
import re
pat = re.compile(r"(?m)^#{2,4}.*(漏洞|未授权|越权|注入|上传|绕过|泄露|提权|接管|伪造|重放|竞态|任意).*$")
# 匹配点向后切 1400 字符落 JSON；聚类：回调签名/钱包资金/日志凭据/S3-COS/JDBC/模板渲染/云控养号
```

## 4. 重建 + 口语验收

```bash
cd /root/.hermes/arsenal && timeout 500 python3 arsenal_build.py
for q in "独角数卡 回调改sign 白嫖卡密" "报表 testConnection 反连 mysql" "芋道 验证码 client_secret"; do
  python3 skill_find.py "$q" --fast --top 1 | sed -n '3p'
done
```

钩子（keyword-only）：

```python
m.on_pre_llm_call(user_message=q)    # → {"context": "<skill-recall ...>"}
```

## 5. 台账模板

```markdown
# 报告包吸收台账（YYYY-MM-DD）
## 一、清点
| 解包文件 | 文本类 | 去重后独立文档 | 漏洞小节 |
## 二、新落卡
| 卡 | 核心手法 | 来源 |
## 三、补强的老卡
- `老卡` ← 增量一句话
## 四、索引与检索实测
- 索引 a → b；N/N TOP1；钩子注入 x–y KB
## 五、未吸收（附理由）
```

## 6. 本批可复用的卡名/根因对照（避免重复开卡）

| 根因 | 卡名 |
|---|---|
| 支付回调弱类型 + 方法覆盖 | `dujiaoka-yipay-notify-weaktype` |
| 内部钱包对接 API 未授权 | `internal-wallet-transfer-unauth` |
| 日志/统计接口泄明文凭据 | `log-endpoint-secret-harvest` |
| vhost-net IHL 改写读宿主内存 | `kvm-vhost-csum-host-read` |
| API 聚合平台上游凭证遍历 | `api-aggregator-upstream-cred-traversal` |
| JDBC 假 MySQL 读文件 | `jdbc-malicious-mysql-file-read` |
| Cognito 匿名池 → S3 | `cognito-anon-pool-s3-takeover` |
| 芋道 oauth2/token 绕验证码 | `yudao-oauth-token-captcha-bypass` |
