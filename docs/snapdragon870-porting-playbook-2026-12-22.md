# 骁龙 870（SM8250-AC / kona）Linux 移植实战复盘

### 给其它 Redmi / 小米及同平台设备的经验、心得、教训与检查表

日期：2026-12-22  
基准项目：Redmi K40S（`munch`，Snapdragon 870 / SM8250-AC）  
最终实机状态：Linux **7.3.10-munch-ubuntu-lean #101** + Ubuntu 26.04.1 LTS ARM64  
适用范围：SM8250 / SM8250-AC（Snapdragon 870，kona 家族）上的 Linux/Ubuntu 移植；
其它骁龙机型可借用方法，但**电压、时钟、GPIO、固件和充电参数不可跨机型照搬**。

> 本文不是 munch 配置表，而是可迁移的工程复盘。munch 专属的引脚、地址、哈希和逐项证据
> 在专门文档里；本文把“哪些是平台共性、哪些必须逐机验证、为什么以及怎么验证”讲清楚。
> 文中所有实现结果均来自截至 #101 的实机验证；未完成项明确标注，不把调研假设写成事实。

---

## 0. 先给结论：20 条最重要的原则

1. **先建立可观察、可回退的最小系统，再逐个点亮外设。** 不要一开始就同时调显示、音频、
   WiFi、充电、modem；一旦黑屏或重启，变量太多无法归因。
2. **原厂固件和原厂驱动是硬件事实的权威源。** 社交平台、其它机型 DTS、社区项目的参数
   只能当线索；同 SoC 不等于同板级连线。
3. **先确认“具体是哪块设备”。** 同型号可能有不同面板/相机模组；DTBO 可能有几十个 overlay；
   要根据 `model`/`board-id` 找到本机那一个，不是取编号好看的那个。
4. **第一次硬件写入前列出原厂证据。** 电压、电流、GPIO 有效电平、时钟、时序、PDO/VBUS，
   每项都要有本机原厂依据；拿不出依据就不写或保持原厂状态。
5. **安全参数优先做减法，不做加法。** 原厂的最大电流/最高亮度/最高频率是动态策略上限，
   不是在没有完整保护环时可直接写入的工作点。munch 的充电停在 2.2A/4.44V 就是典型。
6. **“rc=0”不是功能验收。** `aplay rc=0` 可能无声，`iw` 能看到设备可能不能传数据，
   systemd `running` 不代表外设工作。必须看寄存器/sysfs/中断/数据面，并尽可能让用户实测
   真实输出（听、看、触摸、连接）。
7. **区分修复、规避、临时 workaround、仅降低日志级别。** 每次汇报都明确写是哪一种。
   “dmesg 没了”不等于 bug 修了；关掉 `loglevel`/`printk` 不是修 bug。
8. **一次只改一个变量，保留配对的完整产物。** boot、vendor_boot、DTB、initramfs、modules、
   rootfs 配置、固件版本必须成套保留；只备份 boot 不备份模块/BTF 会给自己挖坑。
9. **每个实验前保存已知可用的回退镜像。** 写入后核对目标分区和 SHA；失败先查
   `fastboot getvar current-slot`，不要继续盲刷或切 slot b。
10. **A/B 不是“每次都能回原厂”。** 一旦 userdata 被改成 Linux 根，slot b 的 Android 通常
    无法原样启动。必须提前说明这个取舍并得到明确授权。
11. **启动成功后还要让系统“长期活下去”。** Ubuntu 不写 Android A/B successful 位，
    SLPI/FastRPC 崩溃恢复可能把 PCIe/WiFi 带走，`unattended-upgrades` 的 logind 片段能把
    休眠拖 30 秒，initramfs 里打开 `/dev/ttyGS0` 能卡 80 秒——这些都不是“驱动没调好”。
12. **先做基线测量，再做根因实验。** 记录时间线、寄存器/计数、ftrace、用户现象；用
    “冻结在某 probe 前”二分定位，不要连续改 10 个参数后靠猜。
13. **把“数字世界”和“物理世界”分开。** 音频用 monitor vs 麦克风回采区分数字流与功放；
    显示用 DPU/DSI trace vs 用户拍照区分内部提交与面板；USB 用枚举/lsusb/端口速率区分
    驱动绑定与实际输出。
14. **驱动注册/设备树 status=okay 不等于硬件可用。** 需要 `probe` 成功、资源/时钟/电源
    完整、数据流开通、用户可见结果成立，且 suspend/resume 可重复。
15. **不要把“借来的 DTS”当真实硬件。** munch 的当前起点 DTS 借来了别的项目/板子的
    sensor、充电、显示模板；后来发现相机 sensor 命名、音频功放型号、充电泵配置等有多处
    不符。每次启用前都必须和本机 DTBO/vendor 核对。
16. **前期保留调试，后期彻底清理。** 临时日志、冻结死循环、纯色帧、诊断 hook 在定位时
    很有价值，但要在提交/交付前逐项删掉，只保留根因修复。仓库里“最终版”应是干净的。
17. **最终验证必须是冷启动，不是只有 kexec/fastboot boot。** kexec 会改变内存布局、GPU
    状态、FastRPC DMA 环境，可能暴露假问题或掩盖真问题；最终部署要冷启动复验。
18. **让用户做最小、明确、可判定的测试。** 例如“按一次电源键，等 5 秒再按一次，告诉我
    几秒亮屏、是否锁屏正常”，比“试试看”更可复现。不要把自己的残影当用户故障，也不要
    把用户操作造成的现象误判为内核问题。
19. **把结论、证据、假设和待验证事项写下来。** 会话会压缩，人会忘；没有落盘的证据等于
    没有做过。文档和 artifact 命名要带版本、日期、SHA。
20. **源码是公共仓库的一部分，要管理发布卫生。** 不把私有镜像地址、密钥、密码、设备唯一
    校准数据或几十 GB 二进制塞进公开 Git；提交前扫描敏感信息，推送前确认远端和分支。

---

## 1. 项目全景：哪些事情真的难

munch 这条路线最终达成的状态（#101）：

- 持久 Ubuntu 26.04.1 LTS ARM64，systemd `running`、0 failed units；
- 内置 L11R 1080×2400 120Hz DSI、FT3658U 触摸、Adreno 650 / FD650 OpenGL/GLES，
  GNOME/Wayland 可用；Vulkan/Turnip 可用（`vkcube` 验证，`vulkaninfo` 有局部 workaround）；
- WCD9380 + 双 TFA9874 立体声扬声器、主/副麦、PipeWire/UCM；USB-C 数字音频可用；
- QCA6390 WiFi + Bluetooth、USB gadget RNDIS+ACM、USB Host hub/键鼠/UAS/网卡等；
- PM8150B SMB5 主充 + BQ27Z561 电量计，保守 2.2A / 4.44V，未上 67W；
- 真实电源键 s2idle：约 1 秒进入、1–2 秒恢复，锁屏正常；
- 冷启动及真实休眠后 `dmesg --level=err,warn = 0`；
- XBL/ABL 的 2MiB 对齐问题通过 `Image` 前置 0x180000 跳板解决；
- A/B 每次启动自动标记 successful，不再过几次重启就掉到 slot b；
- 精简 initramfs 到 38 项/11.3MB，Image/模块/内核配置大幅精简但保留 USB 外设扩展。

仍然没有完成（调研已写但未实现）：

- 原厂安全 67W 快充（BQ2597x + PPS/QC3+ + 热控闭环）；
- 重力/陀螺仪/光线（需 SLPI Sensor Core + hexagonrpcd + libssc + iio-sensor-proxy）；
- GPS（依赖 SDX55M modem 的 QMI LOC，无独立 GNSS 芯片）；
- 相机（实际模组与旧 DTS 不符；缺传感器驱动与完整 ISP/3A）；
- modem（外置 SDX55M 经 PCIe2+MHI，尚未启用）。

> **经验：** 成功的项目不是“把所有 config 打开”，而是把系统做成**可恢复、可观察、有证据、
> 分层可控**的工程。很多时间花在系统软件/固件/用户态细节而不是驱动 C 代码本身。

---

## 2. 开工顺序与阶段门槛

推荐按以下 gates 走，每个 gate 有明确的“完成定义”，未过不进入下一 gate：

### Gate 0：授权、设备身份、只读资料

- 明确设备代号/型号/硬件版本（如 munch、alioth、pipa、lmi 是不同板级）；
- 确认 bootloader 解锁状态、当前 slot、分区表、可用 fastboot；
- 得到用户对“覆盖 userdata/改用自定义启动分区”的明确授权；
- 提取本机原厂 DTBO、base DTB、vendor/odm、modem/dsp 等只读资料并做 SHA 清单；
- 只读备份：原厂 slot B boot/vendor_boot/dtbo/vbmeta、分区表、persist 数据、关键校准。

### Gate 1：最小 kernel + USB 远程可见

- 主线 stable 内核固定版本，能冷启动/从 fastboot 测试；
- 有 RNDIS+ACM（或至少一种可用远程通道），主机能看到设备并能读 `dmesg`；
- 验证 8 CPU 上线、UFS、内存、USB gadget；不要求桌面；
- 有回退镜像和目标分区校验流程。

### Gate 2：持久根文件系统/系统管理

- 根文件系统可挂载、可写、可重启；有 systemd、SSH、包管理；
- 至少能看日志、读写文件、安装模块；
- 用户登录/远程访问安全（key-only SSH，调试通道清楚标记，不进正式系统）。

### Gate 3：基本人机界面

- 显示（fbcon 或 GNOME）正确、无异常闪/花；触摸和电源键至少硬件输入可用；
- GPU 硬件加速可验证；有用户目视确认。

### Gate 4：网络/外设/音频/电源

- 每项独立工艺：WiFi/BT、USB Host、音频、电量计/充电；
- 每个驱动注册后必须有真实数据面验证；保持保守硬件参数。

### Gate 5：可长期日用

- 真实 s2idle 及多次 wake；重启/冷启动；A/B auto-successful；
- dmesg 清零（按第 6 节方法，不做清环掩盖）；
- 日志、文档、脚本、回退、SHA 配对；
- 删掉所有调试 hook/死循环/测试固件，对外发布前扫描隐私。

### Gate 6：高级硬件（相机、modem、67W、SLPI 传感器）

- 先做只读调研/硬件身份确认/用户态可行性；每一项按独立项目立项；
- 不要和 Gate 3–5 的基础稳定性混在一起 debug。

---

## 3. 资料与硬件的“权威顺序”

### 3.1 证据优先级

1. **本机原厂 DTBO overlay + vendor_boot base DTB**：GPIO、上电时序、通道、地址、稳压器；
2. **本机原厂 driver/module/binary**：真实状态机、寄存器位域、容器数据、用户态接口；
3. **本机 vendor rootfs 文件**（`vendor/etc`、`lib64/hw`、`lib64/camera`、`etc/sensors`）；
4. **本机 persist 的校准/registry**（只读导出，不能改）；
5. **同一 OEM/同一 SoC 公开源码**（小米官方内核等）；
6. **同平台其它设备主线移植**（例如 Sony SM8250 edo）：只作结构参考；
7. **其它机型/网上配置**：只能当启发，不能作为寄存器/引脚/电压依据。

### 3.2 munch 实际踩过的“资料坑”

- **DTBO 有 27 个 overlay，只有 entry 16 是本机 munch**（看 `model` 和
  `qcom,board-id=<50 0>`）；最初有人按 WoA 文档的 entry 21，实际是别的型号
  （thyme），如果当时拿错表会改错引脚/时序。
- **vendor A/B 哈希不同不代表内容不同**：munch vendor_a 只比 vendor_b 多 12KB AVB footer，
  共同前缀逐字节相同；不要为一个无意义的哈希差去猜“A 槽是另一套固件”。
- **原厂 DTBO 同时列出二供器件**（LN8000 vs BQ2597x；多个相机模组、多个 sensor 配置）：
  存在节点 ≠ 本机 populated；要结合原厂 config、vendor 库名、persist registry、只读 chip ID。
- **配置文件出现某个字符串 ≠ 那项硬件就在本机**：相机的通用驱动库里也有 `truly_cmb433`/
  `s5k5e8yx_depth` 等不属于 munch 的名字；munch 专属的是 `munch_*` 库。传感器也类似。
- **不要从主 SoC DTS 的默认值推断 board 值**：例如 SD870 额外 CPU7 OPP 名称冲突、
  PM8150B 的 charger/fuel-gauge 节点在不同标注下不存在/不同；需要按 7.3.10 的 upstream
  DTS 结构适配，而不是照抄旧版标签。
- **vendor image 里的文件是只读参考，不是“可以复制到 rootfs 就能用”的同名驱动**：
  Android HAL/私有调优库和 mainline driver 的接口完全不同（充电、相机尤其明显）。

### 3.3 只读证据归档要有“四件套”

为每个子系统留：

1. **原始二进制 + SHA**（dtbo overlay / vendor image / module / firmware）；
2. **可读的反编译或文本摘录**（DTS/phandle 解析、strings/ELF 符号、源文件行号）；
3. **运行时快照**（sysfs 路径和值、dmesg、ftrace 计数、用户确认）；
4. **结论与置信度**（已证实/高可能/待验证假设）。

证据文件命名建议：`<subsystem>-<what>-<date or kernel>[-pass/fail].txt`，并在文档中引用
具体路径和版本。munch 的 `artifacts/enhancement-round/` 下大量日志正是因此有价值。

---

## 4. 构建、内核与 DTS 的工程经验

### 4.1 源码、编译环境与正确的“同源”

- 源码放在 **区分大小写的 Linux 文件系统**（WSL ext4）构建，避免 NTFS 大小写冲突；
  Windows 上的 canonical Git 对象可以保留完整历史，但不要直接在 NTFS 树做构建/大改。
- 选择 upstream stable 固定 tag；使用官方 Clang/LLD（本项目 23.1.8，`LLVM=1`）以匹配
  kernel 要求；验证 `CC_IS_CLANG`/`LD_IS_LLD` 与最终内核版本字符串。
- 从 Git Bash 调 WSL 时要防 MSYS 改写 `/mnt/d/...` 参数；脚本/路径使用明确分隔。
  跨 Windows/WSL 操作 Git 时务必确认 `git rev-parse --show-toplevel`，避免 cwd/PWD 或
  大小写让 Git 操作了错误的仓库/工作树；不要在两边同时改同一份 canonical 源码。
- **WSL/Windows 源码同步必须同步“全部受影响文件”**，包括 Makefile/Kconfig/头文件/
  DTS/新文件；只复制 `.c` 忘了头文件会出现一半旧一半新。同步后核对 Git diff 再 build。

### 4.2 DTS 演进：最小差异，明确标签

- 先让 DTS 能在目标 kernel `dtc` 编译通过，再上机；不要同时大改半棵设备树。
- 7.3.10 对 munch 的实际适配点：
  - 旧 DTS 引用的 `&pm8150b_fg`、`&pm8150b_charger` 在当时节点不存在，先删受影响的
    消费者并注明原因，不要臆造节点；
  - `cpu7_opp21` 在 7.3.10 已被 upstream 占用，SD870 额外 OPP 改 `cpu7_opp22`，
    否则 DTC 报 duplicate label。
- **每次打开一个新的 `status="okay"` 节点都要有依据和回退**。munch #94 之后曾因
  `camcc`/`camss`/`cci` 打开但 sensor 不匹配而出现 CCI 超时和 sync_state pending 警告；
  最终有意 disabled 才得到干净日志。
- **不要“禁用所有东西”换干净 dmesg**：lean 优化保留 PAS/VA macro、显示、音频、WiFi/BT、
  USB 外设等关键路径；禁用只应针对真正不用且会造成 probe/时钟副作用的驱动。

### 4.3 配置与模块：munch 的硬经验

- **初始化顺序是硬件的一部分**：
  - `CONFIG_QCOM_Q6V5_PAS=y`（PAS 必须内建）用于 ADSP；尝试把 PAS 改模块以减小
    initramfs 时，q6afe/VA macro 的 probe 竞争导致音频 `AFE set params failed -22`；
  - `SND_SOC_LPASS_VA_MACRO` 必须保留（fsgen 时钟提供者），否则音频/时钟链断；
  - `CONFIG_QCOM_FASTRPC` 在不需要时关闭可避免 probe/uevent 风暴；启用 SLPI 传感器时
    会需要它，重新开启时要验证内存/DMA 范围；
  - camera 未 bring-up 时不要让 CAMCC/CCI/CAMSS 半探测，避免超时警告。
- **功能未完成前不要过度 lean**：先以能工作为准积累配置，等全部功能稳定后再按类别剪枝。
  精简时保留：USB Host/gadget 类、USB 网卡/存储/音频/DisplayLink、USB 串口、UVC、USB CAN、
  主流 HID；ext4/vfat 内建，exFAT/NTFS/Btrfs/F2FS 等模块化。
- **删除的模块和保留的外设一样重要**：munch #101 把 `=y` 2147→1806、`.ko` 513→315、
  Image 54.1→42.2MB；同时确保 `uvcvideo`、`ch341`、`pl2303`、CAN 适配器、USB 网卡等
  热插拔模块仍然存在且安装完整。
- **BTF 与模块必须成对**：启用 `DEBUG_INFO_BTF` 后 systemd BPF LSM 失败真正修复；
  只换内核不换模块的 BTF 版本会 `failed to validate module [snd_soc_tfa9873] BTF: -22`。
  测试时临时 strip BTF 只能作为试验手段，最终安装匹配的完整模块；
  `/sys/kernel/btf/vmlinux`、`systemctl status systemd` 里的 BPF 加载结果要核对。
- **不要用“缺模块的 rootfs”证明驱动不存在**：本项目多次发现 `CONFIG_*=m` 但模块没安装，
  导致 SPI4 没有 touch、Audio/BT 无声卡/无 HCI；部署后要 `lsmod`/`modinfo`/模块树匹配。
- **Kconfig 名字会骗人**：`CONFIG_CHARGER_QCOM_SMB2=y` 同时编出了 SMB5 路径；
  `CONFIG_QCOM_Q6V5_PAS` 是内置 DSP 通路，不等于外置 SDX55M 的 MHI modem。

### 4.4 内核镜像、boot header、对齐与启动

- Android boot header v3 的 boot/vendor_boot 是分开打包的：内核 Image、DTB、initramfs
  要确认实际进了哪个分区；修改 DTB 只重打包 vendor_boot，修改 Image/initramfs 时注意
  boot vs vendor_boot 的内容分布。
- **`fastboot boot` 的可用性因 ABL 版本而异**：munch 上第一次 fresh fastboot 会话可能接受，
  后续同会话可能 `Load Error`，且受 slot 的 vendor_boot 影响。把它当诊断手段，不当最终
  部署方式；最终用 `fastboot flash boot_a/vendor_boot_a` + 冷启动。
- **物理 kernel 对齐问题**：ABL 把 blob 放在 `0xa0080000`，而 arm64 Image 假设
  `_text` 在 2MiB 对齐；直接包 Image 会 `[Firmware Bug]: Kernel image misaligned at boot`。
  解决办法是在 Image 前加 `0x180000` 的跳板/头（`branch` 到真实入口），使实际 `_text`
  位于 `0xa0200000`。验证应读 `/proc/iomem` 的 `Kernel code`，不是改日志级别。
  不同设备的 ABL 加载基址可能不同；先在 fastboot 用一次非破坏性 boot 验证，
  **不要对其他机型套用相同 0x180000 常量**。
- 关于 kexec：
  - 可作为快速试内核手段，减少刷 boot_a；但可能有 **FastRPC DMA/reserved-memory**、
    GPU/GMU stale state、WiFi/PCIe 等与冷启动不同的失败模式；
  - kexec 后 `/tmp` 是新的 tmpfs，之前拷贝的 initramfs/测试音频会“消失”；
  - 本项目 kexec 曾导致设备进入 fastboot/slot 回退；重大改动最终必须冷启动验证。
- **A/B retry 细节见第 7 节**：boot_a 写成功且 SHA 一致，不代表 ABL 会一直选 slot a。

### 4.5 调试与清理

- 临时 `pr_info`/`pr_err`、debugfs、ftrace 计数要带唯一前缀，并在最终 diff 清理；
- munch 显示调蓝块时用了几十个版本（#74–#81）；保留的是 4 个根因修复文件，其余冻结代码、
  纯色帧、PPDONE hook 全删。这些历史镜像/日志保留在 artifact，但不进稳定源码；
- **源码、模块、DTB、initramfs、rootfs 在每次测试后可能版本不一致**：`uname` 的版本串
  只是第一层，仍需 `sha256sum` 或 `modinfo vermagic/BTF` 核对；munch 曾因模块未换导致
  “声卡消失”被误判为内核失败。

---

## 5. 系统层与用户态：那些“不像驱动”的根因

### 5.1 远程访问与 initramfs

- 用 **RNDIS-first + ACM 第二**的 configfs gadget：Windows 的 RNDIS 驱动对非第一接口
  兼容性差（munch 上 ACM-first 时 RNDIS 报 `CM_PROB_NEED_CLASS_CONFIG`）。提供 MS OS
  descriptors，先 link `rndis.usb0` 再 `acm.usb0`，换 PID/序列号确保主机重新枚举。
- **initramfs 打开 `/dev/ttyGS0` 会阻塞**：无 USB host 时，前台 `echo`/`setsid` 会把
  init 卡死；实测裸启动 kernel 86.5s，修好 1.4s。所有可能等主机的操作放后台/加超时，
  主流程先挂 rootfs、switch_root。
- 最小 initramfs 原则：静态 BusyBox + 必要固件/模块 + 一个会失败诊断的 init；
  不要塞 telnetd、udhcpd、调试 shell、IP 配置、/lib 自愈、所有固件。网络 IP 交给
  rootfs 的 systemd-networkd（配置 `/etc/systemd/network/10-usb0.network`）。
- **ADSP 固件与 PAS 内建**：如果 initramfs 依赖 DSP 固件，只放它真正需要的固件
  （munch 最终为 22 个 ADSP 文件），不要把 CDSP/SLPI/Venus 全塞进去；
  `slpi.mbn`/`venus.mbn` 等可由 udev 从 rootfs 加载（如果驱动是模块且 root 可挂载）。
- **固件 tar 不要直接 `tar -C /` 解开**：如果归档包含顶层 `lib/...`，会在系统实际用
  `/lib -> usr/lib` 的合并根上把 `/lib` 符号链接替换成目录，导致动态加载器找不到、
  系统无法起新进程。本项目曾踩过此坑并从 initramfs 做精确自愈；以后安装任何归档前
  `tar tf` 确认顶层路径，只用 `usr/lib/...` 的 prepared 归档或 `--no-overwrite-dir`；
  发布前检查 `findmnt`、`ls -ld /lib`、`ldd /bin/bash`。

### 5.2 持久 Ubuntu 与登录

- 云镜像 rootfs 的 systemd 默认单元/服务不一定适合手机：`systemd-networkd-wait-online`
  在没有载波的 usb0 上会失败，应禁用/调整；`snapd`、cloud-init、lvm、ModemManager 等
  按需禁用，保证 `systemctl is-system-running=running`、0 failed。
- 首次 SSH 登录慢不一定是 sshd：systemd user@0 首次启动大量用户 socket 会耗 2–3 秒。
  `loginctl enable-linger root` 可让 user manager 提前并行启动，实测首连 4.6s→0.6s。
- SSH 安全：调试密码/root+tty 只限可信 USB；稳定后写入专用 key、禁用 password 和
  keyboard-interactive，保留 tty 仅在本地；不要把私钥/密码写进文档或公开 git。
- 中文桌面配方（可复用）：安装 `fonts-noto-cjk`、`language-pack-zh-hans` 等；设
  `LANG=zh_CN.UTF-8`；写 `~/.config/user-dirs.locale=zh_CN` 但不要重新运行
  `xdg-user-dirs-update` 生成中文目录；GNOME Terminal 字体指定 `Ubuntu Sans Mono 12`
  并确保 `fonts-ubuntu` 已安装（Ubuntu 云镜像可能缺 monospace，回退比例字体）。

### 5.3 电源键与休眠（本项目最有价值的系统级案例之一）

**错误路线**：写一个监听 KEY_POWER 的脚本，只切换
`/sys/class/backlight/.../bl_power` 的 0/1。它看起来黑屏/亮屏，但 SoC 从未 suspend，
耗电和“秒开”判断都是假象，还可能与 GNOME 的 backlight 写值冲突；最终要删掉这种
“假休眠”方案。

**正确路线**：

- logind：`/etc/systemd/logind.conf.d/zz-munch-powerkey.conf` 设
  `HandlePowerKey=suspend`、`HandleSuspendKey=suspend`、`HandleHibernateKey=hibernate`、
  `HandlePowerKeyLongPress=poweroff`；
- GNOME munch 用户 `org.gnome.settings-daemon.plugins.power power-button-action='suspend'`；
- 停用旧 powerkey-toggle 服务和脚本；确认 `/sys/power/state` 有 freeze/mem，
  `/sys/power/mem_sleep` 选 `s2idle`；用 `rtcwake -m mem -s` 测内核本身。

**踩到的发行版坑**：

- Ubuntu 的 `/usr/lib/systemd/logind.conf.d/unattended-upgrades-logind-maxdelay.conf`
  把 `InhibitDelayMaxSec` 设成 **30 秒**。按电源键后 GNOME 立即黑屏，内核却要等 30 秒
  才 suspend，用户以为死机而连按多次；日志显示按键 62 次、logind 等 GNOME 延迟锁。
- drop-in 文件**按完整文件名排序，不按 /etc 优先于 /usr**：最初 `/etc/.../90-munch...`
  排在 `/usr/.../unattended-upgrades...` 前面，被后者覆盖。改成 **`zz-...`** 才生效；
  同时排查过错误 key 名 `InhibitorDelayMaxSec`（正确是 `InhibitDelayMaxSec`）。
- `systemctl reload systemd-logind` 不一定让 Manager 的常量值刷新；改 drop-in 后要重启
  （或确认 `busctl ... InhibitDelayMaxUSec` 读回新值）。
- 把值从 2s 调到 **1s**，用户实测从 3–5s 降到“明显更快且正常”；日志确认按下→suspend
  entry 约 1s、唤醒→面板恢复约 1–2s。不要把 0s 当默认，过快可能在 GNOME 完成锁屏前
  suspend；保留可靠锁屏宽限。
- 测试时区分：内核真实 suspend/resume（`PM: suspend entry (s2idle)`、
  `suspend_stats.success/fail`）、面板恢复时序、用户按键行为。不要只看“屏幕黑了”。
- 睡了多次后 dmesg 可能重新出现 QRTR resume 日志；`net/qrtr/ns.c` 本地服务广播在
  恢复瞬间失败是瞬态非致命路径，应降为 debug 并让控制路径继续；属于合理修复而不是
  屏蔽日志。QCA/BT 初始化偶发 `q6afe DEVOTE basic response`、Bluetooth H4
  `Frame reassembly failed -84` 也是如此：确认协议语义后给正常/可恢复事件合适的级别。

### 5.4 桌面/通知的小坑

- GNOME 设置测试左右声道无声不一定是 ALSA/TFA：看 journal 发现
  `gnome-control-center: Failed to play sound: No such driver`，缺的是
  `libcanberra-pulse`；`canberra-gtk-play` + 麦克风回采可验证。
- 系统按 `fontconfig` 找 `Ubuntu Sans Mono`，云镜像缺 `fonts-ubuntu` 时会静默回退到比例
  字体 DejaVu Sans；先 `fc-match`，再装字体，不要只改终端字号。
- GNOME Dock 的“内部 UFS 分区图标”可用 `dash-to-dock show-mounts=false` 隐藏；
  想要更细粒度可用 udev `ENV{UDISKS_IGNORE}="1"`，但要限制 `ID_PATH` 为内部 UFS，
  避免隐藏用户 USB 存储。
- `vulkaninfo --summary` 的 `VK_KHR_display` OOM 不代表 Turnip 不可用：先
  `vkcube --wsi wayland`/`xcb` 验证驱动；可局部 bypass 该扩展，但不要改 GPU 固件来修
  一个信息工具 bug。

---

## 6. 清理 dmesg 的正确方式

### 6.1 先分类，再决定改什么

- **真 bug/根因**：修资源顺序、驱动状态机、DTS 配置、固件内容；
- **正常协议响应被当错误**：例如 q6afe 的 DEVOTE basic response、QRTR 恢复时本地播发、
  蓝牙 ROM 启动时 UART 瞬态失步、WCD idle 码；确认语义后降为 debug；
- **可选资源缺省**：PCIe/GPU 的 dummy regulator，能改 optional 就改 optional；
- **固件包缺文件**：安装正确 `wireless-regdb`/GPU SQE/board ELF 等，不要改驱动忽略；
- **启动加载器/固件非内核可控**：如 arm64 misaligned 通过跳板真正对齐；不能靠删警告。

### 6.2 典型的“假清理”

- `loglevel=0`、改 `printk` console 等级、只清 `dmesg -c`、把所有 `pr_err` 改 `pr_debug`
  而不理解触发条件——是不被接受的；
- 只关注 `dmesg --level=err` 不够：真修复要清 err 和 warn，同时功能、休眠、重连正常；
- 如果删驱动/禁用节点消除警告，要确认该硬件不是用户要的功能缺口；#101 的 camera
  disabled 是为了稳定迭代，不是相机完成。

### 6.3 munch 的清零构成（49–50 → 0）

| 警告/错误来源 | 根因/处理 | 类型 |
|---|---|---|
| `Kernel image misaligned at boot` | Image 前加 0x180000 跳板，实际 `_text` 到 a0200000 | 真修复 |
| `ITS: No ITS available` | cmdline `irqchip.gicv3_nolpi=1` | 平台配置 |
| 缺 `regulatory.db` | 安装 wireless-regdb | 用户态资产 |
| PCIe/GPU/DSI/UFS dummy regulator | optional regulator 或明确可选；不伪造供电 | 驱动/DTS |
| DSI PLL lock failed + clk warnings | `clk.c` orphan reparent 不启用未 prepare 的 parent PLL；dispcc 早期直接拉低 reset | 真修复 |
| GPU `no GPU device` in display-only KMS | 显示-only 实例按设计无 GPU，降 dev_dbg | 日志级别 |
| FastRPC DMA range / 刷屏 | 最终禁用 FastRPC；启用 SLPI 时需重新设计 DMA/资源顺序 | 架构取舍 |
| PMIC Type-C tx_sig / SWR mismatch / bq27xxx DM / HCI WAKE_ACK / q6adm Found Matching Copp / soc-pcm no backend DAIs 等 | 逐一确认是正常/瞬态后改 dev_dbg 或对应级别；真正错误保持 err | 日志级别+语义 |
| WCD938X idle ramp errors | 空插座 idle 码条件改 dbg，其它仍 err | 条件降级 |
| CCI timeout/sync_state | 关闭未 bring-up 的 camera/CCI，不半探测 | 配置/DTS |
| q6afe DEVOTE basic response / BT H4 -84 | 把正常协议应答/可恢复瞬态按 debug；真正错误保留 error | 驱动语义 |

### 6.4 记录方法

- 每次冷启动保存完整 `dmesg --level=err,warn` 与 `journalctl -b -k`；
- suspend 后再保存一次（resume 专属错误只在此时出现）；
- 不伪报 0：dmesg 有 0 是 `dmesg --level=err,warn | wc -l` 实测；保留原始日志并写版本；
- 行为验证（WiFi 重连、音频、显示、休眠计数）与日志清零同时满足才算修复。

---

## 7. A/B、qbootctl 与“别被启动器坑死”

### 7.1 现象与根因

munch 一个特别重要、且极易被误判为“新内核坏了”的坑：

- Ubuntu/Linux 不调用 Android `mark_boot_successful`；
- Qualcomm ABL 的 `slot-retry-count:a` 约每次正常启动减 1（初始 7）；
- 用 `fastboot --set-active=a` 会清 `slot-successful:a` 并把 retry 重置为 7；
- 耗尽后 ABL 把 a 标 `unbootable`、切到 slot b；slot b 是 Android 内核而 userdata
  是 ext4 Linux，无法启动 → 表现为官方 bootloader 菜单/黑屏；
- 这不是内核崩溃，也不是硬件故障。

### 7.2 正确解决方法（Qualcomm A/B）

- 安装 `qbootctl`（Ubuntu 26.04 有 `0.2.2-1build1`）作为 A/B 成功标记工具；
- 新增自定义 oneshot systemd 服务：每次启动运行 `/usr/bin/qbootctl -m a`，带重试
  （适配 udev 链接尚未就绪）；
- **避免发行版自带 `qbootctl.service` 的竞态**：它可能在 `/dev/block/by-name` 尚未出现
  时抢跑、失败导致 systemd degraded；本项目将其 `mask`，由自己的服务在 late boot
  带重试执行；具体服务是否与其他发行版不同需实机验证；
- 验证方式：
  1. `fastboot getvar slot-successful:a` 应 yes；`slot-retry-count:a` 不再无限递减；
  2. 可通过 `fastboot --set-active=a` 重置后的冷启动验证服务真的运行并标记；
  3. 不存在 `slot-unbootable:a:yes`；
  4. `androidboot.slot_suffix=_a` cmdline 可让 qbootctl 不再警告缺属性。
- 如确认丢失：FASTBOOT 下 `fastboot --set-active=a && fastboot reboot` 以不擦数据
  恢复（会清 successful/重算 retry，启动后服务再标记）。**不要盲刷 slot b。**
- `qbootctl` 修改的是 GPT 分区属性，不是 `misc`/`devinfo`/`uefivarstore`；
  我们实测这些分区跨重启动哈希不变，别在错误位置找“成功位”。

### 7.3 通用教训

- A/B 设备每次大面积测试前检查 `fastboot getvar` 的 slot/successful/unbootable/retry；
  尤其是反复用 `fastboot boot`/写 boot_a 的设备。
- 不要把 slot b 原厂状态当永久保险，因为 userdata 一旦被 Linux 覆盖，slot b Android
  可能也无法启动。做决定前让用户知道这个不可逆性。
- 不同 OEM 的 ABL/成功标记机制可能不同（Google、Qualcomm、联发科等），这里只提供
  Qualcomm A/B 的一个实机验证方法；**不要假定每台 SD870 都完全一样**。

---

## 8. 显示/触摸/GPU：实战经验

### 8.1 面板硬件参数

- 确认实际面板型号及其原厂 timing/on-off 序列；不能从其它同 SoC 面板 copy。
- 把原厂 on-command 按 MIPI 7-byte header 拆分，逐条对 type/channel/ack/delay/len/payload；
  munch 的 L11R init/120Hz 最终逐条一致。
- **检查实际 regulator 输出，不只看 DTS min/max**：DTS min1800000/max1880000 并不代表
  已设 1880mV；RPMH regulator 的 init 值仍沿用 bootloader/硬件，DTS 范围本身不改
  output。munch 的 L14A 实际 1800mV，而原厂要求 1880mV；只将 min 改为原厂 1880
  才真正 output 1880。共享电源不要乱抬上限；先读
  `/sys/kernel/debug/regulator/regulator_summary`。
- 控制变量：vddio 修正后仍闪，说明“欠压”是真实问题但不是唯一根因；不要发现一个
  异常就宣布解释了一切。

### 8.2 逐帧亮度交替（command-mode 面板）

- 现象：画面只要动就亮暗跳，静止不闪；最大亮度也闪；不同内容也会。
- 证据链：
  - ftrace：`msm_atomic_commit_tail` 增加、`l11r_backlight_update`=0，排除软件重复写背光；
  - TE 正常、DPU 两次 commit 状态/带宽相同，排除单 CTL/pingpong 交替；
  - 相同灰帧重复写 fb0 仍闪 → 每次 commit 触发；
  - 原厂 L11R 有 60/90/120 timing；主线60Hz DSI bitclk~507MHz，原厂声明 1.1GHz；
    改用原厂 120Hz timing/序列后用户确认不闪。
- **教训**：120Hz 是有效方案但属于“换原厂 timing 的规避/临时方案”，未解释 60Hz 下
  面板内部为什么逐帧亮度变；不要把它写成根因彻底修复。60/90Hz 需按原厂 timing/PHY
  继续研究，不能盲增 DSC bpp/continuous clock（均实测黑屏/花屏）。
- 另一个独立闪：fbcon 光标约 200ms 闪动触发 command-mode commit，每提交整屏亮度跳。
  用 `cursor_blink=0` 和内核默认 `fbcon_cursor_blink=false` 可消除 console 阶段闪烁；
  这又是软件规避（不发周期性 commit），不是底层 commit 亮度瞬变修好。

### 8.3 开机早期蓝块（最好的“冻结二分”案例）

现象：开机第一行 Linux 文字前随机蓝块/蓝条，有时大半屏。

定位链：

1. 在 `start_kernel()` 第一行死循环：屏幕保持正常 Redmi Logo → 排除 bootloader/logo 加载；
2. 冻在 `dsi_phy_driver_probe` 入口：上半屏蓝紫条纹、下半屏正常 Logo →
   已发生某个破坏，且在 DSI PHY probe 之前；
3. 冻在 `msm_drm_register` 入口：蓝屏已闪过；说明在 MSM DRM 平台驱动前发生；
4. 冻在 `disp_cc_sm8250_probe` 开头尝试 gpiod 复位：返回 `-517 EPROBE_DEFER`（TLMM
   尚未 probe）且蓝块仍出现 → 需要更早的寄存器级复位；
5. 在 `disp_cc_sm8250_probe()` 最前、任何 PLL/时钟寄存器写入前，通过 TLMM north tile
   GPIO12 输出寄存器物理拉低 active-low reset；日志 `0x00000003→0x00000000`；
  用户确认蓝块完全消失，冷启动多次复核。

**通用方法**：

- 在怀疑边界的不同 probe 入口加**只读的早期冻结**（死循环）并用用户拍照/屏幕反馈定位
  发生顺序；每次只挪一个冻结点。它比在几十个驱动加日志更快找到“哪一段代码改坏了
  仍在显示的 bootloader 画面”。
- 冻结法必须有回退/物理重启；不要将冻结代码留在最终版；
- 根因往往不是“复位序列不够”，而是**早期另一个驱动改了共享时钟/电源，而负责复位
  的驱动还没 probe**。`gpiod` 有依赖顺序，但直接写硬件寄存器也意味着你承担了该顺序的
  安全责任：先逐项对照 pinmux、寄存器偏移、active level，只改复位一位。

### 8.4 显示的其他真实修复

- `clk.c` orphan reparent：未 prepare 的 orphan 被临时开关 parent PLL 导致锁失败/警告；
  只在 `prepare_count==0` 时避免临时 enable/disable parent，属于正规 clock 框架修复。
- `msm_fbdev.c`：不要默认复用没有交接协议的 bootloader stolen framebuffer；新分配
  GEM 并清零可减少旧像素残留，但单独这项不能解决蓝块（本项目试过，仍蓝）。
- 120Hz panel 默认 timing + on 后 MIPI PPS（原厂 `mdss_dsi_panel_on`）是最终保留的
  面板修复之一。

### 8.5 触摸与 GPU

- munch 原厂触控是 **FocalTech FT3658U on SPI4（Geni SPI）**，不是主线的通用 I2C
  `edt-ft5x06`；照抄型号/总线会一直 probe 失败。需要查原厂 pinctrl/驱动、只读当前
  固件/不刷写固件、正确 IRQ/reset GPIO/供电，并确保 `CONFIG_SPI_QCOM_GENI=y` 内建
  （设为 `=m` 但 rootfs 没装模块时 SPI 设备不会出现）。
- GPU：
  - Adreno 650 `a650_sqe.fw` 有 minimum version 校验；stock 低版本会被主线拒绝，
    用 Ubuntu `linux-firmware-qualcomm-graphics` 中够新的 SQE；GMU 可用 stock。
  - ZAP 固件不要自己把 split `.mdt/b*.mnb` 简单拼接冒充：本项目拼接 15396B 与通用
    zap 均被 PAS `-22` 拒绝，最终用原厂签名 ELF 13964B 原封不动才成功。**不是所有
    split firmware 都按同一方式可用，必须看签名/格式/内核解析器。**
  - OpenGL/EGL `FD650`、GNOME mutter 真实使用 GPU、devfreq 305↔670MHz 是有效证据；
    `vulkaninfo` 的工具 bug 不等于驱动缺失，`vkcube` 多平台成功更有分量。

---

## 9. USB、WiFi/蓝牙、音频、充电的实战经验

### 9.1 USB gadget/Host

- 主机能枚举 RNDIS 的关键：RNDIS 必须第一 function（Windows NDIS 驱动兼容性）、
  正确 MS OS descriptor、接口顺序；不要只靠改设备名/PID 猜。
- USB host 的“已注册驱动”不等于“能带外设”：munch 插总线供电 Hub 带键鼠失败，
  接外接供电 Hub 后键盘/鼠标正常；ASIX AX88179A 被 cdc_ncm 绑定（不是 ax88179_178a），
  实际 DHCP/路由/SSH 才证明网络可用；要检查设备速度/枚举路径，别只看 `lsusb`。
- 外设方向/命名陷阱：
  - `534d:2109 MACROSILICON USB Video` 是 HDMI→USB 采集输入卡，不是手机输出画面的
    DisplayLink；只绑定 HID/无 UVC 节点符合它的功能，不能据此判断 UDL 失败；
  - Fresco Logic Billboard 只是 Type-C altmode 提示，不代表 HDMI 有输出；
  - UAS 硬盘只跑 480Mbps 要检查 Hub/适配器是否 USB3。
- 原厂 overlay 把 munch DWC3 限制 `high-speed` 且 QMP/DP PHY disabled；即使 SoC
  通用 DTS 有 super-speed/DP combo，也不代表本机线路/retimer 被装配。强行按用户授权
  试 QMP/DP 曾导致黑屏/失联，最终回滚；**在没有原厂支持证据时不把 USB3/DP 当必须功能**。
- 供电限流改变必须按原厂硬件表：本项目最终谨慎把 VBUS 上限设到原厂支持过的 3A，
  但之前从 500mA 提高驱动/探测时出现过头、谨慎回退；每次写后要重新做 USB/充电/热/
  suspend 回归。

### 9.2 WiFi / 蓝牙（QCA6390 及 ath11k）

- 原厂 firmware 的布局不是 mainline 目录布局：`amss20.bin`→`amss.bin`、
  `bd_l11r.elf`→`board.bin` 等；**board 文件是完整 ELF，不能只取 `.data`**（否则
  ath11k 报 CAL/board load 失败）；选正确面板/板型对应的 board 文件。
- 原厂 NVM 可能是占位 MAC（全 0/00:00:00:00:5A:AD），如果 userdata 被清/没保留
  persist MAC，需要在 DTS 设本地管理 MAC（注意 DTS 字节序为 little-endian，Ethernet
  属性为大端；eth 的 local-mac-address 与 Bluetooth local-bd-address 不能照抄别的格式）。
- WiFi 要验证到：wpa_supplicant/NetworkManager 连接、IP、DHCP/路由、ping/SSH 数据面；
  手机的 USB gadget 和 WiFi 可并存，usb0 保持 networkd 管理，wlan 由 NM 管理。
- 蓝牙需安装正确固件 + 模块 + power sequencing；验证 `hci0 UP RUNNING`、实际 scan。
- 不要忽略 `regulatory.db` 缺失/regulatory 降级：安装 wireless-regdb 是正确修复，不是
  把打印等级改掉。

### 9.3 音频（详见 `docs/audio-lessons-learned-2026-12-22.md`）

munch 的音频是“分层对齐”的教科书案例。可迁移经验：

- 不要看见通用 base DTS 的 WSA881x 就以为本机也是：munch 原厂 WSA macro disabled，
  实际是 i2c3 两颗 **TFA9874**（0x34 顶部 RCV、0x35 底部 SPK），走 TERT_MI2S_RX。
- 原厂 TERT_MI2S_RX 使用 **SD1/GPIO137**，不是 SD0/GPIO134；只 mux 了 SD0 会
  `aplay rc=0` 但无声。DAI link 注册成功 ≠ 数据线正确。
- TFA 的 `tfa98xx.cnt` 是板级校准容器，不能简化成“通用 TFA9873 寄存器表”；munch
  两片 TFA9874 没有真正 DSP patch，不要假设 speaker protection；TFA9874 没有
  TFA9894 的 CFE/AMPC 位，不要乱清别的型号的位。
- `spk-sw` 在 stereo/handset 的有效电平可能相反：munch stereo 下 GPIO127 应低，
  只有 handset 拉高；不要看见 enable 就拉高。
- 起始爆音通常是 **AMPE 使能时机** 问题：先按原厂状态机运行到 PWDN=0/CLKS 就绪，
  真正 unmute 再置 AMPE；不要在 DAPM `power_on` 就 AMPE。
- DPCM FE/BE 可以有不同格式：munch 原厂是 **FE 96k/S16_LE + AFE/TFA BE 96k/S32_LE**
  （BCLK 6.144MHz）。把 FE 也设 S32 会让 ASM/q6asm open 失败；`snd_mask_set_format` 是
  OR bit，不是 restriction，须 `snd_mask_none` 再设；`q6routing` 要认识 S32_LE 的
  bits_per_sample。
- PipeWire 可能协商到 S24_32 导致坏数据；在内核 FE 约束格式/速率比在 WirePlumber
  规则里强扭更可靠。
- UCM：双麦 AMIC1/AMIC5 的 DEC/ADC 路由不是“打开了就有”；子麦单声道需要先建立
  另一路 DEC/ADC 使能但不要混入 AIF1；不要在 UCM 加 `CaptureMixerElem "ADC1"`，
  WirePlumber 会把增益推大；`wpctl` id 不固定，用名字/default。
- 验证：`pw-play` rc0 不足；用 **sink monitor（数字流） vs 主/副麦回采（声学）**，
  分析 440Hz/RMS/6–10k 能量；左右声道单独播定位具体 RCV/SPK；用户实听确认起始爆音/音质。

### 9.4 电池与充电

- 先读原厂实际 populated 充电链，不要只激活 SMB5：munch 原厂启用了 SMB5 +
  BQ27Z561 + BQ2597x master/slave，SMB1390/LN8000 仅备选/未编；但最终实际哪个
  在位仍需只读 I2C chip ID 验证。
- 原厂 12.4A 是上限曲线（配合 PPS/QC3+、BQ泵、JEITA/FFC/温控），不是安全常量。
  mainline 只接上 SMB5 时，把 `constant_charge_current_max` 设为原厂冷档 2.2A、
  float 4.44V 是安全默认；不要为了“快充”只提高 FCC/ICL。
- BQ27Z561 主线 `bq27xxx` 原生可绑（`ti,bq27z561`），但要核对
  SOC/容量/功率语义和原厂 profile；`data memory update not supported` 是无害的可选
  DM 日志，不是充电失败，可降级 dev_dbg。
- 若做快充项目，必须分阶段：只读 telemetry → SMB5 基本一致性 → BQ2597x chip id/
  protection → 低功率 pump → PD/PPS policy → 温控/降档 → 高功率验收；每步要能
  fault 关断和回到 #101 的保守配置。

---

## 10. 对 SD870 其它项目尤其有用的平台共性

以下按“平台通常有但必须逐机核对”归纳；munch 只是实例。

| 领域 | SD870/kona 常见组成 | 建议的第一个只读检查 | munch 的教训 |
|---|---|---|---|
| 启动 | XBL/ABL、A/B、UFS LUN、boot header v3、fastboot | `getvar current-slot`/successful/retry；原厂 dtbo/overlay 全量；slot B 备份 | A/B retry 耗尽切 b；`fastboot boot` 一次会话不可靠；0x180000 对齐需按 ABL 验证 |
| 时钟/互连 | GCC/GPUCC/MMCC/CAMCC/VIDEOCC、RPMH | 原厂 DTS 时钟、`providers`、`dmesg` 警告；read-only debugfs clk | 早 probe 的 dispcc 可破坏 bootloader 面板画面；不要乱强开 QMP/DP/未匹配 CCI |
| 显示 | DSI command/video panels、DPU、DSC | 原厂 on/off、timing、regulator、GIP/DSC、TE | 参数逐条核对；fbcon/command-mode 的额外亮度闪需 trace 分层；120Hz 可能只是规避 |
| 触控/输入 | Geni SPI/I2C、FocalTech/Novatek 等 | 原厂总线/IRQ/reset、vendor 驱动、实际 firmware ID | FT3658U 是 SPI 不是通用 I2C；模块未装会假性失败；电源键需区分硬件输入和电源策略 |
| 音频 | WCD938x/WCD937x、TFA/CS35L/aw882xx、WSA（部分） | 原厂容器、TERT/PRI MI2S、SD line、speaker PA、U Speech | 不能凭通用 base DTS；FE/BE、DMA、UCM、PipeWire 多层对齐；rc0 不可信 |
| WiFi/BT | QCA6390/其它 ath11k/CNSS；固件与 board data | 原厂 firmware 文件/完整 board ELF、MAC 来源、PCIe0 供电/时钟 | board 不能只取 .data；MAC 可用本地管理；验证到数据面而非接口存在 |
| 充电 | PM8150B SMB5、BQ27Z561、BQ2597x/BQ25980/LN8000 等 | 原厂 config 开关、overlay pump 节点/中断/ADC、电池 profile | 原厂最大电流是上限；主线 SMBX 仅基本充；pump+policy+thermal 必须一体 |
| 传感器 | Qualcomm SLPI/SSC sensor core；具体 IMU/ALS 看板 | 原厂 `etc/sensors`、persist registry、SLPI firmware/FastRPC | 常不是 AP IIO 直连；先让 SLPI+hexagonrpcd+libssc/proxy 工作，别先写一堆 sensor driver |
| 相机 | CAMSS/CAMCC/CCI + 多摄模组 | 原厂 `lib64/camera/com.qti.sensor.*`、sensor DTS、on/off | 同名机型可能用不同模组；旧 DTS 可能完全错配；主线 sensor driver 缺口大；ISP/3A 另算 |
| Modem/GPS | 外置 SDX55/SDX55M 或集成 modem，PCIe+MHI | 原厂 base DTB mdm/pcie2/mhi、modem 分区、SDK config、`mhi_pci_generic` | GPS 常无独立芯片；先 PCIe2/MHI/QRTR/QMI 上 modem，QMI LOC 才谈 GPS；别覆盖 modem 分区 |
| 电源管理 | RPMHPD/regulators、PMIC PON、s2idle | `/sys/power/*`、logind drop-in 排序、GNOME 电源策略、RTC wake | 假背光切换不是 suspend；30s `unattended-upgrades` drop-in；用 `zz-`；kexec/first boot 需验证 |
| Rootfs/固件 | UFS userdata、persistent root、vendor/odm 只在 Android 分区 | tar 顶层路径、`/lib` symlink、modules 版本、systemd failed units | 绝不要把含 `lib/` 归档解到 `/`；`/lib -> usr/lib` 破坏后系统无法执行新进程；准备精确恢复 |

**不可从 munch 抄的**：具体 GPIO 编号、I2C 地址/总线实例、PMIC LDO 编号/电压、面板 timing、
sensor 型号/朝向、camera 型号、充电泵配置、ABL 加载地址/对齐、slot 行为、DTS 的
`model/compatible/board-id`。**可以抄的**：分层方法、证据标准、测试流程、配置/脚本模板、
失败清单和排查顺序。

---

## 11. 调试工具箱与可复用命令（只读优先）

以下是普通 Linux/Android 工具，按需从可信包安装，避免在设备上留调试服务。

```bash
# 基线快照
uname -a; cat /proc/cmdline; uptime
grep -E 'Kernel code|Kernel data' /proc/iomem | head
systemctl is-system-running; systemctl --failed --no-legend
dmesg --level=err,warn | wc -l; dmesg --level=err,warn
journalctl -b -k --no-pager | grep -Ei 'error|warn|fail|timeout|defer|unknown'
lsmod; ls /sys/bus/i2c/devices/*-*/name 2>/dev/null; ls /sys/class/rtc/rtc0

# 显示
cat /sys/kernel/debug/regulator/regulator_summary | grep -E 'dsi|panel|L14'
for f in /sys/class/drm/card*-DSI-1/status; do cat "$f"; done
cat /sys/class/backlight/*/brightness /sys/class/backlight/*/actual_brightness
cat /sys/class/graphics/fbcon/cursor_blink
# ftrace 过滤：commit 次数、背光更新、TE IRQ、dsi0_pll_bit_clk、ppdone

# 实际功能
cat /proc/asound/cards
wpctl status | grep -E 'Munch|alsa|pipewire'
pw-top   # 看真实 sink 格式/速率
pw-record --target <sink-or-default> --rate 96000 --channels 2 --format s16 test.wav
iw dev wlp1s0 link; bluetoothctl show; lsusb -t

# USB 角色/电源
cat /sys/class/typec/port0/data_role /sys/class/typec/port0/power_role 2>/dev/null
cat /sys/class/power_supply/*/uevent 2>/dev/null | grep -E 'NAME|STATUS|ONLINE|VOLTAGE_NOW|CURRENT_NOW|TYPE'

# 休眠
cat /sys/power/state /sys/power/mem_sleep
busctl get-property org.freedesktop.login1 /org/freedesktop/login1 \
       org.freedesktop.login1.Manager InhibitDelayMaxUSec
journalctl -b -t systemd-logind -t systemd-sleep --no-pager | tail -40
journalctl -b -k --no-pager | grep -E 'PM: suspend|L11R stock|wlp1s0: authenticated'

# 固件/模块匹配
modinfo <module> | grep -E 'version|vermagic|filename'
sha256sum <artifact>; readlink -f /dev/disk/by-partlabel/boot_a
```

**调试原则**：

- 先保存基线，再做实验；保持一个变量改变；
- 每条假设写成“预测如果成立应看到什么”（例如若 vddio 是根因，改 1880 后亮度应稳定；
  若仍闪，假设错或只是其中一个问题）；
- 对瞬时/事件问题用 ftrace、tracepoints、计数、时间戳、用户照片，不要只看静态 grep；
- 用“监视器/回采/两路对比”区分数字与物理，避免在错误层调参数；
- 对话/上下文压缩前保存日志路径、版本、下一步；不要把关键发现只留在会话里；
- 如果无法取得证据或测试条件不成立（比如广角相机实际模组未知、室外 GPS 条件不满足），
  把“未知”写清楚，不猜一个结论交差。

---

## 12. 失败与误判索引（不要重复的尝试）

| 症状 | 曾尝试/错误方向 | 真正原因（若已查明） | 教训 |
|---|---|---|---|
| 内核启动后黑屏/无 USB | 反复重刷同一镜像、怀疑内核 panic | 有些是 kexec/fastboot/ABL/槽位或 initramfs 阻塞；或只替换模块 BTF 不匹配 | 先读当前 slot/日志/回退；确认 build/artifact 配对 |
| 开机蓝块 | 调 DSC bpp、DSC16、连续时钟、dimming 53 28、背光 hold、fbdev memset、PPDONE 延迟、改电源 | dispcc probe 早于面板驱动改写显示 PLL，未复位仍在扫描的 bootloader 面板 | 冻结二分找时间边界；还原早期探测顺序，而不是堆更多显示参数 |
| 逐帧亮度交替 | 调 PWM/背光/软件刷新率/帧格式 | 60Hz command-mode 下每次 commit 面板亮度跳；原厂120Hz timing 可避开，底层原因尚未完全解释 | 先测量因果层次；120Hz 是 workaround，不要宣称根治 |
| fbcon 1Hz 闪 | 怀疑背光驱动、电压、DPU 欠压 | 光标闪烁触发每 200ms 周期 commit；command mode 每提交亮度跳 | 读 traceback/计数；先关光标；区分 console/GNOME 两个阶段 |
| 音频 rc=0 但无声 | 换格式、加延迟、撬 BOOST、继续调 codec 通用寄存器 | SD0 vs SD1/GPIO137、错误 WSA 路径、TFA 容器位域/GPIO 极性、AMPE 时机 | 查原厂数据线/容器；用回采/monitor 验证，不看返回码 |
| 96k 音频打不开/声卡消失 | 把 FE 也强制 S32 | ASM/q6asm 不支持；原厂 FE S16 + BE S32；`snd_mask_set_format` 不是限制 | 分清 FE/BE 与 ASM/ADM/AFE/codec 四层 |
| 双击/启动爆音 | 调增益/延迟/格式 | AMPE 在 DAPM power_on 太早，应在 unmute 时置位 | 按原厂使能状态机；别把时序问题当格式问题 |
| 声音杂音 | 查数字流/改 TDM/改 boost | monitor 数字干净，主麦回采显示顶部 RCV 100% 过载；清 LPM1MODE + 音量 0.8 缓解 | 分离数字/声学；左右声道单独测定位具体功放 |
| 触摸/GNOME 卡 | 通用 I2C edt-ft5x06、改坐标/中断 | munch FT3658U 是 SPI4/Geni，且 `SPI_QCOM_GENI=m` 但模块未安装 | 先核对总线和模组名；模块树与 config 同查 |
| USB Host 无响应/黑屏 | 提高 VBUS 电流、猜 DP/retimer、继续插 Type-C hub | munch 原厂 USB2-only、QMP/DP disabled；Hub 总线供电不足；DP 实验导致失联 | 按原厂最大能力；先外接供电 Hub；不要为了“USB3”赌不存在的 PHY |
| WiFi 找不到/固件失败 | 只取 board ELF 的 .data；使用其它型号 board | 需完整 ELF board data、正确面板/板型；MAC 占位/来源缺失 | 固件格式和板型别猜；检查 ath11k/QMI 证书/校准错误 |
| A/B 启动几次后黑屏/进官方菜单 | 误以为新内核坏了，继续刷 boot_a/boot_b | retry 计数耗尽 -> ABL 切到不可用的 Android slot b | 检查 `getvar`，qbootctl 自动成功标记；不要怪内核 |
| 重启/刷后系统找不到 `/lib` 动态加载器 | 以为是新内核或 UFS 破坏 | 固件归档含顶层 `lib/`，解开覆盖 `/lib -> usr/lib` symlink | 安装归档前 `tar tf`；prepared-v2；具备精确自愈 |
| 拔 USB 裸启动 80 多秒 | 以为是显示修复或 UFS 初始化慢 | initramfs 前台打开 `/dev/ttyGS0` 阻塞 | 调试通道必须后台/超时；先让主启动流不依赖 USB 主机 |
| 按电源键黑屏很久/像死机 | 以为 GNOME/内核 suspend 坏了；重复按 62 次 | `unattended-upgrades` logind InhibitDelayMaxSec=30s，90-dropin 被字母序覆盖 | 查 `systemctl-analyze cat-config` 与 busctl 属性；用 `zz-`；1s 更快但仍锁屏 |
| dmesg 有 “resume error” | 把启动清零当永久、只看 boot | resume 恢复时序专属路径（QRTR/DEVOTE/BT H4）；普通启动基线看不出 | 每次 suspend 后复测；按协议语义修复，不是只清启动日志 |
| kexec 后新内核异音/警告/无声卡 | 判为内核真 bug | kexec 改 DMA 布局/GPU 状态，/tmp 换 tmpfs，modules BTF 不匹配 | 调试可用 kexec，最终必须冷启动+匹配模块确认 |
| 桌面测试音无声 | 继续改 TFA | 缺 `libcanberra-pulse` | 先 journal 找用户态组件 |
| 更新/重启后 systemd degraded | 怀疑无关；或强删服务 | Ubuntu 自带 `qbootctl.service` 启动得太早缺 `/dev/block/by-name` | 自己控制服务时序/重试；mask 抢跑 distro unit |
| `vulkaninfo` 报错说没 GPU | 以为 Turnip/GPU 驱动不工作 | `VK_KHR_display` plane 查询 OOM 的工具 bug；`vkcube` 实际 OK | 交叉验证不同工具/后端，不为工具 bug 改硬件/驱动 |
| 27 个 DTBO 取错 entry | 按网上 WoA 文档取 entry 21 | 本机 munch 是 entry16（model+board-id） | 根据 model/board-id/hash 找本机 overlay |

---

## 13. 充电、传感器、GPS、相机、modem 的调研方法经验

这些项目尚未实现，但从调研阶段已经能提炼出对其它 SD870 移植者有价值的经验：

1. **先把硬件和软件栈找对，再写一行代码。**
   - munch 传感器不是 AP 的 IIO 驱动：由 SLPI Sensor Core 管理，libssc 文档明确说直接
     访问被 hypervisor 禁止；正确路线是 SLPI + FastRPC + hexagonrpcd + libssc + proxy。
   - GPS 不是独立 GNSS 芯片，而是外置 SDX55M modem 的 QMI LOC；modem 不通时写 GPS
     驱动没有意义。
   - 相机 vendor 库显示 4 个实际模组（一种宽幅二选一），和旧 DTS 完全不同。
   - 充电主路径不是只有 PM8150B；查 vendor defconfig 才知道 BQ2597x 是启用泵，
     SMB1390/LN8000 只是备选节点。
2. **先验证前期假设，不要把调研结论当已实现**：munch 之前启用 SLPI 导致 41s
   `sensor_process` watchdog；从 libssc 源码和 hexagonrpc 文档推断是没运行
   hexagonrpcd/没给 FastRPC HexagonFS registry，但这只是强假设，仍需真机先证明
   SLPI 稳定≥2min。
3. **查原厂二进制的大杀器**：完整读 `vendor_b.img`（EROFS）的 `/etc/sensors`、`lib64/camera`；
   `dump.erofs --ls --path` 无需全盘挂载即可列目录；原厂 persist registry 不能改但可只读
   `dd|strings` 查看实际传感器配置；vendor defconfig 的 `#CONFIG_... is not set` 和
   `=y` 往往比 DTBO 更能说明驱动选择。
4. **读外部开源项目的源码和 changelog，而不是只看 README**：
   - 发现 `iio-sensor-proxy 3.8-1` 无 SSC，3.9-1 上游才加入；Debian experimental
     3.8-1.ssc0 还提示加速度/接近有 issue；
   - `hexagonrpcd` 源码 README 的 HexagonFS 映射给出 `sensors/config`、
     `sensors/registry`→persist、`sns_reg.conf`、`dsp/`、`acdb/`、`socinfo`；
   - mainline `pci_generic.c` 的 SDX55M 表、MHI 通道和 Sony edo DTS 比泛泛搜“mainline
     modem”可靠。
5. **对其它 SD870 项目的预期管理**：相机/快充/modern 是最难的三类，sensor 通过
   SLPI 属于“一次打通多传感器、但需要用户态/FastRPC 大修”的高杠杆项；GPS 是 modem
   的下游。不要承诺“一周全部修复”；先做每个子系统的 proof-of-feasibility。

---

## 14. 质量门槛与发布检查表

### 14.1 每次硬件写操作前

- [ ] 我知道实际目标分区/设备节点的完整路径，已验证 `by-partlabel`/sysfs；
- [ ] 已保留可用 boot/vendor_boot/modules/initramfs/rootfs 配置回退；
- [ ] 每个被写的电压/电流/GPIO/时钟/寄存器有本机原厂证据；
- [ ] 新值≤原厂上限/原厂安全档；没有为了排障拉高电压/电流/亮度；
- [ ] 新值只影响一个变量；写后能读回核对；
- [ ] 用户知道可能黑屏/重启以及如何物理恢复 fastboot；
- [ ] 不在 modem/persist/fsg/bootloader/userdata 等高风险分区做无授权写入。

### 14.2 宣布“驱动/功能修好”前

- [ ] 冷启动或用户实际操作可复现，不依赖手动临时命令；
- [ ] 真实数据路径/用户可见输出成立（不只是驱动 bind、rc=0、sysfs 有名字）；
- [ ] 有用户目视/听觉/触觉/实际联网确认的交互项；
- [ ] suspend/resume（如适用）、重复启动/多次操作后仍工作；
- [ ] `systemctl is-system-running=running`、0 failed；
- [ ] `dmesg --level=err,warn` 冷启动 0，若支持休眠则休眠后再测也 0；
- [ ] 没有遗留 debug hook/临时服务/默认登录/开放调试端口；
- [ ] 回退路径、源码/产物/文档已齐全。

### 14.3 发布/提交前

- [ ] `git status` 只含预期改动，没有 artifacts/dl 大文件/密钥/私有 URL/设备唯一数据；
- [ ] 源码、patch、config、脚本、UCM、systemd unit、README 一致且可复现；
- [ ] 内核分支可构建，tag/commit 与所用 Image 对应；如重建历史，记录 tree 差异；
- [ ] `.gitignore` 覆盖大体积构建物/镜像/波形/固件/下载；
- [ ] 公开文档与二进制里没有私网地址、口令、token、唯一校准/IMEI/MAC 等隐私数据；
- [ ] 若重写历史，旧提交/缓存可能仍可达：必要时删除重建仓库或联系 GitHub Support 清除缓存；
- [ ] README/AGENTS/专项文档准确标注“已实现 / workaround / 调研中 / 未完成”。

### 14.4 用户测试请求的设计

- 一次只请求一个最小动作，说明预期结果和回退，例如“现在按一次电源键，等 5 秒再按一次，
  告诉我大概几秒亮、锁屏是否正常”。
- 先确认没有残留测试定时器/脚本/进程（尤其“为什么还要等 20 秒”这类用户质疑）。
  本项目最终排查证明是 distro logind 30s 片段，不是残留脚本；但必须先查证再回应。
- 用户说“黑屏”“慢”“没声音”是症状，不等于原因；检查他们的按键时序、电源/USB、
  当前 slot、真实进程/定时器，再判断。
- 对于破坏性/会黑屏的测试，先告知风险和回退；用户进入 fastboot/物理操作后立刻做只读
  查询和最小必要写入，成功后及时 `reboot` 回系统。

---

## 15. 代码/仓库管理：从 28GB 工作区到可发布内核

本项目把源码、文档、脚本做成可分享仓库时得到的经验：

1. **仓库与构建产物分离**：`.gitignore` 忽略 `artifacts/`、`downloads/`、镜像/固件/波形/
   压缩包/编译产物；只放行最终小配置/证明文本（且小文本也可能要筛选，别把 rootfs 真机
   校准数据、日志隐私放进去）。
2. **可复现的最小资料集**：README（中英双语更利于协作者）、`docs/`、`scripts/`、
   `kernel/configs`、DTS 快照、initramfs init、最终 patch series；大产物写清如何从原厂/
   upstream/脚本重建。
3. **内核历史发布**：原仓库 5GB+ 完整 upstream 历史不适合每次直推；可以把 upstream
   `v7.3.10` 树做成**新的 root snapshot commit**（git archive 注意 Windows CRLF 转换，
   要用 `core.autocrlf=false` 或从 Linux 侧导出），再在其上重放移植 commit（format-patch
   的 patch 可能带 CRLF 文本内容，要理解规范化差异）。验证每个 commit 的 tree，将导出
   HEAD tree 与原 branch tree 对比；记录唯一差异（本项目只有 DTS CRLF→LF）。打 annotated
   tag，保持分支/标签/README 版本对应。
4. **用 `gh`/GitHub 认证与 force-with-lease**：强推前确认远程实际 SHA；历史改写后本地
   reflog 过期+gc；公开仓库/Wiki/README/AGENTS/提交信息全扫描敏感信息。不能把私网 Git
   remote 写进公开 README；一旦曾经推过，单纯新提交不够（历史里还在），应强推重写并
   考虑删除/重建仓库或联系 GitHub 清除不可达对象缓存。
5. **发布前先 build 后测试**：不要只依赖 `git status` 或本地 artifact；从远程 clone/branch
   做一次干净的配置/构建或至少验证 tree、tag、README 工作流。munch 最终把 `main` 文档
   分支和 `k40s-munch-7.3` 内核分支放在同一 GitHub repo，tag 指内核 HEAD；对外文档清楚说明
   artifacts 不入库。
6. **提交粒度**：根因修复的源码提交与临时 debug 分开，最终只留前者；每个提交含
   可审计的 commit message（根因、证据、影响范围）。
7. **给下一个模型或下一位工程师的上下文**：AGENTS 简洁写当前运行版本/分支/回退/SHA/
   隐私与安全边界，旧历史标日期不要删除（但要明确“以下为历史”）。会话压缩前把
   新证据落到 docs/artifacts。

---

## 16. 版本与成果索引（截至 #101）

- 当前运行：`Linux munch-ubuntu 7.3.10-munch-ubuntu-lean #101`，
  原始内核提交 `114b8bacf0bf`（导出历史 tag `v7.3.10-munch-v101`，导出 HEAD
  `7fa3c4055`、tree `ac7257ed…`；与原始 tree 仅 DTS 行尾差异）；
- 最终启动镜像：`artifacts/enhancement-round/slot-a-lean-wrapped/`
  - boot SHA `019b4a51…`、vendor_boot SHA `dbad5745…`；原始 Image SHA `9c5b26fd…`、
    wrapped Image SHA `04e153ea…`；`_text` 物理 `a0200000`；
- initramfs：`artifacts/rootfs/k40s-initramfs-slim.cpio.gz`，38 项，11,275,089B，
  SHA `92998b2f…`，只含 BusyBox + init + 22 个 ADSP 固件；
- 配置：`kernel/configs/k40s-munch-7.3.effective.config`（=y 1806，=m 309），315 个模块；
- `dmesg --level=err,warn = 0`，systemd running/0 failed；用户真实休眠确认快且正常；
  A/B auto-mark successful 验证；`Image`/modules/启动镜像/文档哈希均记录。

主要文档：

| 主题 | 文档 |
|---|---|
| 当前状态/完整历史 | `docs/enhancement-round-status.md`、`AGENTS.md` |
| 早期内核与移植 | `docs/kernel-port.md`、`docs/kernel-baseline-research.md`、`docs/reference-kernels.md` |
| 显示根因/蓝块/闪烁 | `docs/display-blueblock-rootcause-2026-12-22.md`、`docs/display-hardware-param-audit.md`、`docs/munch-l11r-refresh-flicker-research.md` |
| 音频根因/结果/避坑 | `docs/audio-rootcause-report-2026-12-22.md`、`docs/audio-bringup-result-2026-12-22.md`、`docs/audio-lessons-learned-2026-12-22.md` |
| 蓝牙/WiFi/电源/桌面 | `docs/bluetooth-wifi-battery-desktop-2026-12-22.md` |
| 精简内核/休眠/清零/initramfs/A-B | `docs/lean-kernel-sleep-initramfs-2026-12-22.md` |
| 固件提取/安装事故 | `docs/munch-firmware-full.md` |
| 七项硬件开工前调研 | `docs/hardware-preflight-2026-12-22.md` 及四份 `docs/research-*.md` |
| 最终实机证据 | `artifacts/enhancement-round/final-101-runtime-proof.txt`、`final-101-sleep-proof.txt`、`final-rootfs-config/` |

---

## 17. 一句话总结

**SD870 主线移植的难点不是“把驱动编进内核”，而是建立一张从原厂固件 → 设备树 → 驱动/固件 →
用户态 → 真实物理输出的证据链；任何一层都不能用“看起来成功”代替验证。**  
先保住可回退系统，再让最小链路可观察；每项硬件先读原厂证据、一次只改一个变量、把修复与
规避分开记录；安全性优先做减法；最终用冷启动、重复休眠、用户实测和干净日志收尾。

**读完本文若只记十件事：**

1. 原厂 DTBO/vendor/persist 是权威，不从别的机型抄硬件参数；
2. 先 USB/远程通道 + 回退，再调显示/外设；
3. 冻结二分能快速定位初始化顺序问题；
4. 并区分数字流/声学、软件状态/硬件状态、驱动 bind/实际功能；
5. rc=0、systemd running、日志 0 都不是功能验收；
6. 修复、规避、降级日志三件事要分别写清楚；
7. kexec 不是最终验证；成对保留内核/模块/DTB/initramfs；
8. 30 秒 logind、A/B retry、initramfs ttyGS0、`/lib` 符号链接都是会伪装成“驱动坏了”
   的系统级根因；
9. 充电/相机/modem/SLPI 传感器先做硬件与软件架构调研，再写一行代码；
10. 把证据、未完成项和硬件边界写进文档——诚实交接比“宣称全部成功”更有价值。
