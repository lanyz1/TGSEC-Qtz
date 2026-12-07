#!/usr/bin/env python3
"""Generic slider captcha solver: minimum local variance inside pieceY band.

Usage:
  from slide_var import solve
  x = solve(bg_b64, piece_b64, piece_y)     # returns int x offset in px

Why variance, not template match: the puzzle notch is a flat colour patch, while
template matching drifts on textured backgrounds. Restricting the search band to
pieceY +- 3 is what makes it reliable (a full-image search locks onto dark
background regions instead).
"""
import base64
import numpy as np
try:
    import cv2
except ImportError:  # pragma: no cover
    cv2 = None


def _decode(b64_or_bytes):
    if isinstance(b64_or_bytes, str):
        if "," in b64_or_bytes:
            b64_or_bytes = b64_or_bytes.split(",", 1)[1]
        raw = base64.b64decode(b64_or_bytes)
    else:
        raw = b64_or_bytes
    arr = np.frombuffer(raw, dtype=np.uint8)
    return cv2.imdecode(arr, cv2.IMREAD_COLOR)


def solve(bg_b64, piece_b64, piece_y, y_tol=3, topk=5):
    """Return the most likely notch x offset, plus candidate list."""
    if cv2 is None:
        raise RuntimeError("opencv-python is required: pip install opencv-python-headless")
    bg = _decode(bg_b64)
    piece = _decode(piece_b64)
    if bg is None or piece is None:
        raise ValueError("failed to decode bg/piece image")

    ph, pw = piece.shape[:2]
    gray = cv2.cvtColor(bg, cv2.COLOR_BGR2GRAY)
    H, W = gray.shape

    y0 = max(0, int(piece_y) - y_tol)
    y1 = min(H - ph, int(piece_y) + y_tol)
    if y1 <= y0:
        y0, y1 = 0, max(0, H - ph)

    cands = []
    # slide horizontally, variance of the window; flat notch = lowest variance
    for y in range(y0, y1 + 1):
        band = gray[y:y + ph, :]
        for x in range(0, W - pw + 1):
            win = band[:, x:x + pw]
            cands.append((float(np.var(win)), x, y))
    cands.sort(key=lambda t: t[0])

    # cluster: take the first candidate, then keep only ones far from already-picked x
    picked = []
    for var, x, y in cands:
        if all(abs(x - px) > pw * 0.5 for px, _ in picked):
            picked.append((x, y))
        if len(picked) >= topk:
            break
    return picked[0][0], picked


def track(distance, start=(0, 0, 0)):
    """Generate a human-ish drag track. First point MUST be (0,0,0)."""
    pts = [{"x": start[0], "y": start[1], "t": start[2]}]
    total = int(distance)
    cur_x = cur_t = 0
    v = 0.0
    while cur_x < total:
        if cur_x < total * 0.7:
            v = min(v + 1.2, 9.0)
        else:
            v = max(v - 1.6, 0.6)
        step = max(1, int(round(v)))
        cur_x = min(total, cur_x + step)
        cur_t += int(12 + 8 * (0.5 - abs(0.5 - cur_x / max(total, 1))))
        pts.append({"x": cur_x, "y": 0, "t": cur_t})
    if pts[-1]["x"] != total:
        pts.append({"x": total, "y": 0, "t": cur_t + 10})
    return pts


if __name__ == "__main__":
    import sys, json
    if len(sys.argv) < 4:
        print("usage: slide_var.py <bg.png> <piece.png> <pieceY>", file=sys.stderr)
        sys.exit(2)
    with open(sys.argv[1], "rb") as f:
        bg = base64.b64encode(f.read()).decode()
    with open(sys.argv[2], "rb") as f:
        pc = base64.b64encode(f.read()).decode()
    x, cands = solve(bg, pc, int(sys.argv[3]))
    print(json.dumps({"x": x, "candidates": cands}, ensure_ascii=False))
