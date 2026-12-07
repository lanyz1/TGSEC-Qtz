# 族能力缺口审计 — 量化模板与实测记录

## 为什么要有这套流程

用户问「我这套 XX 的 skill，还有加强的地方吗」时，凭印象回答（「应该有吧」「挺全的」）
是最差的输出：既不可证，也没动作。可交付的答案必须带三个数：**族里有几张卡 / 关键词命中几个文件 / 0 覆盖的类目是哪几个**。

## 量化命令

```bash
# 1. 族成员与体量
ls -la /root/.hermes/skills/security/<族>*/SKILL.md
wc -c /root/.hermes/skills/security/<族>*/*.md

# 2. 覆盖矩阵：每个「应该覆盖的词」在全库命中多少文件/行
grep -rliE 'quic|http/3|http3' /root/.hermes/skills --include=SKILL.md | wc -l
grep -rniE 'quic|http/3|http3' /root/.hermes/skills --include=*.md | wc -l
```

判读：文件数 0 = 完全空白（缺口）；只有 1-2 个文件 = 有提及但无打法（半缺口）；
命中集中在同一张卡 = 单点覆盖，族里其他卡不会引导到它（需要写指针）。

## 一次实际结果（connectivity 族，2026-11-21）

- 族成员 10 张；关键词 `quic|http/3|ipv6|AAAA|mtu|mss|knock|ech|alpn|conntrack` → **全库 0 覆盖**。
- 处置：
  - 新增 `references/transport-layer-false-negatives.md`（10 个机制的「症状/机制/判据命令/结论口径」）；
  - 新增 `scripts/conn_matrix.py`（TCP4/6 + UDP 真协议包 + TLS/SNI/ALPN + 双死端口对照 + MTU 二分 + conntrack）；
  - 新增 `scripts/quic_probe.py`（真 QUIC 握手判 h3）；
  - 主卡 15 类 → **18 类**，补「进站 vs 出站」方向维度、采样纪律、三层对照铁律；
  - 机制名与 `udp/quic/http3/ipv6/mtu/socks5h/egress` 等词全部写进 tags。
- 反查：`mtu 黑洞` 1111、`udp 静默` 742、`ipv6` 673、`quic http3 握手` 1153，全部 top1 命中。

## 三个必须写进卡的反面教材

1. 卡里写「UDP 空包/乱包对任何服务都不回，用它只能制造假阴性」，脚本却对 123 端口发了 8 字节垃圾包，
   把能通的 NTP 判成 `INVALID`。**规则写进卡 ≠ 脚本遵守规则**：每加一条判据，就要挑一个已知阳性目标取一次正样本，
   再挑一个死端口取负样本，两者都符合卡里的口径才算闭环。
2. 汇总把「对照/本地」结果算进目标计数 → 目标 0 命中被对照组撑成「有 OK」；改成 `target` / `control` 分组输出。
3. 乱字节打 UDP/443 静默被当成「不支持 HTTP/3」→ RFC 9000 规定如此；没有真 QUIC 栈只能写「未测」。

## 交付口径

回答「还有加强的地方吗」时，按这三段说：

1. **已补的**（带数字：类目数、机制数、脚本行数、实测命中分数）；
2. **补不了的**（本机能力边界：无 v6 全局地址、某协议栈缺失、需要目标侧配合），并说明这是「换节点/换环境」的问题，不是卡的问题；
3. **必须人工的**（应用层类目、需要自有回调域名与外带日志的出站验证）。

不要说「完整了」就收工——说清完整到哪一层，哪一层是空的。
