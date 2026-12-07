# Channel-keyed message / ledger IDOR

Use when an API exposes a conversation-style read: `histories`, `messages`, `hotmessages`, `headermessage`, `chatlist`, `room/*`, or any route whose only key is a `channel` / `conversationId` / `roomId` / `sessionId` string. These routes are usually written as "my history" but implemented as `match{channel: <param>}` against a message index, with no check that the caller belongs to that channel.

## Procedure

1. **Do not guess the channel format — ask the server for it.** Call the route's meta sibling (`friends.meta`, `chat.meta`, `conversation.list`) with your own session and read back the channel string the server itself emits (often an array of strings). Then reuse that exact separator and ordering with a third-party ID. Guessing separators (`_`, `-`, concatenation) burns rounds: the correct one is frequently `a:b` and every wrong guess returns an empty collection, indistinguishable from a well-guarded route.
2. **Prove the missing membership check with a third party's key, not with your own.** Your own channel returning data proves nothing. Send `channel = <other uid>:<my uid>` for a real uid you never talked to; a populated result set is the finding. Keep the count and one record for evidence.
3. **Enumerate system/bot accounts to find the high-value channel classes.** Bots and system services occupy round-number UID blocks, one block per message class. Sweep a dozen round prefixes against the target uid:
   - `10000` binding/referral notices, sometimes customer-support threads (biggest PII class on consumer platforms)
   - `10001` login/security notices
   - `20000` wallet/ledger: gold movements, deposits, payouts, jackpots, bound-telephone events
   - `30000` / `40000` / `50000` upward — scan them on every new platform; a block that is empty on one build is populated on another
   Each bot block costs one request. Finding the wallet block turns a chat IDOR into a full financial-ledger read for any uid.
4. **Read the record shape before paginating.** Message stores wrap the payload two or three levels deep (e.g. `hits[]._source.context.content.text` for the template name plus `.content.context` for the business fields), and the cursor the route wants is the *inner* record id, not the hit id. Print one raw record and map the tree first; parsing the top level only yields zero usable rows and looks like a dead route.
5. **Test pagination by doubling `size`.** Many handlers pass the parameter straight into the query builder, so `size` honors values far above the default (10 → 50 → 200 observed) while an unset call silently returns a page of 10. Combine with the id cursor: `{"channel": ..., "size": 200, "id": <last record id>}`, loop until no new ids, dedupe by id. A whole channel of >1000 events then takes a handful of requests.
6. **Quantify reach before reporting.** Take a random sample of real UIDs (from an already-harvested census, not self-created guests), count how many return any records, and report `M/N sampled with data, total events, plus one worked example`. State plainly which datasets the channel does and does not contain.

## Pitfalls

- **Your own client's read cap manufactures empty results.** A fixed-length read (`resp.read(6000)`) against `size=200` cuts the JSON mid-string: the parse fails or yields 0 hits, and the route looks dead. Read the full body (`Content-Length`, or read to EOF) before concluding anything about a large page size. Same failure mode as any harvest: verify the client can hold the response before judging the server.
- **Channel is a keyword term, not free text.** `*`, `%`, `_all`, a bare uid, or a prefix like `10000:` all return 0 — the query is an exact-term match, not a wildcard. Sending an object/DSL payload (`{"match_all":{}}`) produces a parser error, which proves the value does reach the query but the injection path is closed; stop there instead of reshaping payloads.
- **"No text specified" from the route usually means the channel param was absent**, not that `text` is the real parameter — the handler falls back to a full-text query when no channel is supplied. Supply `channel` alone and the error disappears.
- **A ledger is not KYC.** Payout records typically carry amount, fee, order id, platform order id, payout channel, reviewer, and balance-at-the-time, while the beneficiary account field is empty (`bankName: "undefined"`). Never report "got withdrawal accounts" when all you have is the transaction list; name the missing leg (account number / KYC) in the deliverable.
- **Bot channels interleave real user messages.** A template-driven channel can contain genuine user-typed replies. Treat the whole channel as sensitive: count and sample, do not bulk-export message bodies or paste them into a report.
- **Stay read-only.** Channels also exist for send/bind/follow actions (`sendtext`, `initiation`). Only call read routes; a wrong route in a batch list fires a real message to a real user.
