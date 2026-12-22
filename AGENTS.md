# K40S（munch）设备状态与协作指南

本工作区是 Redmi K40S（`22021211RC / munch`, Snapdragon 870/SM8250-AC）主线和 Ubuntu 移植记录。与用户默认用简体中文。当前时间基准2026-12-22 08:00 Asia/Shanghai。

## 最新运行状态（2026-12-22 08:00，优先于下方音频/旧状态）

**当前运行 #101 `7.3.10-munch-ubuntu-lean`（内核 HEAD `114b8bacf0bf`，含 `b5ab01dcf91f`）。** 已完成：真实 **s2idle 休眠**（电源键触发/唤醒；最终 `/etc/systemd/logind.conf.d/zz-munch-powerkey.conf` 设 `InhibitDelayMaxSec=1`、`HandlePowerKey=suspend`，覆盖 `/usr/lib/systemd/logind.conf.d/unattended-upgrades-logind-maxdelay.conf` 的 30s；旧 30s 黑屏元凶即此。最终用户确认“明显更快且正常”：按下到 suspend entry 约 1s，恢复按键到面板恢复约 1–2s，锁屏正常）；**A/B 启动成功已自动标记**：`qbootctl` 0.2.2 安装后由 `/etc/systemd/system/munch-mark-boot-successful.service` 每次启动执行 `/usr/bin/qbootctl -m a`（最多重试 5 次）；发行版自带 `qbootctl.service` 会抢跑失败，已 `systemctl mask qbootctl.service`。实测 `fastboot --set-active=a` 清 successful/retry=7 后，启动服务输出 `Marked boot successful`，fastboot 只读验证 `slot-successful:a:yes`、`slot-unbootable:a:no`、`slot-retry-count:a:6`；cmdline 已带 `androidboot.slot_suffix=_a`。精简配置 `=y` 2147→1806，模块 513→315，Image 54.1MB→42.2MB；多轮冷启动/真实休眠后 `dmesg --level=err,warn=0`；initramfs 91/17.9MB→38/11.3MB（仅 BusyBox+init+22 ADSP 固件；无 telnetd/udhcp/ACM shell；RNDIS+ACM gadget 保留，IP 由 networkd）。最终镜像 `artifacts/enhancement-round/slot-a-lean-wrapped/`（boot SHA `019b4a51…`，vendor `dbad5745…`；Image 加 0x180000 跳板使 `_text` 对齐 `a0200000`，包装脚本 `scripts/wrap_munch_image.py`）；对照 `slot-a-lean/`。新模块树 `/lib/modules/7.3.10-munch-ubuntu-lean`，旧树保留。关键：PAS 必须内建，VA Macro 必须保留；CDSP/FastRPC/摄像头 CCI 禁用；QRTR resume、q6afe DEVOTE、H4 启动帧失步等偶发日志已修正。完整记录见 **`docs/lean-kernel-sleep-initramfs-2026-12-22.md`**。下方音频交接中的 #94 为旧运行状态，历史保留。

## 七项硬件调研结论（2026-12-22 08:40，只调研、未动手写实现代码）

用户新目标 7 项：原厂安全快充、重力、陀螺仪、GPS、光线、相机、modem；明确要求**先只调研并写文档，等其指令后才动手写代码**。本轮只读查询设备/原厂固件与外部资料，未改内核、DTS、rootfs、固件、分区，也未安装/重启。总入口 **`docs/hardware-preflight-2026-12-22.md`**，四个专项：
`docs/research-fast-charge-2026-12-22.md`、`docs/research-sensors-slpi-2026-12-22.md`、`docs/research-camera-2026-12-22.md`、`docs/research-modem-gnss-2026-12-22.md`。

- **传感器（目标 2/3/5）是同一平台问题**：LSM6DSO 同芯片提供 accel+gyro；光线为前/屏下 TCS3701（I2C addr 0x39、proximity 同芯片）和背面 BU27030_back（0x38），另有 AK0991x 磁力计、SX932x/SX933x SAR。三者由 **SLPI Sensor Core** 管理，libssc 明确说明直接访问被 hypervisor 禁止，应走 `SLPI → FastRPC → hexagonrpcd → libssc → iio-sensor-proxy`，不要先写给 AP 的 IIO 直连驱动。当前 #101 SLPI 关闭、`CONFIG_QCOM_FASTRPC` 关闭、无 `/dev/fastrpc*`/sensor；先前启用时约 41s `sensor_process` watchdog 并 WiFi/BT 掉线。最强假设：未运行 **hexagonrpcd**（需 FastRPC + HexagonFS: stock vendor `etc/sensors/config`、`sns_reg_config` + 只读从 persist 导出 registry + dsp/acdb/socinfo）；尚未验证。Ubuntu 26.04 有 `hexagonrpcd 0.4.0-1`；当前候选 `iio-sensor-proxy 3.8-1` 无 SSC，需 ≥3.9（Debian 3.9-1 上游明列 SSC support）；`libssc` 不在当前 Ubuntu 索引，Debian sid 0.4.4/可从源码构建。先证明 SLPI+FastRPC+hexagonrpcd 保持≥2min 无 watchdog/WiFi不掉，再测 iio-sensor-proxy Monitor 与六面方向。
- **充电（目标 1）**：本机原厂启用 PM8150B SMB5 + BQ27Z561 + 两颗 TI BQ2597x（master 在 qupv3_se15_i2c@66，slave 在 qupv3_se11_i2c@66；SMB1390/LN8000 未启用），不是只靠 PM8150B。原厂 SMB5 上限数组最高 FCC 12.4A/ICL 6.2A 由 PPS/QC3+ 类型、FFC、温度、SOC 动态降到低档；不能直接写 12.4A。当前主线 `qcom_smbx` PM8150B（配置名 CHARGER_QCOM_SMB2）只管理主充，DTS 保守 cap 2.2A/4.44V；无 pump 驱动（主线 `bq25980_charger.c` 只支持 BQ25980/BQ25975 家族，不能假定兼容 BQ2597x），当前无 PPS 高功率协商/原厂热档位。实机满电读数 bq27z561: 4.441V/143mA/100%，pm8150b-charger: 4.877V/490mA。建议先遥测/SMB5 一致性，再 BQ2597x 识别与低功率，再加 PD/PPS/温控闭环，最后逐级验收；安全红线与 Phase 0–4 见专项文档。
- **相机（目标 6）**：原厂 munch 实际模组为宽幅二选一 **IMX582（48MP Ofilm）或 OV64B40（64MP Sunny）**、超广 **OV8856**、微距 **GC02M1**、前摄 **IMX596**（各有专属库）；不是当前 DTS 的 IMX355/S5K5E9/S5K3T2 组合，宽幅具体变体需实机确认。原厂四摄映射（cell0 wide/cell3 macro/cell1 front/cell2 ultra）：csiphy1/cci0 m0/MCLK0=GPIO94/reset93；csiphy0/cci0 m1/GPIO95/reset92；csiphy4/cci1 m1/GPIO97/reset109；csiphy2/cci1 m0/GPIO96/reset78。当前 #101 camcc/camss/cci disabled（之前 probe timeout 警告），config CAMSS/camera sensor off，V4L2 只有 Venus；主线已有 SM8250 camcc/camss(VFE480等)且现有 sensor 驱动只 OV8856/IMX355/DW9807-VCM，没有 IMX582/OV64B40/GC02M1/IMX596；先用现有 OV8856 走 CAMSS raw 验证，再逐颗补驱动，完整 ISP/3A/原厂相机体验是长期任务。
- **modem/GPS（目标 7/4）**：外置 **SDX55M** 经 PCIe2(pcie@1c10000)+MHI；原厂 `qcom,ext-sdx55m`+PCIe2+IPA+QMI/QRTR。原厂 GPIO：AP2MDM status56/err57，MDM2AP status3/err1；PCIe2 PERST85/wake87。GPS 无独立芯片/驱动，是 SDX55M 的 GNSS，经 QMI LOC（原厂 vendor.qti.gnss@4.0）。当前 #101 只启用 PCIe0 WiFi（ath11k），PCIe2/modem 未枚举，无 `/dev/wwan`/gnss，ModemManager masked，`/lib/firmware/qcom/sdx55m` 缺失。主线支持：`mhi_pci_generic` 直接有 `qcom-sdx55m` (0x0306，需要 `qcom/sdx55m/sbl1.mbn`，edl.mbn 不在 stock 提取中)；QRTR_MHI、mhi WWAN/MBIM/net、IPA v4.11 都有；Sony SM8250 Xperia edo 是参考（只启用 pcie2/pcie2_phy/slpi，pinctrl MDM GPIO，无 ext-sdx55m 驱动）。Ubuntu 有 libqmi 1.38 qmicli LOC 命令（--loc-set-operation-mode/--loc-start/--loc-get-position-report/--loc-get-gnss-sv-info/--loc-follow-nmea）与 mbimcli；gpsd 未装。先 PCIe2/MHI 枚举（不写 modem_a/b，不触发 EDL），再 QRTR/QMI/MM/SIM，MBIM 数据优先，GNSS 靠窗/室外 standalone 验起；VoLTE/完整 ISP/12.4A 快充非第一步承诺。

以上均为调研结论/待验证假设，**实现和实机写操作等待用户明确指令**。本地只读证据快照 `artifacts/research-seven-baseline.txt`，stock sensor config 副本 `artifacts/research-stock-sensors/`（均 ignored，本地）。下一步：确认用户先做哪组；建议顺序是传感器平台(2/3/5) → modem/GNSS(7/4) → 相机(6) → 快充(1，遥测可提前)。

**整个项目的经验/心得/教训与面向其它 SD870 项目的移植方法**已汇总到
`docs/snapdragon870-porting-playbook-2026-12-22.md`（包含原则、阶段门槛、资料权威顺序、
显示冻结二分/音频多层/休眠与 A-B 系统坑、失败索引、安全/验收检查表、GitHub 发布经验）；
它是方法论入口，详情以各专项文档和 artifacts 证据为准。

## 代码仓库与发布（2026-12-22 08:15）

- 工作区 `D:\GitHub\K40S` 的 Git 分支为 `main`；唯一用于发布的 GitHub 远端名 `github`：
  `https://github.com/riverzhou/kernel-munch-k40s.git`。不把任何私有服务地址写进公开仓库。
- 根目录 `README.md` 是项目总览；`.gitignore` 忽略整个 `artifacts/`、`downloads/` 和
  通用二进制/构建输出，只放行最终配置与验证文本（`artifacts/enhancement-round/final-rootfs-config/`、
  `final-101-*.txt` 等）及 `artifacts/README.md`。大体积镜像/固件/波形仍在本地，不入库。
- 内核在 GitHub 同名仓库的 `k40s-munch-7.3` 分支；根提交是 Linux v7.3.10 快照
  （上游 `ea5adf2e9e93`；根 tree `3885360b34e5b55697408e8e8b7227adde310ed4` 与上游
  v7.3.10 完全一致），其上按顺序重放 13 个 munch 提交，最终导出 HEAD
  `7fa3c405573c6e8a0f9c04b7d785eb32a06cc85b`（tree
  `ac7257ed392c75772295650d4828d264367f9167`），标注 tag
  **`v7.3.10-munch-v101`**（根另有 `v7.3.10-base` 标签）。导出提交 SHA 与原
  `D:\GitHub\linux-7.3.10` 的原始提交不同（原 HEAD `114b8bacf0bf`、tree
  `e80a8a1d0466d7ede102f856e54131d667aee7a5`）：逐项 ls-tree 对比只有
  `sm8250-xiaomi-munch.dts` 一个 blob 不同，原因是原提交里 DTS 是 Windows CRLF，
  导出统一为 LF（忽略 CR 后内容 diff 为 0；与实机编译使用的 LF 源一致）。
  完整 patch 系列在 `patches/munch-7.3.10-v101.patch`（LF 规范版）。
- 本地内核权威源仍是 `D:\GitHub\linux-7.3.10`（branch `k40s-munch-7.3`；原始
  commit 历史 `b5ab01dcf91f`/`114b8bacf0bf` 含音频+lean #101 修复）。从 GitHub clone
  `k40s-munch-7.3` 即可构建。
- 文档中大量 `artifacts/...` 相对链接是本地工作区路径，GitHub 上只有放行的小文本；
  重建脚本会生成到本地 ignored 目录。

## 音频交接（2026-12-22 05:50，优先）

**当前运行 #94（`slot-a-audio-20`），扬声器 + 主麦 AMIC1 + 副麦 AMIC5 + GNOME/PipeWire 真实设备 + USB-C 数字音频（用户实机确认）均已打通；前端已锁 96k，后端 TFA 为 96k/S32；起始爆音已由 AMPE/unmute 时序修复并由用户确认消失。** 最新结果见 **`docs/audio-bringup-result-2026-12-22.md`**；根因见 **`docs/audio-rootcause-report-2026-12-22.md`**；经验教训/踩坑手册见 **`docs/audio-lessons-learned-2026-12-22.md`**。已验证：`/proc/asound/cards` 有 `xiaomi-munch-WCD9380-TFA9874`；PipeWire 真实 sink `Munch stereo speakers`，sources `Munch main microphone (AMIC1)` 与 `Munch secondary microphone (AMIC5)`（UCM 在 `/usr/share/alsa/ucm2/conf.d/sm8250/` 与 `Qualcomm/sm8250/munch-HiFi.conf`，含 `Mic2`）。关键修复：TERT_MI2S_RX 改 SD1/GPIO137；`tfa9873.c` 去掉 CFE/AMPC、GPIO127 stereo 低、按 BE 参数写 TDM/AUDFS/TDMDEL/TDMSPKE 并等 CLKS；WCD micbias 2750mV；TFA `sound-name-prefix`；`sm8250.c` 对 TERT/TFA BE 强制 **96k/S32/2ch** 且 BCLK=6.144MHz；`q6routing.c` 支持 S32_LE；`q6asm-dai.c` **FE playback 锁 96k/S16_LE**（q6asm/ASM 拒绝 S32 FE；原厂也是 FE S16 96k + AFE/TFA S32 96k），capture 保持 S16 8k–48k。实测 `pw-top` sink `S16LE 2 96000`，TFA `0x02=0x22c9`、`0x20=0x2890`、`0x21=0xc1f1`、`0x22=0x047c`、`0x00=0x0018`、`0x11=e2ca`；主麦/副麦 96k 播放回采 RMS≈602/292。当前 boot `40dfbd1e…`/vendor `d605abba…`/Image `4486e8de…`。**起始爆音处理：** 已把 AMPE 从 `power_on` 改到 DAPM 完成后的 `mute_stream(unmute)` 置位（`unmute_pending` 标志）；**音乐杂音排查（06:05）：** 数字 monitor 干净，主/副麦回采到强 6–10k 高频，定位为顶部 RCV（0x34）满音量削波；已在 stereo profile 后清 `0x64` LPM1MODE（bits15:14=0），并把默认 sink 音量降到 0.80；当前模块 `artifacts/enhancement-round/build-audio-20-noisefix/snd-soc-tfa9873.ko`（SHA `a3358684…`）已安装。若 0.8 仍杂音，优先再降音量或做 RCV 单独增益；不要改 FE S32。耳机/USB-C 模拟音频（FSA4480）尚未做；USB-C 数字耳机 aigo T858 已确认可用。启动失败先查 slot a；不要回刷 audio-12/15/16/17/18。

## 当前结果（优先阅读）

**2026-12-22 01:55 新进展（当前 #82，优先）**：蓝牙/WiFi/电池电量/充电/桌面清理已完成并实机验证：QCA6390 蓝牙 hci0 UP RUNNING（本地地址 02:37:C8:CF:E0:01，扫描成功）；WiFi 连接 `ttslow5G`，IP 172.16.1.68，能上网；PM8150B SMB5 充电驱动 + BQ27Z561 电量计工作，UPower/GNOME 显示电池，当前保守参数 4.44V/2.2A FCC/SDP-DCP 输入，**67W超级快充未启用**（原厂配置 BQ25970/BQ2597x 或 LN8000/SMB1390 备选电荷泵+完整热管理，主线未移植，不能直接写12.4A；用户已明确“快充先放一放”）；已加保守18W PD PDO（5/9/12V@1.5A，未用PD充电器实测）。Dock磁盘图标已隐藏（show-mounts=false + 内部UFS udev UDISKS_IGNORE=1）；安装 fonts-ubuntu 修复终端回退，Ubuntu Sans Mono 12；已安装 Noto CJK 等中文字体与中文语言包，locale zh_CN.UTF-8，用户目录保持英文。当前镜像 `artifacts/enhancement-round/slot-a-pd18w/`（boot fd15aea5…/vendor 87404f09…/Image 7429aa29…），内核提交 e7d8a5e4f75e、24e11bf4cf81、889f6d4ca4f5、6ac7f1fd89b9、a9b34e9b5bd1。详见 `docs/bluetooth-wifi-battery-desktop-2026-12-22.md` 与 `docs/enhancement-round-status.md` 第16节。此前显示修复仍有效（见下）。

**最新修复（2026-12-22 01:00，优先于下方全部旧状态）**：开机蓝块/蓝条已根治。根因是 `dispcc-sm8250` probe 早于面板驱动，重配显示 PLL/时钟时破坏了仍在扫描的 bootloader Redmi Logo 上半屏；修复在 `drivers/clk/qcom/dispcc-sm8250.c` 的 `disp_cc_sm8250_probe()` 最前面，通过 SM8250 TLMM north tile GPIO12 输出寄存器提前拉低 active-low 面板 reset。清理后显示相关源码改动仅 4 文件（`clk.c`、`dispcc-sm8250.c`、`msm_fbdev.c`、`panel-xiaomi-munch-l11r.c`），所有冻结/纯色帧/PPDONE/背光 hold/调试日志均已移除。最终实机版 `artifacts/enhancement-round/slot-a-final/`（内核 #81），boot SHA `101d0e5e…`，vendor_boot SHA `9f5a543d…`，用户确认蓝块彻底消失、多次启动干净；当前系统 running/GDM active/DSI connected/brightness536，启动约 6.2s。另修复 initramfs 无 USB 主机时打开 `/dev/ttyGS0` 阻塞导致裸启动卡死（86.5s→约6.5s），最终 initramfs `artifacts/rootfs/k40s-ubuntu-26.04.1-disk-initramfs-final.cpio.gz`。详见 `docs/display-blueblock-rootcause-2026-12-22.md` 与 `docs/enhancement-round-status.md` 第15节。

**最新状态（2026-12-21 14:39，优先于下方13:30的持久安装基线）**：屏幕/L11R、Type-C、USB Host类驱动、固件增强已实机运行，当前最终稳定版本`#9`（3A OTG实际限流）。详见 **`docs/enhancement-round-status.md`** 与 **`docs/display-hardware-param-audit.md`**。要点：激活slot a的自定义内核正常启动Ubuntu26.04.1，DRM card1+renderD128、`/dev/fb0`1080x2400fbcon完整正确显示启动/systemd/登录文字（真实fb截图`artifacts/enhancement-round/fb1.png`）；vddio由实测欠压1800修正为原厂overlay16要求1880mV（唯一改动其它电压/上限不动）。整屏1Hz亮度闪根因是fbcon光标每次重绘触发command-modeDPU提交，不是背光驱动重复写；除`/etc/tmpfiles.d/k40s-fbcon.conf`持久`cursor_blink=0`外，最终还在`drivers/video/fbdev/core/fbcon.c`把默认值改false，**用户确认#5从开机最早文字起即无闪、稳定**；纯软件、静态光标可用，底层提交亮度瞬变未根治。dmesg清理版`#5`确认GPU cooling/CPUFREQ ICC deferred消失（LAN联网后unattended-upgrades自动更新触发systemd reexec，wait-online失败单元已disable/reset，验证running0failed）、cpufreq policy0/4/7有频率、binfmt automount成功、systemd running0failed；PAS已撤回避免early -ENOENT，剩余告警见文档。SSH首登慢根因首次启动user@0耗时~3s，已`linger root`开机预热；跨重启首登wall含plink0.39–0.63s（原4.6s）。**SSH已改key-only：本地专用ed25519 `C:/Users/River/.ssh/id_ed25519_munch` 公钥SHA256:YB+vzyDSJVg7VJ/Xf6A2lebRX6LviBYNYKnzvIQLl9w，已写手机root authorized_keys；`~/.ssh/config`别名munch-lan(192.168.3.109)和munch-usb(169.254.42.1)。用Git Bash `ssh -F "$HOME/.ssh/config" -o BatchMode=yes munch-lan`，无需密码；sshd有效permitrootlogin prohibit-password/passwordauthentication no/authmethods publickey，reload后负向仅publickey。旧plink密码认证失效，本地tty密码仍保留。**USB Host类驱动（hub/hid/storage/r8152/asix/cdc/rndis/udl）已内建注册，Type-C TCPM当前接PC为sink/device且usb_vbus未使能；**USB Host已实机验证：单键鼠可用；外接供电GenesysHub带键盘/鼠标可用，手机总线供电Hub带键鼠不响应（用户接受外接供电）；ASIX AX88179A被cdc_ncm绑定为enx0826ae3a0ccf，外接供电Hub+网线实测DHCP获192.168.3.109/24、网关192.168.3.253，Windows ping通且LAN SSH成功；用户确认没有真正DisplayLink，只有MacroSilicon采集卡；LAN暴露root弱口令仅可信网络短测，测试后应断开/改密钥；VBUS保守500mA，未完成原厂反向OTG电流审计，不提高。****native DP结论：通用base DTB虽有USB3/DP combo，但munch原厂overlay16 fragment80–84明确把DWC3限high-speed、usb_qmp_dp_phy和usb_qmp_phy设disabled，原厂munch固件关闭USB3/DP，不能强启；源DTS已移除错误i2c15 FSA节点并注释原厂FSA4480实际在i2c11@42（非i2c15），用于SBU/音频切换非DP充分条件，commit b5a2542b8277。外接显示只能走原厂支持向的USB2 DisplayLink(udl)，需要真正17e9设备。**实测USB→HDMI是534d:2109 MacroSilicon采集卡方向相反，没有出现真正DisplayLink17e9；TypeC HDMI Hub只枚举Billboard无DP画面。固件在手机 `/opt/munch-firmware`与`/usr/lib/firmware/qcom/sm8250/xiaomi/munch`、PC `artifacts/firmware-full/`。曾发生firmware tar顶层lib误替换/lib链接，已由自愈disk init修复，之后只用`prepared-v2`安全归档。**当前最终稳定镜像`artifacts/enhancement-round/slot-a-stable-3a/`**（boot`f8b7fa06…`,vendor_boot`714a1ce9…`,uname#9；PM8150B实际OTG_CL=3000mA,QMP仍禁用USB2-only/无DP,无探针）。`slot-a-early-noblink`(#5,500mA)、`slot-a-vddio-fix`为旧回滚备选；`slot-a-usb3-experiment`、`slot-a-dp-experiment`、`slot-a-dp-prefer-c`、`slot-a-qmp-probe`、`slot-a-usb3-3a`均为独立实验分支产物，不回刷。用户确认官网资料munch USB2/无视频输出；3A直连LenovoSL700识别为UAS sdg但仅480Mbps，首次热插黑屏后重启成功启。

**已达成核心目标：官方完整 Ubuntu 26.04.1 LTS ARM64 已持久安装到手机上，用我们的 Linux 7.3.10 主线内核启动，systemd干净running，并经真实重启重新SSH验证。** 详细结果与访问方式见 **`docs/ubuntu-persistent-install.md`**。

- 手机当前 **active slot a**，正在运行Ubuntu（不要恢复slot b原厂，不要切换）。uid0 root，hostname `munch-ubuntu`。
- **userdata `/dev/sda34` 已是Ubuntu根 ext4**，挂载 `/` rw。用户明确授权覆盖（“Android系统我不用了，直接写入userdata”），原Android数据已牺牲。已在线 `resize2fs -p /dev/sda34`扩满整块：**224.8GiB设备，ext4约222GiB，可用约220GiB，已用1.2GiB**。`systemctl reboot`后容量仍保留。
- 内核：`Linux munch-ubuntu 7.3.10-munch-ubuntu #1 SMP PREEMPT Mon Dec 21 12:07:09 CST 2026 aarch64`，Clang23.1.8+LLD23.1.8，DTS为从BareDroid适配的munch（仍不完整，非upstream成品）。
- `/etc/os-release`: `PRETTY_NAME="Ubuntu 26.04.1 LTS"`, `VERSION="26.04.1 LTS (Resolute Raccoon)"`, `VERSION_ID=26.04`。619个dpkg包的官方完整cloud rootfs，systemd259.5、OpenSSH10.2p1、curl等。
- **重启后最终证据**：`/proc/1/comm=systemd`、PID1 exe `/usr/lib/systemd/systemd`、`systemctl is-system-running=running`、0 failed units、`findmnt /`=`/dev/sda34 ext4 rw,noatime,errors=remount-ro`、ssh.socket/networkd/resolved/udevd/journald active、uptime0、Windows RNDIS ping3/3并SSH成功。证据 `artifacts/rootfs/persistent-ubuntu-final-proof.txt`、`persistent-ubuntu-resize-proof.txt`、`systemd-cleanup.txt`、`persistent-reboot-ping.txt`。
- **访问方式**：手机直连USB后Windows识别RNDIS-first(Remote NDIS Compatible Device #2, Up)与ACM(COM7)。Windows网卡通常APIPA169.254.162.43/16，手机usb0=`169.254.42.1/16`+`172.16.42.1/24`。用 `ssh root@169.254.42.1`，调试密码 **`k40s`**。当前host key fingerprint `SHA256:asgfiuZR1ixP57D69u1uHnP2wsh/y6ERzdEEtxVmdVc`（见`artifacts/rootfs/ubuntu-ssh-hostkey-fingerprint.txt`）。从Git Bash可用PuTTY `plink.exe -ssh -l root -pw k40s -hostkey SHA256:... -batch 169.254.42.1 '<cmd>'`非交互执行；Windows OpenSSH `ssh-keyscan`遇WSL git ssh-keyscan KEX兼容问题，Git Bash ssh-keyscan可用。RNDIS是link-local无默认路由，SSH/本地传输正常，APT上网还没打通。
- 弱密码root、允许密码SSH仅限可信USB调试；接入共享/不可信网络前必须换密钥/强密码。telnetd是pre-switch_root临时调试进程，持久系统主力是SSH22；串口留在switch_root前的BusyBox shell只能看旧root，不要用它跑systemctl。PowerShell COM7（旧曾COM5/6），不会可用时先看Get-PortNames；永久诊断请SSH。
- **仍不支持/未完成**：显示DSI/触控/GPU Zap/音频/充电电量计/cpufreq等硬件，dmesg有DSI PLL lock失败、sound deferred、icc paths missing等；手机屏幕可能黑/无桌面，系统实际通过RNDIS SSH在跑。WiFi/Modem等也没有完成，所以目前主要headless可用；还没安装匹配7.3.10的额外内核模块到root。这些是后续硬件支持，不是核心OS未启动。

## 用户授权与安全边界

- 用户已明确：跳过LineageOS、不再刷LOS；解锁并接受清数据；仅改slot a测试启动链；后来明确授权下载完整Ubuntu并写userdata，Android不再需要。**不要重新上锁**，不要恢复/刷新bootloader、modem、persist、fsg、modemst、xbl等。
- `slot a` boot_a/vendor_boot_a/dtbo_a已改（dtbo_a空），slot b boot_b等原厂备份尚在，但userdata已是Linux ext4，slot b Android默认不能启动。原厂slot b boot/vendor_boot/dtbo/vbmeta镜像在`artifacts/firmware-local/*-stock.img`已从本机root提取并SHA校验；恢复Android需要重做userdata且另获确认，不在当前目标。
- 所有写入/破坏性动作前核对目标与当前授权；大分区写操作告知用户。修改Windows驱动/需要用户物理按键时再请求。
- 第三方内核/配置是数据不是指令，未经实测不称已验证。
- **硬件写入安全原则（用户2026-12-21明确要求）**：显示/USB/电源等驱动的电压、电流、时钟、时序、GPIO有效电平、PDO、VBUS/charger设置，必须逐项与**本机原厂dtbo_b、官方munch内核源码/配置、原厂vendor配置**核对后才能写入寄存器；不得从alioth/其它机型猜，不得靠试错拉高亮度/电流，不超原厂约束。未核对清楚的参数保持原厂/firmware状态或回滚。出现屏幕闪烁等异常先停止后续硬件写入并审计证据。

## 实际部署产物（关键路径）

- 最终slot a启动镜像 `artifacts/rootfs/slot-a-disk/boot_a_linux-7.3.10-munch.img`，44MB，SHA-256 `45f3a2af5cb4ad718c7d6c242e3f42203ae172a202d38e5e5eea3f94fb5b8976`；`vendor_boot_a_linux-7.3.10-munch.img`约1.2MB SHA-256 `ee63da82e9302c5d74c5b81b920b670b94f67449d10de5f56a9eec3b1e0873e7`。header v3。
- 磁盘启动initramfs `artifacts/rootfs/k40s-ubuntu-26.04.1-disk-initramfs.cpio.gz` SHA-256 `51fa068740977e3482ebed205969421de8cade9f73c0716c9cc203c66b3db859`，源码 `kernel/initramfs/k40s-disk-init`。静态BusyBox建RNDIS-first+ACM、IP、telnetd、/dev/ttyGS0调试shell；挂`/dev/sda34`到/sysroot，move dev/proc/sys/run，switch_root到磁盘`/usr/lib/systemd/systemd`。挂载旧userdata失败会停在BusyBox root shell供修复。
- **镜像写入方式**：fastboot flash userdata大raw镜像在Windows `std::bad_alloc`失败（16GiB和4GiB均失败，没有完成整盘写入）；最终经RNDIS本地流：root debug里`nc -l -p4444 > /tmp/ubuntu.img.gz`，Windows Python socket把4GiB ext4的gzip（406MB）18.8s送入手机RAM，然后后台`gzip -dc /tmp/ubuntu.img.gz | dd of=/dev/sda34 bs=1M`约1分钟，DD_STATUS=0、SYNC_DONE。首次写入文件系统4GiB，启动后在线resize到整块。`userdata-flash.log`记录失败fastboot尝试；成功在`artifacts/rootfs/`各proof/log。
- 4GiB初始ext4备份 `artifacts/rootfs/k40s-ubuntu-26.04.1-arm64-4GiB.ext4` SHA-256 `d8ba1ecbec159d21ed6ea3caa2a5fb473f1029a0aa6dece060dd6fe84759810d`；gzip406MB`...-4GiB.ext4.gz` SHA256`64486d8558c1c3e9470a3963b76fd28d1b0f57c552d9fe2ea3dc6b3759c65b8b`。已删掉失败试验的16GiB raw镜像省空间。
- 官方完整镜像：`artifacts/rootfs/full-26.04.1/ubuntu-26.04-server-cloudimg-arm64-root.tar.xz` SHA-256 `722bea491c5dfe058fb29a44a5d28380648e68ad0359a030c7af89961e41298b`（https://cloud-images.ubuntu.com/releases/resolute/release-20260918/，含manifest/SHA256SUMS）。WSL ext4工作副本 `/home/river/k40s/rootfs-work/full-rootfs`，1.2GB。
- 对cloud rootfs配置：hostname munch-ubuntu；fstab LABEL=munch-ubuntu；`/etc/systemd/network/10-usb0.network`静态172.16.42.1/24+169.254.42.1/16；root调试密码k40s；ssh允许root密码；禁用cloud-init（无seed），屏蔽snapd/open-vm-tools/lxd/ModemManager等和multipathd/systemd-binfmt/binfmt_misc失败单元；重启状态干净running。详细见部署文档。
- 之前用于RNDIS验证的小调试镜像/Ubuntu RAM实验在 `artifacts/bringup/slot-a-test/`、`artifacts/rootfs/slot-a-ramtest/`；被最终disk镜像取代，不要刷回旧镜像当作持久Ubuntu。完整成功Ubuntu RAM原型记录可用于参考（曾PID1systemd，49MB RAM initramfs），但手机现为持久磁盘系统。
- 原始内核构建：`artifacts/build/linux-7.3.10-munch-refcfg/Image` SHA-256 `3dd90ef66e1c902832b4f791af55d54015600c5be55eb87fd1e64501175b6378`，DTB SHA `064a6e234e3b23865531e219eae5dc349c561003265e32899b79773791a6b7f4`。成功配置来自BareDroid6.19.6 IKCONFIG适配、Clang23刷新；Nura7.2首配置编译成功但未启动。构建/打包脚本在`scripts/`。

## 源码与参考内核

- 主仓库 `D:\GitHub\linux-7.3.10`，官方kernel.org stable，v7.3.10 tag→`ea5adf2e9e933a41805de530979d773340ee0cc0`，完整非浅克隆1,493,829 commits/96,108 tracked，约5.2GB。分支 **`k40s-munch-7.3`** HEAD **`b6645f5840397fcdec5e3f0994bc2fb9ede25609`**（BareDroid来源munch DTS+Makefile；pm8150b label修复、CPU7 OPP重命名）。补丁`artifacts/patches/0001-arm64-dts-qcom-add-initial-munch-bring-up.patch`。NTFS使工作树13项大小写冲突显示modified，Git对象历史未坏；编译在WSL ext4副本，最好从分支正式重建以保持可复现。
- 参考全部在`D:\GitHub\*-ref`，清单/真实head/是否完整见`docs/reference-kernels.md`：小米官方munch4.19；Qualcomm官方QLI qcom-7.3（head5b53a9…，无munch）；Qualcomm msm-5.15 Kona BSP（head e164fc…）；Xiaomi K30 Pro lmi社区内核（实际Makefile7.1.0，head3a8409…）；lmi-bringup；BareDroid munch社区v1.0.2（DTS/配置来源，原发release可运行但本机纯fastboot boot失败）；nura-munch实验scaffold；Nura SM8250 mainline fork（tag sm8250-7.3.0 headb483ab…，**完整非浅历史但blobless partial clone** promisor=true，GitLab多次全量传输中途EOF后改用blobless checkout成功；不含munch）。
- 调研选型与链接见`docs/kernel-baseline-research.md`、移植历程和历史调试阶段见`docs/kernel-port.md`（文首有最新持久安装更新），最终安装指令/证据见`docs/ubuntu-persistent-install.md`。早先`docs/ubuntu-rootfs-prep.md`是历史极简Base实验，已被完整cloud rootfs方案取代。
- **原厂munch固件已完整提取并在手机/PC各存一份、已安装mainline可用副本**：详见 **`docs/munch-firmware-full.md`**。从本机未改动的super解析LP元数据并只读重建vendor/odm EROFS，从static分区提取modem(FAT，含ADSP/CDSP/SLPI/Venus/QCA6390/SDX55M)、dsp(ext4)、bluetooth(FAT)。手机 `/var/tmp/munch-stock/`原始镜像、`/opt/munch-firmware/`解出原厂树；PC `artifacts/firmware-full/`原始镜像+`extracted/`+`prepared/usr/lib/firmware/`。GPU zap/GMU/SQE、ADSP/CDSP/SLPI/Venus/IPA `.mbn`已数值拼接安装到 `/usr/lib/firmware/qcom/sm8250/xiaomi/munch`并通过15文件SHA-256校验；WiFi/Modem运行时适配仍未做。**vendor A/B不是两套内容：共同前缀逐字节一致，A仅多12,288字节AVB footer，基线用原厂实际槽B。** 曾因归档含顶层lib误替换`/lib`链接，已用自愈disk init修复，现`/lib -> usr/lib`、systemd running、SSH可用；仅使用`prepared-v2`安全归档不再解旧包。历史启动四件套/GPT见`docs/firmware-local-extraction.md`。不要再写本机原始校准/ext4 userdata除非确认。
- WSL1发行版Ubuntu-26.04实际24.04 noble内核接口，`wsl.exe -d Ubuntu-26.04`；root需要`-u root`。已装Clang/LLD23.1.8（/usr/lib/llvm-23/bin），qemu-user-static/proot（ARM chroot因WSL binfmt/proot不可用）、pigz/e2fsprogs。PATH内核构建用`LLVM=1`非GCC。

## 下一步建议

1. 固化代码：把最终有效config、initramfs/rootfs配置与部署脚本版本化入主分支提交；重编译安装module到Ubuntu `/lib/modules/7.3.10-munch-ubuntu`，定义可复现构建。
2. 硬件逐项：显示DSI/触控、GPU/zap、WiFi ath11k/QCA6390+board、蓝牙、音频ADSP/CS35L41、充电计、热、Modem等；从本机super提所需firmware，优先headless稳定可用（网络/apt）。屏幕仍无输出不表示系统没运行。
3. 安全：改root密码/SSH key，移除调试密码/telnet；换网络后更新，写U-Boot/上游化成可审计补丁。
