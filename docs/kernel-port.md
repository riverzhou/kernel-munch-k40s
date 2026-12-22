# K40S（munch）Linux 7.3.10 + Ubuntu 26.04.1 移植记录

最后更新：2026-12-21 13:30（Asia/Shanghai）

> **后续里程碑（13:29完成）**：已按用户新授权下载官方完整Ubuntu 26.04.1 ARM64 cloud rootfs并写入整块userdata；经RNDIS直接写入/initramfs改为磁盘switch_root，持久化systemd已重启实测`running`、0失败；`resize2fs`把ext4从4GiB扩至224.8GiB。手机当前active=slot a，正在运行磁盘Ubuntu，不再是“仅debug/已回原厂”。SSH `root@169.254.42.1`（调试密码`k40s`）。完整过程见 `docs/ubuntu-persistent-install.md`。下面12:52的调试阶段记录保留为历史；其中“尚未Ubuntu/回滚slot b原厂正常”为当时状态，userdata写入后slot b Android已不能按原样启动。

## 结论

**第一阶段完成：Linux 官方主线 stable `v7.3.10` 已用官方 Clang/LLD 23.1.8 编译，并作为自定义内核在 Xiaomi Redmi K40S（`munch`, SM8250-AC）上真实冷启动。** 实机运行的是我们的 `7.3.10-munch-ubuntu`，成功进入纯内存调试 initramfs，8个CPU上线、UFS驱动探测到SCSI host、内存约12GB。USB **RNDIS 网卡 + ACM 串口控制台**均已验证，Windows 通过 RNDIS 成功 ping 与 Telnet 到该内核。

**这不是完整 Ubuntu 26.04.1 系统。** 当前仅验证内核/调试 initramfs，还没有 Ubuntu rootfs/systemd；显示、触控、GPU、WiFi、音频、Modem、相机等也未完成移植。验证后手机已切回 `slot b` 的原厂 Android，正常运行且未被改动；新内核测试镜像保留在 `slot a`。

## 1. 地基、源码与提交

| 项目 | 值 |
| --- | --- |
| 主源码目录 | `D:\GitHub\linux-7.3.10` |
| 来源 | `https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git` |
| 固定 tag | `v7.3.10`（annotated tag） |
| 解引用 commit | `ea5adf2e9e933a41805de530979d773340ee0cc0` |
| 克隆类型 | 完整历史单 tag/单分支克隆，**`git rev-parse --is-shallow-repository` = `false`**；1,493,829 commits、96,108跟踪文件，约5.2GB（含 .git 3.5GB） |
| 开发分支 | **`k40s-munch-7.3`** |
| 分支提交 | **`b6645f5840397fcdec5e3f0994bc2fb9ede25609`** `arm64: dts: qcom: add initial Redmi K40S (munch) bring-up DTS` |
| 补丁导出 | `artifacts/patches/0001-arm64-dts-qcom-add-initial-munch-bring-up.patch` |
| 参考源码 | 均在 `D:\GitHub\*-ref`，清单见 `docs/reference-kernels.md` |

说明：Git 工作树在NTFS上因13组大小写冲突文件显示 modified（Git对象/历史完整，见参考清单）；WSL1 ext4 是用于构建的干净大小写敏感副本。首次编译用校验过的官方 `linux-7.3.10.tar.xz`（SHA-256 `42d0e97a7573f377b98f372b69a71c4e7551c9694937917134f076d4961030a1`）在 WSL ext4 解压供快速启动；其源码内容与 `v7.3.10` 相同，munch DTS 与分支提交文件一致。正式源仓库始终是 `D:\GitHub\linux-7.3.10`。

## 2. 编译器与 WSL1 环境

- WSL1：`wsl.exe -d Ubuntu-26.04`（实际发行版标识 Ubuntu 24.04.5 noble，内核接口4.4 WSL1；可用，16逻辑核，约95GB内存），root 用于装包，构建在 `/home/river/k40s` 的 ext4 文件系统。
- 通过 **apt.llvm.org noble llvm-toolchain-noble-23** 安装 **Clang 23.1.8、LLD 23.1.8、LLVM 23.1.8**（包版本 `23.1.8~++20261215074230+8bd1f7f0e771...`）。交叉目标测试 `clang --target=aarch64-linux-gnu` 得到 ELF64 AArch64 object。
- WSL 还安装了内核构建依赖：flex、bison、libssl-dev、libelf-dev、libncurses-dev、dwarves/pahole、device-tree-compiler、lz4、zstd、cpio、kmod、rsync、gcc-aarch64-linux-gnu/binutils（后两者只作交叉binutils/工具，内核用 `LLVM=1`，有效配置确认 `CC_IS_CLANG=y`、`LD_IS_LLD=y`；最终版本字符串明确是 Ubuntu clang/LLD 23.1.8）。
- 安装日志：`artifacts/build/wsl-apt-install.log`、`wsl-llvm23-install.log`。
- 构建脚本：`scripts/build_munch_kernel.sh`（WSL1）。因 MSYS 会重写 `/mnt/d` 参数，Git Bash 调 WSL 时需 `MSYS_NO_PATHCONV=1`。可直接 `wsl.exe -d Ubuntu-26.04 -- bash /mnt/d/GitHub/K40S/scripts/...` 或从 WSL 内执行。

## 3. munch DTS 与 7.3.10 适配

起点为 BareDroid v1.0.2-munch 的树外自定义 `sm8250-xiaomi-munch.dts`（`Rubencsku/BareDroid`，master `b842a4cb...`，GitHub release资产经SHA-256验证），快照 `kernel/dts/sm8250-xiaomi-munch.dts`，已加入主仓库分支。属第三方实验来源，非 upstream；原文件头部标 Copyright (c) 2025 Vitalii Skorkin，GPL-2.0-only OR BSD-2-Clause，并含大量alioth来源固件路径/外设，对munch并非全部正确。

从6.19.6到7.3.10必须处理的两处：

1. **PM8150B标签不存在**：原DTS `&pm8150b_fg`、`&pm8150b_charger` 在7.3.10上游节点/驱动不存在；从 bring-up DTS 暂删这两个消费者并留注释，电池/充电计后续需要正式移植。编译报错 `Label or path pm8150b_fg/pm8150b_charger not found`。
2. **CPU7 OPP 标签冲突**：7.3.10 `sm8250.dtsi` 已用 `cpu7_opp21` 表示3.0912GHz；SD870额外3.1872GHz节点改为 `cpu7_opp22`（Nura也这样做）。原DTC报 duplicate_label。

Makefile增加 `dtb-$(CONFIG_ARCH_QCOM) += sm8250-xiaomi-munch.dtb` 与 `DTC_FLAGS_sm8250-xiaomi-munch := -@`。DTB解编译确认 model `Qualcomm Technologies, Inc. xiaomi munch`、compatible `"xiaomi,munch\0qcom,kona-mtp\0qcom,kona\0qcom,sm8250"`、`qcom,msm-id=<0x164 0x20001>`、`qcom,board-id=<0x32 0>`（即50）。

## 4. 配置与编译结果

- 首版尝试：以 Nura `nura-munch` 实验仓库的7.2 postmarketOS配置为底稿，Clang构建成功产出 `artifacts/build/linux-7.3.10-munch/Image`（SHA-256 `6d001239...`）和DTB，但实机未成功启动，因此**不作为最终bring-up配置**。
- 成功配置：从校验过的 BareDroid `Image-6.19.6-munch` 用内核 `scripts/extract-ikconfig` 提取有效配置（`artifacts/community/baredroid-v1.0.2-munch/reference-6.19.6-effective.config`），在7.3.10 `olddefconfig` 由Clang23刷新；片段 `kernel/configs/k40s-munch.fragment` 设置 localversion `-munch-ubuntu`、关闭DWARF/BTF调试信息、把USB configfs/ACM/RNDIS/ECM内建；`CONFIG_CHARGER_QCOM_SMB5`等在7.3.10被Kconfig自动去除。有效配置 `artifacts/build/linux-7.3.10-munch-refcfg/config`。
- **实机成功产物**：
  - `artifacts/build/linux-7.3.10-munch-refcfg/Image`，43MB类，SHA-256 `3dd90ef66e1c902832b4f791af55d54015600c5be55eb87fd1e64501175b6378`
  - `artifacts/build/linux-7.3.10-munch-refcfg/sm8250-xiaomi-munch.dtb`，SHA-256 `064a6e234e3b23865531e219eae5dc349c561003265e32899b79773791a6b7f4`
  - 版本：`Linux version 7.3.10-munch-ubuntu (river@NUCI9) (Ubuntu clang version 23.1.8 (++20261215074230+8bd1f7f0e771-1~exp1~20261215074251.108), Ubuntu LLD 23.1.8) #1 SMP PREEMPT Mon Dec 21 12:07:09 CST 2026`
- 日志：`artifacts/build/build-7.3.10-clang23.log`（首配置）、`build-refcfg-clang23.log`（成功配置）。多次编译仅因DTS标签/冲突报错，修复后 exit0。

## 5. 实机启动与 slot a

### 纯 RAM `fastboot boot` 结果

- 我们用 mkbootimg v0（kernel+DTB追加）生成的43MB镜像第一次在fresh fastboot会话被ABL接受（`Sending...OKAY`, `Booting OKAY`），但未出现Linux USB gadget，设备回到Fastboot；后续同一fastboot会话再次boot会`Failed to load/authenticate boot image: Load Error`，`fastboot reboot bootloader`后又可接受一次。
- 用BareDroid已发布并SHA校验的6.19.6参考单镜像70MB直接尝试，ABL报`Failed to load/authenticate boot image: Load Error`；gzip压缩成15MB后接受但同样回到Fastboot；v2 header显式DTB则Load Error。因此RAM单镜像路径在本机OS1.0.15固件的ABL上不可用于留下运行中的Linux（手机屏幕上表现为亮屏无内容或Fastboot，能重启回Android）。这是诊断结论，不把失败归因于内核已崩。
- 用户随后**明确授权**写入未激活的 `slot a`：只允许 `boot_a`、`vendor_boot_a`、`dtbo_a`，保持 `slot b`、`userdata`、bootloader、modem/persist等不动。`fastboot fetch`读备份本机ABL不支持（Unable to get max-fetch-size），按用户先前“无需备份”说明继续。**后续已从本机root调试内核只读提取原厂slot b的boot/vendor_boot/dtbo/vbmeta到PC**，见 `docs/firmware-local-extraction.md`；原slot a被覆盖前未单独备份。

### 授权写入记录

- `artifacts/bringup/slot-a-flash.log` 记录每次实际fastboot命令/返回。初始 active `b`；写入前确认 `product:munch`、`unlocked:yes`、`current-slot:b`。
- 多次仅更新 `boot_a`、`vendor_boot_a`（调试initramfs迭代），最终在 `current-slot:b` 时 `fastboot --set-active=a`，重启冷启动自定义内核。
- 最终镜像目录 `artifacts/bringup/slot-a-test/`（Android boot header v3）：
  - `boot_a_linux-7.3.10-munch.img`：44MB，SHA-256 `7523030569d888fe5364ddf990e6719d09d4c1eb863cf01e242a2bb27ce2ee76`
  - `vendor_boot_a_linux-7.3.10-munch.img`：1.2MB，SHA-256 `e89f5ed85da44a2c8d18cd68529a37ec65cee7cd970d81cb2fe8d10abd518374`
  - 打包脚本 `scripts/package_munch_v3_slot_a.sh`；cmdline含 `console=tty0 console=ttyMSM0,115200 earlycon androidboot.hardware=qcom root=/dev/sda34 ... loglevel=7 ignore_loglevel`。
  - `dtbo_a` 按BareDroid经验清空（`fastboot erase dtbo_a`成功）；未动`vbmeta_a`。slot a 原 boot/vendor_boot/dtbo未能备份，原样仅存在slot b。

## 6. 实机启动证据

- **首次枚举**：`12:29`重启后Windows监测到bootloader USB消失，随后出现 `USB\VID_1D6B&PID_0104\MUNCH-MAINLINE-7310`，证明自定义Linux USB gadget运行。相关日志 `usb-monitor-slot-a-firstboot.log`、`fastboot-boot*.log`。
- **串口直接登录**（ACM调试initramfs版本，COM5）：`runtime-identity-com5.txt` 记录 `===K40S-PROOF===`：`Linux munch 7.3.10-munch-ubuntu #1 SMP PREEMPT ... aarch64 GNU/Linux`、Clang/LLD23.1.8构建串、`Qualcomm Technologies, Inc. xiaomi munch`、`uid=0 gid=0`。`runtime-hardware-summary-com5.txt`：CPUs:8、MemTotal:11875800kB、MemAvailable:11686496kB、UDC `a600000.usb`、网络接口usb0等。
- **完整dmesg**：`runtime-dmesg-com5.clean.txt` 772行（从串口抓取后清理控制字符）。确认：
  - `Linux version 7.3.10-munch-ubuntu ... Ubuntu clang version 23.1.8 ... Ubuntu LLD 23.1.8`
  - `smp: Brought up 1 node, 8 CPUs`
  - `ufshcd-qcom 1d84000.ufshc ... scsi host0: ufshcd`
  - `Freeing unused kernel memory: 2112K`、`Run /init as init process`
  - 无 Kernel panic/Oops（dmesg自身日志）。
- **已知告警/未完成**：`[Firmware Bug]: Kernel image misaligned at boot`（bootloader加载布局）、DSI PLL lock failed与clk WARN（显示初始化失败）、`sound` deferred probe（音频）、`qcom-cpufreq-hw: Failed to find icc paths` deferred、FSA4480 not found、Typec deferred、GPU/Zap固件/其他外设未验证。不要把这些误报为工作正常。

## 7. USB ACM + RNDIS（最终持久化并冷启动验证）

### 最终配置（`kernel/initramfs/k40s-debug-init` + `artifacts/bringup/k40s-debug-initramfs.cpio.gz`）

- 引导后挂载devtmpfs/proc/sys/devpts/configfs，创建configfs gadget：
  - `idVendor=0x1d6b`, **`idProduct=0x0106`**, 新序列号 `munch-7310-net-first`，产品 `K40S Linux 7.3.10 RNDIS first + ACM`。
  - composite class **0xEF/0x02/0x01**；功能创建/链接顺序 **rndis.usb0 第一、acm.usb0 第二**（最终枚举为RNDIS MI_00、ACM MI_02）。
  - RNDIS interface OS descriptors：`compatible_id=RNDIS`、`sub_compatible_id=5162001`；gadget `os_desc/use=1`、`b_vendor_code=0xcd`、`qw_sign=MSFT100`，并 `os_desc/c.1 -> configs/c.1`。Windows 用此匹配其自带 `rndiscmp.inf`→`netrndis.inf`。
  - 绑定 `a600000.usb` UDC 后配置 `usb0` 172.16.42.1/24及link-local别名169.254.42.1/16，尝试udhcpd，启动 `telnetd -p23 -l /bin/sh`；等待 `/dev/ttyGS0`，启动 `setsid -c /bin/sh -i` 无认证根调试串口。
  - 注意：Windows实测通过APIPA `169.254.162.43/16`通信；`172.16.42.1`需要Windows侧配置172.16.42.x/24，未依赖DHCP。
- initramfs使用从BareDroid发布包解出的静态ARM64 BusyBox 1.37.0（SHA-256校验的release资产，仅本地调试），加自写init；约1MB gz。只挂虚拟文件、不挂/搜rootfs、不写flash。最终gz SHA-256 `96aafe87f2f52c8e4251639af983d727886b0d1c1bf3902857c34d2f497a5f16`（注意这是最终RNDIS-first打包版本；早先测试的acm-only文件哈希不同）。

### 关键调试点

1. ACM-only 初始以 class EF/02/01 枚举成功Windows `usbser` → `USB 串行设备 (COM5)`，串口登录成功；确认内核与initramfs实际运行。
2. RNDIS初始作为第二接口（ACMfirst）并设置MS OS descriptors后，Windows识别成 `Remote NDIS Compatible Device` 但报 `CM_PROB_NEED_CLASS_CONFIG`→`CM_PROB_FAILED_START`，服务`usbrndis6`停止；重启设备未解决。Linux文档指出Windows RNDIS驱动对非第一接口有已知兼容问题。
3. 从COM6动态reconfig：删除两function/link，**先RNDIS后ACM**，换PID0106/新serial；Windows立即把 `Remote NDIS Compatible Device #2` 状态变为 **OK/CM_PROB_NONE**，网卡 `以太网 4` Up、426Mbps、MAC `34-C9-F0-11-40-D1`、ACM变COM7。把RNDIS-first写入最终initramfs，重打包/flash slot a后冷启动再次自动得到相同状态，说明持久化不是手工临时结果。

### 最终冷启动验证证据（`artifacts/bringup/`）

- Windows PnP：USB Composite `VID_1D6B&PID_0106\MUNCH-7310-NET-FIRST` OK；`Remote NDIS Compatible Device #2` Class Net, Status OK, Problem NONE；`USB 串行设备 (COM7)` Ports OK。Windows自带usbser，未安装第三方驱动。
- `Get-NetAdapter`：`以太网 4` Remote NDIS Compatible Device #2, Status **Up**, ifIndex45, MAC34-C9-F0-11-40-D1, LinkSpeed **426.0 Mbps**；Windows IPv4 `169.254.162.43/16 Preferred`。
- `rndis-persistent-ping-windows.txt`：`ping 169.254.42.1` 3包发送/3接收/0丢失 TTL64 1ms。
- `rndis-persistent-telnet-proof.txt`（原始`rndis-persistent-raw.bin`）：从Windows TCP连 `169.254.42.1:23`，返回 `Linux munch 7.3.10-munch-ubuntu ... Clang23.1.8/LLD23.1.8`、model `xiaomi munch`、`/sys/class/net lo usb0`、gadget functions `acm.usb0 rndis.usb0`、UDC function `g1`。
- 使用方式：原厂Android正常时可 `adb reboot bootloader; fastboot --set-active=a; fastboot reboot` 或关机键组合进入FASTBOOT后仅`fastboot --set-active=a`（不再刷写）。Windows上RNDIS网卡名可能显示`以太网 4`/Remote NDIS Compatible Device #2，IP用`169.254.42.1`；串口最可能COM7但以设备管理器/GetPortNames为准。Telnet/串口均无认证明文，仅可信USB直连。

## 8. 回滚与原厂状态

- 用户确认后执行 `fastboot --set-active=b` + `fastboot reboot`（`slot-a-flash.log`尾部）。等待后ADB在线、`sys.boot_completed=1`、`ro.boot.slot_suffix=_b`、HyperOS `OS1.0.15.0.ULMCNXM`、`ro.boot.flash.locked=0`、`orange`、内核仍原厂 `4.19.157-perf-ge7d64d2c1baa ... Mar 6 2026`。
- Slot b所有分区未写；userdata未写；slot a boot_a/vendor_boot_a为我们的最终debug镜像、dtbo_a为空。原slot a被覆盖前未单独备份（设备不支持fetch；按用户无需备份说明）；之后已从本机root调试内核只读提取未动的原厂slot b `boot_b/vendor_boot_b/dtbo_b/vbmeta_b`到 `artifacts/firmware-local/`，可作为同固件恢复候选，但尚未写回。不要假设slot a仍是原厂内容。
- 再次启动新内核只需把active设a；恢复原厂设b。若以后要装Ubuntu rootfs，需新方案/用户明确确认写入位置；目前未对userdata操作。

## 9. 后续路线

1. 将有效内核配置正式加入分支（`savedefconfig`/提交），固定构建可复现性和从Git提交重建；整理当前 `Nura第一版/失败` 与`refcfg成功` 原因，不把运气当结论。
2. 准备Ubuntu 26.04.1 ARM64 rootfs（ext4独立分区或评估userdata共享，先用户确认），modules匹配7.3.10-munch-ubuntu；让initramfs挂根并switch_root systemd；网络/SSH/包管理验证。
3. 逐项修复显示（DSI PLL/面板L11R/背面等variant）、触控、GPU/Zap固件、WiFi ath11k/QCA6390、音频ADSP/CS35L41、充电电量计、USB roles、Modem SDX55/SLPI/相机等；上游化可审计补丁。
4. 若继续用RNDIS/ACM，保留未认证调试工具仅本地，不作为正式系统安全配置。
