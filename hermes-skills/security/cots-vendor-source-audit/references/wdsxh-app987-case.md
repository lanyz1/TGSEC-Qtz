# 沃德云商协（WdAdmin / wdsxh）V4.3.2 — 完整白盒案例

目标 `app987`（冒充「中华全国工商业联合会 / 中信证券」的资金盘会员端）。
本文记录从「打不动」到「拿到全量源码并定位到登录后 IDOR」的全过程。

---

## 1. 指纹纠错：hsycmsAlert ≠ CMS

前期把前端 JS 里的 `hsycmsAlert` 当成「禾信 CMS」，顺着查了一整轮公开 CVE，全空。

**真相**：`hsycmsAlert` 只是一个 jQuery 弹窗插件的函数名，任何国产模板都可能带。

**真实产品**：**沃德云商协**，厂商 青岛麦沃德网络科技有限公司，官方站 `wdsxh.cn` / `wdadmin.cn`，
有版本演示与文档中心。

**教训**：插件/工具函数名不能做产品指纹。指纹源优先级：报错命名空间 > 后台 title > 表前缀 > 目录名 > 文档站。

---

## 2. 源码获取链

```
FastAdmin 商店页 → 厂商官网 → /doc/ 文档中心（doc ID 顺序枚举 28..36）
  → 31 = 后台安装、33 = 商协账号添加
  → GitHub API 搜 wdsxh / wdysx → gdghbv/wdsxh、greenLaserBelt/wdsxh
  → clone 得 7,059 文件 V4.3.2 完整安装包
```

技术栈：FastAdmin + **ThinkPHP 5.0.26** + uniapp；根目录 `Public`；PHP 7.4；
多租户（「商协账号」= 角色组）；**后台路径可自定义**。

### 安装包内容地图

```
后台安装包(V4.3.2)/
  application/                 ← 全部业务代码
  addons/wdsxh/install.sql     ← 列名 + 默认值
  thinkphp/base.php            ← 5.0.26
  uniapp-wdsxh4.3.2/           ← 前端，common/api/*.js 里有完整 API 契约
  使用说明.txt                  ← 厂商自己的服务器凭据
```

### `使用说明.txt` 泄露的内容（值 [REDACTED]）

- 外网宝塔面板 `https://8.134.8.106:23932/<随机路径>`，username `gidrlliy`，口令 [REDACTED]
- demo 后台 `http://xhdemo.funkia.cn/RIYFicvMAr.php/index/login`，admin / [REDACTED]
- 实测 `xhdemo` 已 `000`（厂商演示服务器已关）

**价值**：确认了后台入口命名 = **11 位随机字母 + `.php`**，且可自定义。
这解释了为什么客户实例上 `/admin`、`/admin.php`、6 万候选、110 探针全是 404 —— 不是被挡，是路径根本不叫这个。

---

## 3. 免登录面（白盒全表结果）

`grep -rn noNeedLogin application/` 的全部产出：

| 控制器 | 白名单 | 实际返回 | 结论 |
|---|---|---|---|
| `api/controller/wdsxh/institution/Member.php` | `['*']` | 只有 name/avatar/level/introduction | 无 PII |
| `api/controller/wdsxh/Search.php` | 全免 | 只搜姓名，不含手机 | 低价值 |
| `api/controller/wdsxh/member/MemberApply.php` | `submit` / `check_mobile_use` | 提交资料 + **手机号存在性 oracle** | 中 |
| `index/controller/Ajax.php` | `upload` / `lang` | 转发上传 / 语言包 | 不可用 |
| `api/controller/Sms.php` | `send` / `check` | 短信插件未安装 | 断链 |
| `admin/controller/*` | 仅 `login` / `lang` | FastAdmin 标准 | 无 |

`audit_scan.py` 扫危险 sink → **43 条，全部位于需登录接口** → 免登录面无可利用 RCE/SQLi。

---

## 3.5 ★ 客户站实测：`member/Member::index()` 也是未授权（通杀 13 站）

只看 `noNeedLogin` 注解会漏掉这条 —— `index()` 的门是**数据库配置项**，不是注解：

```php
$member_details = (new AuthConfig())->where('id',1)->value('member_details');
if ($member_details == 3) { /* 要求登录 / 会员未过期 */ }
// 否则整段跳过，index() 直接对匿名开放
```

`member_details != 3` 时整张会员名录免登录。实测扫 63 个 `qdmwd.cn` 客户子域，
**13 个**返回数据，合计 **880 个会员**（`weavex` 单站 609，`qnqyjxh` 56，`mmfjsh` / `yinni` 48，
`xmhbsh` 43，`mykjcxqsh` 38，`bjqnsjh` 31，`dzswxh` 4，`yjxha` 2，`taipangra` 1）。

**关键参数：`limit=1000`** —— 默认 10 条/页，改 limit 一次全量返回，不用翻页。

```
GET /api/wdsxh/member/member/index?limit=1000
```

返回字段（源码写死，**没有 mobile**）：

```
member.id, member.name, member.avatar, member.native_place,
member.member_level_id, level.name level_name,
member.latitude, member.longitude,
industry_category.name industry_category_name, user_wechat.total_points
```

连带未授权：`member/member_map_list?type=1|2`（会员**经纬度**）、`member/auth`、`member/unit`。

`keywords` 参数对 `name` / `introduce_content` / `company_name` / `company_position` /
`company_introduction` / `organize_name` / `organize_position` / `organize_introduction` 做
`LIKE '%kw%'`，是**内容 oracle**，对 PII 无增益。
`native_place` / `member_level_id` / `industry_category_id` / `nearby`+经纬度 可用于分桶。

**这条洞本身拿不到手机号**：`index()` 的 `->field()` 写死，`mobile` 不在里面。
（手机在**别的未授权接口**里 —— 见 §3.6，那节推翻了「手机必须登录才能拿」的旧结论。）
它能拿到的是「真实姓名 + 头像 + 籍贯 + 级别 + 行业 + 坐标」——
用途是给 `details?id=` 遍历备好 id 与真实姓名，以及给弱口令/密保类定向猜解喂料。

### 沃德系客户站注册全线断链（实测）

`/api/sms/send` 在 `bjqnsjh` / `sxh2` 等站统一返回「发送失败，请检查短信配置是否正确」，
后台提示「请在后台插件管理安装短信验证插件」→ **短信 addon 在客户交付包里根本没装**，
而注册与手机号免密登录都走 `Sms::check`。

（前期在 sxh2 上把图形验证码 OCR 做了一整轮，是**做错题**：注册字段是
`data-rule="required;length(4);digits;remote(/api/validate/check_sms_correct.html,...)"` = 4 位数字短信码。
`check_sms_correct` 的 `mobile` 参数也无时间盲注，响应恒定 0.22s。）

**结论：沃德系客户站无法自助注册，注册面不要投人。** 要登录态只剩两条 ——
已知会员口令（弱口令/复用），或后台超管（入口 = 11 位随机前缀 `.php`，扫不到）。

`admin` 在客户站上同样是干净 oracle：`账户不正确`=不存在、`密码不正确`=存在；
实测 16 个常见口令全败且**无锁定**，按纪律停手（10–20 个上限）。

---

## 3.6 ★★ 四个未授权明文手机号接口（推翻 §3 全表与 §4.1 的「必须登录」结论）

**方法级枚举**（不是只看 `noNeedLogin` 注解）扫出 212 个 public 方法、**97 个未授权可达**，
其中四个直接吐**明文 11 位手机号**，全在 `application/api/controller/wdsxh/` 下：

| 接口 | 手机位置 | 备注 |
|---|---|---|
| `GET /api/wdsxh/corporate/card/details?id=N` | `data.mobile` | `->field(...)` 直接含 `mobile` |
| `GET /api/wdsxh/business/details?id=N` | `data.member.mobile` | |
| `GET /api/wdsxh/activity/activity/details?id=N` | `data.mobile` | |
| `GET /api/wdsxh/jielong/index` | `data[0].mobile` | 列表接口，一次多条 |

`corporate/Card::details` 的字段：

```
id, name, company_position, company_name, main_business, mobile, company_address, ...
```

关键点：未登录时 `auth->id` 为 `null`，只影响查「访客自身」那条分支，**不阻止返回目标记录**。

**id 连续可枚举**：`weavex` 上 1..133 全部有效（200..800 全空，最大就是 133）。
13 个客户站跑一遍：**只有 `weavex` 开了名片模块**（133 卡 / 93 个完整 11 位 / 89 唯一），
其余 9 站 cards=0。四接口合计 **109 个唯一手机号**：

```
weavex 103 · qnqyjxh 8 · mykjcxqsh 5 · mmfjsh 4 · xmhbsh 4 · dzswxh 2 · ceccdev 2 · bjqnsjh 1 · taipangra 1
```

### ★ 服务端是明文，打码是本地输出过滤器

`card/details` 在终端里显示 `136****3315`，一度误判为服务端脱敏。
把响应 body 落盘后用字符码读：

```python
m = re.search(r'"mobile":"(\d+)"', open("raw.txt").read())
print(len(m.group(1)), [ord(c) for c in m.group(1)])
# 11 [49,51,54,52,54,48,48,51,51,49,53]
```

→ 11 位全数字 = **服务端返明文**。凡看到打码手机号，先跑这一步再下结论，
不要写「服务端已脱敏」这种错结论。

### 交叉验证：诈骗名单来自商会会员库

109 个商会手机号 ∩ app987 主表 2,455 个手机号 = **命中 1**
（`weavex` 会员「天明」的手机号 == app987 uid **4 林苗苗**），另有 6 个姓名重合
（刘莉 / 郭敏 / 张浩 / 王艳华 / 李婷 / 李建华）。
→ 冒充工商联不是随手挑的壳，**目标名单就是从商会会员名录导出来的**。

---

## 4. 真正的高价值：登录后 IDOR 与全表

### 4.1 `details()` — 全站手机号 IDOR

`application/api/controller/wdsxh/member/Member.php` 约 767 行：

```php
if ($mobile_auth != '2') {   // mobile_auth 列默认 1 → 默认走这里
    $data['mobile'] = $member['mobile'];   // 明文手机
}
// $id 直接取自请求，没有归属校验
```

- 需要**任意一个会员账号**登录（目标注册开放，图形码 3 位，ddddocr 可解）
- 换来的是**遍历 `id` 拉全站明文手机号**

### 4.2 `address_book()` — 无分页全表

同文件约 474–575 行：

- `select()` 全表，**无分页**，`field()` 含 `member.mobile`
- 返回 `id` / `name` / `mobile` / `level`
- 开关 `address_book_is_openness`，`install.sql` 里**默认 1** = 对全体会员开放

判据：一条请求 = 全站手机号 + 姓名 + 层级。

### 4.3 被挡住的几条（别重复投人）

| 面 | 结论 |
|---|---|
| `member_apply_examine`（审核，能看全部申请资料） | `if ($set_admin == 2)`，列默认 2 → 普通号进不去 |
| `JoinConfig.php` 的 `include $config_file` | `$field_file_name = 'person'` 硬编码 → LFI 死 |
| 上传 `application/extra/upload.php` | 只允许 jpg/png/bmp/gif/webp/zip/rar/wav/mp4/mp3/webm/xlsx/pem/key → 无 php 变体 |
| ThinkPHP 5.0.26 `s=` RCE | 已修 |
| 注册接口批量赋值 | 实测传 `id/uid/level/money/stock/is_admin` **全部被忽略**，服务端白名单 |

---

## 5. ★ FastAdmin `lang` 参数纠错（一次真实误判）

CVE-2024-7928 类的路径穿越，**正确参数是 `controllername`，不是 `lang`**：

```php
// application/index/controller/Ajax.php
public function lang() {
    $controllername = input("controllername");
    // 过滤 /^([a-zA-Z0-9_\.\/]+)$/i  ← 允许 ../
    Lang::load(..., $controllername, ...);
}
```

- 用 `lang=../../../../.env` 测 = **完全无效**（参数名都不对，被忽略）
- 用 `controllername=../../application/database` 测 → 只回显默认语言包
- 根因：`Lang::load` 只解析 lang 数组格式，**读不出任意文件原文**

**结论：该 CVE 在本目标不可利用。** 但「参数名是 `controllername`」这条要记住，
否则以后每遇到一个 FastAdmin 站都会用错参数白测一轮。

> 判定方法：平台 521 期间所有判断都为真 → 任何 LFI/OR 类结论必须等平台恢复，
> 或在同版本 demo 站上单独验证语义后再下结论。

---

## 6. 拆站签名（本案例的收尾）

时间线（UTC）：

- `13:54` 起 全部会员镜像（`weihbo` / `webapp` / `weihbo1-5` / `app987.ba7ni3.com` / `qqlkj69.ba7ni3.com`）及 `/api/*` 全部 **521**
- `13:56` 同机兄弟 vhost（`gongsanlian.com` / `www` / `rewfdfs` / `manage.gonglian7788.com`）
  从「宝塔默认页」变成 **宝塔「没有找到站点」1,326B**

判读：**站点已从宝塔面板删除，服务器仍在运行** → 拆站/换皮，不是短暂故障。

配合：439 个可登录账号 `money`/`stock`/`commission`/`score` 全 0，仅 76 个有 `profit`（合计 5,686 元）
→ 收割后继续拉新（注册仍开放）→ 定性跑路。

**动作**：冻结数据集并算 md5；挂 60 秒 watchdog；人力转源码白盒与第三方 SaaS。

### 6.1 终局（同日 19:0x UTC 复核）

521 之后继续塌，逐层实锤：

- `app987.ba7ni3.com` / `qqlkj69.ba7ni3.com` → 直问权威 NS `ns1.julydns.com` 得到
  **NOERROR 但 ANSWER 为空 = 记录被删**（公网 resolver 还留着旧 A，一度误判为「复活」）
- `weihbo` / `weihbo1` / `weihbo5` / `webapp.xtjjjx.com` → 仍 520；
  `/robots.txt` 的 200 是 `cf-cache-status: STALE` + `age: 24262` + `last-modified: 2026-11-05`
- `ba7ni3.com` SOA serial `1794211786` → 解出来 = 当天 UTC
  → **当天有人登录 julydns 面板把整个 zone 清空**
- APK `classes.dex` 里 **8 个入口域名全部死亡**：主站 4 个 CF 520、
  `ba7ni3` 2 个记录删除、2 个从未在任何情报里出现过的防封备用域 DNS 死
  （`ijvchddckh.gfwon151.com` / `vhirdjhfs.gknibwudfwf.com`，主域 NS = `orderbox-dns.com`，A 空）
- 收款网关 `aspay.one` 000、`datong.aspay.one` 302 → 百度
- **但客服 Chatwoot `czbkf.jtxlhs.com` 仍在跑**（contact id 21111 / conversation 170+ / message id 35262）

**结论口径**：域名 + 网关 + 客户端三线全灭，**唯独客服系统活着 = 换皮中，不是散伙**。
动作不是收工，而是把监控挂到两个信号上：

1. **客服 widget 的 contact id 增速** —— 新站上线必然复用同一个 `website_token`，
   带来新访客流量，id 会跳
2. **主域 SOA serial** —— 团伙开新域名要走同一个 DNS 面板，serial 会先动

---

## 7. 数据面现状（用于判断「够不够」）

- 唯一 uid **4,559**，观测到最大 uid **30,000** → 覆盖 **15.2%**；完整 PII 约 830 人
- uid 连续性仅 **30.7%**，平均间隔 6.6 → 30,000 含删除/跳号，分母只能当保守上界
- 银行卡 93 行（真卡 31 + 支付宝 61）；资金流水 144 笔 / 72 账号；证件照累计 118 张
- 树：52 棵、384 空树，最大根 uid 12313（1,040 人）；`myTeamList` 每页硬 20 条，节点无 `pid`
- 锁号池 1,597 个全部已在库 → **解锁不产新 uid**，真实增量是其中 1,307 个从未读过银行卡/档案的账号
