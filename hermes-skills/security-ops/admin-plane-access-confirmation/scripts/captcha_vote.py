#!/usr/bin/env python3
"""多阈值投票 OCR 一张图形验证码。

用法:
    python3 captcha_vote.py <image.png> [expected_len]

输出每位的多数票、票型与置信占比。识别结果只是候选，真正的判据是
提交后业务报错是否从「验证码错误」翻成下一层（如「密码不正确」）。

依赖: opencv-python, numpy, ddddocr
"""
import sys
import collections

import cv2
import numpy as np
import ddddocr

THRESHOLDS = (30, 40, 50, 60, 70, 80, 90, 100)


def variants(gray):
    out = []
    for th in THRESHOLDS:
        _, bw = cv2.threshold(gray, th, 255, cv2.THRESH_BINARY)
        out.append(bw)
        out.append(255 - bw)
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    path = sys.argv[1]
    expected = int(sys.argv[2]) if len(sys.argv) > 2 else 0

    gray = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
    if gray is None:
        print('cannot read image:', path)
        return 2

    ocr_plain = ddddocr.DdddOcr(show_ad=False)
    ocr_beta = ddddocr.DdddOcr(show_ad=False, beta=True)

    votes = []
    for im in variants(gray):
        ok, buf = cv2.imencode('.png', im)
        if not ok:
            continue
        data = buf.tobytes()
        for ocr in (ocr_plain, ocr_beta):
            try:
                text = ocr.classification(data)
            except Exception:
                continue
            text = ''.join(ch for ch in text if ch.isalnum())
            if text:
                votes.append(text)

    if not votes:
        print('no reading produced')
        return 1

    lengths = collections.Counter(len(v) for v in votes)
    length = expected or lengths.most_common(1)[0][0]
    same_len = [v for v in votes if len(v) == length]
    if not same_len:
        print('no reading of length', length, '- vote pool:', lengths)
        return 1

    consensus = []
    per_pos = []
    for i in range(length):
        counter = collections.Counter(v[i] for v in same_len)
        ch, n = counter.most_common(1)[0]
        consensus.append(ch)
        per_pos.append((i, ch, n, len(same_len), dict(counter)))

    print('reads:', len(votes), 'usable(length %d):' % length, len(same_len))
    print('consensus:', ''.join(consensus))
    for i, ch, n, total, dist in per_pos:
        share = n / total
        flag = '' if share == 1.0 else ('  <-- weak' if share < 0.6 else '')
        print('  pos%d %r %d/%d %s%s' % (i, ch, n, total, dist, flag))
    if all(n == total for _, _, n, total, _ in per_pos):
        print('NOTE: unanimous vote can still be systematically wrong; '
              'if the login keeps answering captcha-error, change preprocessing or read it by hand.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
