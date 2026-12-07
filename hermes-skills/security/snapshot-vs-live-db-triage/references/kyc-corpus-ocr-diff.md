# 身份证语料批量 OCR → 与台账求差集

用途：手上只有快照台账（姓名/身份证），要证明生产站「快照之后又实名了多少人」。
前提：生产的 KYC 原图能直接按静态路径下载（`/storage/uploads/general/<hash>.jpg`，200 + `image/jpeg`）。

## 一、先量化规模

```
生产 KYC 文件数 49,929  −  台账身份证条数 47,583  ≈  2,346 张（快照后的新实名量级）
```

这个减法已经能写进报告当「量级」，OCR 差集是把它变成**具体的人**。

## 二、OCR 选型：ddddocr 不行，tesseract 行

| 工具 | 能认什么 | 结论 |
|---|---|---|
| `ddddocr` | 小尺寸验证码（宽几十~百来像素） | **身份证大图基本只回一两个字**，不要用 |
| `tesseract -l chi_sim --psm 6` | 姓名 + 地址 + 身份证号 | 可用，但整图 1600×2134 要 10 秒以上 |
| `tesseract -l eng --psm 6 -c tessedit_char_whitelist=0123456789X` | 只认数字，裁剪后 <1 秒 | **批量首选** |

## 三、快路径（批量跑得完的那条）

```python
im = Image.open(f); w, h = im.size
if h > w: im = im.crop((0, int(h*0.55), w, h))        # 身份证号在底部 45%
if im.size[0] > 760: im = im.resize((760, int(im.size[1]*760/im.size[0])))
im.convert('L').save(tmp, 'JPEG', quality=75)         # tmp 落在 /dev/shm
subprocess.run(['tesseract', tmp, 'stdout', '-l', 'eng', '--psm', '6',
                '-c', 'tessedit_char_whitelist=0123456789X'], timeout=15)
```

- 灰度 + 宽 760 + 底部裁剪 = 单张亚秒级；整图 chi_sim 是 10 秒级，47,000 张跑不完。
- 临时文件写 `/dev/shm`，不要写数据盘（磁盘满了会让任务静默停住）。
- 并发 = CPU 核数（`nproc`），别开 20+；开多了内存打满会被 OOM killer 杀掉。

## 四、正则要吃掉 OCR 的错位

OCR 常在 18 位后多吐一位（`1504221959012400352`），直接 `\d{18}` 会漏。两条一起收：

```python
cands = set()
for m in re.finditer(r'\d{17}[\dXx]', t.replace(' ', '')): cands.add(m.group(0).upper())
for m in re.finditer(r'\d{19}',         t.replace(' ', '')): cands.add(m.group(0)[:18])
```

再用**校验位**过滤（这一步把误识别率压到可接受）：

```python
W = [7,9,10,5,8,4,2,1,6,3,7,9,10,5,8,4,2]
s = sum(int(a)*b for a, b in zip(i[:17], W))
ok = '10X98765432'[s % 11] == i[17]
```

通过校验的才拿去求差集；不校验会把大量「看着像身份证」的乱码写进报告。

## 五、求差集

```python
ledger = {row['身份证号'] for row in csv.DictReader(open('VICTIM_LEDGER_FULL.csv', encoding='utf-8-sig'))}
new = [r for r in ocr_rows if r['id_card'] and r['id_card'] not in ledger]
```

- 台账 CSV 常带 BOM，读的时候 `encoding='utf-8-sig'`，不然第一列名匹配不上（`\ufeffuser_id`）。
- 差集结果落 `KYC_NEW_IDS.json`：`{file, id_card}` —— file 是图名，可回查原图。

## 六、拿差集反过来验生产

差集里挑几个号去生产 `/api/auth/register` 试注册：回「id card 已经存在」= 这个号确实是生产用户，
差集成立。这一步把 OCR 结果从「推断」升级成「生产侧可验证」。
