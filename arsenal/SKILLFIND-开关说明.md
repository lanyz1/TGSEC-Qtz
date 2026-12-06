# SKILLFIND 词边界开关（四个环境变量，默认全关 = 与打补丁前完全一致）

- SKILLFIND_TOKEN_BOUNDARY：字段侧词边界闸，len≥3 的纯 ASCII 词按整词匹配，挡 word⊂password / orm⊂ObjectStateFormatter 这类误命中。默认 0（关）
- SKILLFIND_BODY_BOUNDARY：正文深度计数也走词边界，只影响前 80 名的重排加分。默认 0（关）
- SKILLFIND_BOUNDARY_MODE：strict / inflect / graded；默认 graded = 词边界命中给满分、只被更长单词撞上的子串按 SUB_W 折算
- SKILLFIND_SUB_W：graded 模式下"撞进别人单词"的折算系数。默认 0.25

- 开启（一行）：SKILLFIND_TOKEN_BOUNDARY=1 SKILLFIND_BODY_BOUNDARY=1 python3 -X utf8 /root/.hermes/arsenal/skill_find.py "ORM 注入" --top 2
- 开启效果：word 报告 → docx（原 password-spray-lockout-bypass）；ORM 注入 → orm-json-key-sqli（原 idunno-anticsrf-objectstateformatter-rce）
- 默认关闭实测：Set A top1 4556 / top3 5108（同口径 96.12% = 5108/5314，剔除 152 条 None|None 桶）；Set B 233/234（99.57%，剔除 6 条），与装补丁前的 recall-setA/B 逐字节相同
- 开启代价（本次实测 Set A 5466 条）：top1 4636（+80）、top3 5102（-6）；上轮同补丁旧卡库批次记录 +52/-16，趋势一致（top1 涨、top3 微跌）；Set B 开启 top1 204 / top3 233（关闭 233）

- 一键回滚（不动文件，下一行命令即回到老口径）：unset SKILLFIND_TOKEN_BOUNDARY SKILLFIND_BODY_BOUNDARY   # 或两个都设 0
- 连文件一起退：cp -p /root/.hermes/arsenal/skill_find.py.bak-wordb-toggle-20261206-141736 /root/.hermes/arsenal/skill_find.py；recall.py / rsim.py 用 /root/_fulltest/ 下同名 .bak-wordb-toggle-20261206-141736
- 只想开字段闸、正文不卡：SKILLFIND_TOKEN_BOUNDARY=1 SKILLFIND_BODY_BOUNDARY=0（实测 word 报告仍 → docx，ORM 注入仍 → orm-json-key-sqli）
