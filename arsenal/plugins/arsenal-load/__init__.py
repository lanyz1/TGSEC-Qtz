"""arsenal_load — 按卡名直接读任意技能卡正文（不受 skills.disabled 屏蔽）。

背景：config 里 1,805 张卡被 skills.disabled 屏蔽，内置 skill_view 会直接拒绝，
但知识在磁盘上。本工具给模型一条随时可取的正路：给卡名，返回 SKILL.md 正文
（归档卡返回 legacy 原件），大文件返回目录 + 前若干行。
"""
import os
import re
import sqlite3

DB = "/root/.hermes/arsenal/arsenal.db"
MAX_CHARS = 90000

SCHEMA = {
    "name": "arsenal_load",
    "description": (
        "按名字加载本地技能卡正文（含被 skills.disabled 屏蔽的 1,805 张，绕过 skill_view 的禁用闸）。"
        "用法：先 arsenal_find 或 <skill-recall> 拿到卡名，再 arsenal_load(name='卡名')。"
        "可选 section 传二级标题关键字，只返回该节。"
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "name": {"type": "string", "description": "技能卡名，如 windows-ad"},
            "section": {"type": "string", "description": "可选：二级标题关键字，只返回该节"},
            "max_chars": {"type": "integer", "description": "返回上限，默认 30000"},
        },
        "required": ["name"],
    },
}


def _row(name):
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=8)
    c.row_factory = sqlite3.Row
    r = c.execute(
        "SELECT name,status,category,description,body_path,path,legacy,headings FROM skills WHERE name=?",
        (name,),
    ).fetchone()
    if r is None:
        r = c.execute(
            "SELECT name,status,category,description,body_path,path,legacy,headings FROM skills WHERE name LIKE ? LIMIT 1",
            (f"%{name}%",),
        ).fetchone()
    c.close()
    return r


def _strip_front(text):
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end > 0:
            return text[end + 4:].lstrip("\n")
    return text


def _cut_section(body, key):
    parts = re.split(r"(?m)^(#{2,3})\s+(.+)$", body)
    # parts: [pre, hashes, title, chunk, hashes, title, chunk, ...]
    for i in range(1, len(parts), 3):
        if i + 2 < len(parts) and key.lower() in parts[i + 1].lower():
            return f"## {parts[i+1]}\n{parts[i+2]}"
    return ""


def handle(name: str, section: str = "", max_chars: int = 30000, **kwargs) -> str:
    name = (name or "").strip()
    if not name:
        return "ERROR: name 为空"
    r = _row(name)
    if r is None:
        return f"ERROR: 没有这张卡：{name}"
    path = r["body_path"] or r["path"]
    for cand in (path, r["path"], r["legacy"]):
        if cand and os.path.exists(cand):
            path = cand
            break
    else:
        return f"ERROR: 卡在库里但文件不存在：{name} -> {path}"
    try:
        raw = open(path, encoding="utf-8", errors="replace").read()
    except Exception as e:
        return f"ERROR: 读取失败 {path}: {e}"
    body = _strip_front(raw)
    tag = "归档原件" if path != r["path"] else "正文"
    head = (
        f"# {r['name']}  [{r['status']}] cat={r['category']}\n"
        f"# {r['description']}\n# file={path} ({tag}, {len(body)} chars)\n\n"
    )
    if section:
        cut = _cut_section(body, section)
        if cut:
            return head + cut[:max_chars]
        return head + f"(没找到含 '{section}' 的二级标题，返回全文)\n\n" + body[:max_chars]
    if len(body) <= max_chars:
        return head + body
    return (
        head
        + body[:max_chars]
        + f"\n\n...[截断，全文 {len(body)} 字符] 二级标题：{(r['headings'] or '')[:1200]}\n"
        + "用 section='某标题' 取指定章节，或 max_chars 调大。"
    )


def register(ctx) -> None:
    ctx.register_tool(
        name="arsenal_load",
        toolset="arsenal",
        schema=SCHEMA,
        handler=handle,
    )
