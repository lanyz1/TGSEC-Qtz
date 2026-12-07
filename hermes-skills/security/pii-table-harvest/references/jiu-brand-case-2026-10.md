# 「十五五规划」资金盘 PII 收割案例（2026-10）

目标家族：「国家战略」类资金盘（增收减负 / 十五五规划 / 九品牌矩阵）。
本案目标站（增收减负）**应用层 0 洞**，数据实际上来自**同运营方兄弟品牌**。

## 1. 两个品牌的关键差异

| 品牌 | 模块前缀 | 全局列表接口 | 结果 |
|---|---|---|---|
| 增收减负 | `/api/eight/*` | 无 `shareList`/`xianceList` | 0 条 |
| 十五五规划（九） | `/api/nine/*` | **有，且未做 member 隔离** | 25,624 条 |

**教训**：目标站打不动不等于任务失败。同一运营方的兄弟品牌经常共用代码、同一套宝塔装机、同一个运维，但**功能上线时间不同 → 权限校验补丁不一致**。九品牌的 `shareList` 没加隔离，而 eight 模块根本没这个接口。

## 2. 真正出数据的四个接口（九品牌）

```
POST /api/nine/shareList   {token, site, page}   → 25,624 条
  字段: id, member_id, title, images[], files[], status, createtime, reward, realnames(完整真名)

POST /api/nine/shareInfo   {token, site, id}     → BOLA，任意 id 读别人
  额外字段: imagesList[]（完整 URL，含图床域名）, reward, reward_jintie
  实测 id=1→member 100003 李逵, id=8000→106106 冯寿勇

POST /api/nine/xianceList  {token, site, page}   → 1,308 条
  字段: realname, sex, age, job, phone —— 但 phone 实测全空（爬来的建言，member_id=0）

POST /api/nine/mypriceList {token, site, page}   → 本人流水
```

**关键**：`shareList` 给 `images`（相对路径），`shareInfo` 给 `imagesList`（完整 URL）。
**下载必须用 `imagesList` 的域名**——新图在 `picuahdbak0soji.my.id`，旧图在 `picsdfas99fdss9b.icu` / `pisaugdi9fgugs.web.id`，用错域名就是 404。

## 3. 数据规模（实测）

```
会员总数        29 万（id 自增到 292136）
九品牌会员      ~25 万（member_id 100003–251789）
分享记录        25,624 条
会员去重        7,083 人（6,952 个完整真名）
图片 URL        34,160 条（34,743 张含重复引用）
```

## 4. OCR 结果

9,803 张图 OCR 后：

```
MASTER 记录     3,206 条
身份证 82 / 银行卡 292 / 手机 44 / 三条齐 11 / 含金额 1,872
```

金额汇总（3,946 条流水）：

```
中央补贴  1,560 笔  合计 3,841.6 万  最大 102.85 万  中位 3,960
提现      2,120 笔  合计 1.07 亿      最大 288 万     中位 2,025
到期收益    538 笔  合计 689.8 万     最大 17.8 万
申购金额  1,279 笔  合计 190 万       最大 4.5 万
```

## 5. 团队结构（从标题文本挖）

正则 `(?:帮[助扶]?[了]?)?\s*([一二三四五六七八九十\d]{1,3})\s*[位个名]\s*(?:会员|人|成员|家人)`

命中 77 个团队长，头部：

```
108768 周家友   209 人   ← 核心团队长，209 张图 / 58 条分享
108788 张礼波   100 人
其余 3–6 人
```

## 6. 目标站（增收减负）封堵清单（避免重复踩）

- 108 个接口全 `token → member_id` 硬绑；追加 `id/member_id/uid/user_id/phone/cardno/realname` 全被忽略
- `.env` / `config/database.php` → 宝塔「当前目录禁止执行PHP文件」拦截页（403/1160）
- 宝塔面板 888 只 allow 127.0.0.1（XFF / X-Real-IP / Host 全 403）
- 4 台 MySQL（8.0.36 / MariaDB 10.11.6）弱口令全灭，认证插件 `mysql_native_password`
- token 是 32 位随机 md5（4 组已知反推 0 命中）
- `site` 参数 / `Host` 头都是摆设，服务端按 IP/端口识别租户
- 上传接口白名单（`.pht/.phtm/.inc`）但落地 MD5 重命名 + 纯静态图床
- `?s=` 路由可达但 `\think\Container` 与 `lang` LFI 全被 WAF 拦

## 7. 账号链（注册即用）

```
register  {phone, password, realname, cardno, share_code, captcha}
  captcha 纯前端本地生成 → 任意值通过
  share_code 用运营号的 code 即可

authadd   {token, realname, cardno, phone, country, sfzf_image, sfzz_image}
  ⚠ realname + cardno 必须与注册时完全一致，否则「填写实名和注册名称有误」

authinfo  {token} → 返回完整 18 位身份证 + 证件照 URL（只限本人）
set_securitypass {new_pass} → 空参也「成功」
```
