#!/usr/bin/env python3
"""百家姓拼音 x 数字后缀 密码字典生成器。

用法:
    python3 gen_surname_dict.py > /root/xing_dict.txt
    hashcat -m 0 todo_all.txt /root/xing_dict.txt --potfile-path=hc.pot -O -w 3 --force

实测（10,641 个 unbroken MD5 的全量集）：+55 / 12,913 条候选。
比手搓 lz123456 / zw123456 这类缩写覆盖面大得多。
"""

# 百家姓拼音（按使用频度优先，可自行截断）
SURNAMES = (
    "zhao qian sun li zhou wu zheng wang feng chen chu wei jiang shen han yang zhu "
    "qin you xu he lv shi zhang kong cao yan hua jin tao qi xie zou yu bai shui dou "
    "yun su pan ge xi fan peng lang lu chang ma miao feng hua fang ren yuan liu bao "
    "tang fei lian cen xue lei ni teng yin luo bi hao an fu pi bian kang gu meng ping "
    "huang mu xiao yao shao zhan mao di mi bei ming zang ji cheng dai tan song pang "
    "xiong shu qu xiang dong liang du ruan lan min ji gui xing jia lou rao zeng sha nie "
    "ju chao guan kuai hou jing hong quan huan gong"
).split()

# 数字 / 弱口令后缀（覆盖 123 系、生日系、连号系、年份系）
SUFFIXES = (
    "123 123456 1234 12345 1234567 12345678 123123 520 1314 111 000 666 888 999 "
    "abc a123 123a 123456789 2023 2024 2025 2026 521 1314520 1234567890 111111 "
    "000000 666666 888888 999999 666888 112233 123321"
).split()


def main() -> None:
    out = set()
    for s in SURNAMES:
        for suf in SUFFIXES:
            out.add(s + suf)              # zhang123
            out.add(s.capitalize() + suf)  # Zhang123
            out.add(s.upper() + suf)       # ZHANG123
    print("\n".join(sorted(out)))


if __name__ == "__main__":
    main()
