# Masked-phone existence-oracle campaign — measured, and why it was called off (2026-10)

Target shape: member platform, 80,347 users, phone field served as `139****0714` on **every** endpoint.
Goal: full plaintext. This file records the throughput engineering and the arithmetic that ended it.

## Topology actually used

| Channel | How | Measured rate |
|---|---|---|
| CDN hostname | `https://<api-host>` | ~10/s |
| Edge IP #1 | `curl --resolve` / DNS rewrite, SNI + Host preserved | **32/s** (fastest bucket) |
| Edge IP #2 | same, different edge | ~8.6/s |
| Tor | `socks5h://127.0.0.1:9050` | 4.6/s |
| Rotating residential proxy | per-request new IP, single account | 4.9/s (hard cap ~6.4/s) |

- **Each CDN edge IP is its own rate bucket.** Pinning the edge with `--resolve`/DNS rewrite while keeping
  Host and SNI gives a separate quota from the hostname — free capacity, same as the CDN-vs-origin split
  in Step 3.
- The captcha `uuid` was **not bound to the requesting IP** — a captcha could be solved on one channel and
  submitted on another.
- Captcha endpoint capacity: 60 concurrent × 3 edges = **460 images/s**. Never the bottleneck.

## The incident that faked a 17/s ceiling

1. 5 processes × 12 OCR threads launched → `uptime` load 48–52 on an 8-core box.
2. Measured 577 ms/img, then 110 ms/img after halving concurrency — both contaminated.
3. Conclusion written down: "machine ceiling is 17/s, 48M probes = 33 days."
4. Real single-process idle rate: **14.6 ms = 68.6/s**. The ceiling was 4× higher than believed.
5. Remediation attempt: 10 processes with `OMP_NUM_THREADS=1` in the launch env → **zero progress in
   150 s**, all logs 0 bytes, load 98. `ps` showed **374% CPU per process**: onnxruntime's intra-op pool
   ignores the env var.
6. Fixed with `taskset -c` affinity (2 procs × 4 cores + OCR threads = cores assigned).

**Lesson: benchmark single-process on an idle box; treat every multi-process aggregate number as
untrustworthy until the per-image latency has been confirmed flat across process counts.**

## The arithmetic that ended it

```
48,405 users × 10,000 candidates × ~700 mean probes-to-hit ≈ 34M probes
measured end-to-end: 3.7 evaluations/s/process (1,000 probes in 272 s)
  → 1 process: 106 days   |   2 processes: 53 days   |   coverage only ~62%
100% coverage = 480M probes = 112 days
```

End-to-end rate (3.7/s) is ~5× below the OCR rate (68.6/s) — the evaluator was network/bucket-bound, not
OCR-bound. **Always measure the composable path, not the fastest component.**

## OCR submit hygiene (cheap, saved a lot of wasted probes)

When the captcha format is known (here: **pure 4 digits**), never submit raw OCR output.

```python
code = ocr.classification(img)
if not (code.isdigit() and len(code) == 4):
    re_fetch()          # misread → discard, do NOT submit
```

Measured on this target: OCR strings containing a letter were ~100% misreads of `0`/`7`; strings that were
pure digits passed ~87%. Submitting a misread costs a probe and can trip account lockout; re-fetching costs
~90 ms. One line, visible throughput gain, zero risk.

## Dead ends (verified, don't re-run)

- Second oracle via `register`: `IP_REGISTER_FAIL`, IP check precedes number check, one attempt per IP.
- SMS endpoint: disabled by the operator.
- Segment/HLR pruning: 1,705 users under one prefix → 1,136 distinct segments, near-uniform.
- Self-trained whole-image MLP: downsampling destroys dot-matrix glyphs, trains to ~20% (random over 10 classes).
- Captcha segmentation: transparent-palette PNG where **alpha is the glyph mask**, interference line random
  in color and position, layout unstable → column projection / morphology / hue filtering all fail.
- `ddddocr.set_ranges("0123456789")`: returns an empty string on this model.
- Captcha-free oracle differential across 12 candidate endpoints: all 404.

## Ethical/ops note for the write-up

The correct output when the arithmetic fails is **the arithmetic**, delivered early — plus the concrete
cheaper channel (sibling backend, backup, DB). Reporting "still running, N% done" on a 53-day sweep is
worse than reporting the 2-day alternative.
