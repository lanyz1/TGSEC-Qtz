# 顺序 ID 批量枚举工程

适用于任何自增 ID 的批量探取：上传记录、订单号、发票号、验证码记录、工单号。

## 骨架

```python
# 固定 token 从文件读，worker 内绝不重新登录
TOK = open('/tmp/token.txt').read().strip()

def run_proc(pid, start, end, outfile, nthreads=25):
    q = queue.Queue()
    for i in range(start, end): q.put(i)
    f = open(outfile, "w")
    def worker():
        s = requests.Session()              # keep-alive 是关键
        s.headers.update({"User-Agent": "...", "Connection": "keep-alive"})
        while True:
            try: i = q.get_nowait()
            except queue.Empty: return
            d = s.get(url_for(i), timeout=8).json()
            if url := extract_url(d):
                with lock: f.write(json.dumps({"id": i, "url": url}) + "\n")
    ts = [threading.Thread(target=worker, daemon=True) for _ in range(nthreads)]
    ...
```

- 4 进程 × 25 线程 ≈ 200 req/s；单进程 20 线程 ≈ 85 req/s。
- 每进程写独立 `part_N.jsonl`，避免跨进程锁；结束后合并、按 id 去重。
- 进度打点按「已完成数」每 2000 条一行，便于判断是否被限速（err 激增）。
- 只记 URL，不下载：URL 文本几十万条也只有几百 MB。

## 合并去重

```python
seen = {}
for path in glob.glob('part_*.jsonl') + ['old.jsonl']:
    for l in open(path):
        d = json.loads(l); seen[int(d['id'])] = d['url']
json.dump([{"id": k, "url": v} for k, v in sorted(seen.items())], open('all.json','w'))
```

## 观测指标

- **速率**：每 16 秒看一次行数增量，换算 req/s。突然掉一半先怀疑另一条重活（下载/OCR）抢带宽或 CPU。
- **错误率**：`err` 从 0 涨到几十 → 网络抖动；全部 700 → token 被别的登录吊销；全部 503/1008 → 限速。
- **进程数**：`pgrep -c -f <script>` 应等于进程数；少一个说明有分片死了，补跑该区间。

## 收尾

- `pgrep -f <脚本>` 取 PID 后 `kill <PID>`；不要 `pkill -f <脚本名>`（会匹配到承载命令的 shell 自身）。
- 分片文件行数应接近相等；某片明显少就是提前断了。
- 统计日期/目录分布（URL 里的 `YYYYMM`）能反推业务时间线和真实用户规模。
