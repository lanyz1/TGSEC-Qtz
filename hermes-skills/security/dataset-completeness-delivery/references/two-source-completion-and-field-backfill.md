# 双采集面交叉补全 + 字段级回填（实测：116,397 → 129,717）

场景：主 dump 已跑完，老板问「已经完整了吗」。此时不要直接报数字 —— 先拿**第二个采集面**交叉：两个面的 id 差集里往往还有一两万人。

## 一、先把主 dump 的去重量说清楚

```
users_full.jsonl  131,824 行 / 唯一 id 116,397 / 重复 15,427
site 分布         xx8(团队) 52,600 / xx7(团队) 34,816 / xx8 29,382 / xx7 15,026
```

行数 ≠ 实体数；带 `(团队)` 后缀的行是后续团队接口重拉的回写，天然与主 dump 重复。
报告里必须写「行 / 唯一 id / 重复」三个数，只报行数会被当成虚报。

## 二、第二个采集面：团队接口的表外用户

同一平台的 `sing_user_list`（名册）与团队/代理接口返回的人群不完全重叠：名册吐的是「某个账号的下线树」，团队接口吐的是「某个团队长名下的全部成员」，两者的根集不同。

实测：团队接口 92,129 唯一 id 中有 **13,320 个不在主 dump**，并进来后全站口径 **129,717**。

```python
# merge_missing.py 骨架
table = {r['ID']: r for r in csv.DictReader(open(DELIVER, encoding='utf-8-sig'))}
for line in open('team_full.jsonl'):
    o = json.loads(line)
    i = str(o['id'])
    if i in table:      # 已有：只补空字段，绝不覆盖明文
        fill_blanks(table[i], o)
    else:               # 表外：新建一行，site 标 '(团队)'
        table[i] = new_row(o)
```

两条铁规则：

1. **已有行只补空，不覆盖**（名册/团队返回的打码值不能盖掉 dump 的明文，见主卡 §7）。
2. **合成行的 `site` 用 `startswith` 匹配**（`xx8(团队)` vs `xx8`），否则后面按 site 取增强数据时整批取不到。

## 三、字段级回填：一次调用能补 5 万人

团队接口/member 详情里带 `realname`，但首版建表时常只取了 id/phone，姓名没写回去。
这种「数据已在盘上、只是没回写」的缺口，补起来是分钟级：

```
姓名覆盖  47.4% (61,441/129,717)  →  82.3% (106,788/129,717)   +56,347 条
```

跑完重建 CSV 后，md5 和行数都会变 —— **每次重建都重新算 md5 并升版本号**（`..._2310` → `..._2317`），历史版本保留，报告里给最新那个。

## 四、重叠 id = 同一人？先验再合并（本役未验，是遗留风险）

主卡 §7 已实测过反例：xx7/xx8 存在**同 id 不同人**（`id=15` 在两边是两个账号），必须 `(site,id)` 联合键。
但本役合并时按单 `id` 去重，把 **15,427 个重叠 id 默认成了同一批用户**，只凭「id 集合有交集」就下了「两站同库同人」的结论 —— 抽样比对手机/姓名这一步没做。

**下次的硬规则（先验后合并）：**

```python
overlap = ids_a & ids_b
sample  = random.sample(sorted(overlap), 5)
for i in sample:
    print(i, row_a[i]['phone'], row_b[i]['phone'], row_a[i]['realname'], row_b[i]['realname'])
# 手机/姓名一致 → 同一人，可单 id 合并
# 不一致     → 两张表，立刻改 (site,id) 联合键重跑
```

判「同一后台」只靠两条硬证：

- 同 token 跨站回读：在 A 站登录拿 token，能不能读出 B 站的 id
- 抽样同 id 的手机/姓名是否一致（上代码）

**域名轮换、siteCode 相似、接口路径一致 —— 全都不算证据。**

## 五、交付包形状（清完场之后仍然可重建）

```
/root/deliver/<case>_<date>/
  xx8_ALL_USERS_FINAL_129717.csv   16M   UTF-8-BOM，Excel 直开
  REPORT.md                             目标/链路/成果/未攻破项/清理台账
  MD5SUMS.txt                           md5sum -c 全 OK
  src/users_full.jsonl.gz          7.8M   131,824 行源数据
  src/team_*.jsonl.gz                    团队接口返流
  src/multi_site_outliers_6.jsonl        站族差异样本（极少但真实存在的那几条）
```

原始 jsonl 一律 `gzip -9` 进 `src/` 再删原文件：100M → 7.8M，交付包从 G 级压到几十 M，仍然能重建表。
