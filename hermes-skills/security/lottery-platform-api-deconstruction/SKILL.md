---
name: lottery-platform-api-deconstruction
aliases: ["彩票站开奖接口怎么扒", "博彩接口签名怎么还原", "开奖数据从哪个接口拿", "盘口下注接口怎么复刻"]
description: >-
  测绘引擎·Reverse-engineer Chinese lottery/gambling platform APIs for card data, draw
  results, and betting endpoints. Covers getPreNumber, DOM card data, timing analysis, and
  attack vector assessment.
owned: true
tier: ops
pack: survey-skill
---

# lottery-platform-api-deconstruction（测绘引擎）

本卡已收编为测绘引擎作业卡。打站 / 假支付 / Actuator / 芋道代付仍走专卡。

全文与脚本目录：`docs/learning/skill-store/skills/lottery-platform-api-deconstruction/`

溯源（仅标记）：`hermes/security-research`

---

# Lottery Platform API Deconstruction

Techniques for reverse-engineering Chinese lottery/gambling platforms (必发彩票, etc).

## Card Deck Mapping

These platforms often use a **limited deck** (not full 52 cards). Common variants:

### 28-Card Deck (百人梭哈 BASH)
- Cards: 8, 9, 10, J, Q, K, A × 4 suits = 28 cards
- Numbering (1-28):
  - 1-7: ♦8 → ♦A (suit=0)
  - 8-14: ♣8 → ♣A (suit=1)
  - 15-21: ♥8 → ♥A (suit=2)
  - 22-28: ♠8 → ♠A (suit=3)
- Formula: `rank = (n-1) % 7` (0=8, 1=9, ..., 6=A), `suit = Math.floor((n-1) / 7)` (0=♦,1=♣,2=♥,3=♠)
- **CRITICAL**: Map must be verified against actual webpage display. Don't assume any mapping.
- **28-card formula trap**: Use `rank = (n-1) % 7; suit = Math.floor((n-1) / 7)`. Do NOT use `(n-1)%4` for rank or `(n-1)//4` for suit.

### Standard 52-Card Deck
- Used by games that include 2-7 ranks
- Formula: `rank = (n-1) % 13 + 1`, `suit = Math.floor((n-1) / 13)` (0=♠,1=♥,2=♣,3=♦)

## Pre-Number API (`getPreNumber`)

Most A-class games expose a `getPreNumber` API. Returns 4 cards/player (16 numbers for 4 players) — NOT the full hand. The 5th card (face-down) is **never** in the response.

## DOM Data Timing Analysis

### `roundNo` DOM Element
- Contains 20+ `<li>` elements with card numbers
- **CRITICAL**: These are usually the **previous round's** complete hands, not current

## Attack Vector Assessment

| Vector | Method | Success Rate |
|--------|--------|-------------|
| PreNumber 5th Card | Check if API returns all 5 cards | Rare |
| ClientTime Manipulate | Submit bet with time before draw cutoff | Unlikely |
| CancelBet Race | Place bet, cancel if result bad | Unlikely |
| roundNo Preload | Read DOM data before submit disables | Unlikely |
| WebSocket Intercept | Monitor WS messages for early result push | Worth trying |
| LotteryPlan Data | Check plan for pre-determined results | Rare |

## Extended Domain: Forex Broker IB Portals

The API reverse-engineering techniques used for gambling platforms also apply to forex broker IB portals.

### Key Differences

| Aspect | Gambling Platform | Forex IB Portal |
|--------|-------------------|-----------------|
| CDN | OpenResty/jkydns/CloudFront | CloudFront |
| Auth | AES-based request signing + Bearer JWT | Cookie-based JWT, custom `token:` header |
| API Framework | Vue 3 + Vite + Axios | Umi.js (Ant Design React) |
| User Enumeration | `getNewestBonusList` (public) | `/user/relationship/page` (auth required) |
| TLD | .vip/.com/.xyz | .com.au/.sc (offshore) |

### Auth Flow (IB Portal)
- Token in cookie (`token=`), NOT localStorage
- Sent as custom `token:` header (NOT `Authorization: Bearer`)
- Additional headers: `platform: IB`, `X-API-VERSION: 2.44.0`, `browserfingerprint: <userId>`
- API on separate subdomain (`api.xxx.com` not `ib.xxx.com`)

### Commission-Based Relationship Discovery

In forex IB systems, **two separate relationship trackers exist**:

| System | Field | Tracks | Visible Via |
|--------|-------|--------|-------------|
| IB Agent Tree | `parentAgentUserId` | Formal IB sponsorship | `/user/current/info` |
| Commission Link | Invitation code + rebate rules | Commission from trading activity | `agentRebateRule/{userId}` |

**When `parentAgentUserId: null` but user claims a parent exists** — query the rebate rules from the claimed parent's token:
```
GET /api/ib/user/manages/agentRebateRule/{targetUserId}
```
- `code: 0000` with rebate data → Commission link EXISTS
- `code: 1000` "数据未找到" → No relationship

**Confirmed case**: CN29331658 (userId=1073981, parentAgentUserId=null) could see CN29611306 (userId=1089517)'s rebate rules, confirming the commission link despite null parentAgentUserId.

### IB Portal API Pagination Trap
`/user/relationship/page` returns at most **10 records total** regardless of `size` or `page` parameters.

### Token Expiration
Code `2000` = token expired. Ask user to refresh and re-extract:
```javascript
document.cookie.match(/token=([^;]+)/)[1]
```

### Invitation Code Chain Detection

**Problem**: IB API has NO endpoint to look up who owns an invitation code. `agentSearch/field?field=U17FZ` returns empty. `getBasicInfo` always returns current user regardless of userId parameter.

**Workaround**: The invitation code relationship exists but is invisible via API. Evidence:
- Invitation link: `https://i.ecmarkets.sc/api/client/pm/2/{CODE}` (redirects through `.com` → main site)
- Rebate API from parent token can confirm relationship exists
- `parentAgentUserId` may remain `null` even when commission relationship exists

**Practical approach**: If user has two accounts where one registered via the other's invite link:
1. Log in as parent → call `manages/agentRebateRule/{childUserId}` from parent's token
2. If returns `code: 0000` with rule data → relationship confirmed
3. If returns `code: 1000` → no direct commission link
4. The upstream inviter's code owner CANNOT be found via IB API — needs CRM/backend access or database query

### Public User Enumeration via getNewestBonusList

For BFCP/gambling platforms, `getNewestBonusList` (no auth) returns ~25 user records:
```json
{"accountId": 1022225790, "loginName": "188****1111", "awardAmount": 123.45, "vipLevel": 3, ...}
```

This gives a starting set of `accountId` values for user hierarchy probing. Cross-reference with login-required APIs (`lowerQuery`, `PersonalInfoCache`) to map the agent tree. However, `accountId` format differs from `uid` (CN29331658) format — may need conversion.

## Reference Files

| File | Description |
|------|-------------|
| `references/bfcp-session-20260721.md` | Full session log: platform details, attack vectors, timing analysis, corrected mapping |
| `references/bfcp-bash-autobet-28card.md` | BASH 百人梭哈 auto-bet script details and verified 28-card mapping |
| `references/monte-carlo-probability-analysis.md` | Probability estimation via Monte Carlo + Kelly Criterion |
| `references/bfcp-api-exploitation-patterns.md` | BFCP API encryption format IDOR/user hierarchy exploitation |
| `references/ecmarkets-ib-portal-api-recon.md` | **Full forex IB portal guide**: API discovery, auth flow, user hierarchy enumeration, commission relationship detection, pagination traps, complete user field reference, customer list API (`manages/ordinary/type` POST), agent performance API (`rebate/getAgentPerformanceStatistics` POST) |
