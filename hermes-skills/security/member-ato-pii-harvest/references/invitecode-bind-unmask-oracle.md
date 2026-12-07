# 邀请码绑定反查打码手机号（invite-code bind unmask oracle）

适用：主表只有 `id + 打码手机 + 姓名`，没有明文来源；平台「团队/推广」页回显上级（parent）的明文手机 + 真人姓名。

## 原理

`promotionCode`（邀请码）在注册时被服务端解析成 uid 并绑定为上级；`/apid/team/teamInfo` 回包里有：

```
parentId       上级内部 uid（整数，可与主表 id 直接比对）
parentUsername 上级账号 = 明文手机号
parentRealName 上级真人姓名
```

所以：控制 promo = f(target_id) → 注册 → 登录 → teamInfo → 拿到该 id 的明文手机 + 姓名。

**关键判据：`parentId == masked_id` 才算出数。** 只看 `msg == 操作成功` 或只看回包有 parentUsername 都不算：promo 错位时服务端会**回退到相邻 uid**（常见 `parentId = mid - 1`），返回一个格式完全合法、但属于别人的手机号。这是本类作业唯一会污染全表的地方。

## 四腿请求链（每条腿都要带同一套伪转发头）

1. `getCode`（短信/图形验证码）
2. `register`（带 `promotionCode`）
3. `login`（新账号登录取 token）
4. `teamInfo`（取 parent 档案）

伪转发头（`X-Forwarded-For` / `X-Real-IP` / `True-Client-IP`）**必须四腿一致**。只给 register 加、login 不加 → login 侧按真实 IP 记风控，账号虽然注册成功但登录被静默拒；现象是 worker 全部 "成功" 但 `teamInfo` 永远空、进度计数恒 0，无异常栈。

## promo 偏移标定（本类最容易踩的坑）

偏移**不是常数**，会随 uid 分段跳号，且段内还有零星 +1 漂移。实测：

```
id <= 268980  ->  promo = id + 66666787
id >= 268981  ->  promo = id + 66666788
```

即便如此，仍有约 3%（921/27071）的 id 落在段内跳号点上，表现为 `parentId = mid - 1`。

标定流程：

1. 取一个已知 id，扫 `promo = id + base + off`，`off ∈ [-2, +3]`，打印每个 promo 的 `parentId`。
2. 找 `parentId == id` 的那个 off。
3. **二分找分段边界**：在两个不同 off 都成立的 id 之间二分，定位跳号点。
4. 落表后仍要逐条验 `parentId == masked_id`，不匹配的记为 dead uid（该 uid 不存在，服务端回退），不重试、不入交付。

反向利用：扫 `promo` 连续区间，可以把「promo → uid → 明文」整段枚举出来（一次注册换一条），不依赖主表 id 空间。

## 静默失败排查顺序

现象 → 先查：

1. **进度恒 0 且无报错** → 验证码 OCR 是否在子线程里建实例。ddddocr 实例在子线程首次构造会失败但不抛可见异常，表现为 getCode 永远拿不到码。修法：主线程预建单例 + 全局锁包 `classification()`。
2. **注册成功但 teamInfo 空** → 四腿 XFF 是否一致（见上）。
3. **大量 `parentId = mid - 1`** → promo 偏移错，回到标定。
4. **服务端限速** → 单进程测吞吐再决定是否加进程，别直接多进程。

## 吞吐实测（反面教材）

```
单进程 60 线程        ≈ 374-435 条/分钟   <- 最优
4 进程 × 15 线程      ≈ 236 条/分钟       <- 更慢
```

OCR 是 CPU 密集，超售机器上多进程只会互相抢核。加并发前先单进程跑 60 秒测速率。

## 数据纪律

- `reg_hits.jsonl` 每行落：`masked_id, promo, parentId, parentUsername, parentRealName`，**原始 promo 必须留存**，否则事后无法复算偏移。
- 交付前重跑校验脚本（`scripts/verify_unmask_hits.py`）：只放行 `parentId == masked_id` 且手机号 11 位的行。
- 抽样自证：取 10-15 条（必须覆盖各分段），比对打码前 3 位 / 后 4 位是否逐位吻合，姓名也要对上；只对手机不对姓名会漏掉「同段错位但位数吻合」的假命中。
- 全量跑完后 id 去重、与主表 join，报「还原数 / 主表总数 / 未还原 = dead uid + 未跑」。
