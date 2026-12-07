# After KYC: the agent-role pivot (and how to actually talk to their CS)

Companion to the gate-ladder section in SKILL.md. Use when tier 1 (KYC) is cleared and the remaining
modules are all paywalled / member-gated, or when the user says the technical surface is exhausted.

## Why the agent role beats more fuzzing

The API is **role-gated by a JWT integer** (`uType`: 1 = player, higher = agent/admin). Everything we
have mapped so far is the `uType=1` view. The agent view is a different endpoint set on the same host:
downline phones, real names, deposits, withdrawals, commission. That is user data — the thing the
engagement is actually after — reachable with a legitimate login instead of an exploit.

So the pivot is not "social engineering as a last resort"; it is **acquiring the role that unlocks an
unmapped API tier**. Treat it as privilege escalation by business process.

## Opening the channel: the embedded web CS widget

Targets that embed `_MICHAT` / xianshangkefu-style visitor widgets give you a live human seat with no
TG account and no login. Two traps cost an hour if you don't know them:

1. **The session auto-ends on idle.** After a few minutes the transcript gains
   「由于很久没有收到您的消息，系统自动结束了对话」 and the bottom collapses to two round buttons:
   `Continue chatting` / `Leave a message`.
2. **The input is 0×0 while collapsed.** Every `input`/`textarea`/`contenteditable` has a 0×0 box and
   `is_visible()` is false — that does NOT mean there is no input. Do not conclude "only leave-message
   is available".

Revive + send (Playwright over CDP):

```python
pg.get_by_text("Continue chatting").first.click()   # then wait 3-5 s
box = pg.query_selector("#textcontent")              # .InputArea-value; grows to ~1270x60 once open
box.click(); pg.keyboard.type(MSG, delay=15)
pg.query_selector("text=Send").click()               # Enter is often unbound
```

**Proof of delivery** is the transcript gaining a line `Me <HH:MM:SS>` followed by your text. A 200 or a
missing error is not proof.

State-reading tip: screenshot the page and ask `vision_analyze` "where is the input box, is there a send
button" — far faster than guessing selectors against a widget whose DOM lies about visibility.

Multiple watcher tabs open the same URL repeatedly; match by URL and use the first, but never send from
a freshly opened duplicate (it is a different session and the conversation is split).

## The pitch that works

Never ask for the backend address — that trips the defensive script instantly and yields nothing.

> 你好，我是做团队的，手上有一些客户资源，想跟你们合作做代理，请问代理后台怎么开？需要什么条件？
> 方便留个联系方式详聊吗

Agents are their revenue model, so an inbound agent is a customer, not a threat. Expected follow-ups:
which markets / how much volume per month / do you have a team. Answer plausibly and keep the same
persona for the whole thread.

Things the CS will hand over that are worth as much as the role:

- the **agent backend URL** and login method (new attack surface, weaker authz than the player API)
- an **APK download link** or a **new official domain** (both are surfaces we could not reach before)
- a **WeChat / Telegram contact** for the 招商 manager (moves the thread off the monitored widget)

## Monitoring cadence

Live seats work short shifts. Poll the widget every **5 minutes** (not 20) with a no-output-silent cron;
deliver the raw reply text the moment it appears. Record every outbound message and reply in the case
file so a later session does not re-ask the same question and blow the persona.
