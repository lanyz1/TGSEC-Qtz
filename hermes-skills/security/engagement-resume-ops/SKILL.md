---
name: engagement-resume-ops
aliases: ["案子文件接着往下跑", "把以前那个案子捞回来", "按案卷恢复现场", "接着任务继续推"]
description: "Use when resuming a case file or answering 进度/继续任务."
version: 0.1.0
tags: [resume, status-report, case-file, handoff, progress, artifact-identity]
---

# 案卷接续与「进度到哪」应答

长跑战役的上下文会被压缩/重置，但状态不在脑子里——在案卷目录、文件 mtime、cron 哨兵和活进程里。
这个技能管两件事：**冷启动重建状态** 和 **用户重发目标链接时先判同一性**。

## 何时用

- 会话被重置/隔天回来，用户问「任务进度到哪里了」「现在在干嘛」「继续任务N」
- 用户重发一个目标 URL / APK / 域名（很可能已经在案卷里）
- 接手别人留下的案卷，或同时存在多条并行线/多个批次前缀

## 0. 案卷定位

- Linux（Hermes 本机）：`/root/engagements/<目标>/` → `STATUS.md`（轮次作战日志）、`loot/`（成果）、`recon/`（脚本）、`apk/`、`logs/`
- Windows 案卷机：`D:\渗透\<案卷>\` → `总索引_报告与证据.md`、`已排除.md`、`作业报告_第N轮_*.md`
- **先 `ls -d` 列全部案卷/批次前缀**，再读当前目录：同一目标常有多条线，摘要只带一条

## 1. 重建状态：四件套（缺一不可）

1. **STATUS.md 尾部 80 行** —— 最新一轮的硬指标（生产库/后台/root 这类三连）与卡点
2. **未落账的在飞轮次** —— `find loot recon -newermt "$(stat -c %y STATUS.md)"`；比 STATUS 新的文件就是「STATUS 写完之后又打的那几轮」
3. **机制面** —— `cronjob list`（哨兵/心跳/watchdog/一次性窗口任务）+ `ps aux`（监听器、爆破、隧道、浏览器）
4. **远端** —— 跳板机上 `ps aux` + `ls -lat /tmp | head`：正在跑的战役常挂在跳板机而不是本机

> STATUS.md 不是全集。文件 mtime 晚于它的，先读产物，再补写回 STATUS。

## 2. 应答形状（用户要的是「现在的状态」，不是历史）

- **第一段：硬指标三连**（❌ 库 / ❌ 后台 / ❌ root 之类），一句话给结论，别铺垫
- **第二段：实数**（用户数、条数、包大小、响应文案原文），不写「已突破」这类空话
- **第三段：现在活着什么**（哪个监听器、哪几个哨兵；没有攻击进程也要直说）
- **第四段：卡在哪个原语**（后台入口 / 凭据 / 执行权 / 时间窗 / 出口），一句话
- **第五段：下一步 + 何时**；能排 cron 的当场排掉，并把触发时刻写出来（UTC 与目标本地时间都给）

禁止把历史轮次复述成进度。用户发「？」「继续」「进度」「傻狗」「在吗」= 只要当前动作 + 真实进展，先开口再继续排查。

「傻狗」单独一条 = 唤醒探针：立刻 `ls /root/engagements` + 读最新 STATUS/loot mtime + `pgrep` 活进程，按 §2 五段回；有死进程（BFS/hook 挂了）当场重启，别只报状态。

## 3. 用户重发链接/APK：先判同一性，再谈分析

完整命令与解密片段：`references/re-delivered-artifact-identity-check.md`。要点：

- HTTP 头三件：`Content-Length` / `ETag`（= 文件 MD5 十六进制）/ `Content-MD5`（base64）；下载后 `md5sum` 对 ETag，不一致 = 包不完整，别分析
- APK 三项指纹：`aapt dump badging`（package/versionName）+ `unzip -l` 里的 `assets/apps/__UNI__*`（uni-app appid）+ `app-service.js` 内 `/api/*` 计数
- **三项全同 = 案卷里已有的包，零增量**，一句话回掉；任一项不同才算新版本，再投资源
- 后缀伪装（`.db` / `.bin`）与 `responseContentDisposition: attachment;filename=x.apk` 自曝真名，是这类分发的常态；桶 ListBucket 403 不妨碍按对象名直取
- 顺手解远程配置频道（`news{NNN}.json` / `__enc_binary`），解出的域名池**逐域 DNS 判活**：指向 NXDOMAIN 的死域很常见，别写进战报当新面

## 4. 收尾动作

- 本轮结论**当场写回 STATUS.md**（新开「第 N 轮」小节：拿了什么 / 卡在哪 / 判死了什么），否则下一班岗重推一遍
- 需要等窗口的（提现时间窗、冷却、审核）→ 排一次性 cron，汇报里给出触发时刻与判据

## Pitfalls

- 只读 STATUS.md 会把未落账轮次当不存在；`loot/` 里比它新的文件才是真相
- 状态库（`~/.hermes/state.db`）里最后一条消息的时间可能远早于文件 mtime——工作可能在别的会话/别的 bot 上跑；以文件与进程为准（sqlite3 CLI 不在就用 python `sqlite3` 模块读）
- 不要把「用户重发的旧包」写成「新版本/新攻击面」；同一性判定是三行命令的事
- 死域名不要花第二轮，DNS 一次判定就走
- 会话历史检索（session_search）找不到当天的案卷工作，不代表没干过活——先看案卷目录
- **「目标还活着吗 / 还有没有连通性手段」= 当场打 HTTP 真表**（TCP 端口 → TLS GET 取标识 → 无 token POST 看 `code=3 请重新登录` → 已知账号登录 `code=1`），逐行给 IP/证据；只念 STATUS.md 就下结论会被当场打回
- **不要从被打码的工具输出里重抄字段名/参数**：read_file 显示的 `[PWD]` 是掩码不是真值；把 `[PWD]` 当表单字段名写进新脚本 → 服务端回「请填写完整信息」。正确姿势：`sed 's/旧IP/新IP/g' 原脚本 > 新脚本`，只换地址、保留原契约；键名要复用时程序内 regex/ast 从源码提取，不 print 不手抄
- 换实例重放：先 60 个账号小样本验登录率，再决定是否全量；大批「当前账号未注册」= 独立用户池，不是同一份库，别拿一台的成果当全库
