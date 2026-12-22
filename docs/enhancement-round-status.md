# 显示/USB/dmesg/SSH 完善轮次状态（2026-12-21）

目标：在已持久运行的 Ubuntu26.04.1 + Linux7.3.10 上，屏上正确输出启动/登录文字控制台；支持USB外部显示和Hub外设；清理dmesg；定位SSH登录慢。**硬件写入安全原则见`AGENTS.md`与`display-hardware-param-audit.md`：未经本机原厂证据核对的电压/电流/时钟/PDO不得写。**

## 1. 内置L11R屏幕文字控制台已工作

- 主line驱动`drivers/gpu/drm/panel/panel-xiaomi-munch-l11r.c`+`munch-l11r-init.h`+`munch-l11r-120.h`从第三方WoA参考移植；补丁与审核源保留在`artifacts/enhancement-round/patches/`，参考克隆`D:\GitHub\woa-xiaomi-munch-community-ref`。
- DTS panel compatible改`xiaomi,munch-l11r-38080a`，firmware路径改`qcom/sm8250/xiaomi/munch/...`，禁用不存在FSA4480。Linux7.3.10构建Clang23.1.8成功。
- 实机新内核`Linux munch-ubuntu7.3.10-munch-ubuntu#1 SMP PREEMPT Mon Dec21 14:08:34CST2026aarch64`：DRM `card1`+`renderD128`、`card1-DSI-1 connected/enabled`、`1080x2400`、`/dev/fb0` `msm-kmsdrmfb`1080x2400bpp32stride4352；backlight`munch-l11r`brightness536/max2047。dmesg记录L11R stock60Hz sequence sent/attached。
- 真framebuffer抓取`artifacts/enhancement-round/fb1.png/fb2.png`显示完整Ubuntu启动/systemd日志、`munch-ubuntu login: tty1`，文字清晰完整；另启动早期显示会在fbdev注册后回放console buffer到屏上。
- **vddio欠压修正**：只把L14A约束从1800–1880改到原厂overlay16要求的唯一1880mV；实测RPMH输出1880。详见`display-hardware-param-audit.md`。
- **整屏1Hz亮度闪规避（含早启）**：证据证明是fbcon光标约200ms重绘触发command-modeDPU提交，每提交整屏亮度瞬变；关闭光标闪烁后DPU计数完全停止，用户确认闪消失。只靠`/etc/tmpfiles.d/k40s-fbcon.conf`时#4开机头几秒仍闪，故最终在`drivers/video/fbdev/core/fbcon.c`把`fbcon_cursor_blink`默认改为false（纯软件），使首次fbcon注册即不启动blink；tmpfiles仍保留。#5实测`CURSOR=0`、DPU计数空闲冻结、VDDIO1880/DSI正常，**用户目视确认#5从开机最早文字起就稳定无闪**。纯软件、不改硬件寄存器。静态光标/文字可用。底层cmd-mode提交亮度瞬变仍未根治，待以后修DPU/TE/DSC。

## 2. USB Host软件与固件准备

- 用户要求外部显示器和USB Hub键鼠网卡。新内核已内建**USB host core,xHCI平台/PCI、DWC3 dual-role、PM8150B TCPM/VBUS驱动**，以及HID_GENERIC/INPUT_EVDEV/USB_HID、USB_STORAGE/UAS、USB_USBNET、RTL8152、ASIX/AX88179、CDCETHER/CDC_NCM、RNDIS_HOST、SMSC75xx/95xx、DM9601/MCS7830/PLUSB等常见USB网卡，`DRM_UDL=y`（USB2 DisplayLink显示器）、`TYPEC_DP_ALTMODE=y`。
- `/sys/bus/usb/drivers`运行时已注册：hub/asix/ax88179_178a/cdc_ether/cdc_ncm/dm9601/plusb/r8152/rndis_host/smsc75xx/smsc95xx/r8152-cfgselector/r8153_ecm/uas/udl/usb/usb-storage/usbhid。这是驱动注册证据，**不代表已经实际枚举过外接设备**。
- DTS修正来自WoA在munch实测的保守配置：connector`vbus-supply=<&pm8150b_vbus>`、op-sink-microwatt2.5W、source/sink PDO仅5V/500mA、VBUS reg max500mA。FSA4480禁用，PM8150B Type-C直接native role。运行时当前PC连接：TCPM `port0`当前device/sink（Host不是当前）、`usb_role=role=device`，UDC configured high-speed，`usb_vbus`enablecount0未对外供电。之前的source3A值已被改小到500mA，属于降额；**还未完成原厂反向OTG电流/GPIO46的逐项审计，也未做真实Hub/键鼠/网卡的带载实测**。
- **native DP结论修正**：通用原厂base DTB里`ssusb@a600000`虽写`dr_mode=drd, maximum-speed=super-speed-plus`且有`usb-ssphy-qmp-dp-combo`，但真正针对本机的**overlay16 fragment80把DWC3改`maximum-speed="high-speed"`、usb-phy只留HS；fragment81(`usb_qmp_dp_phy`)和fragment84(`usb_qmp_phy`)明确`status="disabled"`**。原厂munch固件主动关闭USB3/DP combo PHY，所以不能据通用base宣称可用。依用户安全写入原则，不在这台机器上冒险强启被原厂关闭的QMP/DP/retimer；native DP路线结论为原厂不支持/关闭。外接显示只能走原厂仍支持的**USB2 DisplayLink(`udl`)**，需用户提供真实DisplayLink设备。
- **FSA4480位置修正**：原厂确有FSA4480@42，但`qupv3_se11_i2c`在base是`/soc/i2c@a8c000`，对应主线`i2c11`，不是我们旧DTS放的`i2c15@884000`；旧ENODEV是总线编号映射错误。它用于USB-C SBU/模拟音频切换，不是本机USB3 DP的充分条件。已在源码移除错误i2c15节点并加注释，保持禁用以免无依据写SBU/音频切换寄存器。
- 手机/PC各有原厂固件副本并mainline安装：见`munch-firmware-full.md`。a650 zap/GMU/SQE、ADSP/CDSP/SLPI/Venus/IPA都来自本机原厂B基线，已SHA校验；WiFi/Modem的mainline运行时映射尚未完成。

### 实机外设验证（用户2026-12-21约14:50测试，#5内核，日志`artifacts/enhancement-round/dmesg-after-usb-tests-full.txt`）

- **OTG Host已实际工作**：角色切换后`xhci-hcd`注册USB1/USB2总线，dmesg枚举总线上真实外设，用户单接有线SKN无线键鼠接收器能在屏幕终端输入/回显。没有改任何电压/电流/PDO；仅使用已部署保守500mA source配置。
- **手机总线供电Hub带键鼠不响应；给Hub加外接供电后键鼠正常**，用户明确接受外接供电方案。日志显示外接供电Hub下`05e3:0610 GenesysLogic USB2.1 Hub`枚举，4端口，并在下游枚举SKN与Logitech `046d:c534` HID；`hid-generic`创建input/hidraw，键盘Mouse/Keyboard设备均绑定。外接供电Hub测试时需确保PC线断开，手机USB口不被PC/充电器同时占用；未查清前不要把VBUS 500mA提高。
- **USB以太网已被驱动成功绑定**：ASIX `0b95:1790 AX88179A bcd2.00`在Hub port1-1.2被`cdc_ncm`绑定，dmesg：`cdc_ncm 1-1.2:2.0 eth0: register 'cdc_ncm' ... 08:26:ae:3a:0c:cf`，udev改名`enx0826ae3a0ccf`。持久`/etc/systemd/network/20-usb-ethernet.network`：`Type=ether Name=enx* enp*usb* eth0` + `DHCP=ipv4 IPv6AcceptRA=yes`。**最终实机联网验证通过**：外接供电Hub+网线后networkd从192.168.3.253取得DHCPv4 `192.168.3.109/24`，默认路由经`enx0826ae3a0ccf`到`192.168.3.253`，DNS`202.96.209.5`；Windows对192.168.3.109 ping3/3并从LAN成功SSH，TCPM data_role=host/usb_role=host，VDDIO1880保持。证据`artifacts/enhancement-round/lan-usb-ethernet-proof.txt`。注意LAN上root密码仍为调试弱口令，测试完应断开或换密钥；不把这一调试配置当安全联网系统。
- **USB→HDMI实际设备识别**：插上后枚举`534d:2109 MACROSILICON USB Video`（USB高速度，仅`hid-generic` hidraw绑定，无UVC视频节点）。`534d:2109`是MacroSilicon HDMI→USB采集卡（输入HDMI到手机），并非把手机DP/画面输出到HDMI的适配器，方向相反；不能以它无外屏画面判断udl/DP失败。日志/用户测试中没有枚举任何DisplayLink厂商`17e9`设备；用户确认没有真正的DisplayLink，只有本次测试的USB→HDMI采集卡/Hub，所以无法做`udl`实机输出验证；外接显示当前受实物与原厂关闭DP的硬件边界限制。
- **带HDMI的Type-C Hub**：GenesysLogicHub下游另有`1d5c:7102 Fresco Logic Generic Billboard Device`。Billboard是USB-C altmode协商用的提示设备；手机当前只启用USB2 HS PHY、无QMP USB3+DP combo/DP控制器与orientation mux，因此不会输出DP视频，Hub HDMI自然无画面。**Type-C直连显示器同理，是native DP altmode尚未适配，不是面板/HDMI线问题。**
- 结论：USB主机+键鼠（外部供电Hub）已实机验证；USB以太网枚举成功待联网；USB外接显示需要真正DisplayLink适配器（当前未出现17e9）或继续适配native DP altmode（需要对照原厂QMP USB3-DP PHY、DPU/DP controller、Type-C orientation/DP altmode mux供电等，先审计不可猜寄存器）。

## 3. SSH登录慢：已定位并缓解

- 用户现象：登录建立阶段慢，进去后不慢。实测重启后首连冷启动wall约4.6s，后续plink约1.2s；服务器sshd日志`Accepted password`至session open几乎0瞬时，首登pam_systemd等`user@0.service` Ready约2.8–3.1s CPU时间，systemd-analyze blame首登user@0约3.3s。不是TCP banner/UseDNS/密码校验慢。Linux用户名下有11个默认user socket（dbus/gpg/ssh-agent/snapd等）在首次登录一起启动耗CPU。
- 措施：`loginctl enable-linger root`生成`/var/lib/systemd/linger/root`，开机即并行预热root用户管理器。重启实测linger=yes、user@0在启动早期active；**重启后第一次成功SSH（含Windows plink进程启动）0.625s，第2次0.404s**（改前首次4.597s）。服务器仍用root调试密码，与本次慢无关。
- 证据`artifacts/enhancement-round/ssh-latency-audit2.txt`、`ssh-linger-setup.txt`、`reboot-linger-cursor-proof.txt`。持久化tmpfiles与linger均已跨重启验证。

## 4. dmesg清理与剩余项

第一轮增强后已消除FSA4480 -ENODEV、TypeC deferred、多数sync_state；当前固件已复制到`/usr/lib/firmware`。待继续清理的主要根因：
- `CONFIG_DEVFREQ_THERMAL=y`可修`msm_devfreq_init Couldn't register GPU cooling device`。安全配置。
- `CONFIG_INTERCONNECT_QCOM_OSM_L3=y`可修`cpufreq-hw Failed to find icc paths`deferred（原为=m没有安装ko）。安全配置。
- `CONFIG_BINFMT_MISC=y`可修systemd automount binfmt警告（原=m）。
- `CONFIG_QCOM_Q6V5_PAS=y`+`QCOM_SYSMON=y`使ADSP/CDSP/SLPI remoteproc真正加载原厂固件（原=m导致/sys/class/remoteproc为空）。`QCOM_PD_MAPPER`仍=m因QRTR=m；PAS主体可先启用，后续再处理QRTR PD。
- GPU `vdd/vddcx dummy regulator`、PCIe `vdda/vddpe-3v3 dummy`、UFS vdd-hba、DSI PLL provider早期WARN、audio dai/cpufreq其余等仍需逐项找原厂供电/驱动依据；不得把改loglevel隐藏警告当修复。
- **已构建并实机验证最终版本`#5`**：在`#4`清理版基础上只增加fbcon默认no-blink；Image SHA-256 `6f8643793b3966d0c49c72b68317e49f5b0b905ac3109e131f7f1782b06a9104`，DTB `69636851c5ea494aee64dac157b014640539fec0a6e881f0373cea44a2f5170a`；镜像目录`artifacts/enhancement-round/slot-a-early-noblink/`，boot SHA-256 `a8bb1ef66d8f7c1a180100afe96a118b6fa54a530c273e1bf698fa238c8629c3`，vendor_boot SHA-256`57adff5b50ab5a157bde2061b03dc61c56f6097a80a774b1e965b7228f83d82f`。运行`Linux munch-ubuntu 7.3.10-munch-ubuntu #5 SMP PREEMPT Mon Dec 21 14:37:35 CST 2026 aarch64`。日志`artifacts/enhancement-round/final-clean-runtime-result.txt`（#4同配置）与`early-noblink-runtime.txt`（#5）。拍板前一个`#4`清理版镜像仍在`slot-a-final-clean/`，仅无早启内核默认修复。
- 实测清理有效：GPU `Couldn't register GPU cooling device`消失（DEVFREQ_THERMAL=y）；`cpufreq-hw Failed to find icc paths`deferred消失，`policy0/4/7`均存在并报告scaling_cur/min/max（OSM_L3=y）；systemd binfmt automount成功、`/proc/filesystems`有binfmt_misc、`/proc/sys/fs/binfmt_misc/python3.14`注册成功；systemd running且0 failed。
- PAS实验记录：#2仅启用PAS/SYSMON但QRTR仍=m，出现`failed to initialize qmi handle`反复重试；#3补QRTR=y/PD_MAPPER=y后QMI错误消失、remoteproc0..2出现但rootfs还未挂载时找不到initramfs里的固件，全为early -2/offline，反而增加dmesg噪音。**最终#4撤回`QCOM_Q6V5_PAS`**，避免退化；固件仍在磁盘/init路径备用，将来若要音频/传感器DSP，应把匹配固件随initramfs携带或root挂载后触发并单独实机测试。QRTR/PD_MAPPER/SYSMON内建本身无告警可保留。
- **剩余真实告警（#4）**：GPU `vdd/vddcx not found using dummy regulator`；DSI PHY provider早期`DSI PLL lock failed`+两个clk WARN（之后驱动可正常显示，属待查clock provider reparent问题）；PCIe1c00000 `vdda/vddpe-3v3 dummy regulator`仍在多次deferred重试；`No soundcards found`及`snd-sm8250 MultiMedia1 error getting cpu dai name`；以及早期ABL `Kernel image misaligned`/PSCI firmware PC-mode警告等。没有虚报清理完成；不能用改loglevel隐藏当作修复。

## 5. 镜像和历史

- 当前运行最终镜像`artifacts/enhancement-round/slot-a-early-noblink/`：boot`a8bb1ef6...`、vendor_boot`57adff5b...`（#5）。VDDIO1880 DTB `69636851...`。源码已提交canonical分支`k40s-munch-7.3` commit **`eb3bf334116158596b1cf169f4091b06c5b2a630`**（7文件：L11R驱动/初始化头、Kconfig/Makefile、munch DTS、fbcon默认关闭blink）。
- 第一次增强镜像`slot-a-enhanced/`VDDIO仍1800有欠压，已弃用，不回刷。最初稳定无屏镜像保留`artifacts/rootfs/slot-a-disk/`（自愈initramfs，无显示驱动）可兼容旧root，但会失去修复；若需回滚须说明。
- 后续构建/刷入/测试事实追加记录；目前核心显示文字、闪动规避、SSH延迟已完成；USB实际外设和完整dmesg清理仍未完成，goal保持active。

## 6. SSH改为专用密钥、禁止密码（2026-12-21 15:21）

- 本地生成专用ed25519私钥`C:/Users/River/.ssh/id_ed25519_munch`（不覆盖旧id_rsa），公钥指纹`SHA256:YB+vzyDSJVg7VJ/Xf6A2lebRX6LviBYNYKnzvIQLl9w`，注释`k40s-munch-ubuntu-20261221`。公钥仅追加到手机`/root/.ssh/authorized_keys`（目录700/文件600，108bytes），未改授权账号。
- Git Bash OpenSSH验证LAN hostkey为`SHA256:asgfiuZR1ixP57D69u1uHnP2wsh/y6ERzdEEtxVmdVc`一致后加入known_hosts。`~/.ssh/config`增加`munch-lan`(192.168.3.109)与`munch-usb`(169.254.42.1)，专用IdentityFile、IdentitiesOnly、publickey only、严格host check。用法：`ssh -F "$HOME/.ssh/config" -o BatchMode=yes munch-lan`。
- 正向密钥测试OpenSSH trace：`Server accepts key` → `Authenticated to 192.168.3.109 ... using "publickey"` → `KEY_LOGIN_OK uid=0(root)`，`BatchMode=yes`无密码回退。证据`artifacts/enhancement-round/ssh-key-enroll.txt`、`ssh-key-login-test.txt`。
- 手机`/etc/ssh/sshd_config.d/00-k40s-key-only.conf`：`PubkeyAuthentication yes`、`PermitRootLogin prohibit-password`、`PasswordAuthentication no`、`KbdInteractiveAuthentication no`、`AuthenticationMethods publickey`。旧drop-in备份`/root/sshd-dropin.pre-key-only.bak`。`sshd -t` rc0；reload `ssh.service`后负向测试只返回`Permission denied (publickey)`，正向仍成功。证据`ssh-key-only-policy.txt`。
- 手机本机tty密码仍保留（未锁账号）；远程SSH不再接受旧调试密码，后续自动化必须用key。若LAN IP变化需改munch-lan的HostName或用munch-usb；此专用私钥不要用于其它主机。
- 联网后Ubuntu unattended-upgrades自动安装官方安全更新并reexec systemd，属正常更新；`systemd-networkd-wait-online`因usb0无载波在启动时失败，已disable/reset，核对`SYSTEM_STATE=running`、`FAILED_COUNT=0`、`enx0826ae3a0ccf`仍DHCP192.168.3.109。证据`post-ssh-key-system-health.txt`。
- 实时外设快照`hub-hdmi-live-status.txt`：Hub下游只有AX88179A网卡、SKN/Logitech HID和Fresco Billboard；无534d采集卡、无/dev/video*、无新增外部DRM卡，仅内置card1-DSI-1 connected。Billboard不等于输出画面。用户确认没有真正DisplayLink，只有MacroSilicon采集输入卡，因此当前实物无法做USB外接显示输出验证。

## 7. 按用户要求继续做USB3/DP实验（独立分支，不是稳定版本）

- 独立分支`k40s-usb3-experiment`：commit `429d8a560df0282823a66057b41916ca23c0c8a8`启用QMP组合PHY/FSA4480(i2c11)/DRM DP并公布DP Alt Mode；另一个后续commit把typec_displayport策略改为伙伴支持时优先pin C。
- 实验Image：`artifacts/enhancement-round/slot-a-dp-prefer-c/boot_a_linux-7.3.10-munch.img` SHA `3986d9835be8e1f5093fa588052e2c7153c476e1a0aeccec444792b7069b8c22`，运行uname `#7 SMP PREEMPT Mon Dec 21 16:02:43 CST 2026`；vendor_boot实验`slot-a-dp-experiment` SHA `583569c649e5ed9c3c79901613b59fdc4749c67d995cb64576058a17ae708caf`。**稳定#5仍保留`slot-a-early-noblink`，实验分支不要合并/当稳定。**
- 成功进展：QMP PHY绑定并报告DWC3 max super-speed-plus，vreg_l18a=912mV/vreg_l9a=1.2V在范围内；FSA4480在i2c11@42真实响应DEVICE_ID0xf1；DRM新增card1-DP-1且DP控制器绑定；Type-C伙伴协商SVIDff01 active=yes mode1，支持pin C/D，hpd1，选择pin C后QMP日志明确`switching from qmpphy mode0 to1`(DP-only)。USB3根usb2存在10000Mbps root hub但无下游SS设备。
- FSA只读诊断`i2cget -y -f11 0x42 reg`：rail enable(0x04)=0xf8(USB+SBU启用)，select(0x05)=0x78反向下选USB+SBU。临时改select0x18正向也AUX失败，已恢复0x78。i2c-tools仅为诊断安装。
- 关键失败：DP HPD/OOB到达MSM DP，日志`drm:msm_dp_hpd_plug_handle`，随后`drm_dp_dpcd_probe ... 0x00102 AUX -> ret=-110`(ETIMEDOUT)，两次重试仍超时；EDID0/modes空、dp_debug rate0 lanes0，未进link training。D和优先C/DP-only同样失败，FSA正向/反向同样失败。DP控制器core_aux clock on，QMP aux/com_aux/pipe clocks on；USB3 PHY是否物理接到SBU/SS差分线仍无法由软件证明。
- USB3设备实测：用户插入`174c:55aa ASM1153E`USB3 SATA桥，经Genesys`05e3:0610 USB2.1 Hub`只在usb1以480Mbps枚举，usb2无下游；Hub自身只有USB2.1 id0610，不能据此测手机USB3物理层。需USB3-rated直连OTG适配器或真正有SuperSpeed companion的USB3 Hub。
- 原厂overlay16仍明确禁用QMP，以上只是按用户明确要求的实验；因此目前没有外接HDMI图像，不应声称支持。安全建议回滚稳定#5；若继续，仅剩移植原厂QMP PHY初始化/排查DP AUX硬件走线等高风险/无保证路线。当前实验#7运行中，回滚尚未执行。

## 8. QMP运行时探针实验异常与紧急回滚（2026-12-21 16:26）

- 原厂4.19 `boot_b`内核已用vmlinux-to-elf恢复135672符号到`artifacts/enhancement-round/stock-kernel-4.19.157.symbolized.elf`（55MB，可给IDA），证明确实链接MSM QMP USB-DP与DisplayPort驱动符号（`msm_ssphy_qmp_probe/init/dp_combo_reset`、`dp_ctrl_on`、`dp_link_*`、`dp_display_fsa4480_callback`等）；仅证明原厂有驱动代码，不证明munch线路已接，也不代表启用。
- 实验分支给mainline QMP加MUNCHDBG计数日志，Image `6c24e19550da3e526f65869fc9192b7840271e9c677c77c91281558dfd03b114`（打包boot `c626b262...`，`#8 SMP ...16:15:26`）。直接USB启动时FSA4480意外报-ENODEV、DP无回调，systemd仍running；用户接回Hub+HDMI后手机黑屏、LAN失联。**探针可能导致崩溃/卡死，具体原因未确定，不继续在实机运行该probe Image。**
- 用户已物理进入FASTBOOT；已立即刷回稳定`artifacts/enhancement-round/slot-a-early-noblink/boot_a...img`(SHA a8bb1ef6...)和`vendor_boot_a...img`(SHA57adff5b...)。恢复证据`artifacts/enhancement-round/recovery-stable-5-proof.txt`：`RECOVERED_STABLE_5`，uname `#5 SMP PREEMPT Mon Dec21 14:37:35`,systemd running,CURSOR=0,backlight536,DSI connected/enabled,vddio1880,QMP/FSA未绑定,MUNCHDBG计数0。**当前运行=稳定#5，不再运行QMP/DP实验。**
- 结果：native DP仍未成功或证明硬件支持；实验只证明驱动可绑定、Typec协商到DP pinC/D和FSA切SBU，但AUX DPCD probe总是timeout(-110)，无法完成链路。原厂overlay16禁用QMP是强证据但非电路级定论；需离线继续反汇编或用逻辑分析仪确认AUX/SS物理走线，不能在实机上再盲试未知初始化。

## 9. 最终稳定3A版本（2026-12-21 16:53，当前运行）

- 用户最终确认：按资料munch为USB2端口且不支持视频输出；官方PM8150B OTG硬件表和munch驱动默认支持3A，授权实际限流调整至3A。停止USB3/DP实验，不把QMP禁用作为未完成缺陷。
- 稳定分支`k40s-munch-7.3`提交`49f7dfb19d42`：只把`pm8150b_vbus` regulator min/max从500000改3000000；QMP仍disabled、FSA未启用、无DP/探针；外部Type-C Rp/PDO通告保持500mA不变。
- 最终镜像`artifacts/enhancement-round/slot-a-stable-3a/`：boot SHA256`f8b7fa06192ee4817422a8102991f111c9d113c56f8dd1652e5c73b27e87ae86`，vendor_boot SHA256`714a1ce982d8ea4c7e3dc0c32f65f9ca2bc2082a7a647524c8ec3ea1cf4e5b6e`。实机uname `Linux munch-ubuntu 7.3.10-munch-ubuntu #9 SMP PREEMPT Mon Dec21 16:52:21 CST2026 aarch64`。证据`final-stable-3a-runtime-proof.txt`：systemd running,CURSOR0/backlight536,DSI connected/enabled,`usb_vbus ... 3000mA`,QMP disabled,FSA disabled,card1-DP-1不存在,MUNCHDBG=0,max_speed high-speed,key+password SSH,cpu policies0/4/7,OOPS0/UNDERFLOW0；剩余可选供电器dummy告警18行未清。
- 3A实测证据：在3A实验DTB+稳定#5 Image下，第一次直接插Lenovo SL700 1TB曾黑屏需用户手动重启；重启后盘被识别为UAS `sdg` 1.00TB，但仅USB high-speed480Mbps，无SuperSpeed。3A解决供电使盘可用，但USB3物理不成立。所有实验DTB已撤回，当前只运行stable3a。

## 10. GNOME/Wayland + Adreno GPU 加速与 dmesg清理（2026-12-21 17:22）

- 安装Ubuntu官方`ubuntu-desktop-minimal gnome-shell gnome-session gnome-control-center gnome-terminal gdm3 xwayland mesa-utils mesa-vulkan-drivers vulkan-tools libgl1-mesa-dri libegl-mesa0 libgles2 libgbm1 libglx-mesa0`。新建普通用户`munch`（UID1000，密码1，仅此调试机），加入adm/cdrom/sudo/dip/video/plugdev/netdev/input/render。GDM配置`AutomaticLoginEnable=true,AutomaticLogin=munch,WaylandEnable=true`，默认`graphical.target`。重启后loginctl会话Type=wayland Class=user，进程`gnome-shell --mode=ubuntu`，环境`XDG_SESSION_TYPE=wayland XDG_CURRENT_DESKTOP=ubuntu:GNOME`。用户目视确认GNOME登录/桌面画面正常。
- GPU固件：stock `a650_sqe.fw`版本0x93不符合主线≥0x95安全检查。安装Ubuntu官方`linux-firmware-qualcomm-graphics 20260319.git217ca6e4-0ubuntu1.1`，解压其`qcom/a650_sqe.fw.zst`到`/lib/firmware/qcom/a650_sqe.fw`，新SQE31964B SHA256`c863ceac3a823af215205d7803776bfdc68098c2c2a5d2fd05b4aa77cd336b4b`；GMU与stock相同df79fa…。主线通过SQE校验，GMU固件v2.1.8。原文件备份`/var/backups/munch-firmware/`。
- ZAP：之前`prepare_munch_firmware.py`把mdt+b*.mnb拼接的15396B被`qcom_pas_init_image`返回-22；Ubuntu通用A650 zap也-22。改用**原厂`a650_zap.elf`13964B原封不动**，SHA256`a1aeb3e2fcf431a7a3b988f2bc1b47b1e4484f6220c5b6ffc42daf114f7f878f`，在DTS firmware-name路径安装后PAS接受、GPU初始化成功。现手机`/lib/firmware/qcom/sm8250/xiaomi/munch/a650_zap.mbn`为该原厂签名ELF，备份旧拼接版`a650_zap.mbn.stock-assembled`、通用版`a650_zap.upstream-generic`。
- GPU验证：`eglinfo -B` renderer`FD650`、Mesa26.2.4、GL4.6/GLES3.2；在munch用户真实`wayland-0` socket中Wayland platform renderer也是FD650。GNOME journal：Running GNOME Shell mutter50.1 as Wayland display server / Created gbm renderer for card1 / GPU card1 selected primary from builtin panel / Obtained high priority EGL context。devfreq305↔670MHz有实际转换、GPU runtime suspend正常、kernel GPU fault/error计数0。`vulkaninfo --summary`在该Mesa/KMS组合的VK_KHR_display plane属性上报ERROR_OUT_OF_HOST_MEMORY，未用它宣称Vulkan全通过；OpenGL/GLES硬件加速由EGL和GNOME实证。证据`gui-stage-*`、`gpu-after-stock-zap-elf-reboot.txt`、`gpu-renderer-after-stock-zap.txt`、`gnome-wayland-gpu-proof.txt`。
- 内核清理1/2稳定分支（提交见git log）：GPU vdd/vddcx改`devm_regulator_get_optional`（NULL-safe，由GMU/GPUCC管理，NO dummy告警）；禁用未实现的pcie0/pcie0_phy和sound节点；UFS可选vdd-hba缺失降dev_dbg（并非硬件启用）；fragment加`# CONFIG_SOUND is not set`禁ALSA核心。最终Image `ccae75325f0fc1245cb8db2578272b49d74d14748ac9868cff4eb47f0e385cc9` ->镜像`slot-a-gui-cleanup2/` bootSHA`2b637039398398920bc51e8084e0c5d3b2fcabddca8190845a53072d8fda23fd`, vendor `439321217af4e90b0c19783fd10db102ad3061cb98c7917ac11e48a27dc461ee`。运行uname`#11 SMP PREEMPT MonDec21 17:21:31 CST2026`。
- **最终#11开机journal核验**：systemd running, default graphical.target,GDM active, munch自动登录Wayland; `WARNING:`=2（均DSI早启clk的clk_core_disable/unprepare WARN）, `ERROR`=0,dummy=0,No soundcards=0。剩余非零项：DSI early PLL lock pr_err1 + clk WARN2（deferred probe重排orphan clock时触发，随后显示正常）；systemd`bpf-restrict-fs: Failed to load BPF object: No such process`1（可选BPF LSM hardening，内核缺相应BTF/direct-call条件）；ABL`Kernel image misaligned`、PSCI `failed to set PC mode -3`（Firmware Bug提示，非模块可禁，未修）。**不能称dmesg已彻底清零；没有清环冒充。**

## 11. cleanup3 BPF实验撤回与最终GUI状态（2026-12-21 17:30）

- cleanup2为实际长期采用版本Image2b637039…，运行#11。GPU加速证据：EGL FD650/GL4.6/GLES3.2、GNOME Wayland环境`XDG_SESSION_TYPE=wayland XDG_CURRENT_DESKTOP=ubuntu:GNOME`，mutter gbm renderer card1，devfreq工作，无GPU故障。`vulkaninfo --summary`仅VK_KHR_display扩展枚举失败，不据此称Vulkan全通。
- 尝试cleanup3禁用BPF_LSM和SOUND：`final-gui-cleanup3-runtime-proof.txt`显示GNOME/GPU正常但systemd`bpf-restrict-fs`仍Failing，LSM仅capability（安全退步）且告警未消。因此已回退boot_a至cleanup2镜像，保留SOUND=n、BPF_LSM=y恢复。永久状态`final-cleanup2-restored.txt`。
- 仍余dmesg：DSI早期PLL lock pr_err+两clk WARN（尚未修），systemd可选BPF LSM失败（无BTF，需完整DEBUG_INFO_BTF重编才可能真解），ABL kernel misaligned与PSCI set PC mode Firmware Bug提示。未继续清环冒充。目标保持active至这些被真正处理或明确范围。

## 12. BTF启用真正修复systemd BPF（2026-12-21 17:49，当前#14）

- cleanup2尝试禁BPF_LSM无效已回退。随后正确启用DWARF/BTF：`CONFIG_DEBUG_INFO=y, DEBUG_INFO_DWARF_TOOLCHAIN_DEFAULT=y, DEBUG_INFO_BTF=y, BPF_LSM=y`，恢复LSM含bpf；WSL pahole v1.25，全量重编成功，vmlinux390MB含.BTF/.BTF_ids/debug_info，Image50MB。
- 最终BTF版运行`#14 SMP PREEMPT MonDec21 17:40:11 CST2026`，镜像`artifacts/enhancement-round/slot-a-gui-btf/` bootSHA`24570448b895748473b77c760fc62513a54d380962e51ac8ce16de9df7fc86a3`,vendor`43932121…`。证据`final-gui-btf-runtime-proof.txt`。
- 实机：systemd running,GDM active,munch自动登录`XDG_SESSION_TYPE=wayland XDG_CURRENT_DESKTOP=ubuntu:GNOME`;`/sys/kernel/btf/vmlinux`7,347,512bytes;LSM capability,bpf;GPU GMU v2.1.8 loaded,runtime suspended,cur305MHz无错误。systemd日志`bpf-restrict-fs: LSM BPF program attached`，**原Failed已真正修复**。
- 最终剩余(全boot journal)：`ERROR`0,dummy0,No soundcards0,systemd BPF失败0；`WARNING:`2（DSI early orphan clock reparent clk_core_disable/unprepare），`DSI PLL(0) lock failed` pr_err1/`PLL(0) lock failed`；ABL kernel image misaligned、PSCI failed set PC mode两条Firmware Bug。未把清环或降级当修复。当前#14为最佳稳定版本（可回滚cleanup2 #11），goal仍active至DSI/固件提示处理或明确边界。

## 13. 触摸屏与电源键进展（2026-12-21 18:21，当前#18）

- 触摸：原厂实际为FocalTech focaltech_spi配置FT3658U，appID56:52，非直接I2C edt-ft5x06。采用WoA最小主线驱动munch-ft3658u.c/munch-touch-protocol.h（源自小米OSS，无固件写入/升级，只读现有应用固件、CRC/10点Type-B）；DTS xiaomi,munch-ft3658u，IRQ39下降沿、resetGPIO33 ACTIVE_LOW、VIO L1C、VDD L10C、raw8640x19200。首次#17驱动已内建但CONFIG_SPI_QCOM_GENI=m未装故SPI4无driver/spi设备。补CONFIG_SPI_QCOM_GENI=y后#18实机：spi4.0存在，munch-ft3658u app56:52 ready raw8640x19200 IRQ167,input `POCO F4 FT3658U Touchscreen` event2 registered。用户实机确认触摸/点击正常响应GNOME。证据`touch-geni-runtime-proof.txt`及用户确认。
- 电源键：CONFIG_POWER_RESET_QCOM_PON=y内建后#15已实机绑定qcom-pon→pm8941-pwrkey/resin，input pm8941_pwrkey event0 KEY_POWER。logind HandlePowerKey=ignore防误关机已写。用户反馈“电源按钮正常了”，硬件输入工作；但短按息屏亮屏的明确策略/实测仍未完成，不得用注册冒充功能验收。
- 用户报告进入GNOME后屏有轻微亮度闪，说明此前fbcon光标禁用只解决Console阶段提交；GNOME连续刷新仍可能触发command-mode亮度波动。待独立审计，未把其归为已解决。
- 当前运行#18候选镜像`artifacts/enhancement-round/slot-a-pon-touch-geni/` boot794ed617…/vendoraa9ff32…；稳定回滚#11 cleanup2/#14 gui-btf仍保留。源码触摸提交见git log；fragment含SPI_QCOM_GENI=y,TOUCHSCREEN_MUNCH_FT3658U=y。Goal仍active直到电源键息屏实测/Gnome闪动及最终归档。

## 14. 触摸+电源键实机完成（2026-12-21 18:26）

- 触摸最终验证#18：`spi4.0`绑定`munch-ft3658u`，日志`FT3658U app 56:52 ready raw coords8640x19200 IRQ167`，input `POCO F4 FT3658U Touchscreen` event2。用户实机确认触摸/点击正常响应GNOME。提交`1305dff4669e`；最终候选`slot-a-pon-touch-geni/`。
- 电源键硬件：#15起qcom-pon内建绑定，`pm8941_pwrkey` event0 KEY_POWER。部署`/usr/local/sbin/munch-powerkey-toggle`和`/etc/systemd/system/munch-powerkey-toggle.service`，监听KEY_POWER value1切换`/sys/class/backlight/munch-l11r/bl_power` 0↔1，不挂起SoC；logind `HandlePowerKey=ignore`防关机，GNOME munch用户power-button-action设为`nothing`避免重复动作。用户实机短按一次息屏、再按一次亮屏均正常；证据`powerkey-toggle-runtime-proof.txt`。
- 剩余不属本goal验收：用户报告GNOME连续刷新时轻微亮度闪仍存在（Console阶段规避只覆盖fbcon）。`pcie/sound`暂时禁用以清dmesg。Goal触摸+电源完成。

## 15. 开机蓝块/蓝条根因修复 + 裸启动卡死修复（2026-12-22 01:00，最终 #81）

- **蓝块根因已定位并修复**：`dispcc-sm8250` 的 probe 在面板驱动 probe 之前改写显示 PLL/时钟门控，而 bootloader 的 Redmi Logo 仍由 L11R 扫描；此时 GPIO 控制器尚未 probe，gpiod 返回 `-EPROBE_DEFER`，无法用 gpiod 提前复位。`disp_cc_sm8250_probe()` 最前面直接清 SM8250 TLMM north tile GPIO12 输出位（`reg[2]+0xc004` bit1，实测 `0x00000003 -> 0x00000000`，active-low reset），早于任何 PLL 写入。用户确认蓝块彻底消失并多次启动复核；最终清理版再次确认干净。
- **定位方法**：冻结法逐点二分。#74 `start_kernel` 第一行冻结 = 正常 Redmi Logo；#76 `dsi_phy_driver_probe` 入口冻结 = 上半屏蓝紫花屏、下半屏 Redmi Logo（用户照片 `artifacts/enhancement-round/photo-freeze-phy-entry.jpg`）；#78 `msm_drm_register` 入口 = 蓝屏已闪过；#79 dispcc gpiod 提前复位 `-517`；#80 TLMM 直接写后蓝块消失。
- **保留的显示修复**（清理后相对 HEAD 仅 4 个文件）：`dispcc-sm8250.c` 提前 TLMM 复位（根因）；`clk.c` orphan reparent 不临时开关未 prepare 的 DSI PLL；`msm_fbdev.c` 新分配 GEM + memset，不复用 stolen 显存；`panel-xiaomi-munch-l11r.c` 默认 120Hz + on 后补发原厂 MIPI PPS。所有 DPU/DSI/atomic/fbdev/panel 的调试日志、PPDONE 背光 hold、冻结/纯色帧、亮度 0/display-off 实验均已移除，相关文件恢复基线。
- **附带修复裸启动卡死**：原 initramfs 在无 USB 主机时打开 `/dev/ttyGS0` 会阻塞，卡在 mount userdata/switch_root 前；实测裸启动 kernel 86.5s，阶段日志 6→7 间隔 1.288s→171.108s。已将 ACM 调试 shell 打开/写入放入后台子 shell、移除 ttyGS0 等待、udhcpd 后台化、UDC/网卡等待 20s→5s。裸启动恢复为 kernel 1.418s + userspace 5.130s = 6.548s（插 USB 6.29s），最终清理版 6.214s；用户确认启动正常。
- **最终产物**：`artifacts/enhancement-round/slot-a-final/`，boot SHA `101d0e5e068b835be475f2863667ad4c86993e3e5a247625f57f390a8e2cd0ef`，vendor_boot SHA `9f5a543d08bbe0600cdc3350ab8bc874e6ee864724c04f56b0517916a986f25f`；内核 Image SHA `fae62063df5300e66a19ab3939641c1f0a996275c41091030aa2eeeb3ae5579a`（`#81 SMP PREEMPT Tue Dec 22 00:39:45 CST 2026`）；最终 initramfs `artifacts/rootfs/k40s-ubuntu-26.04.1-disk-initramfs-final.cpio.gz` SHA `307f4a08984eb3b11d0bf827dc4d06ac0afdb87e61fec249c1d393ebe6c2250a`。
- 完整根因、调试/修复分类与证据见 `docs/display-blueblock-rootcause-2026-12-22.md`；最终启动证据 `artifacts/enhancement-round/final-runtime.txt`（systemd running、GDM active、DSI connected、brightness 536、无调试标记）。回滚基线仍是 `slot-a-freshfb-orphanfix/` #40，原 initramfs 与原 init 脚本均保留。
- 内核源码提交：`e7d8a5e4f75e drm/msm: fix L11R boot logo corruption and display bring-up`（仅 4 个显示修复文件；调试/测试改动已排除）。

## 16. 蓝牙 / WiFi / 电池充电 / 桌面清理（2026-12-22 01:55，当前 #82）

- **蓝牙已工作**：安装模块与原厂 QCA6390 固件（`qca/htbtfw20.tlv`、`htnv20.bin`），DTS 加本地管理地址 `local-bd-address=[01 e0 cf c8 37 02]` → **02:37:C8:CF:E0:01**；`hci0 UP RUNNING` HCI 5.2，`bluetoothctl scan` 实际发现多台设备（含 Logi M196 等）。`bluetooth.service` active。
- **WiFi已工作**：启用 `&pcie0`/`&pcie0_phy`，安装 ath11k 模块；原厂 `amss20.bin→amss.bin`、`m3.bin`、`bd_l11r.elf→board.bin`（**完整 ELF，不能只取 .data**）；DTS `wifi@0` 加 `local-mac-address=[02 37 c8 cf e0 02]`；安装 NetworkManager 并连接用户 WiFi **ttslow5G**，IP **172.16.1.68/24**，ping 1.1.1.1 成功，Windows 可经 WiFi SSH。
- **电池电量与安全充电**：PM8150B SMB5 主线驱动（qcom_smbx v4 backport，commit `889f6d4ca4f5`）+ PM8150B charger/ADC5 节点；外部 **TI BQ27Z561** 电量计（i2c16@55，主线 bq27xxx 原生支持，commit `6ac7f1fd89b9`）。当前 **4.44V 浮充（原厂 max-voltage）、2.2A FCC（原厂冷档安全值）、SDP 500mA/DCP 1.5A 输入**；UPower/GNOME 已显示电量，用户确认电池图标。**未启用原厂12.4A/67W超级快充**：原厂配置 BQ25970/BQ2597x（或 LN8000/SMB1390 备选）电荷泵与完整 JEITA/thermal/usbpd_pm 框架，主线 7.3.10 尚未移植，绝不直接抬高电流；官方 `bq2597x_charger_munch.c` 已审计但未移植、未写充电泵寄存器。用户明确“快充先放一放”。已加入保守 PD PDO `5V/9V/12V @1.5A`（最高18W，原厂12V/6.2A总线上限内），**尚未用PD充电器实测**。
- **桌面**：Dock `show-mounts=false`；udev 规则按 `ID_PATH=platform-1d84000.ufshc-scsi-*` 设置 `UDISKS_IGNORE=1` 隐藏内部UFS分区（USB存储不受影响）。安装 `fonts-ubuntu` 修复缺失的 Ubuntu Sans Mono（原回退到比例字体 DejaVu Sans），终端 profile 设为 `Ubuntu Sans Mono 12`。安装 Noto CJK/Noto CJK Extra/WQY/AR PL 中文字体 + 中文语言包，系统/账户 locale 设为 `zh_CN.UTF-8`，`user-dirs.locale=zh_CN` 但目录名保持 `Desktop/Downloads/...` 英文；重启 GDM 后中文会话生效。用户目视确认中文界面、终端字体、Dock 图标消失、电池图标四项全部正常。
- 当前镜像 `artifacts/enhancement-round/slot-a-pd18w/`（boot `fd15aea5…`、vendor_boot `87404f09…`、Image `7429aa29…`、DTB `84ae109f…`）；模块 tar `7afb2556…`。完整记录见 `docs/bluetooth-wifi-battery-desktop-2026-12-22.md`。

## 17. Vulkan 驱动确认与 vulkaninfo 修复（2026-12-22 02:05）

- 用户报告 `vulkaninfo --summary` 报错“好像没有 Vulkan 驱动”。实查 `mesa-vulkan-drivers` 26.2.4、`vulkan-tools` 1.4.341 已装；`vkcube` 在 Wayland 和 Xwayland(XCB) 下都成功选择 **Turnip Adreno (TM) 650**（`vkcube --c 60 --wsi wayland` / `--wsi xcb`，rc=0），EGL/GL 也为 freedreno FD650。驱动并未缺失。
- `vulkaninfo --summary` 错误为 `vkGetPhysicalDeviceDisplayPlanePropertiesKHR failed with ERROR_OUT_OF_HOST_MEMORY`：Turnip 暴露 `VK_KHR_display` 但该 display-plane 查询返回 OOM。采用局部 workaround：复制 `/usr/bin/vulkaninfo` 到 `/usr/local/bin/vulkaninfo`，将副本中唯一的 `VK_KHR_display` 字符串改为 `XK_KHR_display`，使 vulkaninfo 不启用该 display 扩展；现在 `vulkaninfo --summary` rc=0，GPU0 显示 `Turnip Adreno (TM) 650`、driverName `turnip Mesa driver`，GPU1 为 llvmpipe 备用。不修改 Mesa/GPU 驱动；证据 `artifacts/enhancement-round/vulkaninfo-patched`（SHA c1f6d2d6…）、`vulkaninfo-summary-fixed.txt`、`vkcube-wayland-proof.txt`。详见 `docs/vulkan-turnip-2026-12-22.md`。

## 18. 中文输入法（2026-12-22 02:20）

- 已安装 `ibus` 1.5.34、`ibus-libpinyin` 1.16.5、`im-config` 0.62、`ibus-gtk3/gtk4/wayland` 及 libpinyin/opencc 依赖。
- munch `im-config -n ibus` 写 `/home/munch/.xinputrc`；GNOME `org.gnome.desktop.input-sources sources=[('xkb','us'),('ibus','libpinyin')]`、`current=1`；`org.freedesktop.IBus.session.GNOME.service` 自动启动；重启 GDM 后 IBus 成功加载并激活 `libpinyin - Intelligent Pinyin`（`ibus engine=libpinyin`）。
- 切换键 `Super+Space`（反向 `Shift+Super+Space`）；文本框中切换到“拼”后输入拼音，空格/数字选词。证据 `artifacts/enhancement-round/chinese-input-ibus-proof.txt`，详见 `docs/chinese-input-2026-12-22.md`。

## 19. 精简内核 / 真实 s2idle / dmesg 清零 / initramfs 梳理 / A/B 自动标记（2026-12-22 08:00，当前 #101）

- 当前运行 `7.3.10-munch-ubuntu-lean #101`，源码提交 `114b8bacf0bf`（含 `b5ab01dcf91f`）；完整说明见 `docs/lean-kernel-sleep-initramfs-2026-12-22.md`。
- 真正 s2idle：logind/GNOME 电源键 suspend；停用旧 `munch-powerkey-toggle`。Ubuntu 的 unattended-upgrades logind 片段把休眠抑制延迟设为 30s，最终用 `/etc/systemd/logind.conf.d/zz-munch-powerkey.conf` 将其压到 **1s**（`90-` 会被字母序在后的 `unattended-...` 覆盖）；真实按键进入约 1s、恢复约 1–2s，用户确认“明显更快且正常”，亮屏锁屏正常；多轮休眠后 dmesg 仍 0 warn/err、success=3 fail=0。
- 配置 `=y` 2147→1806，已安装模块 513→315，Image 54.1MB→42.2MB；保留并模块化 USB 外设扩展（UVC、USB 串口、USB CAN、USB 网卡/存储/音频、DisplayLink 与主流 HID）；关闭无关 SoC/legacy/摄像头/CDSP/FastRPC，PAS 必须内建、VA macro 必须保留。
- 冷启动及休眠唤醒后 `dmesg --level=err,warn` 均为 **0**（包括修复偶发 q6afe DEVOTE basic response 与 QCA H4 启动帧失步日志）。真实对齐方案：`Image` 前加 0x180000 跳板，使 ABL 加载后的 `_text` 位于 `a0200000`；最终镜像 `artifacts/enhancement-round/slot-a-lean-wrapped/`（boot `019b4a51…`，vendor `dbad5745…`），由 `fastboot boot` 和冷启动双重验证。
- initramfs `audio` 17.9MB/91 项 → `artifacts/rootfs/k40s-initramfs-slim.cpio.gz` 11.3MB/38 项（仅 BusyBox+新 init+22 个 ADSP 固件；去掉 telnetd/udhcp/ACM shell/lib 自愈；IP 由 rootfs networkd 配置）。
- **A/B 自动标记已实机解决**：安装 `qbootctl 0.2.2-1build1`，新增 `/etc/systemd/system/munch-mark-boot-successful.service` 每次启动执行 `qbootctl -m a`（带 5 次重试）；发行版自带会抢跑失败的 `qbootctl.service` 已 mask。`fastboot --set-active=a` 会清 successful/no、retry=7；随后正常启动服务输出 `Marked boot successful`，fastboot 再读为 `slot-successful:a:yes`、`slot-unbootable:a:no`、`slot-retry-count:a:6`；cmdline 已加 `androidboot.slot_suffix=_a`。证据 `artifacts/enhancement-round/final-rootfs-config/`、`final-101-runtime-proof.txt`、`final-101-sleep-proof.txt`。
