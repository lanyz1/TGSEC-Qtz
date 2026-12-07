# <TARGET> 恢复作业手册（下次继续直接看这一份）

## 0. 三十秒定位
- 案卷：`<abs path>`（大小，全留没删）
- 收工时间：<YYYY-MM-DD HH:MM UTC>｜进程 0 / 监听 0 / cron 0｜保留：<tor 等共享基建>
- 进度：`STATUS.md`（第 <N> 轮从第 <line> 行起）；交接：`HANDOFF_<date>.md`
- 硬指标：<生产库 ❌ / 后台 ❌ / root ❌> —— 别拿中间成果冒充

## 1. 恢复步骤（照抄）
1. `sed -n '<start>,<end>p' STATUS.md` 看最后两轮 + `cat HANDOFF_<date>.md`
2. 起监听：`bash <script>` → 验 `ss -lntp | grep <port>`
3. 重建定时任务（定义备份 `<case>/cron_jobs_backup_<date>.json`）：
   - `<script>` → 每 <N>m（作用）
   - ...
4. 关键窗口任务：`<command>`（**只能 <UTC 窗口> 跑**）
5. 数据面自检：`<command>`，期望 `<预期响应>`

## 2. 主线优先级（按序打）
1. <最高可行性> —— 卡点：<已知阻塞>
2. ...
N. <需要用户点头的（社工/破坏性）> —— **必须用户明确同意**

## 3. 明确别再做的（已证死）
- <方向 + 判死依据>

## 4. 关键文件索引
- 客户端/脚本：`<path>`
- 账号/票据：`<path>`（权限 600）
- 测绘产物：`<path>`
- 交付物：`<path>`
