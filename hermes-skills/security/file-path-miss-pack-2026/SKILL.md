---
name: file-path-miss-pack-2026
aliases: ["打文件上传没思路", "路径穿越怎么绕", "文件包含想打RCE", "读配置拿数据库密码"]
description: "Use when 打任意文件上传/穿越/LFI。"
version: 1.0.0
tags: [file-path-miss-pack, cve, poc, 2026, cve-2026-22557, unifi, network-application, ubiquiti, cve-2026-85706-guneykabel, cve-2026-0047, cve-2026-58057, cve-2026-32809, cve-2026-22241, cve-2026-41551, cve-2025-56708-56709, cve-2026-31802, cve-2026-93992, missing, permission, check, flowise, windows, remote, unvalidated, symlink, targets, open, eclass, theme, rtty, simple, proof, concept, analysis]
---

# 文件上传与路径穿越补偿包

任意文件上传、路径穿越、LFI。共 **9** 条，最高 CVSS 8.4。

> 每条给出：CVE / 真产品 / 机制 / 触发点 / PoC 绝对路径。目录名是历史批次桶，**不可信**。

| CVE | 产品/标题 | CVSS | 机制 |
|---|---|---|---|
| `CVE-2026-22557` | UniFi Network Application 路径穿越（PoC 为占位脚本，路径靠猜，**不可当利用链**） | 10.0 | PathTrav |
| `CVE-2026-85706-GUNEYKABEL` | GitLab CE/EE Workhorse LFI（专卡 `gitlab-path-traversal-file-read`） | 10.0 | LFI |
| `CVE-2026-0047` | Missing Permission Check in ActivityManagerService | 8.4 | LFI |
| `CVE-2026-58057` | Flowise    Windows Remote Code Execution Exploit | 7.8 | FileUpload |
| `CVE-2026-32809` | Unvalidated Symlink Targets in Tar Extraction in ouch o | 7.4 | PathTrav |
| `CVE-2026-22241` | 🚨    Open eClass Theme Import Remote Code Execution | 7.3 | FileUpload |
| `CVE-2026-41551` | 复现要点 | 3.1 | PathTrav |
| `CVE-2025-56708-56709` | rtty  /  要点 | ? | FileUpload |
| `CVE-2026-31802` | 🛡️    Simple Proof of Concept Viewer | ? | PathTrav |
| `CVE-2026-93992` | analysis | ? | PathTrav |

## 逐条明细

### CVE-2026-85706-GUNEYKABEL — (未抽出标题)

- CVSS: **10.0** ｜ 类型: `LFI` ｜ 落仓桶: `gitlab`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/gitlab/CVE-2026-85706-GUNEYKABEL`  **[目录不存在]**

### CVE-2026-0047 — Missing Permission Check in ActivityManagerService

- CVSS: **8.4** ｜ 类型: `LFI` ｜ 落仓桶: `cve`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/cve/CVE-2026-0047`
- 机制: **Heap of bitmaps stolen from every running app — zero permissions, zero user interaction.**

```
## Setting Up the Test Environment

You need an Android 16 QPR2 Beta (Baklava) emulator with a security patch level before `2026-03-01`:
```

### CVE-2026-58057 — Flowise    Windows Remote Code Execution Exploit

- CVSS: **7.8** ｜ 类型: `FileUpload` ｜ 落仓桶: `github-enterprise`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/github-enterprise/CVE-2026-58057`
- 机制: <p align="center"> <a href="https://github.com/CerberusMrXi/Flowise-CVE-2026-58057-exploit"> <img src="https://img.shields.io/badge/Project-Flowise%20Exploit-blue?style=for-the-badge&logo=github" alt="Project Badge"> </a> <a href="https://nvd.nist.gov/vuln/detail/CVE-2026-58057" target="_blank"> <img src="https://img.shields.io/
- 触发点: `/api/v1/version`

```
### Exploit Mechanism

1. Attacker authenticates to Flowise

1. Creates/Modifies Custom MCP stdio node

1. Injects lowercase `node_options` environment variable

1. Sets value to `--require malicious-loader.js`

1. Node.js executes loader when MCP stdio runs

1. Arbitrary code execution achieved

## ✨ Features

### Core Capabilities

- ✅ **Reverse Shell** - Connect back to attacker machine

- ✅ **Bind Shell** - Open 
```

### CVE-2026-32809 — Unvalidated Symlink Targets in Tar Extraction in ouch org/ouch (CVSS 7

- CVSS: **7.4** ｜ 类型: `PathTrav` ｜ 落仓桶: `snailsploit`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/snailsploit/CVE-2026-32809`
- 机制: ![GHSA](https://img.shields.io/badge/GHSA-pcw6--cg54--qvm8-orange) ![CVE](https://img.shields.io/badge/CVE--2026--32809-red) ![CVSS](https://img.shields.io/badge/CVSS-7.4%20High-red) ![Platform](https://img.shields.io/badge/Platform-cargo-blue) ![CWE](https://img.shields.io/badge/CWE--59-purple)

```
No validation of `target` — absolute paths and `../` traversals pass through unchecked.

---

## Attack Chain
```

### CVE-2026-22241 — 🚨    Open eClass Theme Import Remote Code Execution

- CVSS: **7.3** ｜ 类型: `FileUpload` ｜ 落仓桶: `github-enterprise`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/github-enterprise/CVE-2026-22241`
- 机制: <img width="800" height="446" alt="1768551798083" src="https://github.com/user-attachments/assets/d1fca109-6c12-408c-9d7b-1dd375dcc49a" />
- 触发点: `//twelvesec.com/2026/01/16/rce-via-arbitrary-file-upload-at-open-eclass/`

### CVE-2026-41551 — 复现要点

- CVSS: **3.1** ｜ 类型: `PathTrav` ｜ 落仓桶: `ros-sharp`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/ros-sharp/CVE-2026-41551`
- 机制: - 目标: Siemens ROS# `file_server` / `file_server2` (ros-sharp), 所有 < V2.2.2; 环境 ROS2 Humble - 原理 (2.2.1 `file_server.cpp::get_file_callback`): 从 `package://<pkg>/<filepath>` 取路径直接 `directory += filepath` 传入 std::ifstream, 未校验 `../` → 相对路径遍历读任意文件 (CWE-23) - CVSS v3.1: 9.1 (AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:N); 修复版 V2.2.2 新增 `valid
- 触发点: `/usr/sbin/nologin`

```
std::string address   = request->name.substr(10);          // 去掉 "package://"
std::string package   = address.substr(0, address.find("/"));
std::string filepath  = address.substr(package.length());
std::string directory = ament_index_cpp::get_package_share_directory(package);
directory += filepath;                                    // 用户可控，含 "../"
std::ifstream inputfile(directory.c_str(), std::ios::binary);  // 穿越读
```

### CVE-2025-56708-56709 — rtty  /  要点

- CVSS: **?** ｜ 类型: `FileUpload` ｜ 落仓桶: `rtty`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/rtty/CVE-2025-56708-56709`
- 机制: - 组件: rtty (zhaojh329/rtty) <= v9.0.0; 攻击面为交互协议 WebSocket 的 `fileInfo` 方法 - CVE-2025-56709 (缓冲区溢出): `start_download_file()` 中 `char *name = savepath + strlen(savepath)` 复用 savepath 全局缓冲; mount check 不通过走 `check_space_fail` 分支时仍执行 `buffer_pull(info, name, len - 4)`, 攻击者持续发 fileInfo 即可不断向 savepath 追加数据 → 溢出 (原文注: 可能 RCE) - CVE-202

```
{"type":"fileInfo","name":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
```

### CVE-2026-31802 — 🛡️    Simple Proof of Concept Viewer

- CVSS: **?** ｜ 类型: `PathTrav` ｜ 落仓桶: `npm-tar`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/npm-tar/CVE-2026-31802`
- 机制: [![Download CVE-2026-31802](https://img.shields.io/badge/Download_CVE--2026--31802-ff6347?style=for-the-badge&logo=github)](https://github.com/Recorded-texteditor120/CVE-2026-31802/releases)

### CVE-2026-93992 — analysis

- CVSS: **?** ｜ 类型: `PathTrav` ｜ 落仓桶: `gopeed`
- PoC 目录: `/root/TGSEC-Qtzuu/domains/0day-exploits/gopeed/CVE-2026-93992`
- 机制: Gopeed through 2.0.0-beta.3 contains a path traversal vulnerability in archive extraction that allows attackers to write arbitrary files outside the extraction directory. Attackers can craft malicious archives with entries containing directory traversal sequences that bypass validation, enabling file write operations when users 

```
for _, f := range reader.File {
    destPath := filepath.Join(destDir, f.Name)    // no sanitization
    if f.FileInfo().IsDir() {
        os.MkdirAll(destPath, f.Mode())           // dir escape
        continue
    }
    os.MkdirAll(filepath.Dir(destPath), 0755)
    extractSevenZipFile(f, destPath)               // file escape
}
```

## 用法

```bash
# 1) 确认目标产品与版本
# 2) 进对应 PoC 目录读 README/analysis 确认前置
# 3) 按上面的触发点/载荷打，先做单发验证再做批量
ls -la <上面对应的 PoC 目录>
```
