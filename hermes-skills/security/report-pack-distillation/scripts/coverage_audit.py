"""报告包覆盖审计：去重 → 抽 finding 标题行 → 按技术族聚类 → 列未映射清单。

用法：
    python3 coverage_audit.py <解包目录> [--min-chars 300] [--sample 3]

输出：
  1) 独立文档数（全文 sha1 去重）与按顶层目录分组的篇数
  2) finding 标题行总数 + 每族计数与样例
  3) 未命中任何族的标题行（人工判断是否需要新卡）

注意：本脚本只做候选定位，大报告的关键段（PoC、请求体）仍要人读。
"""
import os
import re
import sys
import hashlib
import collections
import argparse

FAMILIES = {
    "回调/签名/0元": r"回调|签名|sign|0 ?元|免付|改价|金额|支付|订单",
    "多租户/越权": r"越权|IDOR|BOLA|BFLA|隔离|跨商户|跨租户|遍历|枚举他人|shop_id|tenant",
    "未授权接口": r"未授权|无鉴权|无需认证|免鉴权|anonymous|公开接口|数据面裸奔",
    "令牌/会话/登录": r"token|令牌|会话|session|JWT|认证|登录|验证码|接管|重置密码|免密",
    "注入类": r"注入|SQLi|SSTI|命令注入|模板注入|SpEL|反序列化|表达式",
    "文件类": r"上传|下载|任意文件|任意读|路径穿越|目录|autoindex|包含|open_basedir",
    "信息泄露": r"泄露|暴露|明文|硬编码|配置|日志|密钥|AK|SK|heapdump|actuator",
    "资金面": r"余额|充值|提现|钱包|佣金|资金|红包|handsel",
    "云/存储": r"S3|OSS|COS|bucket|桶|MinIO|Cognito|STS|对象存储|GCS",
    "提权/后门/宿主": r"提权|root|后门|持久化|植入|宿主|内核|逃逸|KVM|容器|沙箱",
    "客户端": r"APK|IPA|iOS|Android|小程序|WASM|加密|JS|前端|dylib",
    "业务逻辑": r"业务逻辑|并发|重放|库存|限购|优惠券|积分|计费",
    "侦察/资产": r"测绘|资产|子域|指纹|端口|CDN|源站",
}

TITLE_HINT = re.compile(
    r"(漏洞|未授权|越权|注入|上传|绕过|接管|泄露|RCE|SSRF|BOLA|IDOR|伪造|竞态|0 ?元|"
    r"弱口令|配置错误|敏感|遍历|提权|后门|劫持|重置|反序列化|XSS|CSRF|签名|令牌|会话|沙箱)"
)
SKIP_PREFIX = re.compile(r"^(修复|建议|影响|验证|判据|证据|备注|说明|参考|结论|下一步|风险)")


def collect(root, min_chars):
    seen = {}
    for dp, _, fs in os.walk(root):
        if "__MACOSX" in dp:
            continue
        for fn in fs:
            if not fn.lower().endswith((".md", ".txt")):
                continue
            p = os.path.join(dp, fn)
            try:
                t = open(p, encoding="utf-8", errors="ignore").read()
            except OSError:
                continue
            if len(t) < min_chars:
                continue
            h = hashlib.sha1(t.encode("utf-8", "ignore")).hexdigest()
            if h not in seen or len(t) > seen[h][1]:
                seen[h] = (p, len(t), t)
    return seen


def titles_of(text):
    out = []
    for line in text.splitlines():
        s = line.strip().lstrip("#").strip().strip("*->")
        if not (8 <= len(s) <= 110):
            continue
        if SKIP_PREFIX.match(s) or not TITLE_HINT.search(s):
            continue
        out.append(s)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--min-chars", type=int, default=300)
    ap.add_argument("--sample", type=int, default=3)
    a = ap.parse_args()

    docs = collect(a.root, a.min_chars)
    groups = collections.Counter()
    for _h, (p, _n, _t) in docs.items():
        rel = os.path.relpath(p, a.root)
        groups[rel.split(os.sep)[0]] += 1
    print(f"unique docs: {len(docs)}")
    for g, c in groups.most_common():
        print(f"  {c:>3}  {g}")

    buckets = collections.defaultdict(list)
    all_titles = 0
    for _h, (_p, _n, t) in docs.items():
        for s in titles_of(t):
            all_titles += 1
            for name, pat in FAMILIES.items():
                if re.search(pat, s, re.I):
                    buckets[name].append(s)
                    break
            else:
                buckets["未命中"].append(s)

    print(f"\nfinding titles: {all_titles}")
    for name, items in sorted(buckets.items(), key=lambda x: -len(x[1])):
        print(f"\n=== {name}  ({len(items)})")
        seen = set()
        shown = 0
        for s in items:
            k = re.sub(r"[\s\d\-—:：|]+", "", s)[:24]
            if k in seen:
                continue
            seen.add(k)
            print("   ", s[:96])
            shown += 1
            if shown >= a.sample:
                break


if __name__ == "__main__":
    main()
