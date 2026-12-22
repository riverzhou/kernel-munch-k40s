# Redmi K40S (munch) — Linux 7.3.10 / Ubuntu 26.04.1 ARM64 移植

[中文](#zh) | [English](#english)

<a id="zh"></a>

## 中文

本仓库记录把 **Xiaomi Redmi K40S / POCO F4（munch，Snapdragon 870 / SM8250-AC）**
运行主线 Linux 并持久安装 Ubuntu 26.04.1 LTS ARM64 的工作，包含移植文档、构建/打包
脚本、最终 kernel 配置、DTS、initramfs 源、验证记录和可构建的移植内核。

> 当前实机版本：**`7.3.10-munch-ubuntu-lean #101`**，本地原始内核 HEAD
> **`114b8bacf0bf`**；GitHub 内核分支 `k40s-munch-7.3`，发布标签
> **`v7.3.10-munch-v101`**。

## 当前状态

- **系统**：Ubuntu 26.04.1 LTS ARM64，root 为 `/dev/sda34` ext4（整块 UFS userdata）；
  systemd 259 `running`、0 failed units；SSH 仅公钥登录。
- **显示/输入**：Xiaomi L11R 1080×2400 120Hz DSI 面板、MSM DRM/Adreno 650、FT3658U 触摸；
  fbcon 与 GNOME/Wayland 可用。
- **音频**：WCD9380 + TFA9874 立体声扬声器、AMIC1/AMIC5 麦克风、PipeWire/WirePlumber
  真实设备、96k 播放路径、USB-C 数字音频；模拟耳机/FSA4480 未完成。
- **连接/外设**：QCA6390 WiFi、Bluetooth HCI UART、USB gadget RNDIS + ACM；USB Host
  支持 hub、键鼠/HID、UAS、USB 网卡、USB 串口、UVC、USB CAN 等按需模块。
- **电源**：PM8150B SMB5 充电 + BQ27Z561 电量计，保守 4.44V / 2.2A FCC；
  67W 快充未启用。**s2idle 休眠**：短按电源键约 1 秒进入，约 1–2 秒恢复；
  多轮休眠后 `dmesg --level=err,warn = 0`。
- **启动可靠性**：slot a 自定义 boot/vendor_boot；`qbootctl` 服务每次启动自动标记
  A/B successful，避免 ABL retry 计数耗尽切回 slot b；内核 Image 经 0x180000 前置跳板
  对齐到物理 `0xa0200000`，消除 arm64 对齐警告。
- **内核精简**：`=y` 2147→1806，已安装模块 513→315，Image 54.1MB→42.2MB；保留并
  模块化常用外设扩展，关闭无关 SoC/板级/legacy/未完成 camera/CDSP/FastRPC 驱动。
- **initramfs**：91 项/17.9MB→38 项/11.3MB；只含静态 BusyBox、新 init 和 22 个 ADSP
  固件，去掉 telnetd/udhcpd/调试 shell/rootfs 自愈。

尚未支持：Modem、相机、67W 快充与完整热管理、模拟耳机、hibernation。
munch 原厂固件限制 USB2-only/无原生 DP。未经授权不要改 slot b、bootloader、
modem/persist/fsg 等分区，也不要重新上锁。

## 仓库结构

| 路径 | 内容 |
|---|---|
| [`docs/`](docs/) | 阶段记录、根因分析、硬件审计、交接文档；推荐先读 [内核精简/休眠/initramfs 记录](docs/lean-kernel-sleep-initramfs-2026-12-22.md) |
| [`骁龙 870 移植复盘`](docs/snapdragon870-porting-playbook-2026-12-22.md) | 面向其它 SD870/kona 项目的完整经验、教训、失败索引、检查表与调试方法 |
| [`scripts/`](scripts/) | 配置生成、构建、模块安装、initramfs 重建、对齐包装与打包脚本 |
| [`kernel/configs/`](kernel/configs/) | munch 配置片段、增强基线、lean 片段和最终 effective config |
| [`kernel/dts/`](kernel/dts/sm8250-xiaomi-munch.dts) | 最终 munch DTS 快照 |
| [`kernel/initramfs/`](kernel/initramfs/k40s-disk-init) | 精简 init 和早期调试 init 存档 |
| [`patches/`](patches/) | 相对上游 v7.3.10 的 13 个 munch 提交补丁和说明 |
| `artifacts/`、`downloads/` | 28GB 本地构建/固件/调试产物（gitignore，仅放行最终配置与证据文本） |

GitHub 仓库布局：

- **`main`**：README、docs、scripts、kernel 配置/DTS/initramfs 源与补丁。
- **`k40s-munch-7.3`**：可构建的移植内核。根提交是 Linux v7.3.10 快照
  （上游 `ea5adf2e9e93`，tree 与上游一致），其上为 13 个 munch 提交，最终 tag
  **`v7.3.10-munch-v101`**。导出历史把 DTS 行尾统一为 LF，其余文件与原 HEAD 相同。

## 构建内核

构建环境：Linux 文件系统（原工作是 WSL1 Ubuntu，避免 NTFS 大小写冲突）、
Clang/LLD 23、GNU make、bc、flex、bison、pahole、cpio、gzip、zstd、Python 3、
`mkbootimg.py` 等。上游基线为 Linux **v7.3.10**。

```bash
git clone --branch k40s-munch-7.3 https://github.com/riverzhou/kernel-munch-k40s.git linux
# 或者把 patches/munch-7.3.10-v101.patch 应用到上游 v7.3.10 工作树

# 最终 lean 配置 = 基线增强配置 + lean 片段
cp kernel/configs/k40s-munch-7.3-enhance.config .config
cat kernel/configs/k40s-lean.fragment >> .config
make ARCH=arm64 LLVM=1 olddefconfig

make ARCH=arm64 LLVM=1 -j$(nproc) Image qcom/sm8250-xiaomi-munch.dtb modules
make ARCH=arm64 LLVM=1 INSTALL_MOD_PATH=/path/to/stage INSTALL_MOD_STRIP=1 modules_install
```

最终配置见 [`kernel/configs/k40s-munch-7.3.effective.config`](kernel/configs/k40s-munch-7.3.effective.config)。
关键约束：**PAS 必须内建**（`CONFIG_QCOM_Q6V5_PAS=y`），**VA Macro 必须保留**，
不要启用 FastRPC/CDSP/未完成的 camera/CCI；启用 USB 外设模块后要安装完整模块树。

部署要点：

- 脚本中的 `/home/river/k40s/...`、`/mnt/d/GitHub/K40S` 是原作者 WSL 路径，
  迁移时用环境变量或修改脚本头部。内核源码应放在 Linux ext4 文件系统里。
- ABL 把 kernel 放到物理 `0xa0080000`；直接用原始 `Image` 会 misaligned。必须用
  [`scripts/wrap_munch_image.py`](scripts/wrap_munch_image.py) 生成加 0x180000 跳板的
  Image，再打包；这样 `_text` 对齐到 `0xa0200000`。
- initramfs 用 [`scripts/build-slim-initramfs.sh`](scripts/build-slim-initramfs.sh) 重建；
  只放 ADSP 固件，其余固件（Venus 等）由 rootfs 的 udev 加载。
- boot/vendor_boot 用 [`scripts/package_munch_v3_slot_a.sh`](scripts/package_munch_v3_slot_a.sh)
  生成 header v3 镜像；cmdline 含 `irqchip.gicv3_nolpi=1`、`androidboot.slot_suffix=_a`。
- 只写核验过的 slot a；原厂 slot b 备份在本地 `artifacts/firmware-local/`。
  详细说明和回滚见 [内核精简/休眠记录](docs/lean-kernel-sleep-initramfs-2026-12-22.md)。

## 实机运行说明

- USB RNDIS 直连时，PC 侧 SSH 别名 `munch-usb`（`169.254.42.1`），root 使用授权公钥，
  密码 SSH 已关闭。rootfs 的 `/etc/systemd/network/10-usb0.network` 配置 usb0
  172.16.42.1/24 + 169.254.42.1/16，由 systemd-networkd 管理。
- **休眠**：短按电源键进入 s2idle，再按唤醒并显示锁屏。最终
  `/etc/systemd/logind.conf.d/zz-munch-powerkey.conf` 设 `HandlePowerKey=suspend`、
  `InhibitDelayMaxSec=1`。必须用 `zz-` 前缀才能覆盖字母序在后的发行版 30s 片段。
- **A/B 自动标记**：`qbootctl 0.2.2` + 自建
  `/etc/systemd/system/munch-mark-boot-successful.service`，每次启动执行
  `qbootctl -m a`（带重试）；发行版自带的抢跑 `qbootctl.service` 已 mask。
- 手动 `fastboot --set-active=a` 会把 successful 清零、retry 重置为 7；正常启动后
  服务会重新标记。若 retry 耗尽切到 slot b，进 FASTBOOT 执行
  `fastboot --set-active=a && fastboot reboot` 可恢复。

## 验证摘要

最终 #101 冷启动及多轮真实休眠/恢复后：

```text
uname: Linux munch-ubuntu 7.3.10-munch-ubuntu-lean #101 SMP PREEMPT ...
Kernel code: a0200000-a1f9ffff (真实 2 MiB 对齐)
systemctl is-system-running: running
systemd failed units: 0
dmesg --level=err,warn: 0 行
suspend_stats: success=3 fail=0（用户 3 轮按键测试）
slot-successful:a: yes, slot-unbootable:a: no, slot-retry-count:a: 6
```

证据：[final-101-runtime-proof.txt](artifacts/enhancement-round/final-101-runtime-proof.txt)、
[final-101-sleep-proof.txt](artifacts/enhancement-round/final-101-sleep-proof.txt)、
[final-rootfs-config/](artifacts/enhancement-round/final-rootfs-config/)。
历史详情、根因和回滚见 [docs/lean-kernel-sleep-initramfs-2026-12-22.md](docs/lean-kernel-sleep-initramfs-2026-12-22.md)；
音频见 `docs/audio-*-2026-12-22.md`，显示/USB/早期 bring-up 见
`docs/enhancement-round-status.md`。

## 说明与声明

- 非官方社区移植；硬件寄存器/电源/时钟等改动必须逐项以本机原厂固件与源码核对，
  不做跨机型猜测。历史实验分支和旧镜像不应直接刷写。
- 内核源码遵循上游 GPL-2.0 许可；原厂固件、参考项目与第三方文件保留各自许可。
- `artifacts/` 中本机大文件（镜像、固件、波形、日志）不随 Git 发布；README/docs 中
  对应路径指本地工作区，可从脚本、配置和 `patches/munch-7.3.10-v101.patch` 重现构建。

---

<a id="english"></a>

## English

**Redmi K40S (munch) — Linux 7.3.10 / Ubuntu 26.04.1 ARM64 port** | [中文](#zh)

This repository documents running mainline Linux and a persistent Ubuntu 26.04.1 LTS ARM64
installation on the **Xiaomi Redmi K40S / POCO F4 (munch, Snapdragon 870 / SM8250-AC)**.
It contains bring-up documentation, build/package scripts, the final kernel configuration,
DTS and initramfs sources, verification records, and a buildable ported kernel.

> Current device version: **`7.3.10-munch-ubuntu-lean #101`**. Original local kernel HEAD
> **`114b8bacf0bf`**; GitHub kernel branch `k40s-munch-7.3`, release tag
> **`v7.3.10-munch-v101`**.

## Current status

- **System**: Ubuntu 26.04.1 LTS ARM64; root is ext4 on `/dev/sda34` (full UFS userdata);
  systemd 259 `running`, 0 failed units; key-only SSH.
- **Display/input**: Xiaomi L11R 1080×2400 120Hz DSI panel, MSM DRM/Adreno 650,
  FT3658U touch; fbcon and GNOME/Wayland work.
- **Audio**: WCD9380 + TFA9874 stereo speakers, AMIC1/AMIC5 microphones, real
  PipeWire/WirePlumber devices, 96k playback path, USB-C digital audio. Analog headset /
  FSA4480 is not implemented.
- **Connectivity/peripherals**: QCA6390 WiFi, Bluetooth HCI UART, USB gadget RNDIS + ACM;
  USB host supports hubs, HID/keyboards/mice, UAS, USB Ethernet, USB serial, UVC and USB CAN
  through on-demand modules.
- **Power**: PM8150B SMB5 charger + BQ27Z561 fuel gauge, conservative 4.44V / 2.2A FCC;
  67W fast charging is not enabled. **s2idle** enters in about 1s on a short power-key
  press and resumes in about 1–2s; after multiple sleep cycles
  `dmesg --level=err,warn = 0`.
- **Boot reliability**: custom slot-a boot/vendor_boot; a `qbootctl` service marks A/B
  successful on every boot so ABL retry exhaustion cannot fall back to slot b. The kernel
  Image uses a 0x180000 trampoline prefix to align `_text` at physical `0xa0200000`,
  removing the arm64 bootloader alignment warning.
- **Lean kernel**: enabled symbols `=y` 2147→1806, installed modules 513→315,
  Image 54.1MB→42.2MB. Common hot-plug peripheral classes remain modular; unrelated
  SoC/board/legacy drivers, unfinished camera, CDSP and FastRPC are disabled.
- **initramfs**: 91 entries/17.9MB→38 entries/11.3MB; only static BusyBox, the new init
  and 22 ADSP firmware files remain. telnetd/udhcpd/debug shell/rootfs self-heal are gone.

Not yet supported: modem, cameras, 67W fast charging and full thermal management, analog
headset, hibernation. Stock munch firmware is USB2-only and has no native DP.
Do not touch slot b, bootloader, modem/persist/fsg partitions or re-lock the bootloader
without explicit authorization.

## Repository layout

| Path | Contents |
|---|---|
| [`docs/`](docs/) | Bring-up stages, root-cause reports, hardware audits, hand-offs; start with the [lean kernel/sleep/initramfs report](docs/lean-kernel-sleep-initramfs-2026-12-22.md) |
| [Snapdragon 870 porting retrospective](docs/snapdragon870-porting-playbook-2026-12-22.md) | Complete transferable lessons, root-cause methods, failure index and checklists for other SD870/kona projects |
| [`scripts/`](scripts/) | Config generation, build, module install, slim initramfs, alignment wrapper and packaging scripts |
| [`kernel/configs/`](kernel/configs/) | munch fragments, enhanced baseline, lean fragment and final effective config |
| [`kernel/dts/`](kernel/dts/sm8250-xiaomi-munch.dts) | Final munch DTS snapshot |
| [`kernel/initramfs/`](kernel/initramfs/k40s-disk-init) | Slim init plus archived early debug inits |
| [`patches/`](patches/) | The 13-commit munch series relative to upstream v7.3.10, with notes |
| `artifacts/`, `downloads/` | 28GB of local build/firmware/debug output (gitignored; only final config and evidence text are included) |

GitHub layout:

- **`main`**: README, docs, scripts, kernel config/DTS/initramfs sources and patches.
- **`k40s-munch-7.3`**: buildable ported kernel. Its root commit is a Linux v7.3.10
  snapshot (upstream `ea5adf2e9e93`, tree identical to upstream), followed by 13 munch
  commits; final tag **`v7.3.10-munch-v101`**. The exported history normalizes DTS line
  endings to LF; all other files match the original HEAD tree.

## Building the kernel

Environment: a Linux filesystem (the original work used WSL1 Ubuntu to avoid NTFS
case conflicts), Clang/LLD 23, GNU make, bc, flex, bison, pahole, cpio, gzip, zstd,
Python 3, `mkbootimg.py`, etc. Upstream baseline: Linux **v7.3.10**.

```bash
git clone --branch k40s-munch-7.3 https://github.com/riverzhou/kernel-munch-k40s.git linux
# Alternatively apply patches/munch-7.3.10-v101.patch to an upstream v7.3.10 tree.

# Final lean config = enhanced baseline + lean fragment.
cp kernel/configs/k40s-munch-7.3-enhance.config .config
cat kernel/configs/k40s-lean.fragment >> .config
make ARCH=arm64 LLVM=1 olddefconfig

make ARCH=arm64 LLVM=1 -j$(nproc) Image qcom/sm8250-xiaomi-munch.dtb modules
make ARCH=arm64 LLVM=1 INSTALL_MOD_PATH=/path/to/stage INSTALL_MOD_STRIP=1 modules_install
```

The resulting config is checked in at
[`kernel/configs/k40s-munch-7.3.effective.config`](kernel/configs/k40s-munch-7.3.effective.config).
Key constraints: **PAS must be built in** (`CONFIG_QCOM_Q6V5_PAS=y`) and **VA Macro must
stay enabled**. Do not enable FastRPC, CDSP or the unfinished camera/CCI path. Install the
full module tree if you enable the modular USB peripheral classes.

Deployment notes:

- Paths such as `/home/river/k40s/...` and `/mnt/d/GitHub/K40S` are the original author's
  WSL paths. Adjust variables/paths for your machine and keep the kernel source on a
  case-sensitive Linux filesystem.
- ABL places the kernel at physical `0xa0080000`; a raw `Image` triggers a misalignment
  warning. Use [`scripts/wrap_munch_image.py`](scripts/wrap_munch_image.py) to add the
  0x180000 trampoline so `_text` lands at `0xa0200000`, then package the boot image.
- Rebuild the initramfs with [`scripts/build-slim-initramfs.sh`](scripts/build-slim-initramfs.sh).
  It includes only ADSP firmware; the remaining firmware (Venus etc.) is loaded by udev
  from the root filesystem.
- Generate Android header-v3 boot/vendor_boot images with
  [`scripts/package_munch_v3_slot_a.sh`](scripts/package_munch_v3_slot_a.sh). The cmdline
  includes `irqchip.gicv3_nolpi=1` and `androidboot.slot_suffix=_a`.
- Only write the verified slot a. Original slot-b backups are in the local
  `artifacts/firmware-local/` directory. See the
  [lean kernel/sleep report](docs/lean-kernel-sleep-initramfs-2026-12-22.md) for details
  and rollback.

## Running on the device

- With USB RNDIS, the PC SSH alias is `munch-usb` (`169.254.42.1`), using the authorized
  root key; password SSH is disabled. Rootfs
  `/etc/systemd/network/10-usb0.network` assigns 172.16.42.1/24 and 169.254.42.1/16
  through systemd-networkd.
- **Suspend**: a short power-key press enters s2idle; press again to wake and show the
  lock screen. `/etc/systemd/logind.conf.d/zz-munch-powerkey.conf` sets
  `HandlePowerKey=suspend` and `InhibitDelayMaxSec=1`. The `zz-` prefix is required to
  override the later-sorting distro 30s drop-in.
- **Automatic A/B marking**: `qbootctl 0.2.2` plus our
  `/etc/systemd/system/munch-mark-boot-successful.service` runs `qbootctl -m a` on every
  boot with retries. The distro's early-racing `qbootctl.service` is masked.
- Manually running `fastboot --set-active=a` clears successful and resets retry to 7; the
  boot service marks the slot again after a normal boot. If retries ever exhaust and
  slot b is selected, enter FASTBOOT and run
  `fastboot --set-active=a && fastboot reboot`.

## Verification summary

Final #101 after a cold boot and multiple real suspend/resume cycles:

```text
uname: Linux munch-ubuntu 7.3.10-munch-ubuntu-lean #101 SMP PREEMPT ...
Kernel code: a0200000-a1f9ffff (true 2 MiB alignment)
systemctl is-system-running: running
systemd failed units: 0
dmesg --level=err,warn: 0 lines
suspend_stats: success=3 fail=0 (three real user power-key cycles)
slot-successful:a: yes, slot-unbootable:a: no, slot-retry-count:a: 6
```

Evidence: [final-101-runtime-proof.txt](artifacts/enhancement-round/final-101-runtime-proof.txt),
[final-101-sleep-proof.txt](artifacts/enhancement-round/final-101-sleep-proof.txt),
[final-rootfs-config/](artifacts/enhancement-round/final-rootfs-config/).
See [docs/lean-kernel-sleep-initramfs-2026-12-22.md](docs/lean-kernel-sleep-initramfs-2026-12-22.md)
for background and rollback, `docs/audio-*-2026-12-22.md` for audio, and
`docs/enhancement-round-status.md` for display/USB and earlier bring-up.

## Notes and disclaimer

- This is an unofficial community port. Hardware register/power/clock changes were
  checked against this device's stock firmware and sources; do not guess values from other
  phones. Historical experiment branches and old images should not be flashed blindly.
- Kernel sources remain under upstream GPL-2.0; stock firmware, reference projects and
  third-party files keep their respective licenses.
- Multi-GB local artifacts (images, firmware, waveforms, logs) are not published in Git.
  Paths under `artifacts/` in the docs refer to the local workspace; they can be rebuilt
  using the scripts, configs and `patches/munch-7.3.10-v101.patch`.
