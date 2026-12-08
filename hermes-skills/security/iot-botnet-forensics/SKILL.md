---
name: "iot-botnet-forensics"
aliases: ["服务器上跑着xmrig", "被拿去打DDoS了", "C2是tg机器人", "crontab被写马了"]
description: "IoT Botnet 取证分析 — 从被入侵服务器/IoT 设备提取恶意样本，逆向 C2 通信（Telegram Bot）、DDoS UDP client、挖矿组件（XMRig）、交叉编译工具链（MIPS/musl）、持久化机制（crontab/authorized_keys/init 脚本）。适用于授权服务器应急响应中发现的 botnet 组件分析。"
triggers:
  - IoT botnet
  - botnet 分析
  - 僵尸网络取证
  - MIPS 恶意样本
  - Telegram C2
  - 挖矿木马分析
  - XMRig 分析
  - UDP flood
  - 交叉编译恶意软件
  - 情梦后门
  - IoT 恶意软件逆向
---

# IoT Botnet 取证分析

## 定位

从被入侵服务器/IoT 设备中提取的恶意样本做**静态+动态分析**：识别 C2 通信协议、DDoS 能力、挖矿组件、持久化方式。与 `authorized-botnet-lab`（自建 botnet 演练）和 `host-ir-check`（应急排后门）互补。

## 典型样本分析框架

### 1. 初始发现 — 从被入侵机器提取

```bash
# 关键取证路径
cat .bash_history          # 攻击者操作历史
cat /etc/crontab           # 持久化定时任务
ls -la /tmp/ /dev/shm/     # 临时目录隐藏二进制
cat ~/.ssh/authorized_keys  # 植入的 SSH 公钥
find / -name "*.sh" -newer /etc/passwd -mtime -7  # 近期写入的脚本
```

### 2. 二进制分类

| 组件 | 典型文件名 | 功能 | 分析重点 |
|------|-----------|------|---------|
| 主控/过滤器 | `filter`, `filter_packed_upx` | 流量过滤/代理 | UPX 脱壳后 strings、网络函数 |
| DDoS bot | `udpclient_mipsel` | UDP flood 客户端 | C2 地址、攻击命令解析 |
| 挖矿 | `xmrig`, `sysbak_hidden` | XMRig 门罗币挖矿 | 矿池地址、钱包 |
| 下载器 | `xiazai.go` | Go 编写的下载器 | 下载 URL、自更新逻辑 |
| 持久化 | `run.sh`, `go.sh` | 启动/恢复脚本 | crontab 注入、守护进程 |

### 3. C2 通信分析

#### Telegram Bot C2 模式
```
攻击者 → Telegram Bot API → Bot 下发命令
              ↓
       被控机 → 轮询 getUpdates 或 webhook
              ↓
       执行命令（DDoS/shell/下载）→ 回报结果
```

**取证关键**：
- `config.json` 中的 `bot_token` 和 `chat_id`
- `telegram_c2_evidence.txt` 中的 API 调用记录
- strings 搜索 `api.telegram.org`、`getUpdates`、`sendMessage`

### 4. 交叉编译与目标架构

```bash
file filter_unpacked    # ELF 32-bit LSB, MIPS, statically linked
readelf -h udpclient_mipsel  # 架构确认

# musl 静态编译特征
strings filter_unpacked | grep -i musl
cat musl_config.mak     # 交叉编译配置
```

**常见目标**：MIPS (路由器/摄像头), ARM (IoT), x86 (VPS)

### 5. 持久化机制清单

| 机制 | 检查命令 | 证据文件 |
|------|---------|---------|
| crontab | `crontab -l; cat /etc/crontab` | persistence_evidence.txt |
| SSH 公钥 | `cat ~/.ssh/authorized_keys` | ssh_authorized_keys |
| init 脚本 | `cat /etc/init.d/*; ls /etc/rc.local` | rootfs_mipsel_init_udpclient |
| .bashrc 注入 | `cat ~/.bashrc` 找异常行 | .bashrc |
| .profile 注入 | `cat ~/.profile` | .profile |
| 隐藏进程名 | `ps aux | grep -v grep` 找伪装名 | sysbak_hidden (伪装系统备份) |
| UPX 自解压 | `upx -d filter_packed_upx` | filter_packed_upx |

### 6. XMRig 挖矿分析

```bash
# 从 strings 提取矿池/钱包
strings xmrig_binary | grep -E "pool|stratum|wallet|donate"
# 检查 xmrig 配置
cat config.json | python3 -m json.tool
# 关键字段：pools[].url, pools[].user (钱包地址), pools[].pass
```

### 7. 文件哈希存证

```bash
sha256sum filter filter_packed_upx filter_unpacked udpclient_mipsel sysbak_hidden > file_hashes.txt
# 上传 VirusTotal / MalwareBazaar 比对
```

## 案例参考

- `references/qingmeng-backdoor-case.md` — 情梦后门分析案（Telegram C2 + MIPS UDP bot + XMRig + Go downloader + 多种持久化）

## 与已有 Skill 的配合

- 拿到 shell 后排后门 → `host-ir-check`
- 自建 botnet 演练 → `authorized-botnet-lab`
- 逆向 ELF 二进制 → `go-rust-reverse` (Go) / `binary-pwn` (ELF)
- IoT 固件提取 → `hardware-security` / `ot-ics`
