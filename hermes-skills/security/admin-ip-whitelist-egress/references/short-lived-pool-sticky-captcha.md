# Short-lived CN pool + sticky captcha

## Pattern

```python
s = requests.Session()
s.proxies = {"http": f"http://{ip}:{port}", "https": f"http://{ip}:{port}"}
s.verify = False
# 1) target public-key / health (prefer over ipify — ipify burns short-lived nodes)
# 2) handshake + captcha init + sleep ≥2s (drag-time gate)
# 3) optional sticky check via SAME session to target; if changed → abort
# 4) verify(moveX + dragTrack with cumulative t≥1500ms) + register on SAME session
```

## Parallel triage

1. Fetch ≤200 nodes (`getnum=200`).
2. Concurrent cheap **target** probes → keep ~15 live Sessions.
3. On live set: one dummy admin login for whitelist oracle (`10014`/`429`/`10002`).
4. Register chain only on sticky survivors.
5. If admin shows `429` across allowlisted exits: **stop password attempts** until cooldown.

## 20007 oracle (split the message)

| message fragment | meaning | fix |
|---|---|---|
| 环境不一致 / IP或设备已变化 | exit or deviceId changed mid-chain | one Session + one deviceId; abort if exit drifts |
| 滑块拖动时间异常 | track wall-clock too short | lengthen `dragTrack[].t` sum to ≥1.5–2.5s; sleep ≥2s before verify |
| 轨迹数据不足 | missing dragTrack | send timestamped points, not offset alone |

Offset OCR can be perfect and still fail on **time**. Do not rotate proxies for a pure timing reject.

## Negative

- `urllib` per-request openers will rotate exit mid-captcha even when the same `ip:port` string is reused.
- Finding Session-sticky on httpbin then losing the node before handshake is normal — treat sticky as necessary not sufficient.
- Burning ipify before every handshake can kill the only sticky survivor; probe `secure/public-key` instead.
- Batch stats like `429×105 / 10002×0` mean allowlist OK but **account lockout** — stop admin sprays.
