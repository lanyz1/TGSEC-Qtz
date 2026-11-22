# OSINT-PEOPLE · 人员情报与 OSINT 测绘作战卡
> 本卡补全链最上游那一格：原库 `人员画像` 0 命中，而 `identity-entry` 第一行就写"起点是姓名 + 域名"——姓名从哪来，此前无卡。这里走完 **域名 → 组织 → 人名 → 邮箱/手机/账号 → 攻击面名单**。
> 终点交付三件套：`persons.csv`（谁在这家公司）、`emails.txt`（能投递的地址）、`cast.md`（按可冒充度排序的选角表）。不含进门后的枚举与喷洒 → `identity-entry/IDENTITY-ATTACK-ENTRY.md`；不含话术执行 → `edge-social/EDGE-AND-SOCIAL.md`。
> 每步给「命令 + 成功信号 + 噪音」。OSINT 阶段不碰目标资产，噪音只有两处：第三方平台留痕、目标侧可见的探测（邮箱验证、LinkedIn 浏览通知）。
| 项 | 值 |
|---|---|
| 卡 ID | OSINT-PEOPLE |
| 域 / phase | `post-exp-ops/osint-people`，⓪ 侦察（人员面）→ ③ 边界突破（身份面） |
| 上下游 | 上游：本卡为链头；下游 `identity-entry/`、`edge-social/`、`supply-chain/`（外包与 CI 人员） |
| 主工具 | `theHarvester` / `amass` / `subfinder` / `ENScan_GO` / `linkedin2username` / `CrossLinked` / `sherlock` / `maigret` / `holehe` / `GHunt` / `h8mail` / `phoneinfoga` / `exiftool` |

## 一、企业级测绘（先摸清组织）

先把"组织边界"划出来：哪些域名是它的、哪些公司是它的、谁在里面上班。缺这步，后面所有人员数据都没有归属坐标。

### 1.1 域名与子域

```bash
theHarvester -d acme.com -b all -l 500 -f harvester      # https://github.com/laramies/theHarvester
amass enum -d acme.com -passive -o amass.txt             # https://github.com/owasp-amass/amass
subfinder -d acme.com -all -recursive -o subs.txt        # https://github.com/projectdiscovery/subfinder
assetfinder --subs-only acme.com >> subs.txt             # https://github.com/tomnomnom/assetfinder
cat amass.txt subs.txt | sed 's#^\*\.##' | tr 'A-Z' 'a-z' | sort -u > all_subs.txt
amass intel -org "Acme Corp" -whois -o org_assets.txt    # 按公司名而非域名找资产
amass intel -asn 64500 -o asn_assets.txt                 # ASN 从 whois/ipinfo 取
# 存活 + 技术栈一次过
httpx -l all_subs.txt -title -status-code -tech-detect -favicon -json -o live.jsonl
dnsx -l all_subs.txt -a -resp -silent -o resolved.txt    # https://github.com/projectdiscovery/dnsx
```
判据：`all_subs.txt` 出现 `vpn.` `mail.` `owa.` `git.` `jenkins.` `jira.` `sso.` `id.` 即本轮人员入口候选，`owa.` 直接标红进 §4.2。噪音 0（纯第三方源）。

### 1.2 组织架构

国内主体一把拉四家平台（天眼查/爱企查/企查查/启信宝）的控股、ICP、APP、公众号：

```bash
./enscan -n "某某科技有限公司" -invest 100 -branch -supplier -holds -desktop -out enscan/   # https://github.com/wgpsec/ENScan_GO
jq -r '.[] | [.name,.legal_person,.invest_ratio,.reg_capital] | @tsv' enscan/holds.json
# 海外主体走 OpenCorporates v0.4（免费 key，50 次/日）
curl -s "https://api.opencorporates.com/v0.4/companies/search?q=acme&jurisdiction_code=us_de&per_page=100" \
  | jq -r '.results.companies[] | [.company.name,.company.company_number,.company.opening_date] | @tsv'
curl -s "https://api.opencorporates.com/v0.4/companies/us_de/1234567/officers" | jq '.results.officers[].officer'
curl -s "https://api.opencorporates.com/v0.4/officers/search?q=john+doe"      | jq '.results.officers[].officer'
```
股权链离线归一：`https://github.com/opensanctions/zavod`、检索 API `https://github.com/opensanctions/yente`。

LinkedIn 公司页要抓的字段（决定人名从哪来）：`name`/`universal_name`（搜人关键词，`CrossLinked -c` 入参）、`staff_count`/`staff_count_range`（定翻页深度）、`headquarters`/`locations[]`（分支 → 交叉验证招聘页）、`industries`/`specialties`（选 pretext 的行业词）、`founded`（老公司=公开痕迹多）、`affiliated_pages[]`（子公司独立页=一批新人）、`job_postings[]`（在招岗位=组织缺口=§1.4 技术栈来源）、`updates[]`（入职/晋升公告=新人名单，§4.3 首选）。

```bash
pipx install linkedin-api                                # https://github.com/tomquirk/linkedin-api
python - <<'PY'
from linkedin_api import Linkedin
api = Linkedin('bot@example.com','PASSWORD')
c = api.get_company('acme'); print(c['name'], c['staffCount'], c['headquarter'], c['specialities'])
PY
python -c "from jobspy import scrape_jobs; scrape_jobs(site_name=['linkedin','indeed'],search_term='Acme',results_wanted=200).to_csv('jobs.csv')"
# https://github.com/cullenwatson/JobSpy
```

### 1.3 分支机构与关联公司

```bash
cut -d, -f4 jobs.csv | sort | uniq -c | sort -rn | head -30            # ① 招聘页办公地点聚合
curl -s "https://crt.sh/?q=%25.acme.com&output=json" | jq -r '.[].name_value' | tr ',' '\n' | sort -u   # ② 证书 SAN
# ③ favicon 哈希聚兄弟域名
httpx -l all_subs.txt -favicon -json | jq -r '[.favicon.hash,.input]|@tsv' | sort \
  | awk '{a[$1]=a[$1]" "$2} END{for(k in a) if(split(a[k],x," ")>1) print k":"a[k]}'
```
判据：同一 favicon hash 出现在 ≥3 个域名 → 同一套后台，人员归属多为同集团。ICP 备案号反查与 ENScan 的 `icp` 字段合并去重。

### 1.4 技术栈画像

```bash
webanalyze -hosts live.txt -output csv -crawl 3 > tech.csv      # https://github.com/rverton/webanalyze
httpx -l live.txt -tech-detect -json | jq -r '[.input,(.tech[]?)]|@tsv' | sort -u >> tech.csv
curl -s "https://api.builtwith.com/v21/api.json?KEY=x&LOOKUP=acme.com" > builtwith.json   # SaaS，无官方 CLI
```
`webanalyze` 跑的是 Wappalyzer 规则库 `https://github.com/enthec/webappanalyzer`（规则可改，加自家内网系统指纹）。招聘 JD 是**内网栈**唯一公开来源：

```bash
python - <<'PY'
import csv,collections
w=collections.Counter()
K=['sharepoint','confluence','jira','gitlab','jenkins','saltstack','ansible','openvpn','fortigate','palo alto','citrix','vmware horizon','sap','kingdee','yonyou','weaver','seeyon','exchange 2016','ad fs','okta','azure ad','ldap']
for r in csv.DictReader(open('jobs.csv',encoding='utf-8')):
    t=(r.get('description') or '').lower()
    for k in K:
        if k in t: w[k]+=1
print(w.most_common())
PY
```
判据：JD 出现 `Exchange 2016`/`AD FS`/`Citrix`/`泛微`/`致远` → 直接跳 `edge-social/EDGE-AND-SOCIAL.md` 对应产品段。

### 1.5 邮箱格式推断（12 种）

| # | 模式 | 示例（张伟 / Zhang Wei） | 命中场景 |
|---|---|---|---|
| 1 | `first.last` | zhang.wei@acme.com | 欧美中型企业、O365 默认 |
| 2 | `f.last` | z.wei@acme.com | 律所、咨询、金融 |
| 3 | `firstlast` | zhangwei@acme.com | 科技公司、初创 |
| 4 | `flast` | zwei@acme.com | AD 老环境（`sAMAccountName` 常为此式） |
| 5 | `firstl` | zhangw@acme.com | 高校、政府 |
| 6 | `last.first` | wei.zhang@acme.com | 亚太、本地化部署 |
| 7 | `lastf` | weiz@acme.com | 制造业 |
| 8 | `first_last` | zhang_wei@acme.com | 自建邮件系统 |
| 9 | `first-last` | zhang-wei@acme.com | 设计、媒体 |
| 10 | `first.middle.last` | zhang.j.wei@acme.com | 大型集团（同名消歧） |
| 11 | `first` | zhangwei2@acme.com（重名加序号） | <200 人公司 |
| 12 | `fl` | zw@acme.com | 内部别名、亚太总部 |

叠加维度：姓名反序（`wei.zhang` ↔ `zhang.wei`）、去变音符（`müller`→`mueller`）、`ü`→`v`/`u`、拼音去声调、部门后缀 `-sales`、旧姓/婚后姓、O365 的 `+alias` 投同一人。定型靠反向求解：一个已知有效地址定全公司格式；没有就走 Hunter 的模式字段（`curl "https://api.hunter.io/v2/domain-search?domain=acme.com&api_key=K"` 返回 `pattern`）。

```bash
python3 linkedin2username.py -c "acme" -n "acme-corp" -d acme.com -o enum/ -l 500   # https://github.com/initstring/linkedin2username
crosslinked -f "{first}.{last}@acme.com" -o txt "Acme Corp" > e1.txt               # https://github.com/m8sec/CrossLinked
crosslinked -t 30 -f "{f}{last}@acme.com" -o txt "Acme Corp" >> e2.txt              # 换关键词再跑一轮
```

## 二、人员发现（核心）

目标只有一个：把 §1.5 的格式套到具体的人上，或把具体的人填进格式。四条主源——LinkedIn（最全）、GitHub（最准，带邮箱明文）、社交账号（最多）、泄露库（最实）。

### 2.1 LinkedIn

```bash
python3 linkedin2username.py -c "acme" -n "acme-corp" -d acme.com -o enum/ -l 800 -g   # -g 只出 username，先拿名再定格式
crosslinked -f "{first}.{last}@acme.com" -o json "Acme Corp" > cl.json
crosslinked -f "{first}{last}@acme.com"  -o json "Acme Corp" >> cl.json
```
```bash
# 手工 dork，前三条必跑
site:linkedin.com/in "Acme" "工程师"
site:linkedin.com/in "Acme" ("@acme.com" OR "acme.com")
site:linkedin.com/in "Acme" ("IT支持" OR "运维" OR "helpdesk" OR "系统管理员")
site:linkedin.com/posts "Acme" "入职"          # 新人 → §4.3
site:linkedin.com/company "Acme" "employees"
```
字段落表：`full_name` `headline` `title` `company` `location` `tenure_start` `school` `skills[]` `profile_url`。`tenure_start` 近 90 天 = 新人标记；`title` 含 `外包`/`contractor`/`vendor` = 第三方通道（弱口令与共享账号高发）。
噪音：中。**LinkedIn 会把"谁看过我"推给对方**（登录态默认推送，匿名模式受限）。用小号、关浏览记录，或全走 `site:` dork 不登录。

### 2.2 GitHub

GitHub 是唯一主动吐出邮箱明文的源。

```bash
gh api /orgs/acme/members --paginate | jq -r '.[].login'      # https://github.com/cli/cli
gh api /orgs/acme/people --paginate  | jq -r '.[].login'      # 含外部协作者
gh repo list acme --limit 200 --json nameWithOwner | jq -r '.[].nameWithOwner' | while read r; do
  git clone --mirror "https://github.com/$r" "repos/$(basename $r).git" 2>/dev/null
  git -C "repos/$(basename $r).git" log --all --format='%ae|%an|%ad' --date=short
done | sort -u > gh_emails.txt
gh api /users/jdoe | jq '{name,company,email,location,blog,twitter_username,created_at}'
gitleaks detect --source repos/ -r leaks.json -v              # https://github.com/gitleaks/gitleaks
trufflehog github --org=acme --json > th.jsonl                # https://github.com/trufflesecurity/trufflehog
gitfive jdoe -v                                               # https://github.com/mxrch/gitfive
```
```bash
site:github.com "acme.com"
site:github.com "acme.com" -site:github.com/acme              # 员工个人仓库里的公司域名
site:github.com "acme.com" ("password" OR "token" OR "secret")
```
判据：`gh_emails.txt` 里非 `noreply@github.com` 的地址 = 已验证可投递的一手邮箱，置信度 0.9。`%ae` 带 `@acme.com` 的是内部员工，带 `@tcs.com`/`@wipro.com` 的是供应商联系人，单开一张表。

### 2.3 社交媒体

```bash
sherlock jdoe --timeout 10 --print-found -o jdoe.txt        # https://github.com/sherlock-project/sherlock（400+ 站点）
maigret jdoe --all-sites --recursive 2 --html --json ndjson -fo reports/   # https://github.com/soxoj/maigret（3000+，自动抽邮箱/电话再递归）
social-analyzer --username "jdoe" --metadata --output json  # https://github.com/qeeqbox/social-analyzer
blackbird -u jdoe --csv                                     # https://github.com/p1ngul1n0/blackbird（吃 WhatsMyName 库 700+）
nexfil -u jdoe -l out.txt                                   # https://github.com/thewhiteh4t/nexfil（350+，假阳性低）
socialscan jdoe jdoe@acme.com                               # https://github.com/iojw/socialscan（判注册状态而非页面存在）
instaloader jdoe --no-pictures --no-videos --comments       # https://github.com/instaloader/instaloader
toutatis -u jdoe                                            # https://github.com/megadose/toutatis（IG → 邮箱/电话/UID）
```
`maigret` 是真扩散器：命中一个 profile 后自动抽其中的邮箱、电话、同名账号再搜一轮，`--recursive 2` 封顶。WhatsMyName 数据集 `https://github.com/WebBreacher/WhatsMyName` 可自扩站点。

### 2.4 手机号

```bash
phoneinfoga scan -n "+8613800138000" -o json > phone.json    # https://github.com/sundowndev/phoneinfoga
python - <<'PY'
import phonenumbers
from phonenumbers import carrier, geocoder, timezone           # https://github.com/daviddrysdale/python-phonenumbers
n = phonenumbers.parse("+8613800138000", None)
print(phonenumbers.format_number(n, phonenumbers.PhoneNumberFormat.E164))
print(carrier.name_for_number(n,"zh"), geocoder.description_for_number(n,"zh"), timezone.time_zones_for_phonenumber(n))
PY
```
号码落地为账号：`ignorant`（查号码是否注册 Instagram/Snapchat/Amazon）`https://github.com/megadose/ignorant`；Truecaller / GetContact 为 SaaS，网页版限量免费、用隐身窗口（安卓 App 端会向对方通讯录侧显示"某人查看了你的号码"）。
判据：`carrier` 返回虚拟运营商 → 注册门槛低、撞库价值高；返回 `fixed_line` → 公司总机，按 `EXT` 分机号猜。

### 2.5 邮箱验证

```bash
holehe target@acme.com --only-used                        # https://github.com/megadose/holehe（300+ 站点，走找回流程，不发信）
ghunt login && ghunt email target@gmail.com --json out.json  # https://github.com/mxrch/GHunt（Google 账号画像）
mosint target@acme.com                                    # https://github.com/alpkeskin/mosint（账号+泄露+关联聚合）
h8mail -t target@acme.com -c h8mail_config.ini -o out.csv  # https://github.com/khast3x/h8mail（多泄露源统一入口）
cut -d@ -f2 emails.txt | sort -u | dnsx -silent -mx -resp > mx.txt
python -c "
from email_validator import validate_email; import sys     # https://github.com/JoshData/python-email-validator
for l in open('emails.txt'):
    try: print(validate_email(l.strip(), check_deliverability=False).normalized)
    except Exception: pass"
```
`holehe` 打的是平台找回流程，不发验证码给目标，但目标平台日志会记一次重置请求。批量控 60 次/分、单 IP 日 ≤200 次，超了触发图形验证反而暴露。

### 2.6 泄露数据

```bash
curl -s -H "hibp-api-key: $HIBP_KEY" -H "user-agent: osint-research" \
  "https://haveibeenpwned.com/api/v3/breachedaccount/target@acme.com?truncateResponse=false" \
  | jq -r '.[] | [.Name,.BreachDate,(.DataClasses|join("|"))]|@tsv'
while read e; do curl -s -o /dev/null -w "%{http_code} $e\n" -H "hibp-api-key: $HIBP_KEY" \
  -H "user-agent: osint" "https://haveibeenpwned.com/api/v3/breachedaccount/$e"; sleep 0.7; done < emails.txt | tee hibp_codes.txt
curl -s -u "$DH_EMAIL:$DH_KEY" -H "Accept: application/json" \
  "https://api.dehashed.com/search?query=email:%22target@acme.com%22&size=100" \
  | jq '.entries[] | {email,username,phone,password,hashed_password,database_name}'
```
HIBP 返回 `200` = 在库，`404` = 干净（未收录的库仍会漏，只降优先级）。`scylla` 类聚合器：`https://github.com/cybersecurity-team/Scylla`。
COMB（3.2B 行）流式匹配，别导库：

```bash
python - <<'PY'
import ahocorasick, glob                     # https://github.com/WojciechMula/pyahocorasick
A=ahocorasick.Automaton()
for l in open('emails.txt'): A.add_word(l.strip().lower(), l.strip())
A.make_automaton(); hits=set()
for fn in glob.glob('/data/comb/*.txt'):
    for line in open(fn,'rb'):
        for _,m in A.iter(line.lower()): hits.add(m)
open('comb_hits.txt','w').write('\n'.join(sorted(hits)))
PY
```
判据：DeHashed 返回**明文口令**优先用——一条明文反推口令构造习惯（`Acme@2023` → `Acme@2024`），直接喂 `identity-entry` 喷洒段。

### 2.7 人名撞库

```bash
python -c "
import pyalex; pyalex.config.email='a@b.c'  # https://github.com/J535D165/pyalex
for w in pyalex.Works().search('Zhang Wei').filter(institutions={'id':'I1234'}).get(per_page=25):
    print(w['publication_year'], w['display_name'], [a['author']['display_name'] for a in w['authorships']][:6])"
python -c "from scholarly import scholarly; print([a['name'] for a in scholarly.search_author('Zhang Wei')][:5])"
# https://github.com/scholarly-python-package/scholarly
curl -s 'https://patents.google.com/xhr/query?url=q%3D%22acme%2Bcorp%22%26assignee%3Dacme&exp=' \
  | jq -r '.results.cluster[0].result[] | [.patent.publication_number,.patent.title,.patent.inventor]|@tsv'
curl -s "https://search.patentsview.org/api/v1/patent/?q=%7B%22_text_any%22%3A%7B%22patent_title%22%3A%22antenna%22%7D%7D" -H "X-Api-Key: $PV_KEY"
python -c "from patent_client import Application; print([a.applicant for a in Application.objects.filter(applicant='Acme')][:5])"
# https://github.com/parkerhancock/patent_client
```
会议名单与演讲嘉宾几乎不设防，直接 dork：`site:*.org "program committee" "Acme"`、`site:*.com "speakers" "Acme" 2024`、`site:eventbrite.com "Acme"`。
判据：专利 `inventor` 列 = 研发线骨干，Google Patents 的申请人地址字段常带公司内部邮箱与门牌；学术库的 `orcid` 给到个人主页，主页挂 CV（PDF → §3.2 元数据）。

## 三、深度画像

一条信息 → 一个人 → 一张网。核心是**同源复用**：用户名、头像、生日、时区会跨平台重复。

### 3.1 从一条信息扩散

```
邮箱 → Gravatar 头像/用户名 → 该用户名全网 → 其他平台 → 真实姓名 → 电话/地址
     ↘ GHunt（Google 账号）→ 姓名+头像 → 人脸检索
     ↘ HIBP/DeHashed → 用户名+口令习惯 → 其他站撞库
     ↘ 找回密码流（holehe）→ 账号清单 → 账号公开字段
```
```bash
h=$(python -c "import hashlib;print(hashlib.md5('target@acme.com'.strip().lower().encode()).hexdigest())")
curl -s "https://www.gravatar.com/$h.json" | jq '.entry[0] | {displayName,preferredUsername,aboutMe,urls}'
curl -s "https://www.gravatar.com/avatar/$h?s=512" -o av.png     # 头像 pHash 反查 / Yandex 贴图
maigret jdoe --recursive 2 --all-sites --json ndjson -fo reports/  # 抽出的邮箱/电话回喂 holehe/phoneinfoga，成环
```

### 3.2 元数据

文档与照片是最易忽略的明文泄露源：作者名、内网路径、设备型号、GPS。

```bash
exiftool -a -G1 -s report.pdf                                  # https://github.com/exiftool/exiftool
exiftool -r -csv -Author -Creator -LastModifiedBy -Company -CreatorTool \
         -GPSLatitude -GPSLongitude -GPSPosition -Model -SerialNumber ./docs > meta.csv
metagoofil -d acme.com -t pdf,doc,docx,xlsx -l 300 -n 60 -o docs/   # https://github.com/laramies/metagoofil
mat2 -s docs/*.pdf                                             # https://github.com/jvoisin/mat2
hachoir-metadata photo.jpg                                     # https://github.com/vstinner/hachoir（兜底容器解析）
```
判据（拿一个就够）：`Author`/`LastModifiedBy` = 员工账号名（`zhangwei` 直接撞库）；`Company` = 内网域名或 AD 域（`ACME\zhangwei`，域控名一起给）；`GPSPosition` = 办公地或住址；`Model`+`SerialNumber` = 设备指纹；PDF 的 `/Producer` = 内网 Office 版本（钓鱼文档兼容性依据）。

### 3.3 时间线重建

```bash
python - <<'PY'
import json
rows=[]
for fn in ['gh_events.json','maigret.json','insta.json']:
    for e in json.load(open(fn)): rows.append((e.get('ts') or e.get('created_at'), e.get('platform'), (e.get('text') or '')[:60]))
for ts,p,t in sorted(rows,key=lambda x:(x[0] or '')): print(ts,p,t)
PY
```
时区推断：30 天发帖小时直方图，峰值补集 = 睡眠区间，其中点在 UTC 上的偏移即常住时区。LinkedIn 写 `Singapore` 但峰值落在 UTC+8 的 09:00–11:00 → 一致；落在 UTC+1 → 人在欧洲或账号被他人使用。`office_hours_utc` 与 `sleep_mid_utc` 差 ≥8h = 跨时区远程，钓鱼要按**他的**工作时间发。

### 3.4 关系图谱

```cypher
// nodes.csv: id,label,type(name|email|phone|account|org),source,confidence
// edges.csv: src,dst,rel(works_at|colleague|coauthor|co_photo|same_phone|same_handle),evidence,confidence
LOAD CSV WITH HEADERS FROM 'file:///nodes.csv' AS r MERGE (n:Entity {id:r.id}) SET n.label=r.label,n.type=r.type,n.conf=r.confidence;
LOAD CSV WITH HEADERS FROM 'file:///edges.csv' AS r MATCH (a:Entity {id:r.src}),(b:Entity {id:r.dst})
  MERGE (a)-[e:REL {rel:r.rel}]->(b) SET e.evidence=r.evidence,e.conf=r.confidence;
MATCH p=(a:Entity)-[*2..3]-(b:Entity) WHERE a.type='org' AND b.type='org' RETURN p LIMIT 50;
```
工具：`maltego` 商业版 + transform 服务端 `https://github.com/MaltegoTech/maltego-trx`；纯 OSS 走 `linkook` 的 Neo4j JSON 导出 `https://github.com/JackJuly/linkook`；图存储 `https://github.com/neo4j/neo4j`；离线渲染 `https://github.com/cytoscape/cytoscape.js`（别把数据贴到在线画图站）；大图 `https://github.com/graphistry/pygraphistry`。
判据（图上三件事）：**孤立高管**（只有 `works_at` 边，无共同项目/论文/照片）多为挂名或外部董事；**高介数节点**（连接两个子公司）= 行政/IT/采购，权限跨域，价值最高；**同名簇**（两个节点经同一 `phone` 或 `same_handle` 连通）= 一人双马甲，画像合表。

## 四、攻击面转化（情报到行动）

### 4.1 名单 → 邮箱列表

```bash
sed 's/^ *//;s/ *$//' emails_raw.txt | tr 'A-Z' 'a-z' | sort -u > emails.txt
rg -N '@(acme\.com|acme-cn\.com|acmegroup\.com)$' emails.txt > emails_in.txt      # 只留目标域与子公司域
cut -d@ -f2 emails_in.txt | sort -u > domains.txt && dnsx -silent -mx -resp -l domains.txt > mx.txt
# catch-all 判定：决定 RCPT 探测是否有判别力
for d in $(cut -d' ' -f1 mx.txt); do swaks --to "zz-noexist-$RANDOM@$d" --from "probe@example.org" \
  --server $(awk -v x=$d '$1==x{print $2}' mx.txt) --quit-after RCPT --timeout 8 2>&1 \
  | rg -N '250|550|551|553' | sed "s/^/$d /"; done > catchall.txt      # https://github.com/jetmore/swaks
# 非 catch-all 域才做 RCPT（1 次/秒，单 IP 单域 ≤50 次）
smtp-user-enum -M RCPT -U emails_in.txt -t $(awk '$1=="acme.com"{print $2}' mx.txt) -p 25 -d 1
# https://github.com/pentestmonkey/smtp-user-enum
```
`catchall.txt` 返回 `250` 的域是 catch-all：全部地址都被判"存在"，只走 `holehe`/`GHunt` 账号侧验证，不碰 SMTP。
噪音：**高**。Exchange/Postfix 把每次 RCPT 记进日志，连续递增本地部分的批量 `550 5.1.1` 在 SIEM 里是一条清晰枚举特征。放最后一步跑，跑完换 IP。

### 4.2 邮箱 → 账号枚举

命令与判据在 `identity-entry/IDENTITY-ATTACK-ENTRY.md`（`o365creeper` / `MSOLSpray` / `AADInternals` / `kerbrute` / `nxc smb`）。本卡只交付可直接入口的输入：

```bash
for d in $(cat domains.txt); do echo -n "$d "; dig +short TXT "$d" \
  | rg -o 'MS=ms[0-9]+|google-site-verification|okta-verification' | tr '\n' ' '; echo; done | tee tenant.txt
paste emails_in.txt <(rg -N -F -f emails_in.txt smtp_ok.txt) > seeds.tsv
```
`tenant.txt`：`MS=ms…` = O365 租户；`google-site-verification` = Google Workspace；`okta-verification` = Okta SSO；三者皆无 = 自建 Exchange/Zimbra，走 `edge-social/` 的 Exchange 段。

### 4.3 人员 → 社工剧本选角

五个维度各 1–5 分，加权求和取前 5 人：

| 维度 | 5 分特征 | 1 分特征 | 权重 |
|---|---|---|---|
| 公开暴露面 | 全平台同名、有 CV/照片/生日 | 仅一条 LinkedIn 且无头像 | ×3 |
| 职位权限 | IT 支持 / 财务 / 高管助理 / 采购 | 研发 / 生产一线 | ×3 |
| 新人程度 | 入职 <90 天（有入职公告） | 工龄 >5 年 | ×2 |
| 可验证细节 | 有具体项目名、客户名、内部系统名 | 无任何业务细节 | ×2 |
| 社交活跃度 | 每周发帖、爱回复转发 | 静默账号 | ×1 |

```bash
sqlite3 cast.db "SELECT full_name,title,ROUND((pub*3+perm*3+newbie*2+detail*2+active*1)/11.0,2) score FROM persons ORDER BY score DESC LIMIT 10;"
```

| 目标类型 | 为什么好打 | pretext 起手 |
|---|---|---|
| 新人（入职 <90 天） | 不熟流程、不敢质疑、急于表现 | "入职材料补充，HR 系统迁移，确认下账号" |
| 外包/驻场 | 账号共享、无 SSO 强认证、怕影响交付 | "甲方安全季度抽查，临时开个只读账号" |
| IT 支持/Helpdesk | 有重置权限，被要求"帮人"是本职 | "我是 XX 总助，老板手机丢了，要重置 MFA" |
| 高管助理 | 能代收代转、能动付款 | "老板在飞机上，这笔款先走，附件是改过的账号" |

避开法务、安全、财务双人审批岗：对异常流程有本能警觉，上报会暴露整条链。

### 4.4 组织架构 → 鱼叉层级策略

```
第 1 波 外包/供应商对接人（外部域名邮箱，不进主域）
        pretext：交付系统报错 + "日志"附件（LNK/ISO）；目标：进供应商门户的账号或能收信的外部件
第 2 波 新人 + IT 支持（主域，横向价值）
        pretext：复用第 1 波的真实项目名/工单号（社会证明 = 真项目经理姓名）；目标：MFA 重置 / VPN / 共享邮箱
第 3 波 中层（部门经理、财务主管）
        pretext：来自"上级"的转发链（用第 2 波拿到的内部签名与模板）；目标：审批流 / 银行信息变更 / 批量导出
第 4 波 高管（仅需董事会级材料或签字时打）
        pretext：董事会材料预览（加密 PDF，口令走第二通道短信）
```
```bash
sqlite3 cast.db "SELECT project_name,client_name,ticket_id FROM context WHERE wave<=2 ORDER BY confidence DESC LIMIT 20;"
```
判据：第 1 波 48h 无回信 → 换人，不重发（同批收件人二次触达会触发内部"这邮件是不是钓鱼"讨论）。第 2 波起必须带真实工单号或真实同事姓名，否则点开率掉到 5% 以下。

## 五、自动化流水线

### 5.1 一条命令串起来

```bash
#!/usr/bin/env bash
# osint_people.sh <domain> <company-keyword> <out-dir>
set -uo pipefail
D="${1:?domain}"; C="${2:?company}"; O="${3:-out}"; mkdir -p "$O"/{raw,subs,people,mail}
LOG(){ printf '[%s] %s\n' "$(date +%H:%M:%S)" "$*" >&2; }

LOG "1/6 组织边界"
subfinder -d "$D" -all -silent > "$O/subs/subs.txt"; amass enum -d "$D" -passive -silent >> "$O/subs/subs.txt" 2>/dev/null
sort -u "$O/subs/subs.txt" -o "$O/subs/subs.txt"
httpx -l "$O/subs/subs.txt" -silent -title -tech-detect -json -o "$O/subs/live.jsonl"

LOG "2/6 公司结构"
command -v enscan >/dev/null && ./enscan -n "$C" -invest 100 -branch -holds -out "$O/raw/enscan"
curl -s "https://api.opencorporates.com/v0.4/companies/search?q=$C&per_page=100" > "$O/raw/opencorp.json"

LOG "3/6 人名"
python3 linkedin2username.py -c "${C%% *}" -n "$(echo "$C"|tr 'A-Z' 'a-z'|tr ' ' '-')" -d "$D" -o "$O/people" -l 500 2>/dev/null
crosslinked -f "{first}.{last}@$D" -o json "$C" > "$O/people/crosslinked.json" 2>/dev/null
gh api "/search/users?q=%22$D%22&per_page=100" 2>/dev/null | jq -r '.items[].login' > "$O/people/gh_users.txt"

LOG "4/6 邮箱"
cat "$O/people"/*.txt 2>/dev/null | tr 'A-Z' 'a-z' | rg -N "@$D$" | sort -u > "$O/mail/emails.txt"
awk '{print $1"."$2,$1$2,substr($1,1,1)$2,substr($1,1,1)"."$2}' "$O/people/names.txt" 2>/dev/null \
  | tr ' ' '\n' | sed "s#\$#@$D#" | sort -u >> "$O/mail/emails.txt"

LOG "5/6 验证"
cut -d@ -f2 "$O/mail/emails.txt" | sort -u | dnsx -silent -mx -resp > "$O/mail/mx.txt"
while read -r e; do
  holehe "$e" --only-used --no-color 2>/dev/null | rg -N '^\[\+\]' | sed "s#^#$e\t#" >> "$O/mail/holehe.tsv"
  printf '%s\t%s\n' "$e" "$(curl -s -o /dev/null -w '%{http_code}' -H "hibp-api-key: ${HIBP_KEY:-}" \
    -H 'user-agent: osint-research' "https://haveibeenpwned.com/api/v3/breachedaccount/$e")" >> "$O/mail/verified.tsv"
  sleep 0.7
done < "$O/mail/emails.txt"

LOG "6/6 落库"
sqlite3 "$O/osint.db" < schema.sql
LOG "done → $O/osint.db"
```

### 5.2 结果结构化

```sql
CREATE TABLE persons (id INTEGER PRIMARY KEY, full_name TEXT, name_variants TEXT, title TEXT, dept TEXT,
  company TEXT, company_alt TEXT, location TEXT, tenure_start TEXT, school TEXT, profile_urls TEXT,
  source TEXT, confidence REAL, first_seen TEXT, notes TEXT);
CREATE UNIQUE INDEX ux_person ON persons(full_name, company, COALESCE(title,''));
CREATE TABLE emails (email TEXT PRIMARY KEY, person_id INTEGER, pattern TEXT, mx_ok INTEGER, smtp_status TEXT,
  catchall INTEGER, hibp TEXT, holehe_hits TEXT, source TEXT, confidence REAL);
CREATE TABLE phones (e164 TEXT PRIMARY KEY, person_id INTEGER, carrier TEXT, line_type TEXT, tz TEXT,
  source TEXT, confidence REAL);
CREATE TABLE accounts (platform TEXT, handle TEXT, url TEXT, person_id INTEGER, email TEXT,
  source TEXT, confidence REAL, PRIMARY KEY (platform, handle));
CREATE TABLE edges (src TEXT, dst TEXT, rel TEXT, evidence TEXT, confidence REAL);
CREATE TABLE context (item TEXT, project_name TEXT, client_name TEXT, ticket_id TEXT, wave INTEGER,
  source TEXT, confidence REAL);   -- §4.4 社会证明素材池
```
```bash
sqlite3 -header -csv osint.db "SELECT * FROM persons ORDER BY confidence DESC;" > persons.csv
sqlite3 osint.db "SELECT email FROM emails WHERE mx_ok=1;" > emails.txt
sqlite3 -header -csv osint.db "SELECT full_name,title,location,confidence FROM persons WHERE confidence>=0.6;" > cast.csv
```

### 5.3 去重与置信度

| 实体 | 归一化规则 | 例 |
|---|---|---|
| 姓名 | 去空格、小写、拼音化、去变音符、姓在前统一 | `Zhang Wei`/`Wei Zhang`/`张伟` → `zhangwei` |
| 邮箱 | 全小写、去 `+alias`、gmail 去点 | `J.Doe+osint@Acme.com` → `j.doe@acme.com` |
| 电话 | E.164 | `138 0013 8000` → `+8613800138000` |
| URL | 去协议、去 `www`、去尾斜杠、host 小写 | `https://WWW.GitHub.com/jdoe/` → `github.com/jdoe` |
| 公司 | 去 `有限公司`/`Inc`/`Ltd`、去括号 | `Acme (China) Co., Ltd.` → `acme china` |

```bash
python - <<'PY'
import dedupe, csv                                    # https://github.com/dedupeio/dedupe
d = dedupe.Dedupe([dedupe.variables.String('full_name'), dedupe.variables.String('title'), dedupe.variables.String('location')])
rows = list(csv.DictReader(open('persons.csv'))); d.prepare_training(rows[:200])
print(d.partition(rows, threshold=0.5))
PY
```

| 分值 | 含义 | 典型来源 |
|---|---|---|
| 0.95 | 目标自家文档/官方页明文 | 官网团队页、PDF 作者、GitHub 提交 `@acme.com` |
| 0.85 | 权威第三方且字段自洽 | LinkedIn 在职 + 公司页 + 招聘 JD 互证 |
| 0.70 | 单源强信号 | 仅 LinkedIn 在职状态 |
| 0.50 | 多源拼接推断 | 邮箱格式推断 + 姓名命中，未见明文 |
| 0.30 | 单源弱信号 | 搜索碎片、同名社交账号 |
| 0.10 | 未验证猜测 | 纯模式生成、零命中 |

下游门槛：`cast.md` 只用 ≥0.6 的人，`emails.txt` 只用 ≥0.5 的地址，`phones` 只用 ≥0.7。

## 六、工具清单表

| 名称 | GitHub | 用途 | 依赖 | star 量级 |
|---|---|---|---|---|
| theHarvester | https://github.com/laramies/theHarvester | 邮箱/子域/主机多源被动收集 | Python 3.10+ | 13k |
| amass | https://github.com/owasp-amass/amass | 子域枚举 + 组织级 intel（ASN/whois） | Go 1.21+ | 13k |
| subfinder | https://github.com/projectdiscovery/subfinder | 被动子域枚举 | Go | 10k |
| assetfinder | https://github.com/tomnomnom/assetfinder | 轻量关联域/子域 | Go | 7k |
| httpx | https://github.com/projectdiscovery/httpx | 存活+标题+技术栈+favicon hash | Go | 7k |
| dnsx | https://github.com/projectdiscovery/dnsx | 批量 DNS / MX / TXT | Go | 2.5k |
| webanalyze | https://github.com/rverton/webanalyze | Wappalyzer 规则指纹 | Go | 1.5k |
| webappanalyzer | https://github.com/enthec/webappanalyzer | Wappalyzer 指纹规则库（可自扩） | JSON | 1.5k |
| ENScan_GO | https://github.com/wgpsec/ENScan_GO | 国内企业：控股/分支/ICP/APP/公众号 | Go + 平台 cookie | 3.5k |
| zavod | https://github.com/opensanctions/zavod | 实体归一、股权链管道 | Python 3.11+ | 1k |
| yente | https://github.com/opensanctions/yente | 实体检索 API（离线） | Docker | 600 |
| JobSpy | https://github.com/cullenwatson/JobSpy | LinkedIn/Indeed 岗位与 JD 抓取 | Python | 1.5k |
| linkedin-api | https://github.com/tomquirk/linkedin-api | Voyager 内部 API 客户端 | Python + cookie | 4k |
| linkedin2username | https://github.com/initstring/linkedin2username | 公司名 → 员工用户名名单 | Python + 登录 | 1.6k |
| CrossLinked | https://github.com/m8sec/CrossLinked | 公司名 → 姓名/邮箱（dork 驱动） | Python | 2k |
| sherlock | https://github.com/sherlock-project/sherlock | 用户名 400+ 站点 | Python | 60k |
| maigret | https://github.com/soxoj/maigret | 用户名 3000+ + 递归关联抽取 | Python | 16k |
| social-analyzer | https://github.com/qeeqbox/social-analyzer | 999 站点 + 元数据 | Python/Node | 13k |
| blackbird | https://github.com/p1ngul1n0/blackbird | WhatsMyName 库账号搜索 | Python | 5k |
| nexfil | https://github.com/thewhiteh4t/nexfil | 350+ 站点低假阳性 | Python | 2.5k |
| socialscan | https://github.com/iojw/socialscan | 邮箱/用户名注册状态判定 | Python | 1.3k |
| WhatsMyName | https://github.com/WebBreacher/WhatsMyName | 700+ 站点数据集（工具上游） | JSON | 1k |
| instaloader | https://github.com/instaloader/instaloader | IG 帖子/评论/元数据 | Python | 9k |
| toutatis | https://github.com/megadose/toutatis | IG 用户名 → 邮箱/电话/UID | Python | 1.6k |
| gitfive | https://github.com/mxrch/gitfive | GitHub 用户深挖（邮箱/组织） | Python | 1.4k |
| gitleaks | https://github.com/gitleaks/gitleaks | 仓库内密钥与内网串 | Go | 18k |
| trufflehog | https://github.com/trufflesecurity/trufflehog | 组织级凭证泄露（含 CI） | Go | 17k |
| gh（CLI） | https://github.com/cli/cli | GitHub API 批量成员/提交 | Go | 38k |
| holehe | https://github.com/megadose/holehe | 邮箱在 300+ 站点注册状态 | Python | 9k |
| GHunt | https://github.com/mxrch/GHunt | Google 账号画像 | Python + cookie | 17k |
| h8mail | https://github.com/khast3x/h8mail | 多源泄露查询入口 | Python | 5k |
| mosint | https://github.com/alpkeskin/mosint | 邮箱聚合（账号+泄露+关联） | Go | 4.5k |
| Scylla | https://github.com/cybersecurity-team/Scylla | 泄露库+社交+域名聚合 | Python | 5k |
| phoneinfoga | https://github.com/sundowndev/phoneinfoga | 号码归属/格式/运营商 | Go | 13k |
| python-phonenumbers | https://github.com/daviddrysdale/python-phonenumbers | 号码解析（运营商/时区/类型） | Python | 3.6k |
| ignorant | https://github.com/megadose/ignorant | 号码是否注册 IG/Snap/Amazon | Python | 1.2k |
| exiftool | https://github.com/exiftool/exiftool | 文档/照片全字段（作者/GPS/设备） | Perl | 1k |
| mat2 | https://github.com/jvoisin/mat2 | 元数据查看与清除对照 | Python | 900 |
| hachoir | https://github.com/vstinner/hachoir | 二进制容器元数据兜底 | Python | 200 |
| metagoofil | https://github.com/laramies/metagoofil | 按域批量拉公开文档抽元数据 | Python | 2.5k |
| scholarly | https://github.com/scholarly-python-package/scholarly | Google Scholar 作者/合作者 | Python | 2.2k |
| pyalex | https://github.com/J535D165/pyalex | OpenAlex 全量学术库（无 key） | Python | 300 |
| patent_client | https://github.com/parkerhancock/patent_client | USPTO/EPO 按申请人检索 | Python | 400 |
| maltego-trx | https://github.com/MaltegoTech/maltego-trx | 自定义 transform 服务端 | Python | 300 |
| linkook | https://github.com/JackJuly/linkook | 用户名递归关联 + Neo4j 导出 | Python | 1.5k |
| neo4j | https://github.com/neo4j/neo4j | 图谱存储与 Cypher | JVM/Docker | 13k |
| cytoscape.js | https://github.com/cytoscape/cytoscape.js | 离线关系图渲染 | JS | 10k |
| pygraphistry | https://github.com/graphistry/pygraphistry | 大图 GPU 渲染 | Python | 2k |
| dedupe | https://github.com/dedupeio/dedupe | 模糊去重 / 同人合并 | Python | 4k |
| pyahocorasick | https://github.com/WojciechMula/pyahocorasick | 百万邮箱对 COMB 一次过匹配 | C/Python | 700 |
| ripgrep | https://github.com/BurntSushi/ripgrep | 流式扫大文件（COMB/日志） | Rust | 48k |
| swaks | https://github.com/jetmore/swaks | SMTP 手工对话（catch-all 判定） | Perl | 900 |
| smtp-user-enum | https://github.com/pentestmonkey/smtp-user-enum | RCPT 用户枚举 | Perl | 1k |
| python-email-validator | https://github.com/JoshData/python-email-validator | 邮箱语法/归一/MX 预检 | Python | 1k |
| curl-impersonate | https://github.com/lwthiker/curl-impersonate | TLS/JA3 与浏览器一致 | C | 6k |
| proxychains | https://github.com/haad/proxychains | 代理链，隔离源 IP | C | 3k |
| katana | https://github.com/projectdiscovery/katana | 限速爬取公开文档 | Go | 12k |

## 七、检测与隐蔽

OSINT 阶段不碰目标资产，暴露面只有两处：第三方平台留痕、目标侧可见的探测。

### 7.1 第三方平台留痕

| 平台 | 留痕形式 | 处置 |
|---|---|---|
| LinkedIn | 浏览通知、`people also viewed` 反推 | 全走未登录 dork；必须登录时关浏览记录 + 无关联小号 |
| GitHub | 无通知，但 `trufflehog --org` 在 audit log 留 API 调用 | 小号 token，`--concurrency 1`，不 clone 私有仓库 |
| HIBP | 无目标侧留痕，服务端记 key 用量 | 1.5 req/s 硬限，超了 429 且封 key |
| DeHashed / LeakCheck | 仅扣查询额度 | 先算额度，别拿全量邮箱去打 |
| holehe | 平台记一条找回请求（目标本人收不到信） | 每地址每平台 1 次，单 IP 日 ≤200；同平台 >50 次触发图形验证 |
| Truecaller / GetContact | 安卓端会向对方通讯录侧显示"某人查看了你的号码" | 只用网页版 + 隐身窗口 |
| 招聘站 | 简历查看记录（对方可见） | 不用真实身份注册招聘站账号 |

### 7.2 目标侧可见的探测

| 档位 | 动作 | 目标侧能看到什么 |
|---|---|---|
| 不可见 | 子域枚举（被动源）、证书透明度、WHOIS、OpenCorporates、学术/专利库、archive.org | 无 |
| 弱可见 | 访问官网/招聘页/公开 PDF（走代理、低频）、`httpx` 存活探测 | Web 日志一条 200，UA 异常才被标记 |
| 强可见 | SMTP RCPT、O365 `getuserrealm` 批量查询、登录态浏览 LinkedIn、私有仓库 clone 尝试 | Exchange 批量 `550`、Azure AD 登录日志、org audit log 告警 |

```bash
httpx -l subs.txt -rate-limit 5 -timeout 10 -random-agent -retries 1 -H "Accept-Language: zh-CN,zh;q=0.9" -o live.txt
katana -list live.txt -rate-limit 5 -concurrency 2 -d 2 -jc -o crawl.txt
curl-impersonate-chrome -s "https://www.acme.com/team" -o team.html       # TLS/JA3 与 Chrome 一致，换指纹不换 UA
proxychains4 -f /etc/proxychains4.conf python3 linkedin2username.py -c acme -n acme -d acme.com -o enum/
```
TLS 指纹比 UA 更容易被抓：Go/Python 默认 ClientHello 与浏览器差异明显，WAF 直接 403。过指纹关靠换客户端，不是换 UA。

### 7.3 反侦察信号（对方在钓你）

1. **蜜罐账号**：资料极完整但 0 连接、0 动态、头像可反查到图库 → 该"员工"不存在。判据：`linkedin2username` 输出里有他，`gh api /search/users?q=<name>` 与 §2.7 学术库全空。
2. **诱饵文档**：官网突然出现"员工通讯录.pdf"，作者字段是整齐的 `employee001@acme.com` → 投喂数据，全部标 0.1。
3. **时间线异常**：200 人的 LinkedIn 在同一周集体更新在职 → 安全团队统一刷新画像，此时按名单打命中率极低，等 2–3 周再动。
4. **响应指纹**：`getuserrealm.srf` 对全部输入返回同一 `NameSpaceType`（含明显不存在的域）→ 前置了统一响应网关，租户判断失效，改从 MX/SPF 侧判断。

```bash
for d in $(cat domains.txt); do printf '%s\t%s\n' "$d" "$(dig +short MX "$d" | awk '{print $2}' | tr '\n' ' ')"; done \
  | rg -i 'pphosted|mimecast|barracuda|proofpoint|messagelabs'
```
`rg` 命中 = 该域邮件全过安全网关，RCPT 探测与投递都会被沙箱先拆一遍，`identity-entry` 的喷洒段要相应降速（网关会把同源高频登录失败汇总成一条告警）。
