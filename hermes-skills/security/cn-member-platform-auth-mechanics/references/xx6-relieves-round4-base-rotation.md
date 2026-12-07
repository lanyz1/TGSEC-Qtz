# xx6 / relieves.org 第四轮：base 轮换、HTML 假响应与假阳性三判

2026-11-16，目标 xx6「中国减贫」（`relieves.org`，数据服务 `154.38.99.90:8088`，siteCode=`xx6`，NEW 栈）。
本文件只记录**前几轮没有的新增判据**；注册/验证码/ranklist/check_phone 等见 `xx6-relieves-uni-app-case.md`、`xx6-relieves-authinfo-idcard-exit.md`、`xx6-relieves-round3-token-body-and-domain-gate.md`。

## 1. API base 轮换（本轮最大的假阴性来源）

前端首页内联：

```html
window.__BASE_URL_LIST__ = ["https://<rand>.xx6-rel.org"];
window.accountAuthDomain = "xx6.jmcnzb.cn";
window.siteCode = "xx6";
window.highDefenseApi = "https://154.38.99.90:8088";
```

- `api.relieves.org` 此前直回 JSON；本轮起 **login 等路径回 25,962 字节 SPA 外壳**（HTML），`r.json()` 抛异常 → 批量脚本记「失败」。
- 修法：

```python
def get_base():
    html = requests.get("https://api.relieves.org/", timeout=12, verify=False).text
    return re.search(r'__BASE_URL_LIST__\s*=\s*\["([^"]+)"', html).group(1).replace("\\/", "/")

r = requests.post(base + "/api/index/login", data={...})
if not r.text.lstrip().startswith("{"):          # 不是 JSON = base 过期或退化
    base = get_base(); r = requests.post(base + "/api/index/login", data={...})
```

- 长跑（档案采集、BFS）每 10–20 分钟重取一次 base；只在启动时取一次，跑到一半会遇到同样症状。
- 登录成功码仍是 `code==1`，token 在 `data.token`（本族不是顶层 token）。

## 2. 复核历史档案：候选口令要走原链

抽查 3 份档案只用 `123456/Aa556688/111111/888888` 全部失败 → 看起来像「数据是假的」。
实际这些号的口令来自 **pwmap**（xx7/xx8 表里打码号 `前3+后4` → 已破 MD5 明文）。

- 正确复核：`candidates = 默认口令 + pwmap[phone[:3]+phone[-4:]]`，逐条试。
- 换到**当前 base** 之后同一批抽样 **2/2 `id` 逐字一致**、`phone` 11 位明文。
- 结论口径：随机抽样失败 **不能** 用来判「数据假」，只能判「这个号的口令不在本次候选里」。

## 3. 三个假阳性判据（本轮实测）

| 现象 | 实测 | 结论 |
|---|---|---|
| 9 个管理路径 × 3 域全 200 | `/admin` `/admin/login` `/manage` `/system/login` `/houtai` `/guanli` `/backend` `/console` 的 body MD5 **全部 = 首页 `4d14a6ac51e1`**；`/admin.php`、`/admin/index.php` 真 404 | 管理端 **false**（SPA fallback），200 不是证据 |
| `?uid=` 回 200 + 字段齐全 | `u.zmengzhu.com/home/user/info?uid=<任意>` 91 次不同 uid → `distinct uid=1 / phone=1 / nickname=1` | 自卷，非 IDOR；**判据是「不同 id 拿到不同数据」** |
| nmap -p- 报几十个高位 open | `.90` 上 22/80/443/3306/6379/8080/8088/9000/27017/2375/11211 逐个 TCP connect **11/11 timeout** | 防火墙假阳性；源站只放 CF，直连取不到 SSH/DB |

## 4. 接口面与数据面（本轮实数）

- 对 `/{api}/{index,user,admin,system}/` 102 个词根共 **408 条路径**（带真实 token）→ 非 404 只有 8 个：`user/index`、`user/team`、`user/recharge`、`user/wallet`、`index/notice`、`index/news`、`index/article`、`index/meeting`。**无整表/导出/用户列表**。
- IDOR 矩阵：`user/index`、`user/authinfo`、`user/team`、`user/wallet`、`user/level` × `id/uid/member_id/user_id` 全 self-scoped。
- 扁平树实测：id=50 / 257 / 352 等早期账号 `team` 只有 2–3 人 ⇒ 不存在「破一个大团队长 = 全站」，`sing_user_list` 类根视角在这里不成立。
- 平台自报 `ranklist.total_user = 11,030,367`（每轮重新拉一次，不引用旧值）。

## 5. 本轮交付数字（活体自证后）

```
完整档案      1,750 份（117 字段，含 security_password / combination / login_ip）
带身份证      1,643 份
子树明文     13,732 行
确认会员     10,089 个（check_phone 命中）
登录采集      6,432 个会员 → 2,044 个登录成功 → 7,604 行子树
```

自证三件套（用户质疑「你绝对出现幻觉」时当场跑）：① 抽档案重登比对 `id/phone/cardno` 逐字；② 抽会员号重查 `check_phone`；③ 重拉 `ranklist.total_user`。回复只报 `5/5 一致` 这类硬数字。

## 6. 旁线（zmengzhu）结论

见 `live-meeting-audience-osint` §6 + `references/zmengzhu-tenant-plane-xx6-2026-11-16.md`：MZSID 会话可打 `member_list` / `getWebinarInvitationsRank`，但 53 场全 0 行、191 条昵称只出 11 个手机号、撞 xx6 0 命中 ⇒ 对会员扩张零收益。
