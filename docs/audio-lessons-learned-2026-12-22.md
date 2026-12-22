# Redmi K40S（munch）Ubuntu 音频移植：经验、心得、教训与踩坑

日期：2026-12-22
设备：Redmi K40S（22021211RC / munch，SM8250-AC）
当前内核：`7.3.10-munch-ubuntu #94`
当前工作镜像：`artifacts/enhancement-round/slot-a-audio-20/`

> 这份文档不是结果报告，而是给后续维护者的“避坑手册”。完整部署结果、哈希和实机证据见 `docs/audio-bringup-result-2026-12-22.md`；原厂驱动/设备树根因见 `docs/audio-rootcause-report-2026-12-22.md`。

## 1. 当前结果（先看结论）

- 扬声器：顶部 RCV（TFA9874 0x34）与底部 SPK（TFA9874 0x35）均工作；前端 PipeWire 固定 **96k / S16_LE**，AFE/TFA 后端 **96k / S32_LE / 2ch**，BCLK 6.144 MHz。
- 主麦克风：AMIC1 → ADC1，PipeWire source `Munch main microphone (AMIC1)`。
- 副麦克风：AMIC5 → ADC4，PipeWire source `Munch secondary microphone (AMIC5)`，单声道。
- GNOME/PipeWire：已显示并使用真实声卡，不再是虚拟输出；GNOME 设置里的左右声道测试也正常。
- USB-C 数字音频：USB Audio Class 路径可用；用户用 USB-C 数字声卡（aigo T858）实测有声音，接在 USB Hub 上。
- 起始爆音：已通过调整 TFA AMPE 使能时机修复；用户连续播放 3 次 10 秒确认无爆音。
- 高音量杂音：定位为顶部 RCV 在 100% 音量下过载；已清掉容器 stereo profile 的 `LPM1MODE=2`，并把默认 sink 音量降到 0.80。用户初步反馈“好像好了”，仍需后续长时间验证。
- 尚未完成：USB-C 模拟音频（FSA4480）、耳机/耳机麦、100% 音量下的 RCV 独立增益限制。

## 2. 最重要的方法论

### 2.1 先读原厂证据，再改一行

这次最大的教训是：**主线 DTS 看起来“合理”不等于硬件真实连接**。必须优先看本机原厂：

1. 原厂 `audio_machine_kona.ko`、`audio_tfa98xx.ko`、`audio_wcd938x.ko`、`audio_q6.ko` 等模块；
2. 本机原厂 `dtbo_b` 解出的 overlay（尤其 `overlay-16.dts`）；
3. 原厂 `audio_platform_info_intcodec.xml`（不要用通用 WSA 版本）；
4. 原厂 `tfa98xx.cnt` 容器（含每个 I2C 地址的 init/profile bitfield）；
5. 原厂 `mixer_paths.xml`、`mixer_paths_overlay_static.xml`、audio HAL 配置；
6. 其他 SM8250/小米移植项目的 TFA、WCD、q6afe/q6asm、UCM 做法，只当参考，不能照抄寄存器。

本项目在早期确实被通用 base DTS 的 **WSA881x** 路径误导过。实际上 munch 原厂 overlay 把 WSA macro 设为 disabled；真正的功放是 i2c3 上的两颗 **TFA9874**（0x34 顶部 RCV，0x35 底部 SPK），走 **TERT_MI2S_RX**，不是 WSA，也不是 PRI_MI2S。

### 2.2 硬件参数必须来自原厂

用户明确要求：电压、电流、时钟、GPIO 有效电平、PDO、VBUS 等必须逐项和本机原厂 dtbo / 原厂 vendor 配置核对，不得从 alioth 或其它机型猜，不得靠试错拉高电流/亮度/boost。音频这边遵循了：

- micbias 从错误的 1.8 V 改回原厂 **2.75 V**；
- SD1/GPIO137 来自原厂 MI2S `rx-lines=0x02`；
- TFA TDM 参数来自原厂容器（96k/32）和原厂机器驱动；
- 没有为了“更大声”去改 boost 电压/电流；音量问题先通过软件音量与容器已有配置解决。

### 2.3 “rc=0”不是验证

`aplay rc=0` 只能证明 ALSA 接受了参数，不能证明扬声器真的发声。有效验证必须是以下一种或多种：

- 从麦克风回采测试音，并分析目标频率（例如 440 Hz）的幅度/RMS；
- 对比 PipeWire sink monitor（数字流）和麦克风回采（声学）；
- 看 TFA 实际寄存器（PWDN/AMPE/CLKS/TDM 配置）；
- 让用户实际听并确认（起始爆音、高音量杂音最终都是用户听感确认的）。

### 2.4 一次只改一个变量，并保留可回退镜像

音频链路跨 DTS、machine driver、q6asm、q6routing、TFA codec、UCM、PipeWire/WirePlumber、用户态包。每次尽量只改一层，记录哈希和证据；保留上一版可用 boot/module/UCM 配对，不要只保留 boot 忘了 module。

## 3. 具体踩坑清单

### 3.1 数据线：SD0 vs SD1（“aplay rc=0 但无声”的直接原因）

- 原厂 `TERT_MI2S_RX` 的 `qcom,msm-mi2s-rx-lines=<0x02>` 是 **SD1 bitmask**，主线对应 `qcom,sd-lines = <1>`；
- 数据脚是 **GPIO137 = mi2s2_data1**，不是 GPIO134（SD0）；
- 此前只 mux 了 SD0/GPIO134，`aplay` 成功但 TFA 没有有效数据。
- 修复：`qcom,sd-lines=<1>`，`&tert_mi2s_active` 增加 `data1-pins`（GPIO137 / mi2s2_data1 / drive-strength 8 / bias-disable / output-high）。

**教训**：DAI link 能注册、BE 能打开，并不代表数据线选对。I2S/TDM 的 `sd-lines` 是硬件连线，必须查原厂。

### 3.2 TFA 容器不是“通用 TFA9873 配置”

- munch 容器 `tfa98xx.cnt` 是 4186 字节，有 per-address init/profile；
- 没有真正 DSP 固件（dummy 6B patch），不能假设有 DSP speaker protection；
- 容器中 `stereo` profile 的关键位：
  - `AUDFS=9`（96k）；
  - `TDMNBCK=2`，`TDMSSIZE=31`，`TDMSPLLN=31`；
  - `TDMSPKS @0x34=0`、`@0x35=1`；`TDMDCS @0x34=1`、`@0x35=0`；
  - `LPM1MODE=2`（`0x64` bits15:14）——后来发现是满音量高频噪声的一部分来源；
- **TFA9874 字段表里没有 CFE(bit2)/AMPC(bit6)**（那是 TFA9894/TFA2 的位）。之前驱动照抄清这些位是错的；去掉后工作正常。
- 不要因为 stock 状态机会写 generic SBSL bit5，就把 SBSL 当成功判据；TFA9874 字段表未定义它。
- 容器 `stereo` 与 `left`/`right` 的唯一重要差异之一是 `LPM1MODE`：`stereo=2`，`left/right=0`。清 `LPM1MODE` 后高频失真下降约 4 dB，但**没有彻底消除**；最终主要靠降低音量。

**教训**：容器是“板级校准数据”，不是可随意简化成固定寄存器表的通用初始化。改驱动时不要照抄别的 TFA 型号的 bit 定义。

### 3.3 GPIO127 spk-sw：stereo 低，handset 高

- 0x34（顶部 RCV）有 `spk-sw` GPIO127；0x35 没有；
- 原厂 `tfa98xx_mute()` 反汇编显示：**stereo profile 下 GPIO127 低，只有 handset profile 才拉高**；
- 之前驱动无条件拉高，是错的。修复后 stereo 下保持低。
- GPIO127 默认 drive-strength 2 → 16（原厂 pinctrl 值）。

**教训**：同名 GPIO 在不同 use case 的有效电平可能相反，不能看到 “enable” 就拉高。

### 3.4 PWDN/CLKS/AMPE：起始爆音是使能时机，不是格式

- TFA 上电需要：写容器 init/profile → TDM 参数 → `MANSCONF` → 清 `PWDN` → 等 `CLKS`（STATUS1 bit7）→ 置 `AMPE`。
- 之前把 AMPE 放在 DAPM `power_on` 阶段，播放开始会“爆”一次；
- 修复：`power_on` 只完成到清 PWDN + 等 CLKS；用 `unmute_pending` 标志，在 ASoC `mute_stream(unmute)` 时再置 AMPE；停止/关断时清 AMPE、置 PWDN；
- 用户连续播放 3 次 10 秒确认不再爆音。

**教训**：功放使能太早会放大时钟/数据建立瞬间的瞬态。先按原厂“OPERATING/MUTE，最后 unmute”的状态机思路做，而不是看到无声就盲目加延时或改增益。

### 3.5 96k/S32 不是“把 FE 也设成 S32”这么简单

- 主线 `sm8250.c` 的 `sm8250_be_hw_params_fixup()` 原来把所有 no_pcm BE 强制 48k/S16；
- 原厂 TERT_MI2S_RX / TFA 是 **96k / S32_LE / 2ch**，BCLK 6.144 MHz；
- 只调用 `snd_mask_set_format(fmt, S32_LE)` **不会限制格式**：它只是 OR 一个 bit。必须先 `snd_mask_none(fmt)`，再设置 S32；
- `q6routing.c` 的 `routing_hw_params()` 原来只处理 S16/S24，BE 用 S32 时 `bits_per_sample` 保持 0，ADM COPP 打开失败（DSP 返回 EINVAL，日志 `q6asm_dai_prepare: stream reg failed ret:-22`）；补 `S32_LE → 32` 才正常；
- 把 FE 也设成 S32_LE 会失败：ASM/q6asm 不支持，日志 `CMD Format block failed` / `q6asm_open_write failed`，声卡设备会消失；
- 原厂组合是 **FE 96k/S16_LE + AFE/TFA 96k/S32_LE**。最终把 `q6asm-dai` playback FE 的 rates 限制到 96k（formats 保持 S16），PipeWire sink 显示 `S16LE 2 96000`；TFA 寄存器为 96k/S32；
- 96k FE 的 S16 数据由 ADSP 送到 32-bit TFA slot；不要误以为“FE 不是 S32 就没有统一”。真正要统一的是 **速率 96k**；格式是原厂分工；
- `PipeWire`/UCM 的 `PlaybackRate` 不一定能强制 ALSA 速率；试过 `WirePlumber node.rate = 1/96000` 规则也没有改变 sink 速率，最后在内核 FE 层锁 96k 才可靠。

**教训**：DPCM 的 FE 和 BE 可以有不同格式；改格式前要分别确认 ASM、ADM、AFE、codec 四层的能力。不要只看 ASoC 能打开就认为声音正常。

### 3.6 PipeWire 选择 S24_32 的坑

- 主线 q6asm-dai FE 原来同时宣告 S16_LE 和 S24_LE；PipeWire 可能协商到 S24_32；
- 在 WCD/TFA BE 实际固定 S16 的情况下，采集会得到异常数据（全幅噪声/无效），播放也不正常；
- 临时方案：q6asm-dai FE playback/capture 只宣告 S16_LE；后来 playback 再锁 96k；
- 这是 munch bring-up 的局部约束，不是通用上游修复。

**教训**：PipeWire 会选“它认为最合适”的格式；如果 FE/BE 格式能力不一致，先在 FE 约束，不要在用户态强行 S16/S24 反复试。

### 3.7 UCM：两个麦克风、MM2/MM3、CaptureMixerElem

- 主麦 AMIC1 路径：`TX DEC0 MUX=SWR_MIC`、`TX SMIC MUX0=ADC0`、`TX_AIF1_CAP Mixer DEC0=1`、`ADC1_MIXER Switch=1`、`ADC1 Switch=1`、`TX0 MODE=ADC_NORMAL`、`TX_DEC0 Volume=84`、`ADC1 Volume=6`，PCM `hw:0,1`；
- 副麦 AMIC5 单走 DEC0/ADC3 时录到全 0；发现需要先建立 DEC1/AMIC1 支路，但用 `TX_AIF1_CAP Mixer DEC1=0` 不混入 AIF1；DEC0/ADC3/ADC4/INP5 才正常；
- `Mic2` 使用 `CapturePCM "hw:${CardId},2"`、`CaptureChannels 1`、`CaptureRate 48000`、`CaptureFormat S16_LE`；
- `SectionVerb` 必须同时打开 `MultiMedia2 Mixer TX_CODEC_DMA_TX_3` 与 `MultiMedia3 Mixer TX_CODEC_DMA_TX_3`；
- 不要在 UCM 里加 `CaptureMixerElem "ADC1"`：WirePlumber 会把 ADC1 Volume 设为最大值，导致削波/异常；增益在 EnableSequence 里固定；
- `wpctl` 的 node ID 每次启动/重启都可能变化，脚本要用 `@DEFAULT_AUDIO_SINK@` 或 node.name/target 名称，不要硬编码 52/53。

**教训**：UCM 的 `CaptureChannels` 和 `CapturePCM` 决定节点形态；单声道副麦是可行的，但硬件路径仍要保证 DEC/ADC 支路上电。

### 3.8 GNOME 设置测试按钮无声：不是 ALSA，是 libcanberra

- 现象：设备已显示，点 GNOME 测试左右声道无声；
- `journalctl` 里 `gnome-control-center: Failed to play sound: No such driver`；
- 根因：rootfs 只有 `libcanberra0`，没有 PulseAudio 后端 `libcanberra-pulse`；
- 解决：`apt-get install libcanberra-pulse`；
- 验证：`canberra-gtk-play -i audio-channel-front-left` 返回 0，并用主麦回采确认有声音（RMS≈381）；GNOME Settings 进程加载了 `libcanberra-pulse.so`。

**教训**：桌面测试音不一定走你正在调的 ALSA 路径；看 `journalctl`，不要先怀疑 TFA。

### 3.9 高音量“杂音”：数字监听 vs 麦克风回采

- 用 `pw-record --target 52`（sink monitor）录数字流，再用主/副麦录声学；数字 monitor 的 6–10k 能量只有 0.4%，主麦回采 6–10k 高达 83%；
- 左声道单独播放（0x34 顶部 RCV）在音量 1.0 时 6–10k 比 440 还高；右声道（0x35 底部 SPK）干净；
- 音量扫描：0.9 及以下失真正常，1.0 突然严重；说明是顶部 RCV 满音量过载，不是 96k 数据格式；
- 处理：清 `LPM1MODE=2`，默认 sink 音量降到 0.80；用户初步反馈好转；
- 如果 100% 也要干净，下一步需要单独限制 RCV 的 TFA 增益或做硬件音量控制，不能继续盲目改 TDM/boost。

**教训**：把“数字流问题”和“声学/功放问题”分开：monitor 与 mic 对比是最便宜、最有效的诊断。左右声道单独播放可以定位到具体功放芯片。

### 3.10 启动/模块/BTF 的坑

- 内核 #92（audio-18）刷入后曾出现启动失败、bootloader 回退到 slot b；用 `fastboot --set-active=a` + 重新刷 `slot-a-audio-15` 恢复；
- 之后用 `kexec` 验证新内核，避免每次都写 boot_a：
  ```
  kexec -l /tmp/test-Image --dtb=/tmp/test.dtb \
        --initrd=/tmp/test-initrd.cpio.gz --reuse-cmdline
  kexec -e
  ```
- kexec 后 `/tmp` 是新的 tmpfs，之前 scp 的 initramfs/测试音频会消失，要重新复制；不要误以为文件还在；
- kexec 启动时 FastRPC 可能报 `reserved memory is beyond device's DMA address range` / `Assign memory protection call failed`，是 kexec 内存布局导致的测试环境噪声，音频路径仍可工作；最终用正常 boot 验证；
- 模块 BTF 和内核严格匹配：只换内核不换 TFA 模块，会 `failed to validate module [snd_soc_tfa9873] BTF: -22`，声卡无 codec、无声卡；测试新内核时可先 strip BTF 模块（`llvm-objcopy --remove-section .BTF`）避免 #92/#93 来回切换时模块失效；最终要安装与内核匹配的完整模块；
- `/tmp` 日志文件可能属于 root，后续以 `munch` 用户写同一路径会 `权限不够`；测试脚本用独立文件名或先 `chown`；
- debugfs `/sys/kernel/debug/regmap/...` 只有 root 能读；不要放在 `sudo -u munch bash -c` 里；
- `pw-play` 文件不存在时返回 1，不要误判为音频失败；
- 失败时先查当前 slot：`fastboot getvar current-slot`；恢复只动 slot a，不要动 slot b / bootloader / modem / persist / userdata。

**教训**：每次内核/模块变更都保留配对镜像和模块；能 kexec 就先 kexec；失败时恢复已知可用镜像，不要连续盲刷。

### 3.11 USB-C 数字音频

- 当前内核 `CONFIG_SND_USB_AUDIO=m`，`snd-usb-audio` 模块存在；`modprobe snd-usb-audio` 成功；
- 用户把 USB-C 数字声卡接到 USB Hub 后确认有声音；dmesg 看到 `8087:1024 aigo T858`，带 USB Audio 接口和 HID 接口，正常枚举后断开（用户拔掉/ Hub 端口断开，不是驱动报错）；
- USB-C 模拟耳机走 FSA4480，和 USB Audio 是两条完全不同的路径；当前没有实现模拟耳机；
- Type-C DisplayPort 音频不可用：原厂 munch USB2-only，DWC3 high-speed，QMP/DP disabled。

**教训**：USB-C 有声音先确认是 USB Audio 数字设备还是 FSA4480 模拟耳机；`lsusb`/`dmesg` 可以区分。

## 4. 推荐验证顺序（以后改音频照这个来）

1. 先确认声卡：`cat /proc/asound/cards`；`lsmod | grep tfa`；`dmesg` 里 TFA/WCD/q6 报错。
2. 确认 UCM/PipeWire：`wpctl status` 看 sink/source 是否为真实节点；`pw-top` 看 sink 的格式/速率（应为 `S16LE 2 96000`）。
3. 看 TFA 寄存器（root）：
   - `0x00=0x0018`：PWDN=0、AMPE=1、DCA=1；
   - `0x02=0x22c9`：AUDFS=9（96k）；
   - `0x11` bit7=1：CLKS 就绪；
   - `0x20=0x2890`：TDMNBCK=2、TDME=1；
   - `0x21=0xc1f1`：TDMSLLN=31、TDMDEL=1；
   - `0x22=0x047c`：TDMSSIZE=31；
   - `0x26`：0x34=0x0010、0x35=0x1001（槽位）；
   - `0x64` bits15:14 应为 0（LPM1MODE=0）。
4. 播放 96k WAV，用主麦和副麦录音，分析 440 Hz 分量和 RMS；不要只看 `pw-play` 返回码。
5. 需要区分数字/声学时：录 `pw-record --target <sink>` 的 monitor，再对比主/副麦；需要定位左右功放时分别播放 left-only/right-only。
6. 需要验证 GNOME 测试音时：`canberra-gtk-play -i audio-channel-front-left` + 麦克风回采。
7. 需要验证 USB-C 数字声卡时：`lsusb`、`dmesg | grep -i usb`、`/proc/asound/cards`。

## 5. 不要重复的坑（检查清单）

- [ ] 不要走 WSA/WSA881x 路径；munch 原厂 WSA macro disabled。
- [ ] 不要把 TERT_MI2S_RX 的 SD 线设成 SD0/GPIO134；必须是 SD1/GPIO137。
- [ ] 不要清 TFA9874 的 CFE/AMPC（不存在的字段）。
- [ ] 不要把 GPIO127 spk-sw 在 stereo 下无条件拉高。
- [ ] 不要在 DAPM power_on 就置 AMPE；应等 DAPM 完成后的 unmute。
- [ ] 不要把 FE 设为 S32_LE；ASM 拒绝。原厂是 FE 96k/S16 + BE 96k/S32。
- [ ] 不要用 `snd_mask_set_format` 当作“限制格式”；需要先 `snd_mask_none`。
- [ ] 不要只改 BE 96k/S32 而忘了 `q6routing` 的 S32 bits_per_sample 和 FE 96k 速率。
- [ ] 不要用 UCM `PlaybackRate` 或 WirePlumber `node.rate` 来“可靠地”强制 PipeWire 速率；内核 FE 约束才可靠。
- [ ] 不要在 UCM 加 `CaptureMixerElem "ADC1"`；会把增益拉到最大导致削波。
- [ ] 不要硬编码 `wpctl` 的 node ID；用名字或 `@DEFAULT_AUDIO_SINK@`。
- [ ] 不要用 100% 音量测试顶部 RCV；它会过载产生高频杂音。默认先 0.80。
- [ ] 不要只换 boot 不换匹配的 TFA 模块（BTF）。
- [ ] 不要在 `sudo -u munch` 里读 debugfs；不要用 root 拥有的旧 `/tmp` 日志文件路径。
- [ ] 不要在失败后乱刷 slot b；先查 current-slot，恢复 slot a 的已知可用镜像。

## 6. 当前仍未完成

- USB-C **模拟**音频（FSA4480）和耳机麦路径未实现；只确认了 USB-C 数字音频（USB Audio Class）。
- 顶部 RCV 在 100% 音量下的过载未做硬件增益限制；目前默认 0.80 规避。若要 100% 也干净，需要 TFA 音量/增益控制或 RCV 单独增益上限。
- 长时间音乐/高温/低电量下的稳定性尚未系统验证。
- 源码尚未做 git commit；当前最终源码快照在 `artifacts/enhancement-round/audio-20-sources/`，UCM 在 `artifacts/audio-ucm/`。
- 原始耳机检测仍有 `Impedance detect ramp error`、SoundWire `SWR read enable valid mismatch` 等日志；不影响当前扬声器/主副麦。

## 7. 关键产物索引

- 结果与实机证据：`docs/audio-bringup-result-2026-12-22.md`
- 根因审计：`docs/audio-rootcause-report-2026-12-22.md`
- 当前镜像：`artifacts/enhancement-round/slot-a-audio-20/`
  - boot SHA-256：`40dfbd1e3309d6121aa0d2a39d79d4126e0e29b757c4b82e054309c1437bbd6f`
  - vendor_boot SHA-256：`d605abbab195c935d35d0d25ab9fb4cc6cc6b5eec1599a2b042c1b705d5c1f68`
  - Image SHA-256：`4486e8de471fab66c7af60fb345ebc1f4f8d319702c19e051c179a9dbe5d73b8`
- 当前 TFA 模块（含 popfix + LPM1MODE 清理）：
  - `artifacts/enhancement-round/build-audio-20-noisefix/snd-soc-tfa9873.ko`
  - SHA-256：`a335868470630147025663389745d12b15a82e62d6d7caa65d224abb6fdeea13`
- 当前源码快照：`artifacts/enhancement-round/audio-20-sources/`
  - `tfa9873.c`、`sm8250.c`、`q6asm-dai.c`、`q6routing.c`、DTS、UCM、模块
- UCM：`artifacts/audio-ucm/munch-HiFi.conf`（SHA-256 `0081e26bb89072d779d18dc16b74fe4c38a46b9313b241fbfec1a38b0943aa3a`）
- 关键实机证据：
  - `artifacts/enhancement-round/audio-20-result.txt`
  - `artifacts/enhancement-round/audio-test-final94-main.wav`
  - `artifacts/enhancement-round/audio-test-final94-mic2.wav`
  - `artifacts/enhancement-round/audio-test-music-monitor.wav`（数字监听）
  - `artifacts/enhancement-round/audio-test-music-main2.wav`、`audio-test-music-mic2.wav`（声学回采）
- 稳定回退：`artifacts/enhancement-round/slot-a-pd18w/`（#82，音频之前的稳定基线）；音频旧工作版 `slot-a-audio-15/`（#89，48k/S16）。回退时 boot 与模块要成对。

## 8. 一句话总结

**音频移植不是“把 codec 驱动起来”，而是把“原厂数据线 + 容器位域 + AFE/FE 速率格式 + AMPE 时序 + UCM 路由 + PipeWire 行为 + 桌面后端”逐层对齐；每一层都要有可观测证据。先读原厂、先小改、先 kexec/保留回退，永远不要用 rc=0 或“能注册声卡”当作成功。**
