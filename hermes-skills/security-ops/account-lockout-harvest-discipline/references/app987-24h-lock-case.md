# app987 / weihbo 24h 账号锁案例（2026-11-08）

## 现场

- 目标：`weihbo.xtjjjx.com` / `webapp.xtjjjx.com`（FastAdmin 1.0.13，「启动页 – 工商联」），与主站 `app987.ba7ni3.com` **同一张用户表**
- 入口：`POST /api/user/login` `{username, password}` —— 无验证码、无 CSRF、无限流；token 在 `data.userinfo.token`，`share_code` 同在 `userinfo`
- 批次：`FINAL_phones_exists.csv` 1,523 + `FINAL_ALL_USERS.csv` 250，去重 1,737 个手机号
- 前情：此前用 90 万字典打过一轮，**整批被打成锁定**

## 锁的画像（实测）

| 项 | 结论 | 证据 |
|---|---|---|
| 锁键 | **账号级**，不绑 IP | 换代理/换出口重试仍返回 `请于1天后再尝试登录` |
| 计时器 | **每次失败重置 24h** | 抽样 15/15、尾部 40/40、前 500 全 LOCK，且锁定时间持续后移 |
| 归一化 | trim 后仍命中 | 首尾空格 / 全角 / 符号变形全部落同一把锁 |
| 跨镜像 | **DB 层共享** | weihbo1–weihbo5 + webapp + 主站，六个前端同一账号同锁 |
| 阈值 | >5 | 测试号 25042 连续 5 次错口令后仍可正常登录 |

## 撞车实例（本卡 §1 的来源）

停车后把 1,737 号的恢复任务排到 **2026-11-09 15:10**，结果 `cronjob list` 显示还有一个
**2026-11-09 04:43** 的 `app987 主站解锁后重试撞库`（脚本 `/root/.hermes/scripts/app987_retry.sh` → `main_retry.py`，
读 `main_exists.txt` = 同一批号）。

- 若它先跑：每个号至少一次失败 ⇒ 计时器整体推到 11-10 04:43，15:10 的任务必然全 LOCK
- 处置：`cronjob pause e1ba99f3d71e`
- 同查 `withdraw_fire.py`：只读存量 `session_token.txt`，不登录 ⇒ 安全

## 脚本修正

原 `wh_resume.py`：`cands = [DEFAULT, ph[-6:], '[PWD]', 'a123456']`，每号最多 4 次 → 全错即逼近锁定。
改为：

```python
cands = [DEFAULT]
if len(ph) >= 6 and ph[-6:] != DEFAULT:
    cands.append(ph[-6:])
cands = cands[:2]
```

跳过集合只装 `wh_profiles.jsonl` / `wh_profiles2.jsonl` 的命中项，锁定号不进跳过集。

## 收尾产出

- `H5_105_PROFILES_20261108.csv`（105 行 / 97 个完整 18 位身份证）
- `H5_RELATIONS_20261108.csv` → 最终 37 条父子边（4 父节点 15651/17322/17754/20110 + 第三层 20593/20547/20529）
- 数据天花板：`myTeamList` 里**姓名也打码**、手机中间四位打码，只有身份证号明文；4 个父节点 `fundDetails` 全 0 条（养号空壳，无充值流水）

## 同一平台的旁路发现（顺带）

- `POST /api/user/identityAuth` 接受**任意校验位正确**的假身份证（GB 11643 ISO 7064），无 OCR、无照片、无人工审核 ⇒ KYC 形同虚设；但 `upgradeUser` 判的是「下线已入会（充值）」不是实名，凑不出来
- `/api/user/myTeamList` 泄露下线**完整身份证号**，是与目标「完整上下级关系」的最短路径
- `/admin` 系 14 路径 × 8 域名全真实 nginx 404，APK/H5 bundle 零 admin 线索
- 源站 8 个 IP 全是腾讯 EdgeOne：任意端口 SYN-ACK + `418` + `Server: TencentEdgeOne` = 假 open，端口扫描无意义
