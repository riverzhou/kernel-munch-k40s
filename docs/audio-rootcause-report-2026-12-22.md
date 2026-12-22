# Redmi K40S（munch）音频系统根因审计与修复方案

日期：2026-12-22 04:30（Asia/Shanghai）
状态：只读审计 + 方案；本轮没有改内核、没有刷机、没有动手机硬件。
目标：停止 WSA/寄存器盲试，用原厂证据定位“为什么 `aplay rc=0` 仍无声”，并给出扬声器与麦克风的分阶段修复路线。

> **实施结果（2026-12-22 05:05 更新）**：本报告的方案已按路线 A 实现并实机验证，当前运行 #89（`slot-a-audio-15`），主扬声器/主麦克风/GNOME-PipeWire 真实设备均工作；实现细节、哈希和限制见 `docs/audio-bringup-result-2026-12-22.md`。

> 本报告修正 `docs/audio-audit-handoff-2026-12-22.md` 中几处会继续误导后续实验的结论。最重要的三条：
> 1. **munch 的 TERT_MI2S_RX 播放数据线是 SD1（GPIO137），不是 SD0（GPIO134）**。当前 DTS 的 `qcom,sd-lines = <0>` + 只 mux GPIO134，足以单独造成“AFE 正常消费、TFA 完全收不到数据、但没有任何报错”。
> 2. 原厂 TFA 容器确实编程了 TDM，但它按 **96 kHz / 32-bit / 2 slot** 配置；主线 SM8250 机器驱动把 BE 强制为 **48 kHz / S16_LE / 2ch**，BCLK 固定 1.536 MHz。当前 `tfa9873.c` 没有 `hw_params`，不会按 48k/S16 改 TFA，所以即便修好 SD1，TFA 的 TDM 帧仍与 AFE 不匹配。
> 3. 本地给 `tfa9873.c` 加的 `CFE/AMPC` 清除位来自 **TFA9894/TFA2** 的 RFC，不是 TFA9874 的寄存器定义；TFA9874 字段表里没有这两位。这个改动没有原厂依据，应撤回。

---

## 1. 结论摘要

### 1.1 扬声器硬件结论（已确认）

- 原厂 munch 的扬声器不是 WSA881x。原厂 `overlay-16.dts` 把 `wsa-macro@3240000` 明确设为 `disabled`，WSA 路径全部应放弃。
- 实际扬声器是 **I2C3 上两颗 NXP/Goodix TFA9874**：
  - `tfa98xx@34`：容器/机器名 **RCV**（顶部 receiver/听筒功放），reset GPIO114，IRQ GPIO113，`spk-sw-gpio` GPIO127；
  - `tfa98xx@35`：容器/机器名 **SPK**（底部主扬声器功放），reset GPIO140，IRQ GPIO112，没有 spk-sw。
- 播放链路是：

```text
APPS / PipeWire
  → q6asm FE MultiMedia1
  → q6afe TERTIARY_MI2S_RX（AFE port 0x1004 / id 20）
  → LPASS TERT MI2S：SCK GPIO133，WS GPIO135，数据 SD1 = GPIO137 (mi2s2_data1)
  → TFA9874 0x34（RCV，顶部） + TFA9874 0x35（SPK，底部主扬声器）
  → 两颗扬声器
```

- 原厂机器驱动的 TFA DAI link 符号名是 `pri_mi2s_rx_tfa9874_dai_links`，但解码 ELF `.data` 后的实际 CPU DAI 是 **`msm-dai-q6-mi2s.2` / “Tertiary MI2S Playback”**，不是 PRIMARY。符号名有误导，TERT 结论不变。
- 原厂 TFA 的配置来自 `tfa98xx.cnt`：
  - 96 kHz（AUDFS=9）；
  - TDM 32-bit slot（TDMNBCK=2、TDMSLLN=31、TDMSSIZE=31）；
  - stereo profile 写 DCA=1、TDMDCE=1；
  - 0x34 RCV / 0x35 SPK 的 `TDM_CONFIG6` 槽位不同：0x34 用 TDMSPKS=0，0x35 用 TDMSPKS=1（即两颗分别取 stereo TDM 的左右 slot）。
- 原厂 TERT MI2S 的 RX 数据线是 **SD1**：`overlay-16.dts` fragment@101 写 `qcom,msm-mi2s-rx-lines = <0x02>`，`0x02` 是 SD1 的位掩码；base DTS 的 `tert_mi2s_sd1_active` 是 GPIO137 / `mi2s2_data1`。
- 当前主线 DTS 写的是 `qcom,sd-lines = <0>`，并且 `&sound pinctrl-0 = <&tert_mi2s_active>` 使用的 `sm8250.dtsi` 状态只 mux 了 GPIO133/134/135（SCK、SD0、WS），没有 GPIO137。**AFE 把数据发到 SD0，TFA 物理接在 SD1，因此完全无声且不报错。**

### 1.2 为什么之前“aplay rc=0 但无声”

按证据强度排序：

1. **P0 确定性错误：MI2S 数据线选错。** 当前 `qcom,sd-lines=<0>` + 缺 GPIO137 pinmux，信号到不了 TFA。原厂和 OnePlus 8T 同构参考都是 SD1。
2. **P0 确定性配置冲突：TFA 仍是 96k/32-bit，AFE 却是 48k/16-bit。** 主线 `sm8250.c` 的 `sm8250_be_hw_params_fixup()` 对所有 no_pcm BE 强制 48 kHz / 2ch / S16_LE，BCLK 固定 1.536 MHz；当前 `tfa9873.c` 在 probe/power-on 时只应用原厂容器的 96k/32-bit 配置，没有 `hw_params` 按 BE 参数改 TDM/AUDFS。ALSA 仍可接受播放并返回 0，但 TFA 的 TDM 帧与 AFE 不匹配。
3. **P1 驱动缺项：当前 `tfa9873.c` 没有显式设置 I2S 的 `TDMDEL`，也没有显式置 `TDMSPKE`。** 原厂容器只写 TDMNBCK/SLLN/SSIZE/DCA/TDMDCE 等，不写 TDMDEL；LMI 和 OnePlus 参考驱动都显式处理了 TDM 使能/延迟位（OnePlus 用 `TDMSPKE`，LMI 用 `TDMSPKE` + `set_fmt` 的 `TDMDEL`）。
4. **P1 无依据改动：清 `CFE|AMPC`。** 这两个位属于 TFA9894/TFA2（RFC），TFA9874 字段表中没有；不能把别的芯片的位布局套到 TFA9874。当前代码基于错误前提改动了电源/放大链路。
5. **P1 双 TFA 声道槽位：** 原厂 0x34 RCV / 0x35 SPK 的 TDMSPKS 不同。若直接换用 LMI 驱动，它把两片的 TDMSPKS 都写 0，只能让两片都取 slot0（可能只响一只或两只同声道）；要完整立体声，必须按 `sound-channel` 或原厂容器分别配置。
6. **P2 命名/DAPM：** 两颗 TFA 没有 `sound-name-prefix`，会生成同名 DAPM widget；AoS 通常会按 component 前缀区分，不是首选阻塞项，但建议加 `Top Speaker`/`Bottom Speaker` 或 `SpeakerTop`/`SpeakerBottom`。

### 1.3 麦克风结论

- 原厂生效的音频平台配置不是通用的 `audio_platform_info.xml`（它写 WSA，是干扰项），而是 **`audio_platform_info_intcodec.xml`**。munch 的 `kona-mtp-snd-card` 走 internal-codec 分支，CAF HAL 会加载 intcodec 版本。
- intcodec 中：
  - 扬声器 backend = `speaker`，interface = `TERT_MI2S_RX`，bit_width = 32；
  - 所有普通 capture（HANDSET_MIC、SPEAKER_MIC、VOICE_REC_MIC、HEADSET_MIC 等）interface = `TX_CDC_DMA_TX_3`；只有 ultrasound 用 TX_CDC_DMA_TX_4。
- 生效的模拟麦（overlay_static）：
  - **AMIC1 = 主麦**：MIC BIAS1，WCD ADC1 → `ADC1_OUTPUT` → `TX SWR_ADC0` → TX macro `TX SMIC MUX0=ADC0` → `TX DEC0 MUX=SWR_MIC` → `TX_AIF1_CAP Mixer DEC0` → `TX_CDC_DMA_TX_3`。
  - **AMIC5 = 副/顶麦**：MIC BIAS4，WCD ADC4，`ADC4 MUX=INP5`，`HDR34 MUX=NO_HDR34`，走 TX DEC0/DEC1 的第二路；stock handset-mic 用两路（ADC0 + ADC3）。
  - **AMIC2 = 耳机/USB-C 麦**：MIC BIAS2，ADC2，`ADC2 MUX=INP2`（`headset-mic` 的 `amic2` 路径）。
  - DMIC 不在任何生效的 handset/speaker/voice-rec capture path 中；overlay_static 把这些路径都改成了 WCD 模拟 ADC0/ADC3。VA macro 仍作为 RX/TX macro 的 fsgen 时钟供应者，应保持 okay，但不要把它当主麦路径。
- 原厂 WCD938x 四路 micbias 都是 **2750 mV（0xABE）**。当前主线 munch DTS 写成 1800 mV，和原厂/LMI 不一致；这很可能导致模拟麦偏置不足或录不到正常信号。
- 当前主线 DTS 的 WCD 供电与复位基本正确：
  - vdd-buck/rxtx/io = S4A 1.8 V；vdd-mic-bias = BOB；reset GPIO32；VA macro micb = S4A 1.8 V；dmic-sample-rate = 600000（与 stock `0x927c0` 一致）。
- 原厂生效的 MBHC 配置在 fragment@102：`hphl-swh=0`、`gnd-swh=0`（覆盖了 fragment@98 的 1），并支持 USB-C 模拟音频（GPIO159 + FSA4480@i2c11 0x42）。主线 WCD938x 默认把 hphl/gnd 开关当作 normally-closed；建议在 munch 的 WCD 节点加 `qcom,hphl-jack-type-normally-closed;` 与 `qcom,ground-jack-type-normally-closed;` 以匹配原厂（主要影响耳机插拔/耳机麦检测，不是主麦第一阻塞项）。
- 当前主线 DTS 使用 `&swr2 0` 是**正确的**：mainline `sm8250.dtsi` 的 swr2 仍是 `din=5/dout=0`，DAI index 0 就是 capture。LMI 的 `&swr2 1` 是因为它同时改了 dtsi 的端口数（din=6/dout=1）；不能只改 index 不改 dtsi。
- 当前 WCD `audio-routing` 没有 LMI 的 `ADCx←AMICx`、`IN3_AUX`、`RX_TX DECx` 等条目。**不要误以为这是主麦第一阻塞项**：mainline WCD 驱动内部已经有 `ADC1←AMIC1`、`ADC4←AMIC5` 的 DAPM 路由，mainline `sm8250-mtp` 也不在 card routing 里写这些；`RX_TX DEC` 主要属于耳机/回声参考路径。主麦第一优先仍是 micbias 2750 mV + 正确的 UCM/mixer 路由。
- 结论：麦克风目前没有独立声卡/没有 UCM，也没有验证过 capture PCM；即使扬声器声卡出现，也要单独配置 WCD 的 UCM/ALSA 路由才能让 GNOME 显示真实输入设备。

### 1.4 当前 GNOME 为什么只有“虚拟输出”

当前运行的是 #82（`slot-a-pd18w`），使用不含 ADSP 固件的 final initramfs。启动链是：

```text
final initramfs 无 adsp.mbn
→ remoteproc adsp 加载 -2，ADSP offline
→ 没有 apr_audio_svc 的 GLINK/rpmsg 设备
→ q6core/q6afe/q6asm/q6adm 不 probe
→ q6asm-dai / q6afe-dai 的 ASoC component 不存在
→ snd-sm8250 解析 MultiMedia1 的 CPU DAI 时 -EPROBE_DEFER
→ 声卡对象没创建（/proc/asound/cards 为空）
→ PipeWire 只有 dummy/null sink，GNOME 显示“虚拟输出”
```

这是 #82 的预期回滚状态，不是 PipeWire/UCM 故障。换成带音频固件的 initramfs 后，`slot-a-audio-12` 已经能注册声卡（但 TFA 仍无声）。所以不要把“无声卡”和“声卡在但无声”混在一起：前者先修 initramfs/ADSP，后者才轮到 DTS/TFA。

---

## 2. 审计范围与证据等级

- 官方 munch 4.19 内核参考树（`D:\GitHub\xiaomi-munch-kernel-official-ref`）的 `techpack/` 只有 `stub`，**没有** `techpack/audio` 源码；全树也搜不到 `tfa9874`。因此“原厂驱动源码”实际上只能从原厂 `audio_*.ko` 二进制、`tfa98xx.cnt`、原厂 DTB/overlay 和 vendor XML 还原。
- 本次已把以下原厂模块复制到 `artifacts/audio-audit-stock-modules/` 并记录 SHA-256：
  - `audio_tfa98xx.ko`（TFA9874 驱动）
  - `audio_machine_kona.ko`（munch 机器驱动，含两张扬声器 DAI link 表）
  - `audio_wcd938x.ko`、`audio_wcd_core.ko`、`audio_bolero_cdc.ko`、`audio_q6.ko`
- 证据等级：
  - **A（硬件事实）**：本机 `dtbo_b` 的 overlay16/base DTS、原厂 `mixer_paths_overlay_static.xml`、`audio_platform_info_intcodec.xml`、`tfa98xx.cnt`、原厂 `audio_machine_kona.ko` 的静态数据/字符串。
  - **B（代码事实）**：mainline 7.3.10 源码、LMI/OnePlus 参考驱动与 DTS。
  - **C（推断）**：由 A+B 推出但尚未实机听声/录音验证的结论；本报告会标注。

---

## 3. 原厂声音系统全图

### 3.1 扬声器硬件与 GPIO

| 项 | 原厂证据 | 当前主线 DTS |
|---|---|---|
| TFA RCV（顶部） | `i2c3@34`，reset GPIO114，IRQ GPIO113，`spk-sw-gpio` GPIO127 | `tfa_top: audio-codec@34`，reset GPIO114，`spk-sw-gpios` GPIO127 |
| TFA SPK（底部主扬声器） | `i2c3@35`，reset GPIO140，IRQ GPIO112 | `tfa_bottom: audio-codec@35`，reset GPIO140 |
| WSA | `wsa-macro@3240000 status=disabled`；WSA881x 节点都在其下 | `&wsamacro disabled`、`&swr0 disabled` |
| TERT MI2S | `fragment@101` target=`dai_mi2s2`；`rx-lines=0x02`（SD1），`tx-lines=0x01` | `qcom,sd-lines=<0>`（错误）；`tert_mi2s_active` 只 mux data0 |
| TERT 引脚 | SCK GPIO133、WS GPIO135、SD0 GPIO134、SD1 GPIO137 | `sm8250.dtsi` 的 `tert_mi2s_active` 仅 GPIO133/134/135 |
| Speaker switch | GPIO127，drive-strength 16；原厂 TFA 驱动在 **stereo 时输出低、仅 handset 时输出高** | `smartpa_spk_sw` output-low，drive-strength 2；当前 `tfa9873.c` 在 stereo 播放时无条件拉高（错误） |

- 原厂 `tfa98xx@34` 的 `pinctrl-0` 包含 `smartpa_top_int_active`、`smartpa_enable_top_active`；`tfa98xx@35` 包含 `smartpa_bot_int_active`、`smartpa_enable_bot_active`。reset 引脚在 active/suspend 都是 output-low，驱动 probe 时通过 GPIO 拉高→拉低完成硬件复位（LMI 驱动：拉高 10 ms，再拉低 10 ms）。
- GPIO127 在 stock 里同时是 WSA `spkr_2_sd_n` 的 active-high 输出；WSA 禁用后它作为 0x34（RCV）的 `spk-sw-gpio`。base DTS 的 pinctrl active=output-high 是 WSA 遗留；原厂 TFA 驱动在运行时用 raw gpio 覆盖方向/电平：`tfa98xx_mixer_profile==1`（handset）才输出 1，stereo(0)/left(2)/right(3) 都输出 0，mute/stop 也输出 0。当前主线把它做成单一 output-low、drive-strength 2 的 state；**drive-strength 建议对齐到原厂 16**，但 stereo 播放时逻辑电平必须保持低，不能因为 pinctrl 的 active-high 就拉高。

### 3.2 原厂机器驱动 TFA DAI link（解码 `audio_machine_kona.ko`）

`audio_machine_kona.ko` 的 `.data` 里同时有：

- `pri_mi2s_rx_tfa9874_dai_links`（符号名）——实际内容：
  - name = `"TERT_MI2S_RX"`
  - stream_name = `"Tertiary MI2S Playback"`
  - cpu_dai_name = `"msm-dai-q6-mi2s.2"`（TERTIARY_MI2S_RX）
  - platform = `"msm-pcm-routing"`
  - codecs 数组：`tfa98xx.1-0034` / `tfa98xx-aif-1-34`，`tfa98xx.1-0035` / `tfa98xx-aif-1-35`
  - init = `tfa98xx_init`，ops = `msm_mi2s_be_ops`
- `tert_mi2s_rx_cs35l41_dai_links`：另一张表，不是 munch 实际使用的 TFA 路径。

结论：**TFA 走 TERT，不走 PRI**；不要因为符号名带 `pri_mi2s` 而改回 PRIMARY。主线 `&q6afedai` 的 `TERTIARY_MI2S_RX` 和 `&sound` 的 `tert_mi2s_active` 方向是对的，错的只是 SD 线选择。

### 3.3 原厂 TFA 容器：它到底配置了什么

容器 `artifacts/enhancement-round/stock-vendor-etc/tfa98xx.cnt` 解析结果：

- 两个 device：0x34（RCV，顶部 receiver/听筒功放）、0x35（SPK，底部主扬声器功放）。
- 每个 device 的 init 段有 51 个 bitfield 写；随后是 profile 描述符。
- profile 名称：`stereo`、`handset`、`left`、`right`、`right.standby`、`calibrate.cal` 等；**没有 `speaker` profile**。当前 `tfa9873.c` 选 `stereo` 是正确的。
- 关键写：

| 字段 | 0x34 RCV / 0x35 SPK 值 | 含义 |
|---|---|---|
| `AUDIO_CTR.AUDFS` | 9 | 96 kHz |
| `TDM_CONFIG0.TDMNBCK` | 2 | 32-bit slot（BCK/FS 比例） |
| `TDM_CONFIG0.TDME` | **未写** | 容器没有写；依赖 POR 或驱动显式补 1 |
| `TDM_CONFIG1.TDMSLLN` | 31 | 32-bit slot |
| `TDM_CONFIG2.TDMSSIZE` | 31 | 32-bit sample |
| `TDM_CONFIG3.TDMDCE` | stereo profile 写 1 | DCDC 走 TDM channel 1 |
| `SYS_CTRL0.DCA` | stereo profile 写 1 | DCDC 使能 |
| `TDM_CONFIG6.TDMSPKS` | 0x34=0，0x35=1 | 扬声器 sink 槽位 |
| `TDM_CONFIG6.TDMDCS` | 0x34=1，0x35=0 | DCDC sink 槽位 |
| `TDM_CONFIG1.TDMDEL` | **未写** | I2S 需要 1-bit delay；不能假设默认值 |
| `TDM_CONFIG3.TDMSPKE` | **未写** | 需要显式置 1 或确认复位默认 |
| `SYS_CTRL0.CFE/AMPC` | 无定义/未写 | TFA9874 字段表没有这两位 |

**重要纠正**：`tfa9873.c` 并不是“没有 TDM 配置”；它通过容器 init 写了 TDM。问题在于这些 TDM 值是 **96k/32-bit**，而主线机器驱动给 TFA BE 的是 **48k/16-bit**。此外容器没有写 TDMDEL/TDMSPKE，也没有解决两颗 TFA 的槽位差异（当前 `tfa9873.c` 会逐地址应用容器 init，所以它其实保留了槽位差异；若换成通用 LMI 驱动则会丢失）。

### 3.4 原厂麦克风与平台配置

- 生效的 platform info：`artifacts/enhancement-round/stock-vendor-etc/audio_platform_info_intcodec.xml`（已从 WSL vendor 树复制到工作区）。它由 CAF HAL 的 `kona-mtp-snd-card` → internal-codec 分支选中；通用 `audio_platform_info.xml` 是 WSA 的通用版本，不能拿来判断 munch。
- intcodec 关键值：
  - `SND_DEVICE_OUT_SPEAKER` backend `speaker`，interface `TERT_MI2S_RX`，bit_width 32；
  - `SND_DEVICE_IN_HANDSET_MIC` / `SPEAKER_MIC` / `VOICE_REC_MIC` / `HEADSET_MIC` 等 interface 全部 `TX_CDC_DMA_TX_3`；
  - 仅 `SND_DEVICE_IN_ULTRASOUND` 用 `TX_CDC_DMA_TX_4`；
  - 所有普通 capture 不经过 `WSA_CDC_DMA_*`。
- overlay16 中 WCD938x：
  - `compatible="qcom,wcd938x-codec"`（主线为 `qcom,wcd9380-codec`）；
  - `qcom,split-codec=<1>`；
  - `cdc-vdd-rxtx/vddio/vdd-buck` 1.8 V；`cdc-vdd-mic-bias` 来自 BOB；
  - `qcom,cdc-micbias1..4-mv = 0xabe = 2750 mV`；
  - VA macro `va-vdd-micb` 1.8 V，`va-dmic-sample-rate = 0x927c0 = 600000`。
- overlay_static 的 capture 路径：
  - `handset-mic`：`TX_CDC_DMA_TX_3` 两通道，`TX DEC1 MUX=SWR_MIC`，`TX SMIC MUX1=ADC0`，`ADC1_MIXER Switch=1`，`TX DEC0 MUX=SWR_MIC`，`TX SMIC MUX0=ADC3`，`ADC4 MIXER Switch=1`，`ADC4 MUX=INP5`。
  - `speaker-mic`：`TX DEC0 MUX=SWR_MIC`，`TX SMIC MUX0=ADC3`，`TX_CDC_DMA_TX_3 Channels=One`，`ADC4 MUX=INP5`，`ADC4_MIXER Switch=1`。
  - `voice-rec-mic`：`TX DEC0 MUX=SWR_MIC`，`TX SMIC MUX0=ADC0`，`ADC1_MIXER Switch=1`，`ADC1 Volume=8`，`TX_DEC0 Volume=86`。
  - `headset-mic`：common `amic2` → `TX DEC0 MUX=SWR_MIC`，`TX SMIC MUX0=ADC1`，`ADC2 MUX=INP2`，`ADC2_MIXER Switch=1`，`HDR12 MUX=NO_HDR12`。
- 结论：主麦/副麦是 WCD938x 的模拟 ADC 路径，不是 VA DMIC。VA macro 只作为时钟提供者，不要删掉它。

### 3.5 原厂 TFA 驱动的性质

- `audio_tfa98xx.ko` 是完整的 NXP/Goodix `tfa98xx` 下游驱动，带容器解析、DSP/校准/扬声器保护相关代码，支持 `tfa9874`；编译源路径字符串指向 `vendor/qcom/opensource/audio-kernel/asoc/codecs/tfa9874/src/tfa98xx.c`。
- 它不是主线 `tfa9873.c` 的同一个实现；当前主线候选 `tfa9873.c` 只实现了容器 bitfield 的一部分，没有 DSP/保护，也没有完整的 TDM/供电链。
- 对 munch 的基本出声来说，不需要 DSP/扬声器保护；但至少需要：正确的 MI2S SD 线、与 AFE 一致的 48k/S16 TDM、I2S delay、DCA/AMPE/PWDN 上电链、以及两颗 TFA 的槽位选择。后续若要用原厂容器恢复调音/保护，再考虑完整容器驱动。

---

## 4. 根因清单

| ID | 发现 | 证据 | 置信度 | 后果 |
|---|---|---|---|---|
| R1 | TERT_MI2S_RX 用了 SD0/GPIO134，原厂是 SD1/GPIO137；GPIO137 未 mux | overlay16 fragment@101 `rx-lines=0x02`；base DTS `tert_mi2s_sd1_active=gpio137`；mainline `q6afedai` 读 `qcom,sd-lines` 为线号数组；OnePlus 参考 `<1>` + gpio137 | **高（确定性）** | AFE 发 SD0，TFA 接 SD1；`aplay rc=0`、无报错、完全无声 |
| R2 | TFA 容器 96k/32-bit，主线 BE fixup 强制 48k/2ch/S16_LE，BCLK=1.536 MHz；`tfa9873.c` 无 `hw_params` | `sm8250.c:19,58-72,163-176`；`tfa98xx.cnt` init/stereo 位；`tfa9873.c` 无 TDM/采样率按流更新 | **高（确定性）** | 修好 SD1 后仍可能无声/失真；ALSA 不报错 |
| R3 | `tfa9873.c` 没有设置 I2S `TDMDEL`，没有显式置 `TDMSPKE`/`TDME`/`TDMSLOTS`，也没有原厂状态机的 CLKS 等待/RST/I2CR 流程 | 容器只写 TDMNBCK/SLLN/SSIZE/TDMDCE 等；LMI `tfa9874_set_fmt` 设 `TDMDEL`；LMI/OnePlus 驱动 init 置 `TDMSPKE`；stock 状态机有 I2CR/RST/CLKS | 中高 | TDM 帧对齐/接收使能/状态机不确定，可能无声或错位 |
| R4 | 清 `CFE|AMPC` 是 TFA9894/TFA2 位，不是 TFA9874 定义 | TFA9874 字段头（`tfa9873-downstream.patch`）只有 PWDN/I2CR/AMPE/DCA/INTP/BYPOCP/TSTOCP；TFA2 RFC 才定义 CFE bit2/AMPC bit6；LMI 驱动不清这两位 | **高（定义错误）** | 可能破坏 SYS_CTRL0 其他位/上电链；至少是无依据改动 |
| R4b | `tfa9873.c` 在 stereo 播放时无条件拉高 GPIO127 spk-sw | 原厂 `tfa98xx_mute()` 反汇编：仅 handset profile index 1 输出 1，stereo(0) 输出 0；mute/stop 输出 0 | **高** | stereo 路径被置于 handset 开关状态，可能无声或误切换功放 |
| R5 | 两颗 TFA 的 TDMSPKS 不同（top=0，bottom=1）；通用 LMI 驱动固定 0 | 容器 init 0x26 位域；`tfa9874.c:378` 固定 0；OnePlus `sound-channel`→`TDM_CFG6.SPKS` | **高（对最终立体声）** | 若直接换 LMI 驱动，两片都取 slot0，可能单声道/两只同声道 |
| R6 | WCD micbias 写成 1.8 V，原厂是 2.75 V | overlay16 `0xabe`；当前 munch DTS:74-77 `<1800000>`；LMI 也是 2.75 V | **高（数值不符）** | 模拟麦偏置不足，可能无声/很小/失真 |
| R7 | 当前 #82 无 ADSP 固件，声卡根本没注册 | #82 final initramfs；`/proc/asound/cards` 空；dmesg `adsp.mbn failed -2`、`MultiMedia1: error getting cpu dai name` | **高** | GNOME 仅虚拟输出；这是当前现场状态，不是 TFA 驱动问题 |
| R8 | 没有 munch 专用 UCM/PipeWire profile；现有 `Qualcomm/sm8250/HiFi.conf` 是 RB5 WSA | 手机 `/usr/share/alsa/ucm2/Qualcomm/sm8250/HiFi.conf` 用 WSA_CODEC_DMA；`wpctl` 无 ALSA device | 高 | 声卡出现后 GNOME 也不会自动选对 TFA/WCD 路由；麦克风不显示 |
| R9 | `no-pcm`、`q6apm/q6prm`、`swr2 1` 等被误列为缺口 | `common.c:299-303` 自动 no_pcm；SM8250 用 legacy q6，无 GPR/q6apm；mainline swr2 端口数未改，index 0 正确 | 高 | 不要浪费时间改这些；不是无声原因 |

### 4.1 为什么 R1+R2 会导致“看似一切正常”

- `aplay` 的 rc=0 只说明 ALSA 接受并消费了 PCM 数据、AFE 没有报错；不保证信号到了 TFA 的物理输入脚。
- AFE 的 `q6afe_i2s_port_prepare()` 在 `sd_line_mask=BIT(0)` 时合法地选择 SD0；它不知道板级把 TFA 接在 SD1。
- 即使数据线正确，TFA 仍按 96k/32-bit 配置等待 6.144 MHz 级的帧，而 AFE 给的是 48k/16-bit/1.536 MHz 的帧；TFA 不会通过 I2C 报“我听到错误速率”，只是不输出。
- 因此“DAPM On、GPIO127 高、寄存器看似写入、aplay rc=0”都不等于声学成功；stereo 时 GPIO127 反而应为低。必须同时检查 SD1 pinmux/AFE 配置和 TFA 的 AUDFS/TDM 配置是否匹配。

### 4.2 为什么 WSA 路线必须永久放弃

- 原厂 `wsa-macro@3240000` 是 `disabled`，WSA881x 节点都在其下；munch 的实际功放是 TFA9874。
- 之前 WSA 的 DAPM/控件“看起来能开”只是因为软件模型允许；物理扬声器并不经过 WSA。继续调 WSA 只会制造“已消费、无声音”的假象，并占用 GPIO26/127 等资源。
- 本报告之后不再建议启用 WSA；`wsamacro`/`swr0` 保持 disabled。

---

## 5. 其他移植项目对照

### 5.1 OnePlus 8T/8 Pro（`nura-sm8250-linux-community-ref`）—— 最接近的双 TFA + TERT 参考

- `arch/arm64/boot/dts/qcom/sm8250-oneplus-common.dtsi`：
  - 两颗 `nxp,tfa9874` @ 0x34/0x35，`sound-channel=<0>/<1>`，`sound-name-prefix="Top Speaker"/"Bottom Speaker"`；
  - `&q6afedai dai@20`：`reg=<TERTIARY_MI2S_RX>`，**`qcom,sd-lines=<1>`**；
  - `&tert_mi2s_active` 追加 `data1-pins`：`gpio137`、`mi2s2_data1`、drive-strength 8、bias-disable、output-high；
  - speaker DAI link：CPU `TERTIARY_MI2S_RX`、platform `q6routing`、两个 TFA codec；不写 `no-pcm`（自动 BE）。
- `sound/soc/codecs/tfa987x.c`：
  - 支持 TFA9872/9873/9874（revision 白名单只有 `0x0c74` 等，若 munch 是 `0x0a74/0x0b74` 会被 `-ENODEV` 拒绝）；
  - DAI 固定 48 kHz / S16_LE / 1-2ch；
  - `sound-channel` 写 `TDM_CONFIG6.TDMSPKS`（解决双 TFA 槽位）；
  - 初始化 TDM 16-bit、TDMSPKE=1、DCA 由 DCDC setup 处理；没有 reset-gpios/spk-sw 支持，DCDC 属性缺省时还有未初始化变量风险。
- 结论：**DTS 写法是最贴近 munch 的已验证模板**；`tfa987x.c` 可借 `sound-channel` 和 48k/S16 的 TDM 配置，但整体不能直接当 munch 成品（revision/reset/spk-sw 不足）。Nura wiki 将 OnePlus 8T 的 Speakers 标为可用、Audio 标为 partial；这是外部状态，不是本机证据。

### 5.2 LMI（`xiaomi-k30-pro-lmi-kernel-community-ref`）—— 最完整的 TFA 驱动与 WCD 麦克风参考

- `sound/soc/codecs/tfa9874.c`：
  - 按 revision `0x0a74/0x0b74/0x0c74` 写初始化序列；
  - DAPM：`POWER`（PWDN 反相）、`DCA`、`TDM`（TDM_CONFIG0 bit4）、`AMPE`、`AIFIN`；
  - `set_fmt()` 处理 I2S `TDMDEL`/时钟反相；`hw_params()` 写 AUDFS 和 TDM bitwidth/slots；
  - 硬件复位 GPIO；支持 8k-96k、S16/S24/S32、1-4ch。
  - 缺陷：`TDMSPKS` 永远写 0（单声道假设）；没有 `spk-sw-gpios`/`sound-channel`；不使用容器。
- LMI DTS：单 TFA @0x34、PRI_MI2S_RX、`sd-lines=<0>`、`&swr2 1`（因为它改了 dtsi 端口数）；WCD938x micbias 2.75 V；有 WCD 麦克风/耳机实际验证记录（AMIC1/AMIC5 48k/S16 录音非零），但主扬声器物理损坏，**不能作为 TFA 声学成功证据**。
- LMI 用户态：`lmi/rootfs/audio/usr/local/bin/lmi-audio-pulse-setup` 是实机用过的 PipeWire-Pulse 逻辑设备脚本，可参考其路由切换方式；UCM 文件本体不在仓库。
- LMI bringup 文档：WirePlumber 探测时会把所有 FE→BE 路由放进 `SectionVerb.EnableSequence`，否则任一 PCM 打不开会导致整个 HiFi profile 被丢弃（只剩 auto_null）。这对 munch 写 UCM 很关键。

### 5.3 mainline `sm8250-mtp` / 其他 SM8250

- `sm8250-mtp` 用 WCD938x + WSA881x，没有 TFA；但其 WCD938x DAI link、`q6routing`、`q6asm`、WCD UCM 片段是主线基础设施参考。
- 不要照抄它的 WSA 扬声器 link；munch 的 WSA 已禁用。
- `no-pcm` 在 `qcom_snd_parse_of()` 里由 platform+codec 自动设置；不需要手写。
- SM8250 不使用 `q6apm/q6prm`（GPR/AudioReach，仅 SM8450+ 等）；当前 `sm8250.dtsi` 的 legacy `q6core/q6afe/q6asm/q6adm/q6routing` 已齐全。不要加 `qcom,q6apm`/`qcom,q6prm` 或 `qcom,smd-channels`。

### 5.4 其他 munch 移植

- `nura-munch-experimental-ref`：音频 DTS/UCM/asound.state 基本是 alioth 的 CS35L41 复制，实机只有 `cs35l41 ENXIO` / `No soundcards`；不可当参考。
- `baredroid-munch-community-ref`：无音频（`SND_SOC_QCOM` 未开），DTS 音频块也是 alioth 复制。
- `woa-xiaomi-munch-community-ref`：无音频实现。
- 所以“参考其他 munch 移植”这条路的结论是：**munch 社区移植没有可用音频；应参考 OnePlus 8T 的 TFA/TERT 硬件同构和 LMI 的 WCD/麦克风实现，而不是 nura-munch/baredroid 的音频块。**

### 5.5 上游 TFA 驱动/RFC 的边界

- 主线 7.3.10 只有 `tfa9879.c`、`tfa989x.c`，不支持 TFA9874。
- Patchew 2026-12-13 的 `tfa9873.c` 候选是当前本地容器驱动的基础；它不是 upstream 成品，仍需修 TDM/帧格式。
- 2026-08-02 的 TFA2 RFC 是给 TFA9894（OnePlus 6T）的；其中 `CFE/AMPC`、TDM 寄存器位布局和 TFA9874 不同。**不能把该 RFC 的 CFE/AMPC 清除逻辑套到 TFA9874**。TFA9874 的字段头明确只有 PWDN/I2CR/AMPE/DCA/INTP/BYPOCP/TSTOCP，没有 CFE/AMPC。

---

## 6. 对 04:00 交接文档的修正

| 交接文档中的说法 | 本次审计的修正 |
|---|---|
| munch 扬声器不是 WSA，是 TFA9874 x2 + TERT_MI2S | **正确**；补充：TFA DAI link 符号名带 `pri_mi2s` 但实际 CPU DAI 是 `msm-dai-q6-mi2s.2`（TERT） |
| 原厂 static overlay 写 `TERT_MI2S_RX`，所以主线路由是 TERT | **正确**；补充：RX 数据线是 **SD1/GPIO137**，不是 SD0；当前 DTS 选错线 |
| `tfa9873.c` “没有显式 TDM 配置，应该换 LMI 驱动” | 不准确。容器 init 实际写了 TDMNBCK/SLLN/SSIZE/DCA/TDMDCE 等（TDME/TDMSPKE 未写，依赖 POR/需显式补）；真正问题是它写的是 96k/32-bit，而主线 BE 是 48k/16-bit；并且缺 TDMDEL/TDMSPKE。换 LMI 驱动也需要同时修 SD1/GPIO137 并补 `sound-channel`，且会丢容器 per-device 配置 |
| TFA2 RFC 说清 `CFE/AMPC`，所以本地也清 | **错误适用**。TFA9894/TFA2 才有 CFE bit2/AMPC bit6；TFA9874 字段表没有这两位。撤回该改动 |
| 下一步先换 LMI `tfa9874.c`，按 48k/16 或 96k/32 验证 | 48k/16 是主线当前唯一可行格式；96k/32 需要先改 `sm8250.c` 的 BE fixup/BCLK，并且 FE q6asm 当前没有 S32_LE。LMI 驱动还必须补双 TFA 的 `sound-channel`，否则只能单声道/两只同声道 |
| 用 `audio_platform_info.xml` 判断扬声器/麦克风 | 通用文件是 WSA 干扰项；生效的是 **`audio_platform_info_intcodec.xml`**（speaker=TERT_MI2S_RX，capture=TX_CDC_DMA_TX_3） |
| 参考 LMI 时把 `&swr2` 改 1 | mainline dtsi 未改端口数，`&swr2 0` 才正确；不要只改 index。只有连同 dtsi 端口数一起改才有意义 |
| 需要 `no-pcm` / q6apm/q6prm | 不需要。`qcom_snd_parse_of` 自动设 BE `no_pcm`；SM8250 用 legacy q6，不需要 q6apm/q6prm |
| 当前 GNOME 虚拟输出是 PipeWire/UCM 问题 | #82 的直接原因是 final initramfs 没有 ADSP 固件，声卡未注册；先恢复 audio initramfs，再谈 UCM |

---

## 7. 建议的修复路线（按阶段，不盲试）

### 阶段 0：冻结现场与可回滚基线

1. 保留当前 #82 的 `slot-a-pd18w` boot/vendor_boot 和哈希（boot `fd15aea5…`、vendor `87404f09…`）；确认 `fastboot getvar current-slot` 为 a，若为 b 先 `fastboot --set-active=a`。
2. 保留 `artifacts/enhancement-round/slot-a-audio-12` 和 `audio` initramfs，不要把 WSA 版本刷回。
3. 任何音频测试都必须使用**与内核同一次构建的模块**，不要混用当前 rootfs 中 #85 去 BTF 的模块；构建后重新安装匹配模块。
4. 不在这一阶段改电压/电流/增益/boost；只用原厂有据的 GPIO、复位、采样率、TDM、micbias 数值。

### 阶段 1：先修 SD1/GPIO137（单变量、必须做）

DTS 改动（示意）：

```dts
&q6afedai {
    dai@20 {
        reg = <TERTIARY_MI2S_RX>;
        qcom,sd-lines = <1>;   /* stock rx-lines=0x02 → SD1 */
    };
};

&tert_mi2s_active {
    data1-pins {
        pins = "gpio137";
        function = "mi2s2_data1";
        drive-strength = <8>;
        bias-disable;
        output-high;          /* OnePlus 同构参考；stock active 只要求 mux+8mA */
    };
};
```

- 也可以直接把 `&sound pinctrl-0` 指向一个包含 GPIO133/135/137 的专用状态；不要删除原 GPIO134 的 mux（保留无妨）。
- 验证目标：`/sys/kernel/debug/pinctrl/.../pinconf-pins` 中 GPIO137 为 `mi2s2_data1`；`q6afedai` 的 `sd_line_mask=BIT(1)`；播放时 AFE 使用 SD1。
- 注意：只做这一项仍可能无声，因为 R2/R3 仍在；这一步是验证物理数据线，不是最终成功判据。

### 阶段 2：修复 TFA 驱动与帧格式（优先保留容器驱动）

原厂驱动审计补充了两个关键事实（见 `artifacts/audio-audit-stock-modules/` 与 NXP 公开 TFA9874 DIN v6.5.5 驱动）：

- **0x34 是 RCV（顶部 receiver/听筒功放），0x35 是 SPK（底部主扬声器功放）**。容器 device 名、machine 的 codec prefix 都是 `RCV`/`SPK`。原厂 `TFA Profile` 共用 index：stereo(0) 两颗都 stereo；handset(1) 时 RCV=handset、SPK=powerdown.standby；left/right 同理。当前只做 stereo 即可，但不要把所有寄存器配置都无差别套给两颗。
- **GPIO127 spk-sw 在 stereo 时应为低，只有 handset（profile index 1）才拉高。** 原厂 `tfa98xx_mute()` 反汇编显示：unmute 时仅 `tfa98xx_mixer_profile==1` 才把 GPIO127 输出 1，否则输出 0；mute/stop 输出 0。当前 `tfa9873.c` 在 power_on 无条件拉高 GPIO127，对 stereo 是错的。
- 原厂容器里没有 DSP 固件（唯一 patch 是 6 字节 dummy/版本检查，没有实际代码）；原厂驱动仍执行一套状态机：`0x00=0x0002`(I2CR) → `0x90.RST=1` → 解锁 key1/key2 → per-rev init → 容器 device bitfields → profile bitfields → `SBSL=0, MANSCONF=1, PWDN=0` → 轮询 `0x11.CLKS` → coldboot/ACS → `RST=0` → `SBSL=1, AMPE=0` → 两个设备都 ready 后 `AMPE=1`；停止时先 `PWDN=1` 再 `AMPE=0`。
- 原厂**没有**清 `CFE/AMPC`；TFA9874 的字段表也没有这两位。当前清除动作没有原厂依据（可能是无害的 reserved 写，也可能影响状态机），不要把它当作修复步骤；应先撤回或至少用读回/实验确认。
- 原厂 AFE 是 96k/S32_LE/2ch（BCLK=6.144 MHz、WS=96k）；FE PCM 缺省约束为 S16_LE，由 ADSP/AFE 转换。当前主线机器驱动把 TFA BE 强制为 48k/S16，因此**原厂 96k/S32 不能在当前主线直接成立**；下面先给最小可行的 48k/S16 适配，之后再考虑恢复 96k/S32。

#### 路线 A（推荐）：保留 `tfa9873.c` 容器驱动，补原厂初始化与 48k/S16 适配

理由：munch 的双 TFA 槽位、DCDC、增益和 per-device 调音都在容器里；`tfa9873.c` 已按 I2C 地址应用 0x34/0x35 各自的 device list，换成 LMI 单实例驱动会丢失这些。建议在现有驱动上做以下有依据的修改：

1. **修 GPIO127 语义**：`tfa9873_power_on()` 不再无条件 `gpiod_set_value_cansleep(tfa->spk_sw, 1)`；stereo 默认保持 0（或按原厂仅在 handset profile 拉高）。同时按原厂把 `smartpa_spk_sw` 的 drive-strength 对齐到 16 mA；默认状态保持低/输入下拉。
2. **补原厂 TDM/状态机关键位**：
   - `TDM_CONFIG3.TDMSPKE=1`（0x23 bit0；容器未写，靠 POR；显式置 1 无害）。
   - `TDM_CONFIG0.TDME=1`（0x20 bit4；容器未写，靠 POR；显式置 1）。
   - `TDM_CONFIG1.TDMSLOTS=1`（0x21 bits3:0，2 slots）；原厂容器没写，但 2 声道需要；LMI 的 `hw_params` 会显式写。
   - I2S `TDMDEL=1`（0x21 bit14）；原厂靠 POR，未确认；按 LMI/OnePlus 参考显式置 1，避免 I2S 左对齐。
   - 在清 PWDN 后轮询 `0x11 bit7 (CLKS)` 再置 AMPE=1；原厂有，当前驱动缺。可选但更完整：按原厂做 `I2CR(0x00=0x0002)` → `0x90.RST=1` → 初始化 → `RST=0` 的状态机。注意：stock 通用状态机会写 `0x00 bit5 (SBSL)`，但 TFA9874 字段表没有定义 bit5；不要把 SBSL 当作必需项或成功判据，先不硬加。
   - 注意：原厂 `TDM_CONFIG3.TDMDCE=1`（stereo），不要像 LMI 那样清 0；DCA 直接控制 DCDC 可以后置验证。
3. **加 `hw_params`/`set_fmt` 的 48k/S16 覆盖**：主线 BE 会把 TFA link 参数固定为 48k/2ch/S16_LE；在 `hw_params` 中按 `params_rate/width/channels` 写：
   - `AUDIO_CTR.AUDFS=8`（48k）
   - `TDM_CONFIG0.TDMNBCK=0`（16-bit slot）
   - `TDM_CONFIG1.TDMSLOTS=1, TDMSLLN=15, TDMBRMG=0`
   - `TDM_CONFIG2.TDMSSIZE=15`
   - 保留容器按地址写入的 `TDM_CONFIG6`（0x34 TDMSPKS=0，0x35 TDMSPKS=1），不要覆盖槽位。
   - 这样 BCLK 1.536 MHz（48k×2×16）与 AFE 一致。若不加 `hw_params`，容器仍会停留在 96k/32-bit，修好 SD1 后仍然不匹配。
4. **`set_fmt`**：对 I2S 设 `TDMCLINV=0`、`TDMDEL=1`；当前 `tfa9873_set_fmt` 只校验，不写这些位。
5. **可选：`pcm_sample_format`/DAI 约束**：原厂 FE 默认 S16_LE；主线 TFA DAI 已支持 S16/S24/S32，先保持宽松即可。不要用原厂 `pcm_sample_format=3` 的动态宽度模式，它会覆盖容器静态 TDM 设置。
6. **命名**：两个 TFA 节点加 `sound-name-prefix`（`SpeakerTop`/`SpeakerBottom` 或 `Top Speaker`/`Bottom Speaker`）便于 DAPM 调试；两个同 DAI 名通常可由 phandle 绑定，如遇 no DAI 再按 I2C 地址区分 DAI 名。
7. **保留 per-device 容器**：不要改成 LMI 的硬编码 init；不要把 `stereo` 换成不存在的 `speaker`；不要照抄 `TFA Profile=Powerdown`（枚举中不存在，默认 index 0=stereo）。

48k/S16 预期寄存器（用于验证；先读回再改，不要盲写）：

- `SYS_CTRL0 (0x00)`：PWDN=0，DCA=1，AMPE=1；`0x90.RST=0`；CFE/AMPC/SBSL 不要作为必需判据（字段表未定义）。
- `AUDIO_CTR (0x02)`：AUDFS=8（48k），DPSA=0；容器里的 REFCKEXT=1、FRACTDEL=22 等保留。
- `TDM_CONFIG0 (0x20)`：TDME=1，TDMNBCK=0（16-bit），TDMCLINV=0。
- `TDM_CONFIG1 (0x21)`：TDMSLOTS=1（2 slots），TDMSLLN=15，TDMBRMG=0，TDMDEL=1（I2S）。
- `TDM_CONFIG2 (0x22)`：TDMSSIZE=15。
- `TDM_CONFIG3 (0x23)`：TDMSPKE=1，TDMDCE=1（stereo），TDMVSE=0。
- `TDM_CONFIG6 (0x26)`：0x34 TDMSPKS=0 / 0x35 TDMSPKS=1（容器/地址决定，不要用同一值）。
- `SYS_CTRL1 (0x01)`：MANSCONF=1。
- `0x11.CLKS=1`（bit7）；`0x04.REFCKEXT=1`；`0x90.RST=0`。

#### 路线 B（备选/快速验证）：LMI `tfa9874.c` + 双 TFA 扩展

若想先用一个较完整的 DAPM 驱动验证硬件，可临时用 LMI `tfa9874.c`；但它不是 munch 的成品：

1. 增加 `sound-channel` 读取并写 `TDM_CONFIG6.TDMSPKS=channel`（0x34=0、0x35=1）；LMI 原版固定 0，会让两片都取 slot0。
2. 增加可选 `spk-sw-gpios`（仅 0x34）：**stereo 保持低**，不要照抄当前 `tfa9873.c` 的拉高。
3. 保留 reset、revision 表、`set_fmt` 的 `TDMDEL`、`hw_params` 的 48k/S16 TDM；它按 BE fixup 自动得到 48k/16。
4. 它会丢失容器的 per-device DCDC/增益/sense 配置（LMI init 只写 per-rev 16 条），所以只适合作为“先听声”验证；验证成功后应回到路线 A 的容器驱动。
5. 不要设置 `pcm_sample_format=3`；不要给 TFA 臆造 regulator；不要用 LMI 的 `PRIMARY_MI2S_RX`/`sd-lines<0>`/`&swr2 1`。

#### 之后（可选）：恢复原厂 96k/S32

如果最终要完全对齐原厂 AFE 96k/S32：需要修改 `sound/soc/qcom/sm8250.c` 的 `sm8250_be_hw_params_fixup()`（按 TFA/TERT link 放开 rate/format）和 `MI2S_BCLK_RATE`（改为按 rate×width×channels 计算，96k×32×2=6.144 MHz），并确认 q6asm FE 支持所需格式（当前 FE 仅 S16/S24）；同时 TFA 侧保留容器的 96k/32 配置。这是一个独立阶段，不要在首声验证中混做。

### 阶段 3：修复麦克风（WCD938x）

1. **先修 micbias**：把当前 munch DTS 的 `qcom,micbias1..4-microvolt` 从 `<1800000>` 改为 `<2750000>`（与 stock overlay16 `0xabe`、LMI 一致）。这是确定性数值错误。
2. 保留 `vdd-buck/rxtx/io = vreg_s4a_1p8`、`vdd-mic-bias = vreg_bob`、reset GPIO32；VA macro `vdd-micb-supply = vreg_s4a_1p8`、`qcom,dmic-sample-rate=<600000>`；`lpass_tlmm`/`rxmacro`/`txmacro`/`vamacro`/`swr1`/`swr2` 保持 okay。
3. 先不用 UCM，直接用 ALSA mixer 验证主麦（AMIC1）：
   - 通过 `amixer -c0 sget 'TX DEC0 MUX'` 等确认控件名；mainline 的 q6routing capture mixer 名称是 `MultiMedia1 Mixer TX_CODEC_DMA_TX_3`（**CODEC**，不是原厂 XML 的 CDC）；mainline 也没有下游的 `TX_CDC_DMA_TX_3 Channels/Format/SampleRate` 控件，BE 参数由 hw_params/fixup 决定。
   - `TX DEC0 MUX` = `SWR_MIC`
   - `TX SMIC MUX0` = `ADC0`
   - `TX_AIF1_CAP Mixer DEC0` = 1
   - `ADC1_MIXER Switch` = 1
   - `ADC1 Switch` = 1
   - `TX0 MODE` = `ADC_NORMAL`
   - 不要尝试设置下游的 `TX_CDC_DMA_TX_3 Channels` 控件（mainline 不存在）；用 `arecord -c 2` 或 UCM 的 `CaptureChannels` 让 BE 使用 2ch（BE fixup 强制 2ch）。
   - `MIC BIAS1` 由 DAPM 自动开（检查 `amixer -c0 sget 'MIC BIAS1'` 或 DAPM 状态）
   - 打开对应 capture FE 到 `TX_CODEC_DMA_TX_3` 的 q6routing mixer（例如 `MultiMedia1 Mixer TX_CODEC_DMA_TX_3`；用 `amixer -c0 contents | grep -E 'Mixer TX_CODEC_DMA_TX_3'` 查；不要凭记忆写 FE 编号）。
   - 用 `arecord` 录 48k/S16 mono/stereo，检查样本非零、RMS 随拍手/说话变化；静音/恒定值不等于成功。
4. 验证副麦（AMIC5）：在 AMIC1 成功后再做；设置 `HDR34 MUX=NO_HDR34`、`ADC4 MUX=INP5`、`ADC4_MIXER Switch=1`、`ADC4 Switch=1`、`TX3 MODE=ADC_NORMAL`，并选择 `TX SMIC MUX0=ADC3`（或 stock 两路 DEC 配置）。不要同时改多个控件，先用单路录到非零。
5. 耳机/USB-C 麦（AMIC2）和 headset jack 是后续；需要 `ADC2 MUX=INP2`、`HDR12 MUX=NO_HDR12`、`ADC2_MIXER Switch=1`、`ADC2 Switch=1`，并考虑 FSA4480/USB-C 音频切换；不是主麦第一优先。
6. DMIC/VA capture 不做；VA macro 只保留时钟角色。不要为了“多一个输入”启用 DMIC 路径，它不在生效 capture 配置里。

### 阶段 4：UCM / PipeWire / GNOME

目标：声卡出现后，GNOME 声音设置显示真实 `Speaker` 输出和 `Microphone` 输入，而不是虚拟输出。

1. 先确认声卡名称（当前 DTS model 是 `xiaomi-munch-WCD9380-TFA9874`；用 `cat /proc/asound/cards` 看实际 card id）。
2. 新建 munch 专用 UCM2 配置（例如 `/etc/alsa/ucm2/Qualcomm/sm8250/munch-HiFi.conf` 或合适的 `conf.d` 入口），不要使用 RB5 `HiFi.conf`（它是 WSA8815 + VA DMIC）。
3. UCM 关键设计：
   - 三条 FE→BE 路由放在 `SectionVerb.EnableSequence`（LMI WirePlumber 实测经验）：TFA 播放 `TERT_MI2S_RX Audio Mixer MultiMedia1`、WCD 播放 `RX_CODEC_DMA_RX_0 Audio Mixer MultiMedia?`、WCD 采集 `MultiMedia? Mixer TX_CODEC_DMA_TX_3`（mainline 是 CODEC，不是 CDC）；具体 FE 编号以 `amixer -c0 contents` 和实际 PCM 列表为准。
   - `SectionDevice."Speaker"`：`PlaybackPCM` 指向 TFA 对应的 FE（MM1），`PlaybackPriority`；设备级只放 codec/amp 控件（TFA 的 DAPM 自动上电，不需要手写 TFA Profile；如果使用路线 A 的容器驱动，可在设备 Enable 时设置 profile/相关 mixer）。
   - `SectionDevice."Mic"`：`CapturePCM` 指向 capture FE（mainline 通常是 MM2/MM3，按 `arecord -l` 确认）；EnableSequence 引用 `/codecs/wcd938x/AnalogMic1EnableSeq.conf` 并设置 TX DEC0/SMIC MUX0/AIF1_CAP Mixer/TX_CODEC_DMA_TX_3/MIC BIAS1 路由；DisableSequence 反向关闭。
   - 可再加 `Mic5`（副麦）作为独立输入设备，使用 `AnalogMic5EnableSeq.conf` + TX SMIC MUX0=ADC3/ADC4 MUX=INP5。
4. 安装后重启 `wireplumber`/`pipewire`（或注销重登），用 `wpctl status` 检查 Sinks/Sources 是否出现真实设备；用 `pactl list short sinks/sources` 交叉验证。
5. 如果 WirePlumber 因任一 PCM 打不开而丢弃整个 profile（只剩 auto_null），回到 LMI 经验：把三条 FE→BE 路由移入 SectionVerb，并检查 PCM 设备编号。

### 阶段 5：验证矩阵与回滚

至少验证：

| 测试 | 判据 |
|---|---|
| 声卡注册 | `/proc/asound/cards` 出现 munch 卡；`aplay -l`/`arecord -l` 有 PCM |
| 扬声器左/右 | 48k/S16 stereo 测试音；左右声道分别听/录制；确认 0x34 RCV / 0x35 SPK 与左右槽位符合容器（0x34 TDMSPKS=0、0x35 TDMSPKS=1） |
| TFA 状态 | DAPM `POWER/DCA/TDM/AMPE` On；寄存器 0x00/0x02/0x20/0x21/0x22/0x23/0x26 与上表一致；GPIO137 为 mi2s2_data1；GPIO127 在 stereo 播放时为低（仅 handset 为高） |
| 主麦 | AMIC1 capture 48k/S16 非静音，拍手/说话 RMS 明显变化；不是恒定 0/噪声 |
| 副麦 | AMIC5 capture 非静音；与主麦可区分 |
| GNOME | 声音设置出现真实 Speaker 和 Microphone（不是虚拟输出） |
| 播放+录音 | 先分别成功，再测同时播放/录音（可后置） |
| 回滚 | 失败时恢复 #82 boot/vendor_boot，确认 slot a 和 WiFi/蓝牙仍可用 |

---

## 8. 立即可做的下一步（建议顺序）

1. **不要先改 96k/S32。** 先按阶段 1 + 路线 A 做一版候选：DTS SD1/GPIO137 + 修好的容器 `tfa9873.c`（补 TDME/TDMSPKE/TDMSLOTS/TDMDEL、48k/S16 hw_params、GPIO127 stereo 低、CLKS 等待），保持主线 48k/S16 BE。若只想快速听声，可临时用路线 B 的 LMI 驱动并补 `sound-channel`，但它不是最终方案。这样每个失败点都可归因：
   - 若无卡：查 initramfs/ADSP/module；
   - 若有卡、aplay 成功但无声：先看 GPIO137 是否 mux、`qcom,sd-lines` 是否 `<1>`，再看 TFA DAPM/寄存器；不要回 WSA。
2. 如果出声但只有一边/声道不对：只检查容器/驱动的 `TDMSPKS`（0x34=0、0x35=1）或 LMI 的 `sound-channel`，不要动 AFE。
3. 扬声器确认后，再单独改 micbias 2750 mV 并做 AMIC1 capture；之后再做 UCM/PipeWire。
4. 最后才考虑把容器调音/保护合并进驱动，或改 `sm8250.c` 恢复原厂 96k/S32。

### 关键验证命令

```bash
uname -a
cat /proc/asound/cards
aplay -l
arecord -l
dmesg | grep -E 'adsp|apr|q6core|q6afe|q6asm|q6adm|snd-sm8250|soundwire|rxmacro|txmacro|vamacro|tfa|deferred'
cat /sys/kernel/debug/devices_deferred

# 播放路由（名称以 amixer -c0 contents 为准）
amixer -c0 cset name='TERT_MI2S_RX Audio Mixer MultiMedia1' 1
aplay -D hw:0,0 -f S16_LE -r 48000 -c 2 -v /path/test48k_s16.wav

# TFA 状态
cat /sys/kernel/debug/regmap/3-0034/registers | head -80
cat /sys/kernel/debug/regmap/3-0035/registers | head -80
cat /sys/kernel/debug/asoc/<card>/dapm/...   # 实际路径以系统为准

# 采集（先找对 capture PCM 编号）
amixer -c0 contents | grep -E 'TX |ADC|MIC BIAS|TX_CODEC_DMA_TX_3|MultiMedia.*Mixer'
arecord -D hw:0,1 -f S16_LE -r 48000 -c 1 -d 5 /tmp/mic.wav
# 检查 /tmp/mic.wav 不是静音；可用 sox/statistics 或脚本计算 RMS
```

---

## 9. 未解问题 / 需要实机确认的点

1. munch 两颗 TFA9874 的实际 revision（0x0a74/0x0b74/0x0c74）；决定 LMI 初始化序列分支。可在 `/sys/bus/i2c/devices/3-0034` probe 日志或读 0x03 得到。
2. 0x34 RCV / 0x35 SPK 与左右扬声器的对应；容器槽位给出 0x34 TDMSPKS=0、0x35 TDMSPKS=1，但声学左右需实测。
3. GPIO127 spk-sw 的时序/极性：原厂 TFA 驱动在 stereo 时输出低，仅 handset（profile index 1）输出高；base DTS 的 active=output-high 是 WSA 遗留。当前 tfa9873 的无条件拉高需要改成 stereo 低，并把 drive-strength 对齐到 16。
4. `TDM_CONFIG3.TDMSPKE` 复位默认值；建议像 LMI/OnePlus 驱动一样显式置 1，而不是依赖容器默认。
5. WCD938x 麦克风在 munch 上是否还需要 LMI bringup 的 `sdw.c`/`wcd938x gnd_det_en`/`wcd-mbhc LINEOUT` 修复：这些是耳机插拔/多 PA 共享 IRQ 的修复，主麦不一定需要；先做基本 AMIC1 capture，若出现 unbalanced/零数据再评估。
6. `&swr2 0` 与 mainline dtsi 配套正确；若未来修改 `sm8250.dtsi` 的 SoundWire 端口数，必须同步检查 DAI index，不要单独改成 1。
7. UCM 的 PCM 编号/控件名需以实际声卡为准（MM1/MM2/MM3 的分配和 card id）。
8. 原厂 TFA 容器中的 `stereo` profile 的 96k/32 位域与主线 48k/16 的差异，最终需要决定“保持主线 48k/S16 + 通用调音”还是“改机器驱动恢复原厂 96k/S32 + 容器调音”；两者不要混做。

---

## 10. 证据索引

- 原厂 DTB/overlay：`artifacts/enhancement-round/stock-dtbo-b/overlay-16.dts`
  - WSA disabled：约 14217 行
  - TERT MI2S：fragment@101，约 14504-14511 行（`rx-lines=0x02`）
  - TFA 节点：fragment@115，约 14870-14910 行
  - WCD938x/micbias：约 14279-14310 行
- 原厂 base DTS：`artifacts/enhancement-round/stock-vendor-boot-b-base.dts`
  - TERT pinctrl sd0/sd1：约 12414-12485 行
  - GPIO127 speaker switch active/sleep：约 12519-12549 行
- 原厂 vendor XML：
  - `artifacts/enhancement-round/stock-vendor-etc/mixer_paths_overlay_static.xml`
  - `artifacts/enhancement-round/stock-vendor-etc/audio_platform_info_intcodec.xml`（生效版本，本轮已复制到工作区）
  - `artifacts/enhancement-round/stock-vendor-etc/audio_platform_info.xml`（通用 WSA 版，干扰项）
  - `artifacts/enhancement-round/stock-vendor-etc/mixer_paths.xml`
- 原厂 TFA 容器：`artifacts/enhancement-round/stock-vendor-etc/tfa98xx.cnt`
- 原厂 TFA 模块/机器驱动：`artifacts/audio-audit-stock-modules/`，README 和 SHA256SUMS 已写入
- 当前主线 DTS：`D:\GitHub\linux-7.3.10\arch\arm64\boot\dts\qcom\sm8250-xiaomi-munch.dts`
  - `q6afedai`：约 1090-1103 行
  - `&sound`：约 1132-1180 行
  - `wcd938x`：约 67-87 行（micbias 74-77 行）
  - TFA 节点：约 1491-1515 行
- 主线机器驱动：`D:\GitHub\linux-7.3.10\sound\soc\qcom\sm8250.c`
  - `MI2S_BCLK_RATE`：19 行
  - `sm8250_be_hw_params_fixup()`：58-72 行
  - TERT 启动设置：99-106 行
  - `sm8250_add_be_ops()`：163-176 行
- 当前本地 TFA 驱动：`D:\GitHub\linux-7.3.10\sound\soc\codecs\tfa9873.c`
  - CFE/AMPC 定义：28-30 行
  - power_on：132-165 行
  - set_fmt/DAI ops：218-243 行
  - container 解析：313-355 行
- LMI 参考：
  - `D:\GitHub\xiaomi-k30-pro-lmi-kernel-community-ref\sound\soc\codecs\tfa9874.c`
  - `D:\GitHub\xiaomi-k30-pro-lmi-kernel-community-ref\arch\arm64\boot\dts\qcom\sm8250-xiaomi-lmi.dts`
  - `D:\GitHub\xiaomi-k30-pro-lmi-bringup-ref\patches\0002-audio-wcd938x-tfa9874-lpass.patch`
  - `D:\GitHub\xiaomi-k30-pro-lmi-kernel-community-ref\lmi\docs\AUDIO_USAGE.md`
  - `D:\GitHub\xiaomi-k30-pro-lmi-kernel-community-ref\lmi\rootfs\audio\usr\local\bin\lmi-audio-pulse-setup`
- OnePlus 8T/8 Pro 参考：
  - `D:\GitHub\nura-sm8250-linux-community-ref\arch\arm64\boot\dts\qcom\sm8250-oneplus-common.dtsi`（717-735、977-987、1268-1277 行）
  - `D:\GitHub\nura-sm8250-linux-community-ref\sound\soc\codecs\tfa987x.c`
- 当前现场：
  - `artifacts/enhancement-round/audio-handoff-state.txt`
  - `artifacts/enhancement-round/audio-initial-state.txt`
  - `artifacts/enhancement-round/audio-pdr-boot.txt`
  - `artifacts/enhancement-round/slot-a-audio-12/`
  - `artifacts/enhancement-round/slot-a-pd18w/`（#82 回滚）
  - `artifacts/rootfs/k40s-ubuntu-26.04.1-disk-initramfs-audio.cpio.gz`

---

## 11. 一句话给下一次实现

> 先把 `TERT_MI2S_RX` 的 `qcom,sd-lines` 改成 `<1>` 并 mux GPIO137；再修容器 `tfa9873.c`（补 TDMSPKE/TDME/TDMSLOTS/TDMDEL、48k/S16 hw_params、CLKS 等待，GPIO127 在 stereo 保持低；删除无依据的 CFE/AMPC 清除），按主线 48k/S16 验证扬声器。不要把 LMI 单实例驱动当最终方案（它可作快速听声参考，但要补 sound-channel 且丢容器调音）。别再回 WSA。扬声器有声音后，把 WCD938x micbias 改成 2750 mV，按 AMIC1→AMIC5 顺序做 ALSA capture，最后写 munch 专用 UCM/PipeWire 配置。
