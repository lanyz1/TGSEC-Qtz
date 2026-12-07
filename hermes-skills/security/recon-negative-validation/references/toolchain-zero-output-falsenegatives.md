# 工具链自身的「0 输出 / 假相关」假阴性（2026-11-21 实测）

两类都不是目标的事，是**工具没真的在干活**。共同特征：**不报错，不脸红，exit 0**。

---

## A. httpx：只打 banner、零行结果、exit 0

### 现象

```bash
$ /root/go/bin/httpx -silent -td -title -status-code http://154.219.127.155

    __    __  __       _  __
   / /_  / /_/ /_____ | |/ /
  ... （只有 ASCII art，没一行结果）
$ echo $?
0
```

同期 `curl -sk -i http://154.219.127.155/` 明明 200 正常页。
**如果不对照，就会把“目标不通”写进战报。**

### 两个独立原因（可能同时存在）

**① 名字冲突 —— `httpx` 是 Python 库不是探测器**

```bash
$ which -a httpx
/usr/local/lib/hermes-agent/venv/bin/httpx     ← Python httpx 库
/usr/local/bin/httpx                            ← 同上
/root/venv/bin/httpx                            ← 同上
/opt/nxcenv/bin/httpx                           ← 同上
$ httpx -silent http://x
Error: No such option '-s'.                     ← 铁证
```

**② 真 PD httpx 不接位置参数 URL，必须 stdin**

装了真版也还会零输出 —— 因为它只从 stdin 读目标：

```bash
# ✗ 位置参数 / -u 都可能只打 banner 就退出（exit 0，零行）
/root/go/bin/httpx -silent -tech-detect http://1.2.3.4

# ✓ stdin，一行一条
printf "%s\n" http://1.2.3.4 https://1.2.3.4:8443 \
  | /root/go/bin/httpx -silent -tech-detect -title -status-code -timeout 8
# → http://1.2.3.4 [200] [Welcome to nginx!] [Nginx:1.24.0,Ubuntu]
```

### 安装与判据

```bash
# 判据：能数出 -tech-detect 才是真版（0 = Python 库）
httpx -h 2>&1 | grep -c -- '-tech-detect'

# 装真版（不覆盖系统 Python httpx，共存）
go install -v github.com/projectdiscovery/httpx/cmd/httpx@latest
# → /root/go/bin/httpx
```

### 回退路径（不想装/装不上时）

```bash
curl -sk -m 10 -o /dev/null -w "%{http_code}|%{content_type}|%{size_download}" "$URL"
curl -sk -m 10 -I "$URL" | grep -i '^server:'      # 最低限度拿到 Server 指纹
```

Server 头已足够喂检索（`nginx/1.24.0` → nginx 卡）。

---

## B. 检索假相关：查询串里存在「库里没有的 token」

不是“命中率低”，而是**零匹配后退化成兜底排序**，返回库里最泛的几张卡，分数 200 上下，
看上看像有相关性。

```bash
$ skill_find "Nginx:1.24.0,Ubuntu"
1. [E] offensive-basic-exploitation    score=215.1
2. [E] php-var-destroy-uaf-rce         score=210.5
3. [E] linux-privilege-escalation      score=198.5
```

**判据**：`hits=` 字段只写 `body`、`name/tags/desc` 全空 ⇒ 你的关键词没进可检索面。
或者：命中卡与该产品毫无关系，但同时查单纯产品名（`skill_find "nginx"'）正常 ⇒ 是分词问题。

机制、修法、验收、影响面全在：
`skill_view(name='skill-library-maintenance', file_path='references/index-build-pitfalls.md')`

---

## C. 通用闸：自动化中新接入一个工具时，必跑「三证」

```
1. 探针自证：`<tool> -h` 或 `-version` 能证明装的是哪个实现
2. 正对照：拿一个已知会命中的目标跑一次，必须出预期行数
3. 交叉对照：同一目标用第二个工具（curl / nmap）跑，两边必须一致
```

三证不全时，得到的「0」只能写「未测」，不能写「不存在」。

**本类坑的发现路径**：把手工步骤串成一条自动化命令（`run_engagement.py`），
底层工具的假阴性立刻浮出水面 —— 手工逐个跑时人会自动绕过去，自动化会把它放大到每一个目标。
