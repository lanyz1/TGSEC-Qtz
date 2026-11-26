# Pearl (PRL / PearlHash) 显卡参数速查（2026-11 厂方指南节选 + 实测）

源：`GPU_TUNING_GUIDE.md`（BzMiner/PeakMiner 官方参数表）。这里只留落地要用的判据，不抄全文。

## 矿工选型

| 矿工 | 抽水 | 适合 | 下载 |
|---|---|---|---|
| BzMiner v100.70 | 0.5% | 4090/3090/A100/A40/H100(≥580 驱动)，40 系首选 | `https://github.com/bzminer/bzminer/releases/download/v100.70/bzminer_v100.70_linux.tar.gz` |
| PeakMiner v2.20.5 | 1-2% | B200/H200/H800/H100 PCIe/5090 极限档 | `https://github.com/peakminer/peakminer/releases/download/v2.20.5/peakminer-2.20.5.tar.gz` |
| KRig v1.5.14 | 0/3% | 驱动锁在 535/550/570 升不上去的 H100/H200 | `https://github.com/kryptex-miners/krig-miner/releases/download/v1.5.14/krig-miner-1.5.14-linux-x64.tar.gz` |

驱动：Hopper/Blackwell 需 ≥ 580；Ampere/Ada 535+ 可跑。

## 启动前系统层（每台都要）

```bash
sudo sysctl -w vm.nr_hugepages=4096
sudo nvidia-smi -pm 1 && sudo nvidia-smi -c DEFAULT
sudo nvidia-smi -mig 0 || true          # 数据中心卡关 MIG
sudo nvidia-smi -rgc && sudo nvidia-smi -rmc   # 清残留锁频
```

## 消费级/工作站卡（最常见的战果）

| 卡 | 矿工 | 锁频 | 显存 | 功耗 | 算力 |
|---|---|---|---|---|---|
| RTX 4090 甜点 | BzMiner | core 2450 + off 225 | 810 | 380 | 310-325 TH/s |
| RTX 4090 能效 | BzMiner | core 2100 + off 200 | 810 | 350 | 268-275 TH/s |
| RTX 3090 | BzMiner | core 1740 + off 150 | 810 | 340 | 135-155 TH/s |
| RTX 5090 甜点 | BzMiner | core 2650 + off 260 | 810 | 500 | 400-415 TH/s |
| L40S 48G | Peak/Bz | 2190-2205 | Peak 9001 / Bz 810 | 350 | 310-317 TH/s |
| A40 48G（关 ECC） | BzMiner | 1710-1740 | 810 | 300 | 145-160 TH/s |
| A16 16G | 默认 | 不锁 | 不锁 | 默认 | 未列表，按 T4 量级估（~35 TH/s） |

**4090 铁律**：锁显存 810 MHz 才触发片上再生内核，省下 80-110W 给核心；报 CUDA error 就把 core offset 每次降 25。

## 数据中心卡

| 卡 | 矿工 | 参数 | 算力 |
|---|---|---|---|
| H100 SXM5 | BzMiner | 不锁频、**严禁锁 810**、`--nvidia`、PL 700 | 815-875 TH/s |
| H100 PCIe | PeakMiner | `--gpu-lcore 1155 --gpu-lmem 1600 --gpu-power 350` | 480-540 TH/s |
| H200 SXM | PeakMiner | `--gpu-lcore 1695 --gpu-lmem 3200 --gpu-power 700` | 785-820 TH/s |
| A100/A800 80G | BzMiner | core 1410，显存锁满 1593，PL 400，**禁锁 810** | 265-285 TH/s |
| A100/A800 40G | BzMiner | core 1410，显存 1215，PL 250 | 220-235 TH/s |
| B200 | PeakMiner | `--gpu-lcore 1590 --gpu-lmem 3996 --gpu-power 985` | 1420-1448 TH/s |

## 坑

- **H20 别碰**：名义 sm_90a，INT8 只有 H100 的 7.5%，单卡 55-80 TH/s。
- **GH200 是 ARM64**：矿工只有 x86_64 包，除非目标能用 qemu/自编译，否则直接跳过。
- **换矿工前先 `bzminer --oc-reset`**，再 `nvidia-smi -rgc -rmc`，否则 810 锁频残留把别的算法拖死。
- 停机收尾同样两步：`--oc-reset` + `-rgc -rmc`，别把机器留在锁频状态（运维一眼看出）。
