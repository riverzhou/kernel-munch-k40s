# 精简内核、真实 s2idle、dmesg 清零与 initramfs 梳理（2026-12-22）

起点为运行时 #94（`7.3.10-munch-ubuntu`，`slot-a-audio-20`）。最终实机运行 **#101**
`7.3.10-munch-ubuntu-lean`，Linux 分支提交 **`114b8bacf0bf`**（在 `b5ab01dcf91f`
之上）。本文记录内核精简、休眠、dmesg、initramfs 与 A/B 自动标记改动及验证证据。

## 1. 最终状态与产物

- 运行内核：`Linux munch-ubuntu 7.3.10-munch-ubuntu-lean #101 SMP PREEMPT Tue Dec 22 07:53:00 CST 2026 aarch64`。
- 物理小内核起点：`/proc/iomem Kernel code = a0200000-a1f9ffff`（真实 2 MiB 对齐）。
- 冷启动 `dmesg --level=err,warn`：**0 行**；`dmesg --level=err`：0 行。
- 多轮真实电源键 s2idle/唤醒后 `dmesg --level=err,warn`：仍 **0 行**；一次测试 `success=3 fail=0`。
- `systemctl is-system-running=running`，无 failed units；音频/显示/WiFi/GPU 正常。
- 启动镜像（当前 slot a）：`artifacts/enhancement-round/slot-a-lean-wrapped/`
  - `boot_a_linux-7.3.10-munch.img` SHA-256 `019b4a5156501490caf6ae050acc8293ff175ea759aa63666af60c4f8b0d12ec`，55,033,856 B
  - `vendor_boot_a_linux-7.3.10-munch.img` SHA-256 `dbad57458675de12c554f8ae5239d4029bc75a0593e6fde2052dbd3616c7f99d`（cmdline 新增 `androidboot.slot_suffix=_a`）
- 未包跳板的对照启动镜像：`artifacts/enhancement-round/slot-a-lean/`（boot SHA `3283b16e…`）。
- 内核 `Image`（未加跳板）`artifacts/enhancement-round/build-lean-test/Image`：42,178,568 B，SHA `9c5b26fdfd8017a567c23d129f91ec0391d809d10e95129b94538c956475762e`。
- 加跳板 Image：`artifacts/enhancement-round/build-lean-wrapped/Image`：43,751,432 B，SHA `04e153eaa8a2f459f4b23730242a68ae66f62152a97b7956ba5823f797734c3a`。
- DTB：SHA `34bec3846a380ef627900a6a03b00e475575784b23bbaa9a723f89904955a145`（176K，禁用 camera、cdsp）。
- 最终 initramfs：`artifacts/rootfs/k40s-initramfs-slim.cpio.gz`，11,275,089 B，SHA `92998b2f4c7dc9b93fd8713dde277f7c4f6357c4cce5fb731b303790cc5aaee7`，38 个归档条目。
- 模块归档：`artifacts/enhancement-round/lean-test/modules-7.3.10-munch-ubuntu.tar.gz`，315 个 `.ko.zst`，SHA `9ce212ae87cd154e46b8fed2a9bf38372e1501c72ba8ba1dc41561e563984880`，安装到手机 `/lib/modules/7.3.10-munch-ubuntu-lean`。
- 配置：`kernel/configs/k40s-munch-7.3.effective.config`（匹配 #101）；覆盖片段 `kernel/configs/k40s-lean.fragment`；旧配置基线 `artifacts/enhancement-round/live-94.config`。
- 最终运行证据：`artifacts/enhancement-round/final-lean-runtime-proof.txt`；睡眠配置副本 `artifacts/enhancement-round/final-logind-zz-munch-powerkey.conf`；initramfs 清单 `artifacts/rootfs/k40s-initramfs-slim.manifest.txt`。

## 2. 休眠系统

### 根因与修复

1. 原来 `munch-powerkey-toggle.service` 只在 `/sys/class/backlight/munch-l11r/bl_power`
   的 0/1 间切换，从未让 SoC 进入睡眠，而且 GNOME 写 4 后会失配。已停用并移走
   该 unit/脚本；旧文件备份在手机 `/root/k40s-sleep-backup-20261222/`。
2. 使用 systemd-logind 的真正 s2idle：
   `/etc/systemd/logind.conf.d/zz-munch-powerkey.conf` 设置 `HandlePowerKey=suspend`、
   `HandleSuspendKey=suspend`、`HandleHibernateKey=hibernate`、
   `HandlePowerKeyLongPress=poweroff`。GNOME munch 用户
   `org.gnome.settings-daemon.plugins.power power-button-action='suspend'`。
3. Ubuntu 自带 `/usr/lib/systemd/logind.conf.d/unattended-upgrades-logind-maxdelay.conf`
   把 `InhibitDelayMaxSec` 设为 30 秒。之前电源键一按 GNOME 已锁屏黑屏，但内核要等
   30 秒才真正 suspend；用户连按 62 次都像“打不开”。由于不同目录的 drop-in 按文件名
   排序而不按 /etc 优先，最初命名的 `90-...` 被字母序在后的 `unattended-...` 覆盖；
   最终改用 **`zz-munch-powerkey.conf`**；先设为 2 秒，最终收紧为 1 秒，读回
   `InhibitDelayMaxUSec=1000000`。
4. 真实电源键已由用户验证：30 秒默认值下像死机；2 秒时 3–5 秒；最终 1 秒时用户确认
   **“明显更快且正常”**。最终日志：按下到内核 suspend entry 约 1 秒，再按到面板恢复约
   1–2 秒，锁屏正常。内核日志确认 `PM: suspend entry (s2idle)`、恢复后
   `L11R stock 120 Hz sequence sent`、WiFi 自动重连；Session `LockedHint=yes`。
5. 只实现了 **s2idle**（`/sys/power/mem_sleep=[s2idle]`）；未启用硬盘/hibernate。
   重启和关闭仍为正常流程。

### 证据

- 自动化测试：`uinput KEY_POWER` 触发 s2idle，RTC `+12s` 唤醒；`suspend_stats.success=1 fail=0`。
- 最终用户真机测试日志显示 1 秒 inhibitor 延迟即进入 suspend，随后按键唤醒并恢复。
- 唤醒后 `dmesg --level=err,warn` 为 0；中途发现的 QRTR 恢复期两行 `pr_err` 已修复。
- 3 轮真实休眠/恢复后 `dmesg --level=err,warn=0`、`suspend_stats.success=3 fail=0`；
  journal 中无内核警告（证据 `artifacts/enhancement-round/final-101-sleep-proof.txt`）。
- 日志中 `systemd-logind` 的 `Power key pressed short` 曾连按 62 次；那是用户按的，不是残留测试。
- 最终检查：无任何残留 k40s 测试 unit/timer/进程，`/sys/class/rtc/rtc0/wakealarm` 为空；
  `/root/k40s-lean-test` 和临时 sleep probe 脚本均已删除。

## 3. 内核配置优化

### 量化结果

| 项目 | #94 基线 | #101 lean | 变化 |
|---|---:|---:|---:|
| `=y` | 2147 | 1806 | -341 |
| `=m` | 490 | 309 | -181 |
| 已安装 `.ko.zst` | 513 | 315 | -198 |
| 未设置符号 | 4492 | 4320 | -172 |
| `Image`（原始） | 54,129,152 B | 42,178,568 B | -11,950,584 B（-22.1%） |
| boot 镜像（包后） | 72,040,448 B | 55,033,856 B | -17,006,592 B（-23.6%） |
| vendor_boot（包后） | 18,087,936 B | 11,460,608 B | -6.6 MB |

### 去掉的无关内容

- 其它 Qualcomm SoC 的时钟/互连/pinctrl：ELIZA、GLYMUR、KAANAPALI、NORD、SHIKRA、
  HAWI、X1E80100、X1P42100、MAILI、IPQ5210/9650、SM8750 等。
- ACPI、EFI、TPM/TIS；非 SM8250 的 8250 UART、PL011、SPI/I2C/GPIO/MFD/LED/RTC/PMIC 驱动。
- MTD、ATA/SATA、非 UFS SCSI、FPGA、PCI endpoint test、9P/NFS/CIFS/SMB 服务端。
- 仅用于其它 Qualcomm 的电话/无线/音频驱动（WCNSS、Q6V5 MSS、IPA、WCNSS、LmH 等）。
- 与 munch 不匹配的显示桥、CS35L41、WSA881X/WSA macro、Freescale 声卡、摄像头传感器驱动。
- 约 80 个冷门 HID 厂商/MFD 驱动；HID 传感器保留。
- **FastRPC 驱动**（未使用；请求 DSP heap 的 SCM 调用在 kexec/异常 resume 场景会刷屏）、
  **CDSP** 节点（仅 FastRPC 使用，DTB 改为 disabled）。
- 摄像头的 camcc/camss/cci0/cci1：硬件驱动未 bring-up，启用会 CCI 超时并拖累时钟
  sync_state。DTS 中统一 disabled，保留驱动源码/模块能力。

### 保留并增强的外设扩展性

- 保留 USB host xHCI/DWC3、USB gadget/RNDIS、UHID/HIDRAW/HID_GENERIC、HID 多触点、
  Logitech/Microsoft/Apple/Sony/Nintendo/Steam/PlayStation/Razer/Corsair/Wacom 等主流
  键盘鼠标手柄；保留 HID sensor hub。
- 保留 USB 存储/UAS、USB 网卡（RTL8152/3、AX88179/8817x、CDC ECM/NCM/MBIM、RNDIS、
  SMSC75xx/95xx、DM9601、PLUSB、MCS7830、Pegasus 等）、USB 音频、DisplayLink `udl`。
- 新增/保留热插拔模块：`uvcvideo`（USB UVC 摄像头）、USB 串口 CH341/PL2303/XR/CP210x/
  FTDI，USB CAN（gs_usb、peak_usb、kvaser_usb、mcba_usb、ucan）。
- 保留 CAN/Bluetooth/WiFi/电池/充电/音频/显示/触摸必需驱动；VA Macro 必须保留
  （fsgen 时钟供应者）。
- ext4/vfat 内建；exFAT/NTFS3/XFS/Btrfs/F2FS/FUSE/SquashFS/EROFS/UDF 以模块按需加载。

### 关键修正

- **PAS 必须内建**：尝试把 `QCOM_Q6V5_PAS` 改模块并从 rootfs 后加载可让 initramfs 无固件
  且可启动，但会与 q6afe/VA macro probe 发生时序竞争，产生 `AFE set params failed -22`；
  已恢复 `PAS=y`，CDSP 禁用，initramfs 只带 ADSP 固件。
- `FASTRPC` 关闭；其原先 `reserved memory is beyond device's DMA address range` 随之消失。
- `net/qrtr/ns.c`：resume 时局部服务的播发消息可能瞬态失败；服务已注册且本地 lookup
  仍会通知，不应让控制路径返回错误并刷 `pr_err`。改为 debug 级、清除该次 ret 并继续。
- `lpass-rx-macro` 的 reg_defaults 在 probe 中 `sort()`，去掉 regmap “Unsorted” 警告；
  去掉三个 LPASS macro 中残留的 `MUNCH-DEBUG` 调试输出。
- munch DTS `&cdsp`、camera 节点关闭；无关日志来源的驱动按实际原因修复或降级，见下。

## 4. dmesg 清零

基线 49–50 条 `err,warn`（另有 `MUNCH-DEBUG` info）。最终为 **0**。

| 基线日志 | 处理 |
|---|---|
| `[Firmware Bug]: Kernel image misaligned at boot` | 真实对齐修复，见下节 |
| `ITS: No ITS available` | 启动 cmdline 加 `irqchip.gicv3_nolpi=1`（SM8250 无 ITS） |
| `regulatory.db` 缺失 | 安装 Ubuntu `wireless-regdb 2026.05.30` |
| PCIe `vdda/vddpe-3v3 dummy regulator` ×多 | pcie-qcom 2.7.0 改可选 regulator，只在 DTS 提供时操作 |
| GPU `no GPU device was found` | 显示-only KMS 实例按设计无 GPU，改 dev_dbg |
| FastRPC DMA 范围警告 | 禁用 FastRPC/CDSP（并修正 fastrpc 资源顺序留档） |
| PMIC Type-C `isr: tx_sig` | 正常 PD 中断，改 dev_dbg |
| RX macro `Unsorted reg_defaults` | probe 前对合并后的 defaults 排序 |
| SoundWire 端口数 mismatch | DT 选择子集属正常，改 dev_dbg |
| CCI timeout ×8 | 关闭未 bring-up 的 camera/CCI 节点 |
| HCI IBS WAKE_ACK in state 0 | 复位/初始化瞬态 ACK，改 BT_DBG |
| SWR read enable valid mismatch | 瞬态中断并被 mask，改 dev_dbg |
| WCD938X ramp error ×4 | 空插座时 c1=3,x1=0 的 idle 码改 dev_dbg；其它 ramp 错误仍 dev_err |
| q6adm `Found Matching Copp` | 正常命中日志，改 dev_dbg |
| ASoC `no backend DAIs` | 用户态探针先 open 未配 UCM 的 FE；-EINVAL 已足够，改 dev_dbg |
| bq27xxx `data memory update not supported` | 可选的 DM 配置，改 dev_dbg |
| resume 后 `failed to announce new service` / `failed while handling packet from 7:-2` | QRTR ns 瞬时播发失败按非致命处理（debug） |
| DWC3 resume `port-1 HS-PHY not in L2` | 外设模式带 host 挂起时的诊断，改 dev_dbg |
| 偶发 `qcom-q6afe ... Unknown cmd 0x100f6` ×2 | DEVOTE 的通用 APR basic 应答不是错误，加入安静处理分支 |
| 偶发 `Bluetooth: hci0: Frame reassembly failed (-84)` | QCA ROM 启动前 UART 轻微失步，驱动已复位继续；仅 `-EILSEQ` 改 debug，真错误仍 error |

### Bootloader 对齐

观察到的 ABL 将 boot 镜像内 kernel blob 放在物理 `0xa0080000`（2MiB 基址 + 0x80000），
而现代 arm64 Image header 的 `text_offset=0`；因此 `_text` 不在 2MiB 边界上，内核发出
Firmware Bug 警告。

最终方案（`scripts/wrap_munch_image.py`）：在真实 Image 前加 `0x180000` 字节，使真实
Image 落到 `0xa0080000+0x180000=0xa0200000`；头部写入一条 `b +0x180000`（编码
`0x14060000`）、NOP、`image_size=0x2d20000`、保留 `ARMd` magic/flags。BOOT header v3
的 kernel_size 仍由 mkbootimg 按包装后文件计算。

验证：先 `fastboot boot` 非破坏性启动包装镜像成功，随后 `dd` 写 boot_a 并回读 SHA，
冷启动成功；`/proc/iomem Kernel code` 为 `a0200000-a1f9ffff`，`dmesg err,warn=0`。
vendor_boot_a 未变（当前就是 #99 起使用的 11MB 精简 initramfs + DTB）。

## 5. initramfs 梳理

| | 基线 audio initramfs | 最终 slim initramfs |
|---|---:|---:|
| 归档条目 | 91 | 38 |
| 压缩大小 | 17,900,457 B | 11,275,089 B |
| 内容 | static BusyBox + **ADSP/CDSP/SLPI/Venus 77 个固件** + 旧 init | BusyBox + **仅 22 个 ADSP 文件** + 新 init |
| 调试 | RNDIS + ACM shell + telnetd + udhcpd + IP 配置 + /lib 自愈 | 仅 RNDIS+ACM gadget；无 telnetd/udhcp/dhcp/交互 shell/自愈 |

- 旧 init 将 ACM 调试 shell、telnetd（-l /bin/bash，但归档里没有 bash）、udhcpd、
  静态 IP 配置和 rootfs `/lib` 自愈全部混在启动路径里；这些已删除。
- RNDIS+ACM configfs gadget 保留在 init 中，保证 systemd/networkd/sshd 一启动 USB 上就有
  网络；**IP 地址不再由 initramfs 配置**，完全由 rootfs 的
  `/etc/systemd/network/10-usb0.network`（172.16.42.1/24 + 169.254.42.1/16）负责，
  已验证 `networkctl status usb0` 的 Network File 正是该项。
- rootfs 不需要另建 gadget 服务；configfs gadget 跨 switch_root 保留在 /sys 中。
- 固件只保留内置 PAS 启动 ADSP 所需文件（`adsp.mbn`、`adsp.b00..b18`、`adspr.jsn`、
  `adspua.jsn`）。CDSP 在 DTS 关闭，SLPI 原先已关闭，Venus 为模块并由 rootfs 固件目录
  在 udev 阶段加载。`init` 注释、路径、失败诊断全部按此重写。
- 曾实测 **无固件 11 条目/1009K**（PAS=m）在 kexec/冷启动可启动，但因 q6afe probe 竞争
  引起音频错误，撤回为 PAS=y + 最小 ADSP 固件，未把有音频回归的方案留作最终。
- 打包脚本 `scripts/build-slim-initramfs.sh` 可复现（提取基准归档中的 BusyBox 与 ADSP
  文件，`cpio --reproducible`、`gzip -n -9`）；清单见 manifest 文件。

## 6. 验证与回滚

### 验证

- `kexec -l/-e`：首次单次 kexec #97/#98 可启动到 systemd；发现并要求修复了
  VA Macro/PAS 模块时序和 FastRPC 刷屏；之后改为冷启动验证。
- 冷启动 #99、#100、#101 均成功。最终 #101 包装镜像经 `fastboot boot`（#100 先行验证）
  和写 boot_a/vendor_boot_a 后冷启动
  均成功，`systemd is-system-running=running`。
- final runtime：DRM DSI connected、backlight brightness 536、GPU cur_freq 305MHz→670MHz
  已出现、音频 `xiaomi-munch-WCD9380-TFA9874` 及 PipeWire speaker/两路麦克风、WiFi connected
  到 ttslow5G、`wp-play` 返回 0。
- 真实电源键：用户确认最终 1 秒配置 **明显更快且正常**。按键日志显示 suspend entry 约
  1 秒后发生，恢复按键到面板恢复约 1–2 秒；锁屏需解锁。3 轮真实休眠后
  `suspend_stats.success=3 fail=0` 且 dmesg 仍 0 warn/err。

### 回滚

- 旧的 `-munch-ubuntu` 模块树 `/lib/modules/7.3.10-munch-ubuntu` 保留；旧启动镜像
  `artifacts/enhancement-round/slot-a-audio-20/` 保留，但该旧镜像使用旧 initramfs 与旧模块树。
- 恢复 #94：fastboot 写 `slot-a-audio-20/boot_a...img` 与 `vendor_boot_a...img`，确保
  `fastboot --set-active=a`、`fastboot reboot`。新 `-lean` 模块树可保留不影响旧内核。
- 当前系统移除测试脚本后的 `/root` 仅保留旧电源键脚本备份目录
  `/root/k40s-sleep-backup-20261222/`；无残留服务/定时器。

## 7. A/B 自动标记启动成功（已解决）

**根因**：Ubuntu 用户态从不调用 Android `mark_boot_successful`。实测多次正常 reboot
后 ABL `slot-retry-count:a` 从 7 递减；耗尽后会把 a 标 `unbootable` 并切到 **slot b**
（原厂 Android 镜像，但 userdata 是 ext4 Linux，无法正常进入，表现为官方菜单）。
无 A/B 元数据位于 `misc`/`devinfo`/`uefivarstore`/`metadata`/`frp`（逐次重启动哈希
均不变）；ABL 的 successful 位实际读自 GPT 分区属性。

**解决**：安装 Ubuntu `qbootctl`（Qualcomm bootctrl HAL for Linux，`0.2.2-1build1`），
新增 `munch-mark-boot-successful.service`（oneshot，enabled），每次启动最多重试 5 次
执行 `/usr/bin/qbootctl -m a`，并 mask 发行版自带的 `qbootctl.service`（它 `DefaultDependencies=no`
会在 udev `/dev/block/by-name` 未就绪时抢跑失败，导致 systemd degraded）。
`qbootctl -m a` 写入 GPT 的 `successful`/`bootable` 位；服务实现可复现副本见
`artifacts/enhancement-round/final-rootfs-config/munch-mark-boot-successful.service`。

**实机验证**：
- 在 FASTBOOT 执行 `fastboot --set-active=a` 后立即读到 `slot-successful:a:no`、
  `slot-retry-count:a:7`；正常启动 #100/#101 后我们的服务输出 `SLOT _a: Marked boot
  successful`。
- 再进 FASTBOOT 只读验证得到 `current-slot:a`、`slot-successful:a:yes`、
  `slot-unbootable:a:no`、`slot-retry-count:a:6`。这证明 qbootctl 写入确实被 ABL 认可，
  不再需要每次手动 `--set-active=a` 重置。
- root 登录后 `qbootctl` 显示 `_a Active=1 Successful=1 Bootable=1`；
  `systemctl is-system-running=running`，0 failed units。

**注意**：如果以后主动执行 `fastboot --set-active=a`，ABL 会把 successful 清零、
retry 重置为 7；正常启动后本服务会再次把它标回 successful。当前启动 cmdline 带
`androidboot.slot_suffix=_a`，qbootctl 不再报缺属性。
