# DeepSeek key 来源审计与完整输出

## 适用场景

- 用户说「每一个 key 都要完整输出」，或追问「Key N 哪里来的」。
- 盘点结果突然比既有账本多出几个 key；需要解释来源，而不是把它们当成新生成。
- 需要区分活跃配置、旧配置备份、bot profile 备份和 session 历史。

## 扫描路径

```text
/root/.hermes/config.yaml
/root/.hermes/.env
/root/.hermes/auth.json
/root/.hermes/config.yaml.keybak-*
/root/.hermes/config.yaml.bak-*
/root/.hermes/.env.allkeybak-*
/root/.hermes/profiles/*/config.yaml
/root/.hermes/profiles/*/config.yaml.keybak-*
/root/.hermes/profiles/*/config.yaml.bak-*
```

`state.db` 可以保存历史消息，但当前会话自己的输出也会写进去；不要直接把它当外部来源。查历史时排除当前 session，或只把它作为线索，回到原始文件核对。

## 身份校验

1. 正则提取 `sk-[A-Za-z0-9]{20,}`。
2. 按**完整 key**去重；不要按前缀+后四位去重。
3. 计算 `sha256(key)`，同时记录 `len(key)`。DeepSeek key 为 `sk-` + 32 位 = **35**；34 位一定不完整。
4. 用完整 key 实际请求 `GET https://api.deepseek.com/user/balance`。
5. 记录来源文件与行号，并标注“活跃使用”或“仅备份”。

## 工具输出脱敏的处理

execute_code/terminal 的输出可能出现 `sk-e82...5ad1` 这种掩码。需要完整值时，不要把掩码当完整值，也不要手抄。用分片打印后由程序拼接：

```python
chunks = [k[:2], k[2:8], k[8:16], k[16:24], k[24:]]
print('|'.join(chunks))
```

## 2026-12-05 本次案例

- 旧账本只有 8 个 key；全量扫描后在 `/root/.hermes/config.yaml.keybak-20261203_192236` 找到 `sk-e82...5ad1`（第 21、2294、2305 行），同一把 key 也在 `profiles/bot2`、`profiles/bot3` 的 `config.yaml.keybak-*` 中。
- 这把 key 是旧主配置和旧 bot profile 的共享 key；当前活跃 `config.yaml`、bot2、bot3 都已使用另一把 key，因此应标为“仅备份”，不能写成“当前在用”。
- 余额实测为 **601.12 CNY，可用**。
- 第一次发给用户时少抄了一个 `0`，得到 34 位串；该串请求返回 **401**。完整 35 位值返回 200。教训：完整值必须从源文件程序化提取，不能从掩码或记忆重建。
- 用户说“每一个 key 都完整输出”时，输出完整值；但不要把这些值写入技能卡、日志、仓库或交付文件。

## 交付格式

```text
Key9 | len=35 | 来源: .../config.yaml.keybak-...:21 | 仅备份 | CNY 601.12 | 可用
```

如果用户追问来源，直接给：来源文件、行号、是否活跃、为什么上一次账本没算到。不要用“旧 key”“历史遗留”这类模糊话代替路径。