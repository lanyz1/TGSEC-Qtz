# Decepticon 战术层 · plugin-scanner（1 张）

> 蒸馏自 BitterSecurity/Decepticon `skills/` 目录。每节保留触发条件、章节骨架与首条可执行命令。


## scanner-overview
**用途**: Stage 1 broad-spectrum scanner playbook. Sharded sweep over very large codebases producing CANDIDATE nodes for the Detector to reason about. Load at scanner-agent startup.
**触发词**: scanner stage 1 broad spectrum codebase sweep candidate sharded pipeline
**章节**: Operating principles | Decision: shard_total | Workflow | Sink kinds (reference) | What NOT to do
```
1. ls -la /workspace/target                    # sanity-check scope
2. find /workspace/target -type f | wc -l      # size estimate
3. scan_shard(root, 0, N), ..., scan_shard(root, N-1, N)   # parallel
4. rank_candidates(concat_of_shard_outputs, top_k=50)
5. kg_add_candidate(...) for each top-ranked hit
6. "scanned X files, promoted Y candidates, top sinks: ..."
```
<!-- src: plugins/scanner/SKILL.md · 2595B -->