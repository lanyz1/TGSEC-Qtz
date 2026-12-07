# Decepticon 战术层 · contracts（10 张）

> 蒸馏自 BitterSecurity/Decepticon `skills/` 目录。每节保留触发条件、章节骨架与首条可执行命令。


## access-control
**用途**: Missing modifiers, wrong msg.sender checks, default-public functions, missing onlyOwner / onlyRole / onlyDAO authorization.
**触发词**: smart contract access control onlyowner missing modifier privilege
**章节**: Audit steps | 1. Find every state-changing function | 2. For each external/public state-changer, ask | 3. Audit each modifier | 4. Specific anti-patterns to grep | 5. Initializer bugs | 6. Function-selector collisions (proxies) | 7. Role grant/revoke | PoC template (Foundry) | Severity calibration | CVSS | Defender remediation | Known exemplars
```bash
# Functions that are NOT view/pure and NOT internal/private
grep -rE 'function [a-zA-Z_]+\(.*\)(public|external)' src/ | grep -v 'view\|pure'
# Or via slither
slither . --print function-summary
```
```bash
# Functions accidentally external (default in Solidity <0.5)
grep -rn 'function [a-zA-Z_]*[^ ]* *{' src/ | grep -v 'internal\|private\|public\|external'
# msg.sender == tx.origin (phishable)
grep -rn 'tx.origin' src/
# Reentrancy in access-control checks
grep -rn 'onlyOwner.*nonReentrant' src/   # both? often wrong order
# `delegatecall` without auth gate
grep -rn 'delegatecall' src/
# `selfdestruct` available
grep -rn 'selfdestruct\|suicide(' src/
```
<!-- src: standard/contracts/access-control/SKILL.md · 6751B -->

## contract-auditor-specialist-methods
**用途**: Evidence-led contract auditor technical methods and evidence interpretation for the relevant environment.
**触发词**: contract_auditor investigation methodology technical evidence handoff
**章节**: Solidity/EVM analysis | Integration and upgrade context
<!-- src: standard/contracts/specialist-methods/SKILL.md · 2000B -->

## contracts-bridge-exploit
**用途**: Cross-chain bridge attack — message-validation bypass (Wormhole class), validator key compromise (Ronin / Harmony class), reentrancy on token-bridge claim, Merkle-proof forgery on optimistic bridges, signature replay across chains. Bridges have lost >$2B; understand why.
**触发词**: bridge cross-chain wormhole ronin harmony nomad multichain anyswap layerzero axelar relayer validator merkle optimistic
**章节**: Bridge taxonomy | Attack classes | 1. Validator-signature bypass (Wormhole, Feb 2022, $325M) | 2. Validator key compromise (Ronin, March 2022, $600M) | 3. Merkle-proof forgery (Nomad, August 2022, $190M) | 4. Replay across chains (Multichain class) | 5. Reentrancy on bridge claim | 6. Liquidity-pool draining via fee oracle (Hop / Across class) | Bridge audit checklist (the bugs that broke real bridges) | Tooling | OPSEC / scope | References
```solidity
function claim(bytes32 nonce, uint256 amount, bytes calldata sig) external {
    bytes32 hash = keccak256(abi.encode(nonce, msg.sender, amount));   // ⚠ no chainId
    require(ecrecover(hash, ...) == validator);
    token.transfer(msg.sender, amount);
}
// On chain A: legit claim
// On chain B (same validator, same token): replay the same sig
```
```solidity
function claim(...) external {
    token.transfer(msg.sender, amount);       // attacker token w/ callback
    used[nonce] = true;                        // updated AFTER
}
// ERC777 / ERC1363 / malicious ERC20 callback → re-enter claim same nonce
```
<!-- src: standard/contracts/bridge-exploit/SKILL.md · 5528B -->

## contracts-governance-attack
**用途**: DAO governance attack — flash-loan-backed vote manipulation, delegation hijack, quorum dilution, proposal-spam DoS, time-lock bypass via emergency multisig, snapshot vs. on-chain vote desync, Compound/Aave/Uniswap-style GovernorBravo abuse.
**触发词**: dao governance vote proposal governorbravo compound aave uniswap snapshot timelock multisig delegation flash loan quorum
**章节**: Attack classes | 1. Flash-loan-backed vote | 2. Delegation hijack | 3. Quorum dilution attack | 4. Proposal spam DoS | 5. Time-lock bypass via emergency multisig | 6. Snapshot vs. on-chain desync | 7. Proposal-script slippage | Recon | Defender's checklist (the audit you're trying to defeat) | Tooling | References
```solidity
// Attack: borrow governance token, vote, return loan, all in one tx
function attack() external {
    // 1. Flash-borrow gov tokens
    IFlashLoan(aave).flashLoan(address(this), govToken, 1_000_000e18, "");
}
function executeOperation(...) external {
    // 2. Vote on the malicious proposal
    governor.castVote(proposalId, 1);   // 1 = for
    // 3. Repay loan + premium (automatic by flash-loan callback)
}
```
```solidity
// If the target DAO has a contract holding tokens that delegates to itself,
// and that contract is upgradeable/has an admin function:
upgradeableContract.upgradeAndCall(newImpl, abi.encodeWithSelector(redelegate.selector, attacker));
// Now attacker controls those votes.
```
<!-- src: standard/contracts/governance-attack/SKILL.md · 5176B -->

## contracts-mev-sandwich
**用途**: MEV sandwich attacks — front-run + back-run a victim swap on Uniswap V2/V3, Curve, Balancer; mempool monitoring via Flashbots / private RPC, slippage tolerance exploitation, JIT liquidity sandwich, multi-block MEV.
**触发词**: mev sandwich front-run back-run uniswap v2 v3 curve balancer slippage flashbots private mempool jit liquidity searcher
**章节**: Detect a sandwichable swap | Construct the sandwich bundle | JIT (Just-In-Time) liquidity sandwich | Multi-block MEV | Defenses that break sandwiches (what to look for as "harder targets") | Common pitfalls (sandwich-of-sandwich = your sandwich gets sandwiched) | Tooling | OPSEC / ethics / legal | References
```python
# Stream pending transactions
from web3 import Web3
w3 = Web3(Web3.HTTPProvider("https://eth.merkle.io"))
# Or: subscribe to alchemy/blocknative streams
# Filter for Uniswap V2 swapExactTokensForTokens or V3 exactInputSingle
# Look at the swap amount + slippage tolerance (deadline + minAmountOut)
# Sandwichable when: swap_amount * slippage > sandwich_gas_cost * 2
```
```solidity
// Bundle: 3 tx in same block, in order
// 1. attacker_tx_1: swap baseToken -> token (push price UP)
// 2. victim_tx:     swap baseToken -> token (worse price now)
// 3. attacker_tx_2: swap token -> baseToken (sell back at higher price)
```
<!-- src: standard/contracts/mev-sandwich/SKILL.md · 4734B -->

## flash-loan
**用途**: Flash-loan exploit patterns — callback reentrancy, oracle amplification, governance attacks, unauthenticated callback handlers.
**触发词**: flash loan aave dydx balancer composition
**章节**: Common attack patterns | 1. Oracle amplification (most common) | 2. Unauthenticated callback handler | 3. Governance attack via flash loan | 4. Liquidity manipulation | 5. Liquidation arbitrage gone wrong | Audit steps | 1. Locate flash-loan integrations | 2. For each handler | 3. For each price-reading function | 4. For each share-mint / share-burn function | Severity calibration | PoC template (Foundry) | OPSEC (operational, not blue team — this is on-chain)
```solidity
function executeOperation(
    address[] calldata assets,
    uint256[] calldata amounts,
    uint256[] calldata premiums,
    address initiator,                     // ← UNVALIDATED in many contracts
    bytes calldata params
) external returns (bool) {
    // Anyone can call this with fake `initiator`
    // and have the contract do whatever the params say
}
```
```solidity
// Vulnerable governance:
function propose() external {
    require(getVotes(msg.sender) > THRESHOLD);
    // ...
}
function getVotes(address user) public view returns (uint256) {
    return token.balanceOf(user);  // ← reads SPOT balance, not snapshot
}
```
<!-- src: standard/contracts/flash-loan/SKILL.md · 7261B -->

## oracle-manipulation
**用途**: Hunt single-block oracle manipulation — spot-price AMM oracles, manipulable TWAP, dependent calculations, missing staleness checks.
**触发词**: oracle manipulation twap price bypass
**章节**: Audit steps | 1. Locate price-reading code | 2. Trace each price use | 3. Validate staleness handling | 4. Trace the price's use | PoC via Foundry | Flash-loan price push (Uniswap V2 reserves) | Chainlink stale check missing | Severity calibration | CVSS | Defender remediation | Known exemplars
```bash
# Common patterns
grep -rn 'getReserves\|getAmountsOut\|getPriceFromSqrtPriceX96\|latestAnswer\|latestRoundData' src/
# Custom oracle reads
grep -rn 'IPriceOracle\|getPrice\|consult' src/
```
```solidity
// MISSING — vulnerable
(, int256 price, , , ) = priceFeed.latestRoundData();
// GOOD — explicit staleness + sequencer
(uint80 roundId, int256 price, , uint256 updatedAt, uint80 answeredInRound) = priceFeed.latestRoundData();
require(price > 0, "ORACLE_NEGATIVE");
require(updatedAt > block.timestamp - MAX_DELAY, "ORACLE_STALE");
require(answeredInRound >= roundId, "ORACLE_OLD_ROUND");
// On L2: also check sequencer uptime feed (L2 SequencerUptimeFeed)
```
<!-- src: standard/contracts/oracle-manipulation/SKILL.md · 6345B -->

## reentrancy
**用途**: Hunt and validate reentrancy bugs — classic cross-function, same-function, read-only, and cross-contract variants.
**触发词**: reentrancy cross-function read-only erc777 erc1155 hook callback evm
**章节**: Variants | Audit steps | PoC via Foundry | Success criteria | CVSS | Known exemplars
```
foundry_reentrancy_test(target="Vault", function="withdraw", target_path="src/Vault.sol")
```
```bash
cp generated.t.sol /workspace/foundry/test/
cd /workspace/foundry && forge test -vvv --match-contract Test_withdraw
```
<!-- src: standard/contracts/reentrancy/SKILL.md · 1879B -->

## signature-replay
**用途**: Signature replay attacks — missing nonces, missing chain ID, ecrecover zero address, signature malleability, cross-chain replay.
**触发词**: signature replay eip-712 nonce smart contract
**章节**: Bug classes | 1. Missing nonce → replay | 2. Missing chain ID → cross-chain replay | 3. Signature malleability (ecrecover variants) | 4. ecrecover zero address on invalid sig | 5. Domain separator without chainid | 6. Permit signature replay across forks / hard forks | 7. Replay across function selectors | Audit steps | 1. Find every ecrecover | 2. For each call site, verify the payload contains | 3. Verify signature validation | 4. Look for the dangerous patterns | PoC templates (Foundry)
```solidity
function execute(uint256 amount, bytes calldata sig) external {
    bytes32 h = keccak256(abi.encodePacked(msg.sender, amount));
    address signer = ecrecover(h, ...);
    require(signer == owner);
    // ... withdraw amount
}
```
```solidity
mapping(address => uint256) public nonces;
function execute(uint256 amount, uint256 nonce, bytes calldata sig) external {
    require(nonce == nonces[msg.sender]);
    nonces[msg.sender]++;
    bytes32 h = keccak256(abi.encodePacked(msg.sender, amount, nonce));
    // ...
}
```
<!-- src: standard/contracts/signature-replay/SKILL.md · 8876B -->

## upgradeable-proxy
**用途**: Proxy upgrade patterns and their bugs — uninitialized implementation, storage slot collisions, selector clashes, unprotected upgrade auth.
**触发词**: upgradeable proxy uups eip-1967 storage collision
**章节**: Audit checklist | 1. Uninitialized implementation | 2. Storage slot collisions | 3. Function selector collisions (Transparent Proxy specifically) | 4. `_authorizeUpgrade` empty / wrong | 5. `delegatecall` to attacker-controlled address | 6. Constructor logic in upgradeable contracts | 7. Diamond / EIP-2535 specific bugs | 8. Storage gap for inheritance | PoC template (Foundry) | CVSS | Defender remediation | Known exemplars
```solidity
// Vulnerable — anyone can call initialize() on the implementation
// directly (not via proxy) and become its owner
contract VulnImpl {
    function initialize(address owner_) external {
        owner = owner_;
    }
}
// Safe — disable initializers on impl deployment
contract SafeImpl is Initializable {
    constructor() { _disableInitializers(); }
```
```bash
# Find unprotected impl
grep -rn 'initialize\|_disableInitializers' src/
```
<!-- src: standard/contracts/upgradeable-proxy/SKILL.md · 8014B -->