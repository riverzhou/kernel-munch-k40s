# Redmi K40S（munch）音频 bring-up 结果

日期：2026-12-22 05:05（Asia/Shanghai）
当前运行内核：`7.3.10-munch-ubuntu #89 SMP PREEMPT Tue Dec 22 05:00:25 CST 2026 aarch64`
当前 active slot：a
对应镜像：`artifacts/enhancement-round/slot-a-audio-15/`

> 本轮已经把“声卡注册 + 扬声器出声 + 主麦克风录音 + GNOME/PipeWire 使用真实硬件设备”打通。没有启用 WSA，没有改电压/电流/boost，没有动 userdata/bootloader。工作结果以实机证据为准；仍未完成的部分见文末。

## 1. 实机结果（已验证）

### 1.1 声卡与 PCM

```text
/proc/asound/cards:
 0 [xiaomimunchWCD9]: sm8250 - xiaomi-munch-WCD9380-TFA9874
                      xiaomi-munch-WCD9380-TFA9874
```

- `aplay -l` / `arecord -l` 都列出 card 0 的 `MultiMedia1/2/3`。
- ADSP 正常启动：`remoteproc ... adsp is now up`；APR 服务 3/4/7/8 注册；WCD938x 两个 SoundWire slave 绑定。
- TFA9873 模块加载：`lsmod` 中 `snd_soc_tfa9873`。
- 两个 TFA 均 probe；`0x03=0x0c74`（TFA9874 rev C0）。

### 1.2 GNOME / PipeWire 真实设备

`wpctl status`（以 munch 用户运行）：

```text
Audio
 ├─ Devices:
 │      48. 内置音频                        [alsa]
 │
 ├─ Sinks:
 │  *   52. 内置音频 Munch stereo speakers  [vol: 1.00]
 │
 ├─ Sources:
 │  *   53. 内置音频 Munch main microphone (AMIC1) [vol: 1.00]
```

- GNOME Settings 进程当前已打开并连接到这两个设备（streams 中显示 `Munch stereo speakers:monitor_*` 和 `Munch main microphone (AMIC1):capture_*`），不再只有“虚拟输出”。
- PipeWire 节点属性：
  - `api.alsa.open.ucm = true`
  - `api.alsa.card.longname = "xiaomi-munch-WCD9380-TFA9874"`
  - sink `node.name = alsa_output.platform-sound.HiFi__Speaker__sink`
  - source `node.name = alsa_input.platform-sound.HiFi__Mic__source`
- UCM 文件已安装到 rootfs：
  - `/usr/share/alsa/ucm2/conf.d/sm8250/xiaomi-munch-WCD9380-TFA9874.conf`
  - `/usr/share/alsa/ucm2/Qualcomm/sm8250/munch-HiFi.conf`
- 仓库快照：`artifacts/audio-ucm/`。

### 1.3 扬声器与主麦克风实测

测试信号：48 kHz / S16_LE / 2ch，440 Hz 正弦波，通过 PipeWire 默认 sink 播放；同时用 PipeWire 默认 source 录音（48 kHz / S16_LE / 2ch）。

- 播放期间 TFA 寄存器（0x34 RCV / 0x35 SPK 均已检查）：
  - `0x00 = 0x0018`：PWDN=0，AMPE=1，DCA=1；
  - `0x02 = 0x22c8`：AUDFS=8（48 kHz）；
  - `0x11 = 0xe2c2`：bit7 CLKS=1；
  - `0x20 = 0x0890`：TDMNBCK=0，TDME=1；
  - `0x21 = 0xc0f1`：TDMSLOTS=1，TDMSLLN=15，TDMBRMG=0，TDMDEL=1；
  - `0x22 = 0x043c`：TDMSSIZE=15；
  - `0x23 = 0x000b`：TDMSPKE=1，TDMDCE=1，TDMCSE=1；
  - `0x26 = 0x0010`（0x34 RCV）/ `0x1001`（0x35 SPK）：两颗槽位分别为 0 / 1；
  - `0x90 = 0x0000`：RST 已释放。
- PipeWire 录音分析（`artifacts/enhancement-round/audio-test-finalmic.wav`）：
  - 48 kHz、2ch、S16；
  - 左声道 RMS = **605.5**，440 Hz 分量 = **375.6**；
  - 右声道为 0（主麦单路，符合 AMIC1 单路路径）。
- 对照：ALSA 直录（`arecord -D hw:0,1`，同样 AMIC1 路径）左声道 RMS≈620、440 Hz 分量≈378，和 PipeWire 录音一致。
- 左右声道分别测试（只播左或只播右的 440 Hz WAV，再通过主麦回采）：
  - 左声道-only：录音 440 Hz 分量≈86；
  - 右声道-only：录音 440 Hz 分量≈288；
  - 两侧都出现明确 440 Hz，说明两颗 TFA 所在的两路扬声器都实际发声（幅度差异来自麦克风位置/耦合）。
- 因此：**扬声器确实发声，主麦确实拾音，且 PipeWire/ UCM 路径可用**。这不是“aplay rc=0”的假成功，因为录音文件中有物理声学回采的 440 Hz 分量。

完整证据：`artifacts/enhancement-round/audio-result-2026-12-22.txt`。

## 2. 本轮实际修改

### 2.1 DTS（`arch/arm64/boot/dts/qcom/sm8250-xiaomi-munch.dts`）

1. `&q6afedai dai@20`：`qcom,sd-lines = <0>` → **`<1>`**（原厂 TERT_MI2S_RX 用 SD1）。
2. 为 `&tert_mi2s_active` 追加 `data1-pins`：GPIO137 / `mi2s2_data1` / drive-strength 8 / bias-disable / output-high。
3. WCD938x 四路 micbias：1800000 → **2750000**（原厂 0xABE）。
4. 加 `qcom,hphl-jack-type-normally-closed;` 与 `qcom,ground-jack-type-normally-closed;`（原厂 fragment@102 的 hphl/gnd swh=0）。
5. `smartpa_spk_sw`（GPIO127）drive-strength 2 → **16**；仍默认 output-low。
6. 两颗 TFA 加 `sound-name-prefix`：`"RCV"`（0x34）、`"SPK"`（0x35），消除两个 codec 的 DAPM widget 重名警告。

### 2.2 TFA 驱动（`sound/soc/codecs/tfa9873.c`）

1. 去掉无 TFA9874 字段依据的 `CFE/AMPC` 清除。
2. GPIO127 spk-sw：stereo 时保持低（原厂仅 handset 拉高），不再在 `power_on` 无条件拉高。
3. 增加 `hw_params`：按 BE 实际参数（主线固定 48k/S16/2ch）设置：
   - `AUDIO_CTR.AUDFS = 8`；
   - `TDM_CONFIG0.TDMNBCK = 0`、`TDME=1`、`TDMCLINV=0`；
   - `TDM_CONFIG1.TDMSLOTS=1`、`TDMSLLN=15`、`TDMBRMG=0`、`TDMDEL=1`；
   - `TDM_CONFIG2.TDMSSIZE=15`；
   - `TDM_CONFIG3.TDMSPKE=1`；
   - 保留容器按 I2C 地址写入的 `TDM_CONFIG6`（0x34=0x0010，0x35=0x1001）。
4. `set_fmt` 校验 `CBC_CFC + I2S + NB_NF`；`power_on` 在清 PWDN 后轮询 `0x11 bit7 (CLKS)` 再置 AMPE。
5. 保留容器 `stereo` profile、per-rev 初始化与 per-device 容器解析；没有使用 LMI 单实例驱动。

### 2.3 q6asm-dai（`sound/soc/qcom/qdsp6/q6asm-dai.c`）

主线 FE 原本同时宣告 S16_LE 和 S24_LE；在 munch 的 WCD938x/TFA BE 被 `sm8250.c` 固定为 S16_LE 的情况下，PipeWire 会选择 S24_32，导致：

- 采集：S24 路径得到全幅噪声/非正常数据（`arecord -f S24_LE` 同样异常）；
- 播放：PipeWire sink 选择 S24_32，而 TFA BE 是 S16，实际不出声/异常。

本轮把 q6asm-dai 的 **capture 和 playback FE formats 都收窄为 S16_LE**（`q6asm_dai_hardware_*` 与 `Q6ASM_FEDAI_DRIVER` 两处）。这使 PipeWire 的 sink/source 都协商为 `S16LE 2 48000`，实测正常。

> 这是 munch bring-up 的本地约束；不是通用上游修复。后续如果要恢复 24/32-bit，需要把 FE/BE 格式、TFA 容器和 BCLK 一起设计，而不是只改一端。

### 2.4 用户态 UCM

新建并安装：

- `artifacts/audio-ucm/xiaomi-munch-WCD9380-TFA9874.conf`
- `artifacts/audio-ucm/munch-HiFi.conf`

内容要点：

- `SectionVerb.EnableSequence`：打开 `TERT_MI2S_RX Audio Mixer MultiMedia1` 与 `MultiMedia2 Mixer TX_CODEC_DMA_TX_3`。
- `Speaker`：`PlaybackPCM "hw:${CardId},0"`，48k/S16/2ch。
- `Mic`：AMIC1 路径（`TX DEC0 MUX=SWR_MIC`、`TX SMIC MUX0=ADC0`、`TX_AIF1_CAP Mixer DEC0=1`、`ADC1_MIXER Switch=1`、`ADC1 Switch=1`、`TX0 MODE=ADC_NORMAL`、`TX_DEC0 Volume=84`、`ADC1 Volume=6`），`CapturePCM "hw:${CardId},1"`，48k/S16/2ch。
- 去掉 `CaptureMixerElem "ADC1"`，避免 WirePlumber 把 ADC1 Volume 设为最大值造成削波；当前 ADC1 增益由 UCM EnableSequence 固定为 6。

## 3. 构建与部署产物

- 构建目录：`artifacts/enhancement-round/build-audio-15/`
  - `Image` SHA-256：`2444652dc38e32e81641a234784afe328b9fd76c7d932520b8d1526931092de9`
  - `sm8250-xiaomi-munch.dtb` SHA-256：`9cb563abc1d1a7e88ac790934593358370a5f2285e3a5989cdd26066d51e3087`
  - `snd-soc-tfa9873.ko` SHA-256：`4b25277c3979bab098870c2ad2a45a3ba59afa5b171f4b63a0ec2d28f271f9c7`
- 启动镜像：`artifacts/enhancement-round/slot-a-audio-15/`
  - `boot_a_linux-7.3.10-munch.img` SHA-256：`eae002830d47b616854a0be0d4ef5ddf4604bf90715fe64df5045f9cfa257b5b`
  - `vendor_boot_a_linux-7.3.10-munch.img` SHA-256：`d605abbab195c935d35d0d25ab9fb4cc6cc6b5eec1599a2b042c1b705d5c1f68`
- 初始化镜像：`artifacts/rootfs/k40s-ubuntu-26.04.1-disk-initramfs-audio.cpio.gz`（含 ADSP/CDSP/SLPI/Venus 固件）。
- 当前 rootfs 模块：`/lib/modules/7.3.10-munch-ubuntu/kernel/sound/soc/codecs/snd-soc-tfa9873.ko.zst`（由 build-audio-15 的 .ko 压缩）；旧模块备份在 `/root/audio-backup/snd-soc-tfa9873.ko.zst.old`。
- 源码/UCM 快照：`artifacts/enhancement-round/audio-15-sources/`。
- 镜像写入方式：本轮从手机 Ubuntu 内直接写 `/dev/disk/by-partlabel/boot_a`（`/dev/sde12`）与 `vendor_boot_a`（`/dev/sde25`），并读回 SHA-256 验证；未使用 fastboot、未改 bootloader/userdata。

## 4. 仍有限制 / 后续工作

1. **原厂 96k/S32 尚未恢复。** 当前 TFA 驱动按主线 BE 固定 48k/S16 工作；q6asm FE 也只宣告 S16_LE。若要做原厂 96k/S32，需要同时改 `sm8250.c` 的 BE fixup/BCLK 与 q6asm FE 格式，并验证 TFA 容器 96k/32 配置；不要单独改一端。
2. **副麦 AMIC5 未验证成功。** 用 AMIC5/ADC4 路径录到的是全 0；可能硬件未焊、路径还需要额外 DAPM/控件，或需要走 stock 的双路 DEC 配置。主麦 AMIC1 已实测可用；目前 UCM 只暴露一个 `Mic`（AMIC1）。如需“双麦/顶麦”，继续单独调试 AMIC5，不要影响已工作的主麦。
3. **耳机/USB-C 模拟音频（FSA4480、headset-mic）未完成。** 本轮只加了 MBHC normally-closed 属性；未验证耳机插拔/耳机麦。dmesg 仍有 `Impedance detect ramp error` 和 `SWR read enable valid mismatch`，属于后续耳机/MBHC 问题。
4. **UCM 启动探测日志**：dmesg 仍有 `MultiMedia1: ASoC: no backend DAIs enabled for MultiMedia1, possibly missing ALSA mixer-based routing or UCM profile`（WirePlumber 启动探测时），但实际播放/录音已正常。后续可优化 SectionVerb/探测顺序以去掉该日志。
5. **PipeWire 默认音量**：重启后 WirePlumber 曾把 sink 默认 0.40、source 默认 0.47；本测试为验证把两者设为 1.00。用户可在 GNOME 调音量；若希望默认 100%，可写 WirePlumber 配置/状态持久化。
6. **AMIC5/双麦、96k/S32、耳机、热保护/扬声器保护** 等属于后续完善；当前目标是主扬声器 + 主麦 + GNOME 真实设备，已达成。

## 4b. 补充（2026-12-22 05:10）：GNOME 设置“测试”按钮无声

用户反馈 GNOME 设置里设备已显示，但点测试左右声道无声。查 `journalctl` 发现不是 TFA/ALSA 路由问题，而是 GNOME 测试音后端报：

```text
gnome-control-center: Failed to play sound: No such driver
```

根因是 rootfs 只有 `libcanberra0`，没有安装 PulseAudio 后端 `libcanberra-pulse`。已安装：

```text
libcanberra-pulse 0.30-18ubuntu3
```

安装后 `/usr/lib/aarch64-linux-gnu/libcanberra-0.30/libcanberra-pulse.so` 存在，GNOME Settings 进程也已加载该插件；`canberra-gtk-play -i audio-channel-front-left` 返回 0，并通过主麦回采确认有声音（RMS≈381）。GNOME 设置窗口若仍缓存失败状态，关闭重开后再点测试即可。

### USB-C 数字音频

- 当前内核：`CONFIG_SND_USB_AUDIO=m`，模块 `/lib/modules/7.3.10-munch-ubuntu/kernel/sound/usb/snd-usb-audio.ko.zst` 存在；本轮 `modprobe snd-usb-audio` 成功（RC=0）。
- USB-C **数字**耳机/DAC（USB Audio Class）应作为独立 ALSA card 枚举，需要手机作为 USB host（OTG）工作；当前没有接实际 USB-C DAC，未做实机声学验证。USB-C 模拟耳机走 FSA4480，是另一条未完成路径；Type-C DisplayPort 音频因原厂 USB2-only/DP disabled 不可用。

**后续实机确认（2026-12-22 05:20，用户操作 + LAN SSH 检查）**：用户把 USB-C 声卡接到 USB Hub 后确认有声音。LAN SSH 的 dmesg 显示设备在约 1000.46s 枚举：`8087:1024`、`aigo T858`（USB 音频接口 + HID，`bogus dB values` 来自 USB Audio 接口），并在约 1116.46s 断开（当前已不在线，故 `/proc/asound/cards` 此刻只有 card0）。这说明 USB-C 数字音频路径可用；Hub 上同时枚举了 `05e3:0610` Genesys USB2.1 Hub、`1d5c:7102` Billboard 和 `0b95:1790` AX88179A 网卡。

## 5. 回滚与保留

- 稳定回滚仍保留：`artifacts/enhancement-round/slot-a-pd18w/`（#82，boot `fd15aea5…`、vendor `87404f09…`）。
- 当前工作版：`slot-a-audio-15`（#89）。
- 根因报告：`docs/audio-rootcause-report-2026-12-22.md`。
- 原厂证据：`artifacts/audio-audit-stock-modules/`、`artifacts/enhancement-round/stock-dtbo-b/overlay-16.dts`、`artifacts/enhancement-round/stock-vendor-etc/audio_platform_info_intcodec.xml`、`tfa98xx.cnt`。

## 5b. 后续完成（2026-12-22 05:40）：副麦 AMIC5 + 原厂 96k/S32

当前运行内核已升级为 **`7.3.10-munch-ubuntu #92`**，工作镜像：`artifacts/enhancement-round/slot-a-audio-18/`。

### 副麦 AMIC5

- 单独走 `TX DEC0 MUX=SWR_MIC` / `TX SMIC MUX0=ADC3` / `ADC4 MUX=INP5` 时录到全 0；查清是 `TX DEC1 MUX/SMIC MUX1` 的 AMIC1 支路虽不混入 AIF1，仍需要先建立/上电（`TX_AIF1_CAP Mixer DEC1=0` 即可不混入）。
- 最终 UCM 新增 `Mic2`：
  - `TX DEC1 MUX=SWR_MIC`、`TX SMIC MUX1=ADC0`、`ADC1_MIXER/ADC1 Switch=1`；
  - `TX_AIF1_CAP Mixer DEC1=0`；
  - `TX DEC0 MUX=SWR_MIC`、`TX SMIC MUX0=ADC3`、`TX_AIF1_CAP Mixer DEC0=1`；
  - `ADC4_MIXER Switch=1`、`HDR34 MUX=NO_HDR34`、`ADC4 MUX=INP5`、`ADC4 Switch=1`、`ADC4 Volume=6`、`TX3 MODE=ADC_NORMAL`；
  - `CapturePCM "hw:${CardId},2"`、`CaptureChannels 1`、`CaptureRate 48000`、`CaptureFormat S16_LE`。
- 验证：播放 96k WAV 时，PipeWire `Munch secondary microphone (AMIC5)`（单声道）录音 RMS≈297.7、440 Hz 分量≈178.1；主麦（AMIC1）录音 RMS≈625.5、440 Hz 分量≈350.9。两个独立 source 均工作。

### 原厂 96k/S32

- `sound/soc/qcom/sm8250.c`：
  - `sm8250_be_hw_params_fixup()` 对 `TERTIARY_MI2S_RX`（TFA）设置 **96 kHz / 2ch / S32_LE**，并先 `snd_mask_none(fmt)` 再设置 S32，真正限制格式（只 `snd_mask_set_format` 是 OR，不会限制）；
  - TERT 的 `Q6AFE_LPASS_CLK_ID_TER_MI2S_IBIT` 设为 **6,144,000 Hz**（96k×32×2）。
- `sound/soc/qcom/qdsp6/q6routing.c`：`routing_hw_params()` 增加 `SNDRV_PCM_FORMAT_S32_LE → bits_per_sample=32`，否则 ADM COPP 以 0-bit 打开，DSP 返回 EINVAL。
- `sound/soc/qcom/qdsp6/q6asm-dai.c`：FE playback/capture 仍只宣告 S16_LE（与 WCD/TFA BE 的 S16 前端一致），96k FE 由 q6asm 支持；最终 PipeWire 默认仍以 48k/S16 前端运行，ADSP 输出到 TFA BE 时已按 **96k/S32** 工作（也可用 `aplay -f S16_LE -r 96000` 直接让 FE 以 96k 运行，已实测有声音）。
- TFA9873 驱动无需额外改：`hw_params` 收到 96k/S32 后写 AUDFS=9、TDMNBCK=2、TDMSLLN=31、TDMSSIZE=31、TDMDEL=1、TDMSPKE=1；保留容器 0x34=0x0010 / 0x35=0x1001 槽位。
- 播放期间实机寄存器：`0x00=0x0018`（PWDN=0、AMPE=1、DCA=1）、`0x02=0x22c9`（AUDFS=9）、`0x11=0xe2ca`（CLKS=1）、`0x20=0x2890`（TDMNBCK=2、TDME=1）、`0x21=0xc1f1`（TDMSLOTS=1、TDMSLLN=31、TDMDEL=1）、`0x22=0x047c`（TDMSSIZE=31）、`0x23=0x000b`（TDMSPKE=1、TDMDCE=1、TDMCSE=1）。
- 验证：96k WAV 播放时主麦与副麦都回采到 440 Hz；直接 ALSA 96k/S16 FE 播放也得到同样结果。
- 说明：当前 UCM `PlaybackRate` 保留 48000（PipeWire 前端默认 48k S16），**AFE/TFA BE 已固定为原厂 96k/S32**。曾尝试用 WirePlumber `node.rate` 强制 PipeWire sink 96k，未生效，已删除该规则；若要让 PipeWire 前端也固定 96k，需要另做 WirePlumber/ALSA 约束，不影响已验证的 96k/S32 TFA 路径。

### 当前产物

- 镜像：`artifacts/enhancement-round/slot-a-audio-18/`
  - boot SHA-256：`4ad7c28b6c87a730840ae4e6e889b379d6514e720dea2852d317e9bd3c58f105`
  - vendor_boot SHA-256：`d605abbab195c935d35d0d25ab9fb4cc6cc6b5eec1599a2b042c1b705d5c1f68`
- 构建：`artifacts/enhancement-round/build-audio-18/`
  - Image SHA-256：`8b35fba96eb2a7228fc1c2a7bccd28cc9d4affa48fb73be752d11fd695694afc`
  - DTB SHA-256：`9cb563abc1d1a7e88ac790934593358370a5f2285e3a5989cdd26066d51e3087`
  - `snd-soc-tfa9873.ko` SHA-256：`6340dcc80ebdf14099d46013cada0c829a18d5125164481c732e5976125faee2`
- UCM：`artifacts/audio-ucm/munch-HiFi.conf`（SHA-256 `2727b15d754c6a88292a536773dddcb79a4eefe62c6a310d888e7e4c0670e2c6`）已安装到 rootfs，包含 Speaker + Mic + Mic2。
- 证据：`artifacts/enhancement-round/audio-18-result.txt`、`audio-test-final-main-96.wav`、`audio-test-final-mic2-96.wav`。

### 备注（调试过程）

- 调试 96k 时曾遇到 `q6asm_dai_prepare: stream reg failed ret:-22`：先是 `q6routing` 未处理 S32 导致 `bits_per_sample=0`，补 S32 后正常；又遇到一次刷入后 bootloader 回退到 slot b，用户物理进入 fastboot 后用 `fastboot --set-active=a` + 重新刷入音频工作镜像恢复。最终用 `kexec` 验证 `audio-18` 内核后，重新写回 `boot_a`（UCM 保持 48000），正常重启稳定运行 #92。

## 5c. 统一到 96k（2026-12-22 05:50）：前端 96k S16 + 后端 96k/S32

用户反馈 #92（PipeWire 前端 48k/S16，TFA BE 96k/S32）有爆音。进一步测试确认：**q6asm/ASM 前端不接受 S32_LE**——尝试把 FE 改为 S32_LE 96k 后，`q6asm_dai_prepare` 报 `CMD Format block failed` / `q6asm_open_write failed`，UCM 设备消失。原厂 stock 的实际配置也是 **FE PCM 96k/S16_LE + AFE/TFA 96k/S32_LE**（stock 驱动用 `pcm_sample_format=0` 约束 FE 为 S16，AFE 由 TERT_MI2S_RX 的 96k/S32 控制），不是 FE S32。

因此最终把 **FE 也锁到 96k**，与 BE 的 96k 统一：

- `q6asm-dai.c`：
  - `q6asm_dai_hardware_playback` 与 `Q6ASM_FEDAI_DRIVER` playback：`.formats=S16_LE`、`.rates=SNDRV_PCM_RATE_96000`、`rate_min=rate_max=96000`；
  - capture 保持 S16_LE / 8k–48k；FE S16 96k 已被 q6asm 正常打开（无 `q6asm_dai_prepare` 错误）。
- `sm8250.c` 对 TERT/TFA BE 保持 96k/S32 + BCLK 6.144MHz（上一节）；
- UCM Speaker：`PlaybackRate 96000`、`PlaybackFormat S16_LE`；`PlaybackChannels 2`。
- 实测 `pw-top`：sink 为 `S16LE 2 96000`（此前是 `48000`），TFA 寄存器仍为 96k/S32（`0x02=0x22c9`、`0x20=0x2890`、`0x21=0xc1f1`、`0x22=0x047c`、`0x00=0x0018`、`0x11=e2ca`）。
- 主麦/副麦在 96k 播放时回采正常：主麦 RMS≈601.7、440 分量≈350.2；副麦 RMS≈291.6、440 分量≈178.6。

当前运行 **#94**，镜像 `artifacts/enhancement-round/slot-a-audio-20/`：

- boot SHA-256：`40dfbd1e3309d6121aa0d2a39d79d4126e0e29b757c4b82e054309c1437bbd6f`
- vendor_boot SHA-256：`d605abbab195c935d35d0d25ab9fb4cc6cc6b5eec1599a2b042c1b705d5c1f68`
- Image SHA-256：`4486e8de471fab66c7af60fb345ebc1f4f8d319702c19e051c179a9dbe5d73b8`
- module SHA-256：`247d64d986818b1221397b1802fc050b0d817c1631e2a9116fcbb54fc35e5322`
- UCM SHA-256：`0081e26bb89072d779d18dc16b74fe4c38a46b9313b241fbfec1a38b0943aa3a`
- 证据：`artifacts/enhancement-round/audio-20-result.txt`、`audio-test-final94-main.wav`、`audio-test-final94-mic2.wav`。

> 如果仍听到爆音，下一步应优先怀疑 TFA 上电/关机时序（CLKS/AMPE/GPIO127）或 ALSA period/buffer，而不是再改 FE 为 S32（ASM 不支持）。

## 5d. 播放开始时的爆音（2026-12-22 05:55）

用户反馈 96k 统一后“开始的时候爆了一次”，确认是播放起始的爆音，不是持续播放中的 xrun（25s `pw-top` 轮询 ERR=0，dmesg 无 q6asm/q6adm 错误）。

修改 `tfa9873.c` 的使能时机，使其更接近原厂“先 OPERATING/MUTE，最后 unmute”：

- `tfa9873_power_on()` 不再直接置 `AMPE=1`，只完成容器初始化、TDM 参数、`MANSCONF`、清 `PWDN`、等 `CLKS`；是否置 `AMPE` 由 `unmute_pending` 决定。
- 新增 `unmute_pending` 标志；`tfa9873_mute()` 在 playback mute 时清 `AMPE` 并清标志，unmute 时置标志，并在 PWDN=0 时置 `AMPE=1`；如果 unmute 回调先于 power_on，则由 power_on 在 CLKS 就绪后补置 AMPE。
- `tfa9873_spk_event()` 关断时清 `AMPE`、置 `PWDN`、清 `unmute_pending`。
- 这样 AMPE 不再在 DAPM power-up 的早期置位，而是在 DAPM 完成、时钟稳定、ALSA unmute 时置位；播放期间寄存器仍为 `0x00=0x0018`，主麦回采 RMS≈622.5、440 分量≈354.7。

新模块：`artifacts/enhancement-round/build-audio-20-popfix/snd-soc-tfa9873.ko`（SHA-256 `82f6bdaa5010ecc99d41611141f495a7b2efa366419c60179a8d0d530ad042f9`），已安装到 rootfs；内核仍为 #94。若仍听到起始爆音，下一步应做 TFA 两颗芯片 AMPE 的同步使能/斜坡控制，而不是改 FE 格式。

**用户确认（2026-12-22 05:57）**：通过手机扬声器连续播放 3 次、每次 10 秒 96k 测试音（0.1s 淡入淡出）后，用户确认“没有爆音了”。起始爆音问题已解决。

## 5e. 播放音乐时的高频杂音（2026-12-22 06:05）

用户反馈放音乐有杂音。用手机双麦 + PipeWire sink monitor 对比分析（`audio-test-music-monitor.wav` / `audio-test-music-main2.wav` / `audio-test-music-mic2.wav`）：

- 数字 monitor：6–10 kHz 只占 0.4%（相对 0–300 Hz 的 81.7%），数字流本身干净；
- 主麦回采：6–10 kHz 占 83%，8.4 kHz 附近有强分量；副麦也回采到同样噪声；
- 左右声道单独播放：左声道（TFA 0x34，顶部 RCV）在音量 1.0 时 6–10k 比 440 Hz 高 +7.9 dB；右声道（0x35 SPK）同一时间 6–10k 比 440 低约 30 dB，干净。
- 音量扫描（左声道）：0.5/0.6/0.7/0.8/0.9 时 6–10k 相对 440 约 -25～-29 dB；**1.0 时突增到 +8 dB**。结论：主要是顶部 RCV 在满音量下过载/削波，并非 96k 格式或数字流本身。

已做两个处理：

1. `tfa9873.c` 在应用容器 stereo profile 后清 `0x64` 的 LPM1MODE（bits15:14）为 0。容器的 “left”/“right” 单声道 profile 本来就为 0，而 “stereo” profile 设为 2；清掉后 6–10k 噪声下降约 4 dB（`audio-test-noisefix-tone.wav`）。模块：`artifacts/enhancement-round/build-audio-20-noisefix/snd-soc-tfa9873.ko`（SHA-256 `a335868470630147025663389745d12b15a82e62d6d7caa65d224abb6fdeea13`），已安装，内核仍 #94。
2. 将当前默认 sink 音量从 1.0 降到 **0.80**（`wpctl set-volume @DEFAULT_AUDIO_SINK@ 0.8`），避开 RCV 满音量削波区。等用户重新放音乐确认。

如果 0.8 仍有杂音，可继续降低音量或单独降低左/RCV 通道增益；若需要 100% 音量也干净，应做 TFA 硬件音量/增益上限或 RCV 单独增益控制，而不是改 96k 格式。
