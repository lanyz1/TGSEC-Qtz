# 新卡可调性四通道实测（2026-11-01）

对象：`threatwire-cve-briefs-2026-11`（11,277 → 13,606 字符，9,007 字符正文），索引 2,308 张。
问题：老板问「你现在先告诉我 新吸收的在实战的 能不能调用得到 现在」。

## 通道① 自动召回钩子（真调用，不是读代码）

```python
import importlib.util
spec = importlib.util.spec_from_file_location(
    "asr", "/root/.hermes/plugins/auto-skill-recall/__init__.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
r = m.on_pre_llm_call(user_message="碰到一台 Cisco ASA 防火墙 开了 SSL VPN 要不要试 76418")
print(len(r["context"]), "自动加载正文" in r["context"])
```

实测 8 条现场说法：

| 查询 | 排名 | 备注 |
|---|---|---|
| 碰到一台 Cisco ASA 防火墙 开了 SSL VPN 要不要试 76418 | **1** | 注入正文，ctx 7,779 字符 |
| Tomcat 10.1.5x 集群端口暴露 想打反序列化 | **1** | body=False（冷却） |
| WordPress 7.1.3 想抢升级窗口 装 php 代码 | **1** | body=False（冷却） |
| NetScaler ADC 默认配置 命令执行 | **1** | score 2402.9 |
| Grafana Editor 账号 联系人 凭据（补词后） | **1** | 补词前被 ueditor 抢 TOP1 |
| AD CS 普通域用户 拿域管 证书模板 SKI（补词后） | 2 | 补词前掉出前 5 |
| 自建 GitLab 19.4.1 能不能直接 RCE 正则那个洞 | 3 | 前两名 gitlab-public-recon / gitlab-path-traversal-file-read |

## 通道②③④

- `skill_view('threatwire-cve-briefs-2026-11')` → 全文 13,606 字符，7 节全在。
- `skill_find.py "threatwire CVE 简报 Cisco NetScaler" --top 1` → 第 1，score 2,930.6。
- `arsenal_load(name=…, section='现成 PoC')` → 首次 `TypeError: handle() got an unexpected keyword argument 'task_id'`。

## arsenal_load 的 bug 与修法

```python
# 错（Hermes 调工具时会传 task_id）
def handle(name: str, section: str = "", max_chars: int = 30000) -> str:

# 对
def handle(name: str, section: str = "", max_chars: int = 30000, **kwargs) -> str:
```

进程内带 `task_id` 复验：返回 1,329 字符（含 §6 PoC 表）。**运行中的网关仍挂旧代码**，需重启 gateway（`discover_plugins(force=False)` 幂等，不热加载）。

## 常量（`auto-skill-recall/__init__.py`）

`TOP_N=5` · `MIN_SCORE=350` · `AUTO_BODY_SCORE=700` · `BODY_MAX=6000` · `BODY_COOLDOWN=1800` · `CACHE_MAX=128`。

含义：
- 分数 350–700 → 只给卡名 + load 行；≥700 且 30 分钟内未灌过 → 连正文进去。
- 同一查询串前缀会进 `_cache`，**压缩回放时不会再刷屏**；但这也意味着同一个问句重发不会重新注入。
- `BODY_MAX` 6000：卡超过这个长度时后半部分（附表/附录）天然进不了上下文——所以卡的前 6,000 字符必须自包含。
