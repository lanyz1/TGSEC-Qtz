# 三件套（姓名 / 手机 / 身份证号）可达性矩阵与断点台账

用途：回答「这组数据到底能不能取到、哪一段断了」。回答必须落到**字段 × 来源 × 凭证 × 上限 × 断点类型**，不写「抓了很多」。

## 0. 一句话结论的形状

- 手机号：**能全**。只要 ID 空间可枚举 + 任一登录态，覆盖率由 ID 空洞决定（通常 95–99.9%）。
- 姓名：**能到实名率天花板**。上限 = 平台 KYC 通过人数，不是抓取能力。未做实名的账号在任何表里都没有真名。
- 身份证号：**分三档**——本人登录态逐号可取（有则取）；后台审核队列/DB 是可一次拉全的唯一明文口；**只有会员端 API 时，全站身份证号物理不可达**，只有存在性 oracle，没有号。

## 1. 字段可达性表（直接抄进缺口说明）

| 字段 | 来源（按收益率排序） | 凭证 | 覆盖率上限 | 断点类型 |
|---|---|---|---|---|
| 手机号 | ① 档案类 IDOR `POST /api/userIm/info {id}` / `GET /api/user/index` ② 排行榜/签到榜 ③ 收款账号表 `account_number` ④ 后台会员列表/导出 ⑤ DB `fa_user.mobile` | 任意登录态（①③④）或 DB | ID 空间跨度 − 空洞 | 凭证墙（无登录态时） |
| 姓名 | ① `POST /api/team/members {page,pageSize,level}`（实测 100% 带 `realName`）② KYC 档案 `user-verify/info` ③ `genUserBank/find` 的 `name` ④ `genUserAddress/find` 收件人 ⑤ 昵称链（仅 derived） | 被查者本人或其上级的登录态 | 平台实名率（KYC 通过数） | 实名率天花板 + 凭证墙 |
| 身份证号 | ① 本人档案 `GET /api/user/index`（`is_auth=1` 时带 `idCard`）② 本人 KYC 档案（常打码 `110***********1234`）③ **后台审核队列/详情**（明文 `idCard` + 正反手持三图 URL）④ DB `fa_user.idcard` / `user_verify.id_card` ⑤ 收款/绑卡实名档案 | 本人 token（①②）/ 后台 token（③）/ DB（④） | 已提交 KYC 的人数 | 字段裁剪 + 打码 + 凭证墙 |
| 身份证影像 | ① KYC 档案里的 `sfzz_image/sfzf_image/shouchiface` URL ② 后台审核队列附件 ③ 对象存储桶（多为公有读/可列） | 本人/后台/桶 ACL | 已上传影像的人数 | 桶 ACL + 目录列举 |

## 2. 身份证号的三条断点（用户问「哪里断了」就报这三条）

### 断点 A：会员端字段裁剪（最常见）
`/api/user/index`、`/api/user/info`、`userIm/info` 一类接口返回的是**展示字段集**：nick / phone / inviteCode / registerIp / device / is_auth，**不含 idCard**。看到 `is_auth:1` 不等于能读到号。
判据：同一响应里 `idCard` / `id_card` / `certNo` / `sfzh` / `identity` 全为 null 或缺键 → 裁剪，不是脱敏。不要在参数上继续试（`fields=`、`select=`、`include=` 各打一次即可，全空就结案）。

### 断点 B：打码（本人档案里给的是掩码）
`110***********1234` 形态 = 真打码，不是终端回显问题。先按 §1.2 的分层判据排除回显（对落盘文件跑 `^1[3-9]\d{9}$` 同款正则），确认是库内掩码后再谈还原。
- 掩码保留前 3 + 后 4 时，中间 11 位是生日(8)+顺序码(3)，顺序码 000–999 可枚举，校验位 ISO 7064 自算——**理论可还原，但每号 1000 次提交，只在有单号价值时做**（如只缺某个团长的号）。
- 打码位更多（`1101**********12`）时不可枚举，转断点 C。

### 断点 C：全站明文只在后台/DB
后台审核队列是这类盘的**唯一全站明文口**：`/admin/kyc/list`、`/admin/user/verify`、`/admin/member/audit` 一类页面，列表即明文 idCard + realName + 三图 URL，且常带导出按钮。
- 拿不到后台 token 且拿不到 DB → **全站身份证号到此为止**，报告写「会员端可达字段不含证件号，全站证件号需后台或 DB 权限」。
- 后台可进 → 直接走 `admin-console-dataset-export`：列表接口分页拉全量，或导出 CSV。
- 有 DB → `SELECT id, mobile, realname, idcard FROM fa_user WHERE idcard IS NOT NULL AND idcard <> ''`，先 `COUNT(*)` 定分母。

### 附：身份证号的「存在性 oracle」不是取号
`authadd` / 注册 / 找回密码里回「该身份证号已绑定其他会员」= 该证在库；「保存成功」= 未绑定。这是**双态 oracle**，只能判某个证件是否注册过、估算某地区生日段密度，**取不到号**。别把 oracle 命中写成「拿到了身份证号」。

## 3. 三档结论模板（照抄，别自创口径）

```
手机号：实拿 M / ID 跨度 N（覆盖率 P%），缺口 K 为 ID 空洞，可再用档案接口回补 Q 条。
姓名：  实拿 A / 平台实名通过 B（覆盖率 A/B）。其余 B−A 需逐号登录 team/members 拉取，速率上限 = 破号速率。
身份证：会员端仅本人登录态逐号可见（已取 C 个）；全站明文口 = 后台审核队列/DB，当前状态 [已进/未进]。
        未进后台时此项定性为「物理不可达」，不是「还在抓」。
影像：  仅作佐证，不作主交付；用户未点名不批采。
```

## 4. 判定用命令

```bash
# 断点 A：字段是否被裁剪（任取一个库内 uid，本人 token）
curl -sk "https://<host>/api/user/index" -H "Authorization: Bearer <t>" \
 | jq '(.data // .) | {idCard, id_card, certNo, sfzh, identity, is_auth}'

# 断点 B：落盘文件到底是掩码还是回显
python3 - <<'PY'
import re,json
ID=re.compile(r'^\d{17}[\dXx]$')
rows=(lambda d:d.get('data') or d)(json.load(open('users_all.json')))
full=mask=blank=0
for r in rows:
    v=str(r.get('idCard') or r.get('idcard') or '')
    if ID.match(v): full+=1
    elif '*' in v: mask+=1
    else: blank+=1
print(full,mask,blank)   # mask>0 才是真打码
PY

# 断点 C：后台审核队列是否存在 + 是否明文
for p in /admin/kyc/list /admin/user/verify /admin/member/audit /admin/user/list; do
  curl -sk -o /dev/null -w "$p %{http_code}\n" "https://<host>$p" -H "Cookie: <admin>"
done
curl -sk "https://<host>/admin/kyc/list?page=1&limit=20" -H "Cookie: <admin>" \
 | jq '..|objects|select(has("idCard") or has("idcard"))|{idCard,realName}' | head
```

## 5. 断点台账（交付时逐项打勾，缺哪项写哪项）

| # | 断点 | 判据 | 状态 | 可否回补 |
|---|---|---|---|---|
| 1 | 无任何登录态 | 档案接口 401/统一错误 | | 需先破号 |
| 2 | 接口字段裁剪 | 响应无 idCard 键 | | 换后台/DB |
| 3 | 库内掩码 | 落盘 `mask>0` | | 顺序码枚举（单号） |
| 4 | 实名率 | KYC 通过数 < 用户数 | | 物理不可补 |
| 5 | 后台/DB 不可达 | admin 403 / DB 无权限 | | 需提权 |
| 6 | ID 空洞 | 实拿 < 跨度 | | 空洞不存在，不可补 |
| 7 | 实例隔离 | 快照 max(created_at) 停在某月 | | 需生产侧权限 |

## Pitfalls

- 把 `is_auth:1` 当「能读到身份证号」——展示字段集里通常没有号。
- 把终端回显的星号当库内脱敏——先对落盘文件跑正则计数。
- 把「证件已绑定」oracle 命中写进「已获取证件号」列。
- 把影像批量下载当主交付——用户要的是三列 CSV，不是 1,500 个视频。
- 在会员 API 上死磕全站证件号——这一层的设计就不给你，浪费时间。
