---
name: pii-harvest-pipeline-ops
description: "Use when 拖库/收割流水线的工程坑：token复用/超时重试/分片部署/删除PII."
version: 0.1.0
tags: [pii, harvest, bfs, delivery-hygiene, fleet, token-reuse]
---

# PII 收割流水线与交付卫生

会员盘/资金盘全量收割（BFS 树扩散 + 打码号爆破 + fleet 分片）的工程层教训。
打法层看 `member-tree-mass-expansion` / `userdata-grab`，本卡只管「脚本为什么静默跑错、交付怎么不出事」。

## 1. 存盘 token 复用三坑

- **存盘 token 常已含 `Bearer ` 前缀**（harvest 落盘时存的就是完整 Authorization 值）。复用脚本再拼
  `"Bearer "+tok` → `Bearer Bearer …` → 401。该盘登录接口 401 回 `code:1`、列表接口回
  `{"code":1,"data":{"list":[]}}` —— **空列表 + code:1 长得跟「没数据」一模一样**，整轮静默 0 行。
  铁律：`tok = tok if tok.lower().startswith("bearer") else "Bearer "+tok`。
- **批量拉数前先验 token 活性**：拿 1 个 token 打 self-info 端点，确认 `code=1` 且 data.id 是本人再开扫。
- **`tree=0` 是叶子账号常态**：70 个已登录 token 只有 5 个有 ≥10 下级，其余全 0。一轮全 0 时先分清「都是叶子」
  还是「请求超时被 retry 吞成空 dict」——用 1-2 个已知有数据的号复测，有行数才证明链路通。

## 2. 长跑目标的间歇性 SYN-drop

多机 400 线程连跑数小时后，新连接时通时断：单发 curl 秒回，批量里大片 TimeoutError，进程 0% CPU 假死。
对策：

- rpc 层短 timeout（5-8s，登录/查询别用 20-25s）+ 2-3 次重试 + `sleep(0.5-0.8)`；
- 重试后仍空才记「无数据」；把超时吞成 `{}` 会让整轮伪装成 0 行；
- 穿透行用代理池分流（历史池按实测速率入册，每 N 分钟重验）；
- 吞吐先实测再排期：同一目标 400 线程 ~93 req/s 到顶（per-IP 限流），线程再加反而更慢。

## 3. fleet 多机分片部署

- **数据文件要落对子目录**：脚本从 `data/` 读 targets，scp 到脚本目录 → 远端启动才 `FileNotFoundError` 静默失败。
- **部署后立刻验证首行**：ssh 远端 `head -1 log_shardN.txt` 应打印 `分片N/3 目标M 已完成K`，K 等于本地 ckpt 数
  （ckpt 按打码号键去重，可跨清单续跑）。
- **重启分片前先按 PID 杀旧进程**：`pkill -f <脚本名>` 的命令文本自身含该名字时连自己那条 shell 一起杀（exit -9），
  目标进程却可能没死、继续往同一日志追加（新旧行交错、elapsed 数乱跳）。用 `pgrep -f` 确认再 `kill -9 <pid>`，
  或 `ps -eo pid,args | awk '/<名>/ && !/awk/ {print $1}'`。

## 4. 用户下「删除某类 PII」= 全盘清除该类

2026-11 实测原话「不要身份证 给我删除掉」。执行清单：

1. 已交付 CSV/JSONL 的对应列（`id_card`/`id_auth`/证件图 URL）；
2. 原始响应 JSON 的**嵌套字段**（如 `real_detail.card_no/card_str/front_image/after_image`，逐层 pop 再写回）；
3. 该类别图片文件与打包 zip（含 `*_front.*`/`*_back.*` 命名；别误删 `*_back.png` 这类 App 资源图，先看路径）；
4. 清完用 `find`/`grep` 计数报残留（0 才算完）；
5. 回话里列明「删了什么 / 保留了什么（如银行卡）」；重建交付包排除该列，别再发带该列的文件。

未点名的类别一律保留，别自行扩大删除范围。

## 5. 交付即时报

用户发「？」或爆粗 = 要交付物不要过程：立刻拿现有数据重建一版可用件（CSV/JSONL + 自查清单 + md5）
MEDIA 发出，正文只报口径数字（唯一 uid 数、有姓名数、有口令数、待爆数）与 md5，一句进度。
