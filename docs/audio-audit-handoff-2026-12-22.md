# munch 音频模块审计与交接报告（2026-12-22 04:00）

> 用户要求：停止盲试，精读原厂声音驱动并参考其他 munch/同平台移植项目，写交接文档供新会话继续。
> 本文件是音频部分的**权威交接**。当前手机已经恢复稳定系统，音频实验产物保留但未启用。

## 1. 当前现场（新会话先读）

- 运行内核：`Linux munch-ubuntu 7.3.10-munch-ubuntu #82 SMP PREEMPT Tue Dec 22 01:29:39 CST 2026 aarch64`
- 当前 active slot：**a**（注意：启动失败时 bootloader 曾自动回退到 slot b，导致“刷了稳定镜像还是启动不了”；用 `fastboot --set-active=a` 切回后恢复）
- 已刷稳定镜像：
  - `artifacts/enhancement-round/slot-a-pd18w/boot_a_linux-7.3.10-munch.img` SHA `fd15aea57937437ec50046f2f58d280182fc0b98cb8f31877506001850f0e5fe`
  - `.../vendor_boot_a_linux-7.3.10-munch.img` SHA `87404f097177c0704e65d6065e875db72e3cc7217fb4c542ea5aed006a0cf4f3`
- **WiFi/蓝牙已恢复**：`wlp1s0` 连接 `ttslow5G`；`hci0 UP RUNNING`（BD 02:37:C8:CF:E0:01）。
- **声音目前没有声卡**（`/proc/asound/cards` = no soundcards）：因为 #82 使用原始 `final` initramfs，ADSP/音频固件没有在 early boot 加载，且 #82 DTB 没有启用音频硬件路径。这是回滚后的预期状态，不是新的故障。
- 已安装但当前 #82 下不生效的实验性文件：
  - `/lib/firmware/tfa98xx.cnt`（原厂 TFA 容器，4186 B）
  - `/lib/modules/7.3.10-munch-ubuntu/kernel/sound/soc/codecs/snd-soc-tfa9873.ko.zst`
  - `/etc/udev/rules.d/70-munch-wsa-no-autosuspend.rules`（旧 WSA 实验遗留，建议后续清理）
  - `/lib/firmware/qcom/sm8250/xiaomi/munch/` 已改为 `mdt + bXX` 分段固件（来自音频实验；#82 未加载）
- **重要恢复 hack**：为了在 #82 内核下加载模块，已对 `/lib/modules/7.3.10-munch-ubuntu` 下全部 513 个 `.ko.zst` 删除 `.BTF` section（`objcopy --remove-section .BTF`），因为原来 rootfs 中的模块是 #85 构建的，BTF 与 #82 内核不匹配。之后重启 WiFi/蓝牙恢复。这个状态可运行，但模块不是 #82 原生构建；后续若重建/重装模块，要重新做 BTF 匹配，或保留“去 BTF”的临时处理。证据：`artifacts/enhancement-round/audio-handoff-state.txt`。
- `alsa-ucm-conf` 1.2.15.3 已安装（`/usr/share/alsa/ucm2/Qualcomm/sm8250`、`/codecs/wsa881x`、`/codecs/qcom-lpass/wsa-macro` 等），但当前 #82 无声卡，PipeWire 仍只有虚拟输出。

## 2. 结论摘要（最重要）

1. **原厂 munch 的扬声器不是 WSA881x**。原厂 overlay16 明确把 `wsa-macro@3240000` 设为 `status="disabled"`；实际启用的是 **`qupv3_se3_i2c` 上两个 NXP TFA9874（`nxp,tfa98xx`）智能功放**，地址 `0x34/0x35`。我们之前把 WSA881x 当功放，所以 WSA 所有控件都调通、`aplay rc=0`，但物理扬声器根本不走 WSA，当然一直无声。
2. 原厂 TFA 路径的接口是 **`TERT_MI2S_RX`**（stock `mixer_paths_overlay_static.xml`），不是 WSA 的 `WSA_CODEC_DMA_RX_0`。原厂静态配置写的是：
   - `TERT_MI2S_RX Channels = Two`
   - `TERT_MI2S_RX Format = S32_LE`
   - `TERT_MI2S_RX SampleRate = KHZ_96`
   - `TERT_MI2S_RX Audio Mixer MultiMedia1 = 1`
3. **最适合参考的移植项目是 `xiaomi-k30-pro-lmi-kernel-community-ref`**（同 SM8250/骁龙865/870 平台，TFA9874）：
   - 文件 `sound/soc/codecs/tfa9874.c`（12 KB）是一个完整主线 ASoC 驱动。
   - DTS 参考 `arch/arm64/boot/dts/qcom/sm8250-xiaomi-lmi.dts` 第 590 行附近（TFA 节点）和第 759-825 行（sound DAI link）。
   - bringup patch `xiaomi-k30-pro-lmi-bringup-ref/patches/0002-audio-wcd938x-tfa9874-lpass.patch`。
4. 我们上一版用的 `tfa9873.c`（2026-12-13 主线候选，从 patchew 移植）**不是最佳实现**：它靠 NXP container 里的 bitfield 配置，但没有明确编程 TFA 的 TDM/I2S framing，也没有 LMI 驱动里的 DAPM `TDM/DCA/POWER/AMPE` 完整供电链。**建议下一会话直接换用/移植 LMI 的 `tfa9874.c`**，而不是继续在 `tfa9873.c` 上猜。
5. 之前尝试的 WSA 路径全部可以丢弃：WSA 节点在 stock 中 disabled，启用它只会造成“DAPM 看似 On、ADSP 消费、但扬声器不响”的假象，并占用 GPIO26/127。下一次不要把 WSA 接回扬声器路径。

## 3. 原厂证据（已核对）

### 3.1 硬件树 / GPIO

文件：`artifacts/enhancement-round/stock-dtbo-b/overlay-16.dts`

- WSA：
  - `fragment@97 / wsa-macro@3240000`：`status = "disabled"`（约 14217 行）。
  - `wsa_swr_master` 下 4 个 `wsa881x@...` 节点也在 disabled 的 macro 下。
  - 因此不能把 WSA 当 munch 扬声器。
- TFA（`fragment@115`，target 是 `qupv3_se3_i2c`，约 14870 行）：
  - `tfa98xx@34`：`compatible = "nxp,tfa98xx"`，`reg = <0x34>`，`reset-gpio = GPIO114`，`irq-gpio = GPIO113`，`spk-sw-gpio = GPIO127`，pinctrl active/sleep，`status = "ok"`。
  - `tfa98xx@35`：`reg = <0x35>`，`reset-gpio = GPIO140`，`irq-gpio = GPIO112`，`status = "ok"`。
  - `fragment@115` 的符号映射：`qupv3_se3_i2c = "/fragment@115:target:0"`，主线对应 `i2c3`（`i2c@98c000`，地址与 GENI SE3 一致）。
- TFA 的 pinctrl 状态（stock overlay 约 360-480 行）：
  - `smartpa_top_int_active`：GPIO113，input，pull-up
  - `smartpa_top_enable_active`：GPIO114，output-low
  - `smartpa_bot_int_active`：GPIO112，input，pull-up
  - `smartpa_bot_enable_active`：GPIO140，output-low
- GPIO127：stock 的 `spkr_2_sd_n_active` 是 GPIO127 output-high；同时 top TFA 的 `spk-sw-gpio` 也是 GPIO127。WSA 禁用后这个引脚可用于 TFA speaker switch；实测不拉高时是 input low，播放时必须由 TFA 驱动拉高。
- 原厂 TFA 节点没有 `vddd-supply`（至少 overlay16 里没有）；LMI 的 TFA 节点也没有 supply，所以不应先猜电源。

### 3.2 原厂 mixer / 音频配置

- `artifacts/enhancement-round/stock-vendor-etc/mixer_paths_overlay_static.xml`
  - 第 19-24 行左右：`TERT_MI2S_RX Channels=Two`、`Format=S32_LE`、`SampleRate=KHZ_96`
  - 第 115 行起：`deep-buffer-playback speaker` → `TERT_MI2S_RX Audio Mixer MultiMedia1=1`
- `artifacts/enhancement-round/stock-vendor-etc/audio_platform_info.xml`
  - 其中仍把 `SND_DEVICE_OUT_SPEAKER` 映射到 `WSA_CDC_DMA_RX_0`；**这份通用配置有误导性**，与 stock overlay16（WSA disabled）及 `mixer_paths_overlay_static.xml`（TERT_MI2S）冲突。应以硬件 DTS + overlay_static 为准。
- `artifacts/enhancement-round/stock-vendor-etc/audio_tuning_mixer.txt`
  - 里面 `RAS_TEST_SPKR_PHONE_SPKR_STEREO` 是 WSA 的调音用例（`WSA RX0 MUX` 等），不是 munch 实际 TFA 路径；不要拿它来调 munch 扬声器。
- 原厂 TFA 驱动模块：`/tmp/vendor-b-extract/lib/modules/audio_tfa98xx.ko`（WSL 提取树；PC 未直接保留该 .ko，但手机 `/opt/munch-firmware`/vendor 镜像可再提取）。字符串包含 `tfa9874`、`spk-sw-gpio`、`TFA98XX_SPK_SW`。
- 原厂 TFA 容器：`artifacts/enhancement-round/stock-vendor-etc/tfa98xx.cnt`（已复制到手机 `/lib/firmware/tfa98xx.cnt`）。
  - 容器包含两个设备：地址 0x34、0x35；profile 名称是 `stereo`、`handset`、`left`、`right.standby`、`calibrate.cal` 等；**没有叫 `speaker` 的 profile**。我们最初默认用 `speaker` 导致 `no profile 'speaker'`，改成 `stereo` 后消失。
  - 解析器/字段参考：`artifacts/enhancement-round/tfa9873-patch.mbox` 和 `tfa9873-downstream.patch`（大补丁，包含 TFA9873/TFA9874 寄存器字段名，确认 AMPE=bit3、DCA=bit4、MANSCONF=bit2、AMPC=bit6、PWDN=bit0）。

### 3.3 寄存器位（来自 NXP 字段头/大补丁）

- TFA9874 `SYS_CTRL0`（0x00）：PWDN bit0，I2CR bit1，CFE bit2，AMPE bit3，DCA bit4，AMPC bit6。
- TFA9874 `SYS_CTRL1`（0x01）：MANSCONF bit2，AMPINSEL bits 1:0。
- `AUDIO_CTRL`（0x02）：AUDFS bits 3:0（采样率），DPSA bit7。
- TDM 寄存器：`TDM_CONFIG0` 0x20（TDME bit4，TDMNBCK bits 15:12，TDMCLINV bit6）；`TDM_CONFIG1` 0x21（TDMSLOTS/TDMSLLN/TDMBRMG/TDMDEL）；`TDM_CONFIG2` 0x22（TDMSSIZE）；`TDM_CONFIG3` 0x23（TDMSPKE bit0）；`TDM_CONFIG6` 0x26（TDMSPKS bits 3:0）。
- RFC TFA2 驱动（Lore 2026-08-02，David Heidelberg）强调：TFA2 复位后 `AMPC` 默认置位（放大器由 DSP 控制）；**不用 DSP 固件时必须清 `CFE` 和 `AMPC`，否则 AMPE 无效、放大器保持静音**。这是 v1 `tfa9873.c` 缺失的关键之一（我们后来补了清 CFE/AMPC，但还没换成完整 LMI 驱动）。
- RFC URL：https://lore.kernel.org/linux-devicetree/20260802-tfa98xx-upstream-v1-2-4dd55cdd658a@ixit.cz/ （TFA9894，但 TFA2 行为可参考）。

## 4. 其他移植项目参考（重点）

### 4.1 LMI 社区内核（最推荐）

路径：`D:\GitHub\xiaomi-k30-pro-lmi-kernel-community-ref`

- `sound/soc/codecs/tfa9874.c`（12 KB）：
  - 寄存器定义完整（SYS_CTRL、TDM、AUDFS、protected key）。
  - `tfa9874_unlock_protected_regs()` + 分 revision（0x0a74/0x0b74/0x0c74）初始化序列。
  - `tfa9874_hw_reset()`（reset GPIO 拉高 10ms 再拉低 10ms）。
  - `tfa9874_set_fmt()`：处理 I2S `TDMDEL` 和时钟反相。
  - `tfa9874_hw_params()`：设置 `AUDIO_CTR.AUDFS`，并设置 TDM bitwidth/slot/sample size（`TDM_CONFIG0/1/2`）。
  - DAPM widgets：`POWER`（PWDN 反相）、`DCA`（bit4）、`TDM`（TDM_CONFIG0 bit4）、`AMPE`（bit3）、`AIFIN`；路由 `OUT <- AMPE <- POWER/DCA/TDM/AIFIN`。**这会自动按正确顺序打开 DC-DC、TDM 接口、放大器。**
  - DAI：`tfa9874-hifi`，支持 8k-96k、S16/S24/S32、1-4 channels。
- DTS `arch/arm64/boot/dts/qcom/sm8250-xiaomi-lmi.dts`：
  - 约 590 行：`&i2c3 { tfa9874: codec@34 { compatible="nxp,tfa9874"; reset-gpios=<&tlmm 114 GPIO_ACTIVE_HIGH>; pinctrl...; sound-name-prefix="Speaker"; #sound-dai-cells=<0>; }; }`
  - 约 759 行 `&sound`：`pinctrl-0=<&pri_mi2s_active>`（LMI 用 PRI_MI2S；munch 用 TERT_MI2S），`speaker-dai-link` 使用 `no-pcm;`、CPU `q6afedai PRIMARY_MI2S_RX`、platform `q6routing`、codec `tfa9874`。
  - LMI 只有一个 TFA 0x34；munch 原厂有 0x34 和 0x35 两个。
- bringup patch `D:\GitHub\xiaomi-k30-pro-lmi-bringup-ref\patches\0002-audio-wcd938x-tfa9874-lpass.patch`：
  - 含 `SND_SOC_TFA9874` Kconfig/Makefile/驱动、用户态 helper 路由说明（`MultiMedia1 -> PRI_MI2S_RX -> TFA9874`）。
  - 注意：该调试机物理主扬声器已损坏，LMI 文档里也明确说不能作为声学成功判定；但驱动和 DTS 路径是有效参考。

### 4.2 2026-12 主线候选 `tfa9873.c`（我们当前树里的）

- 来源：`https://patchew.org/linux/20261213-aries-audio-v1-0-686258d9d0d8@yahoo.com/20261213-aries-audio-v1-10-686258d9d0d8@yahoo.com/`
- 文件已保存 `artifacts/enhancement-round/tfa9873-patch.mbox`（需 quoted-printable 解码；`artifacts/enhancement-round/tfa9873-downstream.patch` 是另一个较大的下游补丁）。
- 它支持 TFA9873/TFA9874，但**通过 `tfa98xx.cnt` 容器 bitfield 加载板级设置，没有 LMI 驱动那样显式配置 TDM/I2S 和 DAPM 供电链**。
- 我们把它放入 `D:\GitHub\linux-7.3.10\sound\soc\codecs\tfa9873.c`，并做了这些修改（当前未提交）：
  - 默认 profile 从 `speaker` 改为 `stereo`（原厂容器里没有 speaker）。
  - 加 `spk-sw-gpios` 可选支持（top TFA GPIO127 在 power_on 拉高，关闭拉低）。
  - DAI rates 增加 `96000`（原驱动只 48000）。
  - `tfa9873_power_on` 中清 `CFE|AMPC`，并改为 **先清 PWDN 再 set AMPE**（这是最后未验证的修改；随后一次重启 bootloader 回退到 slot b，不能确定是否已生效/是否该改动导致 boot fallback）。
- 当前树中还包含 `CONFIG_SND_SOC_TFA9873=m`、Kconfig/Makefile 条目。

### 4.3 其他相关

- 主线 7.3.10 已有 `sound/soc/codecs/tfa989x.c`（只支持 TFA9890/9895/9897，不支持 TFA9874）；`tfa9879.c` 也不支持 TFA9874。
- 官方 munch 内核的 `techpack/` 目录存在，但当前参考树里没找到可直接编译的 TFA9874 源码；`/tmp/vendor-b-extract/lib/modules/audio_tfa98xx.ko` 只有二进制（strings 显示 tfa9874）。
- WSA 参考：`alsa-ucm-conf` 的 `Qualcomm/sm8250/HiFi.conf` 和 `codecs/wsa881x` 只适用于 WSA 设备；munch stock 禁用了 WSA，不应作为扬声器方案。

## 5. 本轮音频实验的代码/产物状态

### 5.1 源码（`D:\GitHub\linux-7.3.10`，WSL 编译树 `/home/river/k40s/linux-7.3.10`）

未提交修改：
- `arch/arm64/boot/dts/qcom/sm8250-xiaomi-munch.dts`
  - 禁用 WSA：`&wsamacro { status = "disabled"; }`、`&swr0 { status = "disabled"; }`、移除 `wsa-dai-link` 与 `SpkrLeft/Right` 路由。
  - `&i2c3` 添加 `tfa_top@34`、`tfa_bottom@35`（`nxp,tfa9874`、reset GPIO114/140 active high、pinctrl、`spk-sw-gpios` GPIO127 top、firmware-name `tfa98xx.cnt`）。
  - `&sound`：model `xiaomi-munch-WCD9380-TFA9874`，`pinctrl-0=<&tert_mi2s_active>`，新增 `tfa-dai-link`（CPU `TERTIARY_MI2S_RX`，codec `<&tfa_top>, <&tfa_bottom>`，platform `q6routing`）。
  - `&q6afedai`：`dai@20 { reg=<TERTIARY_MI2S_RX>; qcom,sd-lines=<0>; }`（必须，否则 `no line is assigned` / `fail to prepare AFE port 14`）。
  - `&tlmm`：`smartpa_top_int_active`、`smartpa_top_enable`、`smartpa_bot_int_active`、`smartpa_bot_enable`、`smartpa_spk_sw` pinctrl。
  - 之前还改过 WSA 的 `powerdown-gpios`、`qcom,din-ports=3`（已回退），以及 `&lpass_tlmm status=okay`、`&slpi status=disabled`（保留；SLPI 崩溃循环是之前 WiFi/蓝牙掉线的原因，stock SLPI 每约 40s watchdog 崩溃并重置 PCIe；音频不需要 SLPI，禁用后 WiFi/蓝牙稳定）。
- `sound/soc/codecs/tfa9873.c`（新增，未提交）。
- `sound/soc/codecs/Kconfig` / `Makefile`：`SND_SOC_TFA9873` 条目。
- `sound/soc/qcom/qdsp6/q6asm-dai.c`：移植 2026-11-29 上游补丁（`ASoC: qcom: q6asm-dai: retry playback queuing on -EAGAIN`）：`q6asm_dai_queue_playback()`、RUN_DONE/WRITE_DONE 时排队、ack 在 `snd_pcm_running` 才排队、trigger 后排队。
- `sound/soc/qcom/qdsp6/q6asm.c`：配套补丁（dsp_buf 仅在发送成功后推进、buffer 校验）。
- `sound/soc/codecs/lpass-rx-macro.c` / `lpass-tx-macro.c` / `lpass-wsa-macro.c`：之前调试用的 `MUNCH-DEBUG` `dev_info` 仍在（**下次应清理**）。
- `sound/soc/qcom/qdsp6/q6afe.c` 的 `MUNCH-Q6AFE` 调试洪泛已移除（#83 时移除）。
- `kernel/configs/k40s-enhancement.fragment` 已加 `CONFIG_SND_SOC_TFA9873=m`。
- `sound/soc/qcom/qdsp6/q6asm-dai.c` 之前还加过 `prtd->queue_ptr = 0` 等，需结合 diff 查看。

### 5.2 产物

- 当前稳定回滚：`artifacts/enhancement-round/slot-a-pd18w/`（#82，boot fd15aea5… / vendor 87404f09…）。
- 最后音频候选（#85）：`artifacts/enhancement-round/slot-a-audio-12/`
  - boot SHA `9858c9232cf30faad82e658dbfd5f966a23fb806eed820beb048c31234d1b14c`
  - vendor SHA `c0807793f726d16f7a7a8a7f70219ae4a7b7625aac45536d5256e837c531c1ed`
  - 注意：该 slot-a-audio-12 是 **修改 PWDN/AMPE 顺序之前**的 module/DTB？Image #85 是同一个 `5bb032ac…`；vendor 是 audio-12 DTB `d8989be2…`（含 spk-sw pinctrl）。最后一次模块改动只重建模块，没有重新打 slot 镜像。因此后续要复现“最终 v1 驱动状态”，需使用当前源码中的 `tfa9873.c` + 重新构建模块/打包。
- 其他候选：`slot-a-audio-10/11`（TFA 路径逐步修正）；`slot-a-audio-6` 等（q6asm 修复后、仍 WSA 的版本）。
- 证据文件：`artifacts/enhancement-round/audio-handoff-state.txt`、`audio-fw-initramfs-boot.txt`、`audio-pdr-boot.txt`、`audio-lpass-tlmm-boot.txt`、`tfa9873-patch.mbox`、`tfa9873-downstream.patch`、`stock-vendor-etc/`。
- 音频 initramfs：`artifacts/rootfs/k40s-ubuntu-26.04.1-disk-initramfs-audio.cpio.gz`（含 ADSP/CDSP/SLPI/Venus 分体固件；#83+ 用；当前 #82 不使用）。#82 的 `final` initramfs 没有这些固件，所以当前无声卡。

## 6. 本轮的失败/关键发现时间线（避免重走）

1. #82：无声卡；dmesg 报 `remoteproc ... adsp.mbn failed -2`。根因：ADSP 固件在 rootfs，但 remoteproc 在 initramfs 挂载 rootfs 之前 probe。
2. 发现 `.mdt + .bXX` 直接拼接为 `.mbn` 对 mainline mdt loader 不正确；mainline 要求 `adsp.mbn` = `.mdt` 头 + `adsp.bXX` 分段。放入 initramfs 后 ADSP/CDSP/SLPI 能启动。
3. 恢复 `qcom,protection-domain` 后 PDR 音频域加载，声卡 `xiaomi-munch-WCD9380-WSA8810` 出现。
4. 启用 `&lpass_tlmm` 后 rx/tx/wsa macro 能 probe；WSA881x 需要 `powerdown-gpios` GPIO26/127、SoundWire PM 保持 active（udev 规则）才能不报 `Initialization not complete`。
5. 设置 WSA 路由/开关后 `aplay` 能消费、DAPM 全 On、GPIO127 高，但**仍无声**。
6. 重新读 stock overlay：`wsa-macro` 实际 disabled；真正是 TFA9874；stock static overlay 扬声器走 TERT_MI2S 96k S32_LE。
7. 改 TFA 路径：i2c3 TFA 节点、TERT_MI2S DAI link、q6afedai `qcom,sd-lines` 后 `aplay` rc=0、无 q6afe 错误，但仍无声。
8. 移植 tfa9873 v1：最初 `no profile speaker`，改为 `stereo` 后正常；加 spk-sw、96k、清 CFE/AMPC、调 PWDN/AMPE 顺序。最后一次改动后启动进入 slot b（boot fallback），随后回滚 #82；**该最后版本未得到声学验证**。但 LMI 的 `tfa9874.c` 提供了更完整的 TDM/DCA 初始化路径，下一会话应从它开始。

## 7. 下一会话推荐做法（不要盲试）

1. **先恢复音频实验环境但保留稳定回滚**：
   - 确认 `fastboot getvar current-slot` 为 `a`；如为 `b`，先 `fastboot --set-active=a`。
   - 可重新刷 `slot-a-audio-12`（或按新 DTS 重新打包）与 `audio` initramfs；但**先把当前稳定 #82 的 boot/vendor 和 rootfs 模块备份**。
   - 由于模块 BTF 问题：新内核必须构建/安装与之匹配的模块（不要混用）；当前 rootfs 的模块是 #85 BTF-stripped，只适合 #82 恢复。
2. **换用 LMI `tfa9874.c`**：
   - 直接复制 `xiaomi-k30-pro-lmi-kernel-community-ref/sound/soc/codecs/tfa9874.c` 到 `sound/soc/codecs/`，Kconfig 用 `SND_SOC_TFA9874`，Makefile 对应。
   - 保留 munch 特有的 **TFA9874 x2**、`TERTIARY_MI2S_RX`、`qcom,sd-lines=<0>`、`tert_mi2s_active` pinctrl、TFA reset GPIO114/140、top `spk-sw` GPIO127。
   - LMI 驱动没有 spk-sw；在 LMI 驱动里加 optional `spk-sw-gpios`（power on 拉高 / off 拉低），或先验证 GPIO127 在播放时高（此前我们已观察高时仍无声是因为 v1 驱动没有 TDM）。
   - LMI 的 DAI link 用 `no-pcm;`；munch 可参考写成 `no-pcm;` 并仅用 `TERTIARY_MI2S_RX`；`sound-name-prefix` 给两个 TFA 用不同前缀（如 `SpeakerLeft`/`SpeakerRight`）以避免 DAPM widget 重名警告。LMI 只一个 TFA；munch 有两个，注意 `Amp/OUT/POWER` 等 DAPM 名重复可能覆盖，若驱动直接沿用，需确认两个 codec 的 DAPM 状态都 On，或暂时只启用 top TFA 验证主扬声器。
   - LMI 驱动的 DAPM `TDM`/`DCA` 会显式设置 `TDM_CONFIG0.TDME` 和 `DCA`，并编程 `AUDIO_CTR`/TDM framing；这是 v1 driver 缺失的。
3. **测试顺序**（每步先看 dmesg/寄存器，不靠猜）：
   - 声卡出现：`cat /proc/asound/cards` 应为 `xiaomi-munch-WCD9380-TFA9874`（或带 sound-name-prefix 的模型）。
   - 设置 `amixer -c 0 cset name='TERT_MI2S_RX Audio Mixer MultiMedia1' 1`。
   - 用 **48k/16bit stereo** 先验证（LMI 驱动支持），再按 stock 的 **96k/S32_LE stereo** 验证；stock 的 `mixer_paths_overlay_static.xml` 明确 96k/S32_LE，但驱动可支持两者。
   - 播放期间检查：
     - `GPIO127` 为 out high；
     - TFA regmap `3-0034/registers` / `3-0035/registers`：`0x00` 应有 AMPE/DCA 位，PWDN 清除；`0x20` TDME bit4，`0x23` TDMSPKE bit0，`0x26` TDMSPKS=0；`0x02` AUDFS 与采样率匹配；
     - DAPM `tfa9874.3-0034/dapm/OUT`、`AMPE`、`DCA`、`TDM`、`AIFIN` 均为 On；
     - 用户实际听声（最终判据）。
   - 若仍无声，先查 TFA 寄存器是否真的写入（regcache/cache_only、reset、I2C 状态），再考虑 TFA 初始化序列与两个 codec 的 DAPM 重名，而不是再改 WSA。
4. **桌面/PipeWire**：
   - 声卡出声后安装/配置 `alsa-ucm-conf` 的 UCM 或自建 `ucm2` profile，让 GNOME 声音设置不再只有“虚拟输出”。当前 `alsa-ucm-conf` 已装，可参考 `Qualcomm/sm8250/HiFi.conf`，但它是 WSA 路径；TFA 需要新 UCM profile（`TERT_MI2S_RX` + TFA 控件）。
   - `pw-cli`/`wpctl status` 当前只有虚拟输出是正常（#82 无声卡）。

## 8. 回滚/安全注意事项

- **不要擦除 userdata**；原厂 recovery 菜单中的“清除数据”绝不能选。当前 Ubuntu 在 `/dev/sda34`。
- 启动失败时先检查 `fastboot getvar current-slot`；如果变成 `b`，执行 `fastboot --set-active=a`，再重启；之前误以为稳定镜像无效就是这个原因。
- 当前稳定回滚：#82 `slot-a-pd18w`；当前 rootfs 模块是 #85 去 BTF 版本（WiFi/BT 已验证）。如重建 #82 模块，需要重新构建并安装匹配的模块；否则 WiFi/BT 会因 BTF mismatch 失效。
- 回滚后要保留当前 `artifacts/enhancement-round/slot-a-audio-*`、`docs/audio-audit-handoff-2026-12-22.md`、`artifacts/enhancement-round/audio-handoff-state.txt`。
- 不要回刷 Android；不要动 bootloader/modem/persist 等分区。
- 硬件 GPIO/电源/时序：已有原厂证据的才写；TFA reset GPIO114/140、spk-sw GPIO127 来自 stock overlay16；WSA GPIO26/127 属于旧错误路径。TFA 的 TERT_MI2S 96k/S32_LE 来自 stock static overlay。
- 本次没有修改 TFA 供电/电压；只使用 GPIO 和寄存器初始化。若后续要调 boost/增益/电流，应先读 TFA9874 数据手册/原厂容器与 stock 调音，不要盲猜。

## 9. 证据/参考文件索引

- 当前状态证据：`artifacts/enhancement-round/audio-handoff-state.txt`
- 原厂 overlay16：`artifacts/enhancement-round/stock-dtbo-b/overlay-16.dts`
- 原厂 base DTB 反编译：`artifacts/enhancement-round/stock-vendor-boot-b-base.dts`（GPIO26/127/114/140 pinctrl 来源）
- 原厂 vendor 配置：
  - `artifacts/enhancement-round/stock-vendor-etc/mixer_paths.xml`
  - `artifacts/enhancement-round/stock-vendor-etc/mixer_paths_overlay_static.xml`
  - `artifacts/enhancement-round/stock-vendor-etc/audio_platform_info.xml`
  - `artifacts/enhancement-round/stock-vendor-etc/audio_tuning_mixer.txt`
  - `artifacts/enhancement-round/stock-vendor-etc/tfa98xx.cnt`
- LMI 参考：
  - `D:\GitHub\xiaomi-k30-pro-lmi-kernel-community-ref\sound\soc\codecs\tfa9874.c`
  - `...\arch\arm64\boot\dts\qcom\sm8250-xiaomi-lmi.dts`
  - `D:\GitHub\xiaomi-k30-pro-lmi-bringup-ref\patches\0002-audio-wcd938x-tfa9874-lpass.patch`
- 主线候选补丁：
  - `artifacts/enhancement-round/tfa9873-patch.mbox`
  - `artifacts/enhancement-round/tfa9873-downstream.patch`
  - https://patchew.org/linux/20261213-aries-audio-v1-0-686258d9d0d8@yahoo.com/20261213-aries-audio-v1-10-686258d9d0d8@yahoo.com/
- TFA2 RFC：https://lore.kernel.org/linux-devicetree/20260802-tfa98xx-upstream-v1-2-4dd55cdd658a@ixit.cz/
- 当前未提交源码：`D:\GitHub\linux-7.3.10`（DTS、q6asm、tfa9873、Kconfig/Makefile、lpass macros 调试日志）

## 10. 一句话给新会话

> 停止 WSA 路线。munch 原厂扬声器是 **i2c3 的 TFA9874（0x34/0x35）+ TERT_MI2S_RX**；最值得照抄的是 **LMI 社区内核的 `sound/soc/codecs/tfa9874.c`** 和其 DTS 的 TFA DAI link，而不是我们临时的 `tfa9873.c`。当前手机已恢复 #82（WiFi/蓝牙正常，active slot a），音频源码/镜像都是未启用实验状态。下一步先换 LMI 驱动、按 stock 96k/S32_LE 或 LMI 48k/S16 验证 TFA 寄存器与 TDM 位，再配置 UCM。
