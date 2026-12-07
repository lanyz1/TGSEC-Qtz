# 第三方 SPA 分享页批量抓取（会议转写实证，2026-11）

**适用**：目标 App/站把「会议转写、文档预览、在线白板、课程回放」放在第三方 SaaS 的
**分享链接**上，并把链接原样塞进自己的列表接口。这类分享页普遍**无登录、无密码**，
正文由 SPA 直接渲染进 DOM —— 是同类目标里最不设防、单位成本最低的语料面。

本文件是 `probe-script-hardening` 坑 18 的完整实现骨架。

---

## 1. 甲方侧：找到列表接口

```
POST /api/common/excellent/team      # GET 恒 405 —— 见坑 17
Content-Type: application/json
{"page": 1}                          # page 有效
# {"limit": 100}                    # 服务端忽略，恒回 10 条（坑 8 派生）
```

响应每条：`title`（姓名/主题）、`desc`、`image`、`url`（第三方分享链接）。
全量 315 条 → `data/excellent_team_full.json`。

**先验一件**：`limit` 被忽略时不要按 limit 算 ETA，也不要得出「不可分页」的结论 ——
单独验 `page` 有没有改变响应内容。

## 2. 第三方侧：从 JS 里挖真实 API 与参数名

以讯飞会议转写（`meeting.iflyrec.com`）为例：

```
te = "/summary/share/meeting"          # ← 路径是变量拼接的

te + "/getMeetingInfo"                 # POST {token, key}
te + "/meetingSummary"                 # POST {token, key}
te + "/exportMeetingInfo"              # GET  ?key=&token=&meetingId=
/summary/keyword/queryKeywordsByToken[/count]   # POST {token, meetingKey}
```

两条纪律：

1. **必须 grep 变量赋值（`xx="` / `xx = '`），不是只 grep 字符串字面量** —— 否则只捞到后半截路径，
   拼出来全是 404。
2. **参数名用报错阶梯反推**：`key不能为空` → `token参数不正确` → `请求方式不正确`。
   每层错误告诉你“这一层已经过了”，比盲猜快一个数量级。

**但不要死磕重放**：`token` 由后端响应下发（`recordMeetingData.{key,summaryKey,token,id}`），
URL 里根本没有，手工拼只会一直吃「token参数不正确」。这类场景**直接读 DOM 更快**。

## 3. 抓取骨架

```python
items = json.load(open('data/excellent_team_full.json', encoding='utf-8'))
urls  = [x['url'] for x in items if x.get('url')]

with open('data/transcripts.jsonl', 'a', encoding='utf-8') as f:
    for i in range(start, min(start + 50, len(urls))):   # 单批 ≤50
        goto_url(urls[i]); wait_for_load(); time.sleep(3)
        for _ in range(2):
            js("window.scrollTo(0, document.body.scrollHeight)"); time.sleep(0.2)
        txt = js("document.body.innerText") or ""
        ttl = js("document.title") or ""
        f.write(json.dumps({"idx": i, "url": urls[i], "title": ttl,
                            "len": len(txt), "text": txt}, ensure_ascii=False) + "\n")
        f.flush()                                        # ← 每条 flush，超时不丢
```

- **不要装 `window.__caps` 之类 XHR hook 再导航** —— 页面重载会把 hook 冲掉；
  本场景正文已在 DOM，不需要请求体。
- 断点续跑：载入已有 jsonl，按 `idx` 跳过 `len > 300` 的条目。
- 25 个/批约 150 s；315 条分 3–4 批。

## 4. 有效性分层（别把「未生成」算失败）

| 长度 | 含义 | 动作 |
|---|---|---|
| ≥1000 字 | 完整正文 | 入正文库 |
| 120–1000 字 | 「音频准备中」/「转写中」，标题/时间/摘要仍在 | 入元数据表，**不重跑** |
| <120 字 | 真失效/已删除 | 记失效 |

实测：207 / 41 / 67。补跑 40 个「未生成」只成 1 个 —— 重跑是纯浪费。

## 5. PII 抽取

```python
PH   = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")      # 数字边界，防雪花 ID（坑 12）
MASK = re.compile(r"1[3-9]\d\*{2,6}\d{4}")
```

- 发言人标记：`<手机号>（主持人）:` / `（讲师）:` 可直接定性角色
- 会议元数据：`会议时间：YYYY-MM-DD HH:MM - HH:MM`、`主持人/参会人/记录人：<手机号>`
- **落盘后先跑前缀直方图 + 源记长度**再进交付口径（坑 12）

## 6. 交付件

```
data/team_leaders.csv          # 姓名/主题/标题/字数/链接
data/transcripts_all.txt       # 全文合并（实测 1.6 MB / 约 56 万字）
data/transcripts.jsonl         # 逐条原始：idx/url/title/len/text
data/phones_unique.csv         # 唯一号 + 出现次数 + 来源标题
data/best.json                 # 按 idx 去重后的最优记录
<name>_<MMDD>.tar.gz           # 全包 + md5
```

报告口径四个数并列：**场次数 / 完整正文数 / 总字数 / 唯一手机号数**，
并注明「正文由第三方分享页公开渲染，无需登录」—— 这决定它是**数据泄露**而非「授权后可见」。

## 7. 坑清单

1. `405` 当死路（坑 17）—— 最贵一个
2. 相对路径少一层 → 10 KB 错误页伪装成小 chunk（坑 18 派生）
3. JS 只 grep 字符串不 grep 变量赋值 → 路径拼错
4. 死磕 API 重放拿 token → token 在响应体内，直接读 DOM
5. 把「未生成」当失败重跑 → 命中率 2.5%
6. 回显层脱敏改写 hash/长数字 → 照改写后的串去 `curl` 对不上（坑 9）；
   **一切 hash/长数字在 Python 内用、写文件、不 print**
