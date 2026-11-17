#!/bin/bash
set -e
cd /root/TGSEC-Qtzuu || exit 1
rm -f scripts/_cleanup.sh
git add -A
echo "=== staged ==="
git diff --cached --stat | tail -3
git -c user.name="TGSEC" -c user.email="tgsec@local" commit -q -F - <<'EOF'
feat(2026-11-17): 12 仓吸收 — 12 新卡 + 33 张历史欠账 + 7 处补强（2,435 → 2,480）

六 CVE 仓逐份读正文拆 PoC:
- assoc-array-shortcut-chain-eop: keyring 短路链, 无 CVE, cap_effective 提权
- cve-2026-99288: NoisyTCP reqsk AB​A, 仅 listen() 即崩
- cve-2026-98432: 补完整 LPE 链 (ring-0 回调 → modprobe_path), 85 → 208 行
- cve-2026-88235: TrustFall CBS COM, 交互用户任意文件写
- cve-2026-126187: Next.js 16.0-16.4 RSC Flight desync
- nable-ncentral-appliance-pentest: +§9 4EverAble2Shell 一条报文打穿, 24 行 CVE 表

报告包第二轮 146 文件 → 96 篇去重 / 221 条小节:
- hotel-pms-unauth-surface: 六酒店 PMS 家族, 响应判据矩阵 / 404 Referer 软门 / PSB 报送面
- signature-gate-bypass: 条件校验置空
- sub2api-plugin-rce: 自研 0day CVSS 9.1, uid=985
- x-ui-panel-takeover: securecookie blockKey=nil + gob 完整包路径

补强 7 处: sqli-manual 四问边界 + 列表页注入点 / api-authz-idor-testing uid 镜像钥匙 /
egress-proxy-pool Tor 电路隔离 / gpu-hunter XDP+LKM 摘链矛盾 / 98432 / nable / ibm-rmc

33 张本机有仓库缺的历史欠账入仓; README + START.md 时间线; docs/updates/UPDATE-2026-11-17.md
RustyTux exploit: /tmp → /dev/shm; .gitignore 忽略 *.o 与 exploit 二进制
EOF
echo "=== commit ok ==="
git --no-pager log --oneline -1
git push -q origin HEAD:master && echo "=== push ok ==="
