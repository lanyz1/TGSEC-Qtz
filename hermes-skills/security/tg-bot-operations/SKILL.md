---
name: tg-bot-operations
aliases: ["采集机不推数据了", "数据池合并脚本怎么跑", "机器人采集管道断了", "数据机器人怎么加固"]
description: 触发 tg bot/采集机/merger/数据池. TG数据机器人运维 采集管道+交互+加固
---

# TG 数据推送机器人全栈运维

覆盖:多台采集机(国内) + 海外主服(合并+bot) + TG 交互的完整系统构建/运维/加固。
实战案例细节见 `references/95306-data-bot.md`。

## 1. 架构模式

```
采集机 ×N(/opt/v6/collector.py, 60s 轮询, 落盘 /tmp/targets/<projId>/)
  → 主服 merger(5min 并行拉取 4 台, 合并 → /data_pool/<projId>/)
  → bot(读数据池, 交互/推送)
```

- **心跳机制**:采集机每轮写 `/tmp/v6_heartbeat.json`(ts/targets/disk/**waf**),merger 拉取并汇总 `/data_pool/health.json`,bot 展示状态+告警。
- **WAF/封禁探测**:心跳里记录审计接口 HTTP 状态码,403/429/5xx → `blocked` → 状态页"🚫 封禁(WAF)"。
- **时区容错**:采集机可能 UTC、主服 UTC+8,心跳 gap 计算需 `if gap < -6h: gap += 8h; elif gap > 18h: gap -= 8h`,否则显示负值/误报。
- **加速器模式**:常规 60s/5min vs 加速 30s/2min,由 bot 菜单开关 → 主服 accel.py SSH 切换各机 daemon(`collect_daemon.sh` / `collect_daemon_fast.sh`)。

## 2. daemon 运维坑(反复踩)

- **pkill 自杀**:`pkill -9 -f 'xxx'` 会匹配 exec_command 自身 shell 命令行(若命令串含真实字面量 `xxx.py`)。两种修复:
  1. `[x]` 正则技巧:`pkill -9 -f '[c]ollect_daemon'`(仅防字面量含方括号的形态)
  2. **分两条 exec_command**:先单独 `pkill ...; echo K`,再单独启动命令(最可靠)
- **双调度叠加**:crontab wrapper + nohup daemon 同时跑 → 进程堆积、请求翻倍。检测:`ps aux | grep -c '[c]ollector'` 数量异常时查 `crontab -l` 与 `ps aux` 完整命令行。
- **setsid 保活**:`cd /opt/v6 && setsid nohup python3 xxx.py > log 2>&1 < /dev/null &` 脱离 SSH 会话。
- **后台长任务**(批量采集/补采):sftp 上传脚本再 `setsid nohup python3 script.py > /tmp/x.log &`,轮询日志到 DONE;heredoc 写脚本在 paramiko exec_command 里不可靠。

## 3. bot 交互工程

- **回调 data 64 字节限制**:完整 UUID(36)可用,`proj:{pid}` OK;不要用截断前缀(13K 项目有 ~2% 碰撞),用 `_resolve_pid` 精确优先。
- **分页不刷屏**:翻页用 `editMessageText` 编辑原消息;**edit 失败必须降级为新消息**(消息超 48h/被删时内容不丢)。
- **Markdown 400 降级**:用户数据(项目名/企业名)含 `_*[]` 等会 parse 失败 → 失败后去掉 parse_mode 重发。
- **耗时操作异步化**:SSH 收集/加速器切换/生成大 CSV 全部 `threading.Thread(target=..., daemon=True)`,完成回调 send_msg;超过 1500 项目的结果给提示并限制,避免主线程卡死 + 超 TG 50MB 文件限制(>48MB 拒发)。
- **输入状态机**:`PENDING_INPUT[cid] = {"m": mode, "t": time.time()}`,带 10 分钟超时自动清除(否则用户忘取消后下条消息被误当关键词执行)。
- **权限分层**:ADMIN_IDS 常量 + `users.json` 持久化授权,`is_allowed`/`is_admin` 实时读取;回调与文本入口双重检查;非管理员入口按钮不显示。
- **版本公告推送**:每次部署更新只推本次变更(新增/优化/修复/数据状态),**不重复历史内容**;bot 重启静默(只写日志),不推"已上线"。
- **命令注入防护**:SSH 内嵌脚本参数用 `json.dumps(cfg)!r` + 子进程内 `json.loads`,禁止 f-string 直接拼口令。

- **状态口径统一(v9.18/v9.19)**:`/q` 与「分类总览」均已改 stage 生命周期口径(与🏁/菜单B 同源):**竞价室关闭即"已结束"**,不再等平台 status=14;流标=平台 status22 标记。详见 `references/95306-v918-v919-stage-unification.md`。

## 4. 云主机加固(反渗透防御,先测试再收紧)

```
① 密钥登录:主服 ssh-keygen ed25519 → authorized_keys 分发 5 台 → 测试密钥登录
② 禁密码:PasswordAuthentication no + PermitRootLogin prohibit-password(先 sshd -t 再重启)
③ 防火墙:采集机只允许主服 IP 的 22(`iptables -A INPUT -p tcp --dport 22 -j DROP` 兜底)
④ 爆破限速:recent 模块 60s/6 次自动 DROP
⑤ 密码轮换:禁密码后改强随机密码(纵深防御)
⑥ 配置 chmod 600(jumpers.json 等)
⑦ 入侵检测 daemon:lastb 失败登录增量 → TG 告警(5min)
⑧ 完整性:关键脚本每日 sha1 对比基线 → 变化告警
```

**注意**:采集机只放行主服 IP 后,本机直连采集机永久失效 → 所有操作走主服跳板(私钥),或云控制台。加固前先确认密钥登录可用,防锁死。

## 5. 数据补采(采集缺失的包件层)

- 采集机脚本支持 `--pid <projId>` 模式:跳过搜索,直接按 projId 找公告→readNoticeInfo→正则解析包件(第N包/保证金/开启结束时间)→落盘。
- 公告查找顺序:**notTitle 用项目名前 20 字搜索**(命中率高)→ 翻 3 页匹配 projId。
- bot 侧:项目详情"🔄 补采包件"按钮(异步 SSH)+ 管理员 `/repackall` 批量(串行,每项目 ~15s)。
- 包件正则:`第(\d{3})包[：:](.*?)(?=第\d{3}包|包件具体内容|交付时间)`,保证金 `竞卖保证金:人民币([\d.]+)元`,时间 `开启时间:\s*(\d{8})\s*(\d{2}:\d{2}:\d{2})`。

## 6. 陷阱清单

- `find /data_pool -name '包件清单*'` 输出为空先确认 merger 拉取文件名编码(中文文件名 sftp 传输 OK,但 merge 循环里 `fn.replace` 需精确匹配)。
- 索引被 merger 覆盖:merger 写 index.json 时须读旧值合并(保留历史),否则 live 项目挤掉 13K 历史。
- merger 覆盖 pack_map:合并旧 enterprises + 新数据,否则 8515/手动导入的数据下一轮被清空。
- 企业数统计:从合并后的 pack_map 读(含历史),不从采集机原始数据读。
- xlsx 生成:零依赖手写 zipfile+XML([Content_Types].xml/_rels/workbook/sheet),避免主服无 pip。


---

## 外部库增量（2026-10-11 分享包）

## 适用场景
用 Python + long polling 开发/迭代数据推送 bot(数据池 → TG 查询/下载/推送),典型形态:采集机产数据 → 主服合并 → bot 读取文件系统提供查询/下载/订阅推送。本技能沉淀完整可复用的 bot 工程模式与用户明确要求的交付规范。

## 用户交付规范(明确纠正过,必须遵守)
1. **更新公告只推本次内容**——push_update(version, changes) 只含本次新增/优化/修复,绝不重复之前版本推过的条目;CHANGELOG.md 同步只记本次。
2. **静默重启**——bot 重启/内部操作**不推"已上线"消息**(无信息量);启动只写日志。推送 = 更新公告/每日汇总/周报/订阅事件/健康告警。
3. **下载要"随心所欲"**——不接受固定文件下载,必须支持:条件筛选(路局×物资×状态×时间)→ 勾选项目(分页)→ 挑字段(全字段/精简/仅项目/仅企业/仅包件)三级挑选。
4. **所有功能可点击**——用户中心仪表盘(/start)= 动态数据总览 + 全功能 inline 按钮;☰ 输入框菜单按钮用 setMyCommands + setChatMenuButton。
5. **管理员自主服务**——授权管理/跳板机新增更换等操作管理员在 bot 内自助完成,不找助手。

## 核心架构模式

### 菜单/回调体系
- 用户中心 `/start`:动态统计(项目/包件/企业/加速器状态/订阅数)+ 全功能按钮矩阵。
- 回调 data 命名:`main/pool/bidday:0/1/2/3/qryset:bureau:2/proj:<36位pid>/qrydl:sel`。
- **callback_data 64 字节限制**:完整 36 位 UUID 可以放(proj:xxx=44B),不要用前缀截断(前 20 位有 ~2% 冲突概率)。
- 分页导航:`bidday:{mode}:{page}`、`qrypage:{n}` 格式,页码进回调。

### 状态机输入(PENDING_INPUT[cid] = 模式)
文本输入流:collect(收集项目)/ addauth(添加授权)/ jumpadd(新增跳板机)/ jumpswap:{old_name}(更换)。
- 回调设置模式 → 提示输入格式(带示例)→ handle_text 优先检查 PENDING_INPUT → 处理完 pop。
- `/cancel` 或"取消"必须可退出。
- 模式值可携带参数:`jumpswap:{old_name}` 用 startswith 匹配。

### 定时线程(daemon 线程,不阻塞主循环)
- `daily_checker`:每日 20:00 汇总 + 周日 20:30 周报(用 last_day/last_week 去重)。
- `sub_checker`:每 60s 检查订阅项目变化(新报名/审核状态变化/竞价开始结束)→ broadcast。
- `health_checker`:每 5min 检查采集机心跳,异常推送告警(alerted 文件防重复)。
- 状态文件无锁读写(sub_state.json/health_alert.json)——低频小文件可接受,异常全 try/except。

### 权限分层
- `ADMIN_IDS`(硬编码)+ `users.json`(动态):admins + allowed。
- 鉴权函数 `is_allowed(uid)` 实时读文件(新增授权立即生效,无需重启)。
- 管理功能按钮仅 is_admin(cid) 可见;**回调处理内也要二次校验**(伪造回调防护)。
- broadcast 目标 = admins + allowed(新授权用户自动进广播)。

### 数据池对接(文件系统即数据库)
- `/data_pool/<projId>/{项目信息.json, pack_map.json, 包件清单.json, bid_status.json, bid_live.json}` + `index.json`(全量索引,带 live 标记)+ `汇总/` + `企业档案/` + `供应商/`。
- bot 读 index.json 内存缓存(30s)+ 按需读项目文件夹;13K 项目内存 dict 可行。
- **merger 写 index/pack_map 必须"读旧值合并",不能整体覆盖**——否则历史导入的数据(8515/08文件)会被实时数据挤掉(实测坑)。

## 交互陷阱清单(两轮审查成果——"看似能实现、操作困难"的暗坑)
1. **主线程重活卡 bot**:遍历 13K 项目读文件(排行)→ 缓存 10 分钟;CSV 生成/文件发送 → threading 后台,完成自动发。
2. **大文件超 TG 50MB**:生成后检查大小,超限提示缩小范围;下载前限制项目数(>1500 提示加条件)。
3. **分页刷屏**:翻页必须 editMessageText 编辑原消息(记录 msg_id);**edit 失败(超48h/被删)自动降级为新消息**,否则内容消失。
4. **固定 sleep 等待远程命令**:用 exit_status_ready() 轮询等真实完成,否则超时误报"失败"。
5. **假成功**:加速器 4 台切换必须逐台报告 ✅/✗,失败计数并警告,不能笼统"已切换"。
6. **列表无分页**:任何"还有 N 个..."提示都是失败设计——必须翻页按钮。
7. **顺序随机**:os.listdir 顺序不定,企业搜索先精确匹配再模糊。
8. **无反馈按钮**:noop 等占位回调要 answer_cb 提示"暂无更多"。
9. **Markdown 注入**:项目名/企业名含 `_*[]` 等 → send_msg 400;失败自动降级纯文本重发(parse_mode 弹出重试)。

## 跳板机自助管理(管理员闭环)
- 配置 `jumpers.json`:collectors[{name,ip,port,pwd,role,ts}] + master。
- 状态页 = health.json(merger 汇总各机心跳):✅正常(gap<300s)/⚠️异常(gap≥300)/🚫封禁(WAF blocked)/❌无心跳。
- **WAF 封禁探测**:采集机每轮复用审计请求的状态码(403/429/5xx → heartbeat 标 blocked)——零额外请求。
- 新增/更换流程(bot 内状态机):输入"名称 IP 端口 口令 角色"→ 后台线程 SSH 验证 → 上传 collector.py → pkill+setsid 启动 daemon → 写 jumpers.json → 提示"≤5min 心跳上报"。
- 更换 = 部署新机 + 旧机标记 disabled(数据保留)。
- 操作权限:状态页所有人可见,新增/更换仅管理员。

## 推送格式规范
- 更新公告:`🔔 **<bot名> <version> 更新公告**` + 分区(🆕新增/🔧优化/🐛修复/📊状态)+ `👉 发送 /start 查看用户中心`。
- 订阅事件:`🔔 **<项目名>**` + 事件(🏢新报名/📋审核变化/⚡竞价开始/🏁竞价结束)。
- 告警:`🚨 **采集机告警: <机名>**` + 状态/心跳,dedupe 文件防重复轰炸。

## 参考案例
- `auditlog-ticket-harvesting` 技能 references/95306-session10-v6-tgbot-v3.md — 95306 数据池 bot 全量部署实录(采集/合并/推送链路)。
- `remote-daemon-ops` 技能 — daemon 部署/pkill 自杀/setsid 保活/双调度(pkill 自杀的 [x] 技巧与杀启分离必须遵守)。
