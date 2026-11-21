---
name: iot-security-testing
description: >-
  测绘引擎·IoT/嵌入式安全测试：固件分析/硬件安全/通信协议/MQTT/BLE/ZigBee/车联网/ICS-SCADA/2026 Matter协议/5G IoT
---

# iot-security-testing（测绘引擎）

## 本仓探针

```bash
python3 tools/ops/iot_surface_probe.py drive --host <授权IP> --case <案>
```

L2=MQTT/SSDP/CoAP/RTSP 协议应答。证据进案卷 `测绘/`。

目标须在 `config/scope*.json`。本库已有专链时专卡赢。

## 真源

- 长文：`docs/learning/shizhan-pack/skills/iot-security-testing/SKILL.md`
- 手法：`docs/playbooks/案卷Triage与手法索引.md`
- 工具：`python3 tools/ops/css_query.py --help`
- 路由：`python3 tools/ops/shizhan_pack_route.py --name iot-security-testing`

---

长文超过 1800 行，作业时 Read 真源全文，不要凭记忆。

# IoT/嵌入式安全测试技能

## 概述

本技能覆盖 IoT/嵌入式安全测试全栈技术体系，从硬件层到云平台，从固件逆向到协议分析，涵盖 2026 年最新 IoT 攻击面与技术趋势。适用于渗透测试工程师、安全研究员、产品安全架构师等角色。

### 核心技术域索引

| 技术域 | 覆盖范围 |
|--------|----------|
| 固件分析 | 固件提取(SPI/SWD/JTAG/eMMC)/解包(binwalk/unblob)/逆向/后门发现/硬编码凭据提取 |
| 硬件安全 | UART串口调试/JTAG/SWD/SPI Flash读取/I2C嗅探/PCB逆向/芯片丝印查询 |
| 通信协议 | MQTT/CoAP/ZigBee/Wi-Fi/BLE/Z-Wave/LoRaWAN/NFC/RFID |
| 移动端与云平台 | IoT App逆向/API安全/云平台横向移动/MQTT Broker未授权 |
| 2026新攻击面 | Matter协议/Thread网络/5G IoT/边缘计算/AIoT设备 |
| 硬件工具链 | JTAGulator/BusPirate/Logic Analyzer/Shikra/Proxmark3/HackRF |
| 嵌入式系统 | ARM TrustZone/安全启动绕过/TEE攻击/固件签名绕过/UBoot漏洞 |
| 车联网 | CAN总线/OBD-II/UDS/ECU逆向/V2X通信 |
| ICS/SCADA | Modbus/DNP3/OPC UA/PLC攻击 |
| 实战工具链 | firmwalker/EMBA/FACT/OFRAK/Ghidra固件分析 |

---

## 一、固件分析 (Firmware Analysis)

### 1.1 固件获取途径

固件是 IoT 设备安全测试的起点，获取途径包括：

```
# 途径1: 厂商官网下载
# 搜索关键词: "firmware download" "GPL source" "open source" site:vendor.com

# 途径2: 设备OTA抓包
# 配置代理截获设备更新请求
mitmproxy -p 8080 --mode transparent
# 或使用 tcpdump 抓取更新流量
tcpdump -i eth0 -w ota_capture.pcap host <device-ip>

# 途径3: 从设备硬件提取（见硬件安全章节）
# 使用 SPI Flash 编程器 / JTAG / SWD 读取
```

### 1.2 固件解包与分析

#### binwalk 基础使用

```bash
# 安装 binwalk
sudo apt install binwalk

# 扫描固件文件结构
binwalk firmware.bin

# 递归提取固件中的所有文件系统
binwalk -e -M firmware.bin

# 指定提取目录
binwalk -e -M -C extracted_firmware/ firmware.bin

# 查看固件熵值（识别加密/压缩区域）
binwalk -E firmware.bin

# 使用 binwalk 签名扫描
binwalk -A firmware.bin          # 扫描常见架构操作码
binwalk -R "\x00\x00\x00\x00" firmware.bin  # 自定义魔数搜索

# 快速提取所有已知文件类型
binwalk --dd='.*' firmware.bin
```

#### unblob 高级固件解包

```bash
# 安装 unblob (2024+ 推荐，智能识别嵌套固件)
pip install unblob

# 解包固件，自动处理多层嵌套
unblob firmware.bin


…（其余见长文）


---

## 外部库增量（2026-10-11 分享包）

## 二、局域网活体面（2026-11 增补，源 `lflfllll/iot-scanner` + `myname-noname/H3C-Router-Security-Scanner`）

固件分析是"拿到固件之后"的活；进现场最常见的是"只给一个网段、什么都不知道"。这节是从网段到设备台账的最短路径，纯标准库可跑。

**四层递进**

| 层 | 手段 | 拿什么 |
|---|---|---|
| 活体 | ICMP 扫荡 + TCP 保活 + ARP 表合并 + mDNS/NBNS/DNS 反解 | 幽灵设备清单 |
| 端口 | 85 个 IoT 常用端口 / 全 1024 | 暴露面 |
| 指纹 | MAC OUI（IEEE MA-L 10568 条）+ Banner + 首页标题 | 厂商/型号/类型 |
| 深度 | HTTP 危险方法/目录列表、**匿名 MQTT**、**RTSP 免认证播放**、FTP 匿名、**Redis 未授权**、SNMP public、HTTPS 证书 | 直接可利用面 |

**组播发现比端口扫描有效**：
- ONVIF WS-Discovery → `239.255.255.250:3702`，一个 Probe 摄像头自己报型号和 XAddr，比扫 554 快一个数量级
- SSDP M-SEARCH → `239.255.255.250:1900`，`ST: ssdp:all`，路由/NAS/电视/打印机全应答

**出厂默认口令 22 组**（Telnet/HTTP Basic/FTP）：海康 `admin/12345`、大华 `admin/admin`、TP-Link `admin/admin`、宇视 `admin/123456`、通用 `root/root`、`admin` + 空口令。只在 `--creds` 显式开启时试，避免误锁。

**H3C ER 系列配置泄露（未授权）**：

```
GET /userLogin.asp/../actionpolicy_status/../ER8300G2-X.cfg
```

路径穿越绕过鉴权直接下配置。`@webadmin` 段 `admpwd` = Web 管理密码，`@base` 段 `vtypasswd` = Telnet 密码，明文或弱可逆。型号写对（`ER8300G2-X` 即型号），不对就换型号试。同族：华为 AR / TP-Link 企业路由的 `.cfg` 下载口，路径不同思路一致 —— 先 `/../` 穿越，再猜 `<model>.cfg`。

**"房间里有摄像头吗"**：组播发现 + 摄像头 OUI 指纹 + 红外灯/镜头反光物理检查。会议室/酒店排查用，比扫端口准。

## 工具（2026-09 上游收割补充）

- MQTT 面：`MQTTsa` / `MQTTCheck`（匿名订阅、主题通配、`$SYS` 泄露）
- 车联网/总线：`CANtact`、`ICSim`、`UDSim`
- BLE：`Ubertooth`、`BLEAH`；固件侧 `ChipWhisperer`
