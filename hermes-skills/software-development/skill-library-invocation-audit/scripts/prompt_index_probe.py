#!/usr/bin/env python3
"""读 state.db 里渲染后的系统提示，量出模型实际看到的技能目录。

用法:
    python3 prompt_index_probe.py              # 最新一条 system prompt
    python3 prompt_index_probe.py <keyword>    # 含关键词的最新一条

输出: 技能行数 / 块字符数 / 系统提示总字符数 / 逐行长度分位 / 触发词被截断的卡名。
判据: 行数 ≈ config 里 enabled 卡数（少了 = disabled 或条件过滤）；
      触发词落在 57 字后的卡 = 模型只看到半句，需把关键词前置。
"""
import os, re, sqlite3, sys

DB = os.path.expanduser("~/.hermes/state.db")
LIMIT = 60  # agent/skill_utils.py: SKILL_PROMPT_DESC_LIMIT
TRIG = re.compile(r"(Use when |用户提到|触发[:：]|使用时|需要时)")


def load_prompt(keyword: str | None) -> str:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        cur = con.cursor()
        if keyword:
            cur.execute(
                "select prompt from system_prompts where prompt like ? "
                "order by rowid desc limit 1",
                (f"%{keyword}%",),
            )
        else:
            cur.execute("select prompt from system_prompts order by rowid desc limit 1")
        row = cur.fetchone()
        if not row:
            sys.exit("no system prompt matched")
        return row[0]
    finally:
        con.close()


def main() -> None:
    keyword = sys.argv[1] if len(sys.argv) > 1 else None
    prompt = load_prompt(keyword)
    m = re.search(r"<available_skills>(.*?)</available_skills>", prompt, re.S)
    if not m:
        sys.exit("no <available_skills> block in this prompt")
    block = m.group(1)
    lines = [ln.strip() for ln in block.splitlines() if ln.strip().startswith("- ")]

    lens = sorted(len(ln) for ln in lines)
    p = lambda q: lens[min(len(lens) - 1, int(len(lens) * q))] if lens else 0

    print(f"prompt chars   : {len(prompt)}")
    print(f"skills block   : {len(block)} chars")
    print(f"skill lines    : {len(lines)}")
    print(f"line len p50/p90/max: {p(0.5)} / {p(0.9)} / {lens[-1] if lens else 0}")

    truncated = [ln for ln in lines if ln.rstrip().endswith("...")]
    print(f"truncated (…): {len(truncated)}")

    cut = []
    for ln in truncated:
        body = ln.split(": ", 1)[1] if ": " in ln else ln
        mm = TRIG.search(body)
        if mm and mm.start() >= LIMIT - 3:
            cut.append(ln.split(": ", 1)[0].lstrip("- "))
    print(f"trigger cut off: {len(cut)}")
    for name in cut[:15]:
        print(f"  - {name}")


if __name__ == "__main__":
    main()
