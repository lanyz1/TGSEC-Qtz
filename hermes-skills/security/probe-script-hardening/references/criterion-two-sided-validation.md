# 判据两侧验证：阴性必须 0，阳性必须 1

写任何「异常判据」之前，先在两个样本上各跑一次。少任何一侧，判据不成立。

- 阴性侧：已知干净的主机/配置，命中数必须 = 0。不满足 → 判据在无辜对象上狂报警，假阳性淹没真信号。
- 阳性侧：已知存在该问题的样本，命中数必须 ≥ 1。不满足 → 判据根本不会触发，问题被当成「不存在」。

两侧都跑过，判据才能进卡、进脚本、进报告。

---

## 实证 1：LKM 自摘链判据（阴性侧失败）

错判据：`ls /sys/module | wc -l` 与 `/proc/modules` 行数不一致 = 有 rootkit 自摘。
干净主机一跑 225 vs 100 —— 差的 125 个是 builtin（编进内核，有 `/sys/module` 目录但无 `/proc/modules` 条目）。判据对 125 个无辜模块报警。

正确判据：只有带 `sections/` 子目录的才是真 LKM，凡不在 `/proc/modules` 里的才是自摘。

```bash
for m in /sys/module/*; do
  [ -d "$m/sections" ] || continue
  n=$(basename "$m")
  grep -q "^$n " /proc/modules || echo "HIDDEN: $n"
done
```

实测干净主机：真 LKM 100、`/proc/modules` 100、`HIDDEN` 0。阴性侧达标。

## 实证 2：UDP 探针（阳性侧失败）

错判据：往 `--udp 123` 发 8 字节任意数据，有回复就算通。
`ntp.aliyun.com:123` 收到垃圾包按协议丢弃 → 静默 → 判据输出 `INVALID`，把活的端口判成「测不了」。

修法：按端口选真实协议包（53→合法 DNS 查询，123→48 字节 NTP v3 客户端包，161→`snmpget`）。改完后 `ntp.aliyun.com:123` → `OK 48B from=203.107.6.88 li=0 vn=3 mode=4`。

## 实证 3：`.user.ini` 生效判据（输入不全导致结论反转）

判据：请求页面，body 里看得到 hook 的 marker 就算生效。
第一次测没有 `HOOK|` → 结论「`.user.ini` 不生效」。
实因：裸 FastCGI 请求没传 `DOCUMENT_ROOT`，PHP 不激活 per-dir 配置（`.user.ini` 的激活前提），hook 未被 include。补齐 `DOCUMENT_ROOT` 后立刻 `HOOK|BODY`、子目录 `HOOK|SUB_BODY`。

教训不是「`.user.ini` 不好用」，是**判据的输入不全**：CGI 变量缺一个，结论就反了。修法：脚本里强制补齐全部 CGI 变量 + 加一个无 `.user.ini` 的对照目录，证明 marker 不是业务输出。

---

## 写进卡的格式

不写「已验证」「跑通了」，写两侧的数：

```
判据：有 sections/ 的模块不在 /proc/modules 里
阴性：干净主机 100 个真 LKM，命中 0
阳性：构造自摘样本，命中 1
```
