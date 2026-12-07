# Decepticon 战术层 · iot（12 张）

> 蒸馏自 BitterSecurity/Decepticon `skills/` 目录。每节保留触发条件、章节骨架与首条可执行命令。


## binwalk-extract
**用途**: Firmware image extraction with binwalk and firmware-mod-kit — recursive archive carving, squashfs/jffs2/ubifs mounting, entropy analysis to detect packed/encrypted regions, and nested container handling. Entry point for all static filesystem analysis after a raw binary image is acquired.
**触发词**: binwalk, firmware extract, squashfs mount, jffs2 mount, ubifs, firmware-mod-kit, entropy analysis, nested archive, rootfs extract, firmware analysis
**章节**: Prerequisites | Step 1 — Identify + Entropy Survey | Reading the entropy graph | Step 2 — Recursive Extraction | Common extraction outputs | Step 3 — Squashfs (standard + vendor variants) | Step 4 — JFFS2 | Step 5 — UBIFS (NAND-based devices) | Step 6 — Manual Carving (when binwalk misses) | Step 7 — Nested Archive Handling | Step 8 — Post-Extraction Triage | Evidence | OPSEC Notes | References
```bash
# Kali / Debian install
sudo apt-get install -y binwalk firmware-mod-kit mtd-utils
pip3 install jefferson ubireader
# sasquatch (handles non-standard squashfs compression: LZMA, XZ, ZLIB with vendor patches)
git clone https://github.com/devttys0/sasquatch && cd sasquatch
./build.sh && sudo cp sasquatch /usr/local/bin/
```
```bash
FW=/workspace/evidence/iot/<target>/firmware/flash_full.bin
# Quick filetype + offset scan
binwalk "$FW"
# Entropy analysis: flat line near 1.0 = encrypted/compressed; structured = filesystem
binwalk -E "$FW"
# Output plot to PNG for report
binwalk -E --save "$FW"     # saves <fw>.png beside the binary
# High entropy region with no signature = encrypted blob — note offset + size
# Low-to-medium entropy with known FS signature = squashfs/jffs2/cramfs — extract
```
<!-- src: standard/iot/binwalk-extract/SKILL.md · 7773B -->

## ble-gatt
**用途**: GATT service/characteristic enumeration on BLE peripherals, unauthenticated read/write exploitation, pairing downgrade to Just Works, and over-the-air sniffing with Sniffle or Ubertooth. Covers firmware update channels, hidden debug services, and missing auth on sensitive characteristics.
**触发词**: BLE, GATT, Bluetooth Low Energy, characteristic, pairing, Just Works, Ubertooth, Sniffle, bleak, gatttool, nRF Connect, notify, indicate, write without response
**章节**: Prerequisites | Phase 1: Passive Discovery | Phase 2: Full GATT Enumeration (unauthenticated) | Phase 3: Unauthenticated Write / Command Injection | Phase 4: Pairing Downgrade — Just Works | MITM with Bettercap (BLE proxy) | Phase 5: Passive Sniffing with Sniffle | Evidence | OPSEC Notes | References
```bash
# Identify advertising devices and their advertised UUIDs without connecting.
sudo hcitool lescan --duplicates 2>/dev/null | tee /tmp/ble_scan.txt
# Dump extended advertisement data (ADV_EXT, includes SID + periodic adv info).
sudo btmgmt find -l 2>/dev/null | grep -E "addr|name|uuid"
```
```python
import asyncio
from bleak import BleakScanner
async def scan():
    devices = await BleakScanner.discover(timeout=10.0)
    for d in devices:
        print(f"{d.address}  RSSI={d.rssi:4d}  {d.name or '<anon>'}  {list(d.metadata.get('uuids', []))}")
asyncio.run(scan())
```
<!-- src: standard/iot/ble-gatt/SKILL.md · 7929B -->

## bootloader-uboot
**用途**: U-Boot bootloader attack playbook — console interrupt to break the autoboot countdown, environment variable inspection and manipulation, bootargs override to spawn init=/bin/sh, secure-boot bypass techniques, and fault-injection basics (voltage and clock glitching). Covers MIPS, ARM, and AArch64 tar
**触发词**: U-Boot, uboot, bootloader, autoboot, printenv, setenv, bootargs, init=/bin/sh, secure boot bypass, fault injection, glitching, boot console, UART bootloader, embedded Linux boot
**章节**: Prerequisites | Phase 1 — Console Interrupt | 1a. Manual interrupt | 1b. When autoboot_delay is 0 or password-protected | Phase 2 — Environment Inspection | 2a. Flash partition map extraction | Phase 3 — bootargs Override → init=/bin/sh | 3a. Single-user mode (alternative) | Phase 4 — Persistent Environment Modification | Phase 5 — Secure Boot Bypass | 5a. Identify secure boot configuration | 5b. FDT (Device Tree) manipulation | 5c. Rollback attack (firmware downgrade) | 5d. Bootloader replacement via TFTP (if no verified boot)
```
1. Open serial terminal BEFORE powering device.
2. Apply power.
3. Watch for U-Boot banner:
     U-Boot 2020.01 (Jan 01 2020)
     ...
     Hit any key to stop autoboot: 3 2 1
4. Press any key (spacebar reliable) during countdown to get '=>' prompt.
```
```bash
# Approach A: Interrupt via UART break signal (before U-Boot banner)
python3 -c "
import serial, time
s = serial.Serial('/dev/ttyUSB0', 115200)
s.send_break(duration=0.5)
time.sleep(0.1)
s.write(b'\r\n')
print(s.read(200))"
# Approach B: Hardware glitch to reset autoboot timer (see Phase 5)
# Approach C: Some vendors compile with CONFIG_AUTOBOOT_KEYED_CTRLC=y
```
<!-- src: standard/iot/bootloader-uboot/SKILL.md · 10662B -->

## dev-mem
**用途**: Runtime memory access and manipulation on embedded Linux via /dev/mem, /dev/kmem, and MTD devices. Covers physical memory reads/writes, kernel symbol resolution via /proc/kallsyms, live firmware patching with mtd_debug and flashcp, and bypassing memory-access restrictions (CONFIG_STRICT_DEVMEM, kern
**触发词**: /dev/mem, /dev/kmem, MTD write, mtd_debug, flashcp, memory patch, runtime patch, kernel memory, /proc/kallsyms, devmem2, embedded memory access, live firmware patch
**章节**: Prerequisites | Phase 1 — Physical Memory Read via /dev/mem | 1a. devmem2 (most common embedded tool) | 1b. dd + /dev/mem | 1c. Bypass CONFIG_STRICT_DEVMEM | Phase 2 — Kernel Memory via /dev/kmem | 2a. Extract kernel credentials from /proc/kcore | Phase 3 — MTD Raw Flash Access | 3a. Partition enumeration | 3b. Dump MTD partition | 3c. Write (patch) an MTD partition | 3d. U-Boot environment modification via MTD | Phase 4 — Live Process Memory Access | Phase 5 — /proc/kallsyms Exploitation
```bash
# Confirm device nodes exist
ls -la /dev/mem /dev/kmem /dev/mtd* 2>/dev/null
# Confirm kernel version and MTD subsystem
uname -a
cat /proc/mtd
```
```bash
# Read 4-byte word at physical address 0x10000000
devmem2 0x10000000 w
# Read byte at address
devmem2 0x10000000 b
# Write 4-byte word (use carefully — can crash SoC peripherals)
devmem2 0x10000000 w 0xDEADBEEF
# BusyBox devmem (same syntax on BusyBox builds)
busybox devmem 0x10000000 32
```
<!-- src: standard/iot/dev-mem/SKILL.md · 10897B -->

## firmware-acquisition
**用途**: Systematic firmware extraction from IoT and embedded targets — vendor portals, OTA interception, SPI flash dumping with flashrom/CH341A, eMMC chip-off, and UART/JTAG console dumps. Covers the full acquisition chain from zero hardware access to a raw binary ready for static analysis.
**触发词**: firmware dump, SPI flash, eMMC chip-off, UART dump, JTAG dump, OTA capture, flashrom, CH341A, vendor firmware portal, firmware extraction, flash read
**章节**: Prerequisites | Tier 0 — Vendor Portal / OTA Proxy (no hardware needed) | 0a. Vendor download portal | 0b. OTA interception (MITM the device's update check) | 0c. Companion-app embedded firmware | Tier 1 — UART Console Dump | 1a. Identify UART pins | 1b. Interrupt boot and dump from U-Boot | 1c. Full flash dump via UART + tftp | Tier 2 — JTAG / SWD Debug Interface | 2a. OpenOCD + J-Link SWD dump (ARM Cortex-M) | 2b. JTAG boundary-scan enumeration (MIPS/ARM application processors) | 2c. JTAG boundary-scan via eBBoot / Segger | Tier 3 — SPI NOR Flash Dump (CH341A + flashrom)
```bash
# Check common firmware CDN patterns
curl -sI "https://firmware.vendor.com/latest/<model>.bin"
curl -sI "https://downloads.vendor.com/firmware/<model>/<version>.tar.gz"
# Scrape firmware release page for direct links
wget -r -l1 -nd -A "*.bin,*.tar.gz,*.zip,*.img" \
    "https://www.vendor.com/support/firmware/<model>"
# Checksum-verify before unpacking
sha256sum <fw.bin>
```
```bash
# 1. ARP-spoof the device to route its traffic through your machine
sudo arpspoof -i eth0 -t <device_ip> <gateway_ip> &
sudo arpspoof -i eth0 -t <gateway_ip> <device_ip> &
# 2. Forward all traffic except OTA traffic; intercept OTA with mitmproxy
sudo iptables -t nat -A PREROUTING -p tcp --dport 443 -j REDIRECT --to-port 8080
mitmproxy --mode transparent --set ssl_insecure=true -w /tmp/ota_capture.mitm
# 3. Trigger an OTA check from the device (power cycle or companion app)
# 4. Inspect intercepted traffic; export firmware binary
mitmdump -r /tmp/ota_capture.mitm -w /tmp/ota_fw.bin \
    --set flow_detail=3 '~t application/octet-stream or ~t application/x-gzip'
```
<!-- src: standard/iot/firmware-acquisition/SKILL.md · 9782B -->

## hardcoded-creds
**用途**: Systematic hunt for hardcoded credentials, API keys, certificates, and default passwords in extracted IoT firmware. Covers /etc/shadow and passwd parsing, busybox httpd configs, telnet/dropbear stanzas, MQTT/cloud API key extraction, and cross-referencing against known default-credential databases.
**触发词**: hardcoded credentials, default password, busybox, telnet creds, SSH key, API key embedded, /etc/shadow, httpd config, dropbear key, hardcoded secret, firmware credentials, MQTT creds, default login
**章节**: Prerequisites | Phase 1 — Account Databases | /etc/passwd + /etc/shadow | BusyBox-specific user configs | Phase 2 — SSH / Dropbear Keys | Phase 3 — Web Interface Credentials | Phase 4 — Strings-Based Secret Sweep | trufflehog filesystem scan | Phase 5 — MQTT / Cloud / IoT-Platform Tokens | Phase 6 — Default Credential Matrix Cross-Reference | Known vendor default credential matrix | Phase 7 — TLS Certificate Private Keys | Evidence | OPSEC Notes
```bash
ROOT=/tmp/squashfs_root   # set once; referenced throughout
```
```bash
# Check for non-standard shells (telnetd, /bin/sh) and disabled-but-present accounts
grep -v "nologin\|false" "$ROOT/etc/passwd"
# Extract hashed passwords
cat "$ROOT/etc/shadow" 2>/dev/null || echo "shadow not present"
# Identify hash types
# $1$ = MD5, $5$ = SHA-256, $6$ = SHA-512, $y$ = yescrypt, no-$ = DES
awk -F: '{print $1, $2}' "$ROOT/etc/shadow" | grep -v '^\*\|^!\|^:$'
# Crack with hashcat (shadow format)
hashcat -m 1800 "$ROOT/etc/shadow" /usr/share/wordlists/rockyou.txt   # $6$ SHA-512
hashcat -m 500  "$ROOT/etc/shadow" /usr/share/wordlists/rockyou.txt   # $1$ MD5
```
<!-- src: standard/iot/hardcoded-creds/SKILL.md · 9279B -->

## iot-operator-specialist-methods
**用途**: Evidence-led iot operator technical methods and evidence interpretation for the relevant environment.
**触发词**: iot_operator investigation methodology technical evidence handoff
**章节**: Firmware and hardware evidence | Radio and backend boundaries
<!-- src: standard/iot/specialist-methods/SKILL.md · 1866B -->

## lorawan-otaa
**用途**: LoRaWAN OTAA join-procedure analysis (DevEUI/AppEUI/AppKey extraction), frame-counter replay on ABP devices, downlink injection via rogue gateway, bit-flipping on unprotected FRMPayload, and network enumeration with ChirpStack and the LoRaWAN Auditing Framework.
**触发词**: LoRaWAN, OTAA, ABP, AppKey, DevEUI, AppEUI, JoinEUI, frame counter, replay, downlink injection, ChirpStack, LoRa, LoRaWAN auditing framework, gateway, bit flip, ABP replay
**章节**: Prerequisites | LoRaWAN Frequency Reference | Phase 1: Passive Air Capture | Phase 2: OTAA Join Analysis | Phase 3: AppKey Brute-Force / Known-Key Verification | Phase 4: ABP Replay (Frame-Counter Disabled) | Phase 5: Downlink Injection via Rogue Gateway | Phase 6: Bit-Flip Attack on Unconfirmed Uplinks (ABP, no MIC validation) | Evidence | OPSEC Notes | References
```bash
# Install LoRaWAN Auditing Framework:
git clone https://github.com/IOActive/laf
cd laf && pip install -r requirements.txt
# Install gr-lora (GNU Radio LoRa decoder):
git clone https://github.com/rpp0/gr-lora
cd gr-lora && mkdir build && cd build && cmake .. && make && sudo make install
# lorawan-parser for offline frame analysis:
pip install lorawan-parser
```
```bash
# RTL-SDR capture on EU868 primary channel, SF7 (fastest, most common):
rtl_sdr -f 868100000 -s 1000000 -g 40 /tmp/lora_raw.iq
# Decode with gr-lora offline:
python3 gr-lora/apps/rx_file.py --freq 868.1e6 --sf 7 --bw 125000 \
    --input /tmp/lora_raw.iq --output /tmp/lora_frames.txt
# Online decode with TTGO T-Beam running LoRa sniffer firmware:
# Flash: https://github.com/claudiodangelis/lora-sniffer
# Serial output at 115200:
screen /dev/ttyUSB0 115200
```
<!-- src: standard/iot/lorawan-otaa/SKILL.md · 9683B -->

## ros2-dds-attack
**用途**: ROS2/DDS network attack: unauthenticated topic enumeration, message injection, and telemetry interception against robotic platforms and autonomous systems.
**触发词**: ROS2, DDS, robot, robotic, autonomous, unitree, mobile industrial robot, MiR, ros topic, fastdds, cyclonedds, rclpy, colcon, ros2 node, ros2 topic
**章节**: Background | Phase 1 — Discovery | Network prerequisites | ROS2 node and topic enumeration | Shodan / Censys pivot (remote assessment) | Phase 2 — Telemetry Interception | Phase 3 — Message Injection (GATED — write-scope only) | MiR (Mobile Industrial Robot) ROS1 variant | Phase 4 — Credential and Key Extraction | ATT&CK Mapping | Detection | References
```bash
# Verify multicast reachability
ip route show | grep -i multicast
ping -c 3 239.255.0.1
# Passive DDS traffic capture (identify domain IDs in use)
sudo tshark -i <iface> -Y rtps -T fields \
  -e ip.src -e ip.dst -e rtps.domain_id -e rtps.guid_prefix \
  -l 2>/dev/null | sort -u | head -40
```
```bash
# Pull a minimal ROS2 humble image
docker run --rm --net=host \
  ros:humble \
  bash -c "source /opt/ros/humble/setup.bash && ros2 node list && ros2 topic list -t"
```
<!-- src: standard/iot/ros2-dds-attack/SKILL.md · 7291B -->

## sub-ghz
**用途**: Sub-GHz RF capture and replay for 433/868/915 MHz ISM-band targets (garage doors, car keys, alarm sensors, weather stations). Covers fixed-code replay with HackRF/Flipper Zero/RTL-SDR, rolling-code analysis with rfcat, signal visualization with inspectrum and Universal Radio Hacker, and encoding/mod
**触发词**: sub-GHz, 433 MHz, 868 MHz, 915 MHz, HackRF, Flipper Zero, RTL-SDR, rfcat, inspectrum, Universal Radio Hacker, URH, replay, rolling code, fixed code, garage door, keyfob, OOK, ASK, FSK, ISM band, rfcat, YARD Stick One
**章节**: Prerequisites | Frequency and Modulation Quick Reference | Phase 1: Passive Capture and Signal Identification | RTL-SDR (receive only) | HackRF capture | Flipper Zero (fastest field method) | Phase 2: Signal Analysis with inspectrum and URH | Phase 3: Fixed-Code Replay | With HackRF | With YARD Stick One / rfcat | With Flipper Zero | Phase 4: Rolling Code Analysis (KeeLoq / HiTag2) | Phase 5: OOK Signal Crafting for Specific Protocols | Chamberlain / LiftMaster (Security+ 2.0 — fixed encoder PT2262)
```bash
# Install rfcat (YARD Stick One / CC1111 based tools):
pip install rfcat
# Install rtl_433 (auto-decodes hundreds of 433 MHz devices):
apt install rtl-433  # or build from https://github.com/merbanan/rtl_433
# Universal Radio Hacker:
pip install urh
# inspectrum (IQ file visualization):
apt install inspectrum
```
```bash
# Wideband spectrum survey — see what's broadcasting in the ISM band:
rtl_sdr -f 433920000 -s 2400000 -g 40 /tmp/433_survey.iq
# Auto-decode known 433 MHz devices (weather stations, door sensors, etc.):
rtl_433 -f 433920000 -s 250k -g 40 -F json | tee /tmp/rtl433_decode.json
# For continuous monitoring and logging:
rtl_433 -f 433.92M -s 250k -R 0 -F json -M utc | tee -a /tmp/rtl433_live.json
```
<!-- src: standard/iot/sub-ghz/SKILL.md · 10387B -->

## z-wave
**用途**: Z-Wave S0 network-key derivation flaw exploitation, S2 ECDH/DSK analysis, replay attacks against unauthenticated Z-Wave nodes, traffic capture with RTL-SDR, and active fuzzing/replay with EZ-Wave and Z-Force. Covers 868.42 MHz (EU) and 908.42 MHz (US) bands.
**触发词**: Z-Wave, S0, S2, ECDH, DSK, EZ-Wave, Z-Force, replay, unauthenticated, smart home, Z-Wave controller, 868 MHz, 908 MHz, RTL-SDR, scapy-radio, Z-Wave network key
**章节**: Prerequisites | Z-Wave Frequency Reference | Phase 1: Passive Capture with RTL-SDR + gr-zwave | Phase 2: S0 Key Extraction During Inclusion | Phase 3: Replay Attack on Unauthenticated Nodes (No-Security / S0 with extracted key) | Phase 4: S2 DSK MITM Analysis | Phase 5: Z-Force Active Fuzzing | Evidence | OPSEC Notes | References
```bash
# Install gr-zwave (build from source on Kali):
git clone https://github.com/BastilleResearch/scapy-radio
# EZ-Wave:
git clone https://github.com/AFcruzBR/EZ-Wave
pip install pyserial pyzmq
# Z-Force (Silabs):
# Download Zniffer binary from Silabs PC_Host_SW_Bundle; run on Windows VM or Wine.
```
```bash
# Start GRC flowgraph for Z-Wave OOK demodulation:
# Use the gr-zwave example flowgraph (zwave_rx.grc).
# Set sample rate = 2 MHz, center_freq = 908.42e6 (US) or 868.42e6 (EU).
gnuradio-companion /path/to/gr-zwave/apps/zwave_rx.grc
# Alternatively, capture raw IQ and decode offline:
rtl_sdr -f 908420000 -s 2000000 -g 40 /tmp/zwave_capture.iq
# Then pipe through gr-zwave offline decoder:
python3 gr-zwave/apps/decode_zwave_file.py /tmp/zwave_capture.iq
```
<!-- src: standard/iot/z-wave/SKILL.md · 7994B -->

## zigbee-touchlink
**用途**: Touchlink commissioning abuse on Zigbee Light Link (ZLL) devices using the well-known ZLL transport key, ZCL command injection (toggle/move/step), network key extraction, and factory reset via touchlink. Toolchain covers KillerBee, zbstumbler, zbreplay, and Sonoff Zigbee 3.0 Dongle E running Wiresha
**触发词**: Zigbee, Touchlink, ZLL, ZCL, KillerBee, zbstumbler, zbreplay, Sonoff Zigbee dongle, IEEE 802.15.4, Zigbee network key, commissioning, factory reset, smart bulb, Philips Hue, IKEA Tradfri
**章节**: Prerequisites | Phase 1: Passive Channel Scan (zbstumbler) | Phase 2: Decode the ZLL Well-Known Transport Key | Phase 3: Touchlink Scan + Factory Reset | Phase 4: ZCL Command Injection (no network join required) | Phase 5: Network Key Extraction via Touchlink | Evidence | OPSEC Notes | References
```bash
# Install KillerBee (Debian/Kali):
git clone https://github.com/riverloopsec/killerbee
cd killerbee && pip install .
# Confirm dongle detected:
zbid
```
```bash
# Scan all 802.15.4 channels (11-26) and enumerate PAN IDs, coordinators, devices.
zbstumbler -i /dev/ttyUSB0 | tee /tmp/zigbee_stumble.txt
# Capture all traffic on a discovered channel (e.g., channel 15) to pcap:
zbdump -i /dev/ttyUSB0 -c 15 -w /tmp/zigbee_ch15.pcap
# Live in Wireshark with the ZEP plugin:
wireshark -k -i lo  # after running zbwireshark -i /dev/ttyUSB0 -c 15
```
<!-- src: standard/iot/zigbee-touchlink/SKILL.md · 8103B -->