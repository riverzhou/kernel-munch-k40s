# 蓝牙 / WiFi / 电池充电 / 桌面清理（2026-12-22）

目标：在 Redmi K40S munch（Ubuntu 26.04.1、Linux 7.3.10-munch-ubuntu）上完成蓝牙、WiFi、电池电量与安全充电、Dock 内置分区图标清理、终端字体、完整中文字体/中文界面（用户目录保持英文）。

## 1. 蓝牙

- 内核已有 `CONFIG_BT=m`、`CONFIG_BT_HCIUART=m`、`CONFIG_BT_HCIUART_QCA=y`、`CONFIG_BT_QCA=m`、`CONFIG_POWER_SEQUENCING_QCOM_WCN=m`，但根文件系统没有安装模块；构建并安装全部 515 个模块到 `/lib/modules/7.3.10-munch-ubuntu`。
- 安装原厂 QCA6390 蓝牙固件：`/lib/firmware/qca/htbtfw20.tlv`、`htnv20.bin`（以及 10 版本备用），来自手机 `/opt/munch-firmware/bluetooth-image/`。
- DTS 原厂 NVM 只有占位地址 `00:00:00:00:5A:AD`；persist 分区未找到原厂蓝牙 MAC（Android userdata 已重利用）。在 `bluetooth` 节点加入本地管理地址（小端 DTS 字节序）`local-bd-address = [ 01 e0 cf c8 37 02 ]`，显示地址 **02:37:C8:CF:E0:01**。
- 实机：`hci0` `UP RUNNING`，HCI 5.2，名称 `munch-ubuntu`；`bluetoothctl scan on` 成功发现多台 BLE/经典蓝牙设备（含 `Logi M196`、`NARWAL-09f877` 等）。
- 安装 `bluez`（5.85）、`bluez-tools`，`bluetooth.service` 已 enabled/active；`gnome-bluetooth-sendto` 安装时缺 `bluez-obexd`/libebook 依赖，未完成该可选发送菜单，不影响蓝牙控制器与扫描。

## 2. WiFi

- 启用 DTS 的 `&pcie0` 与 `&pcie0_phy`；内核模块 `ath11k`、`ath11k_pci`、`mac80211`、`cfg80211`、`pwrseq_qcom_wcn` 自动加载。
- 原厂固件映射（来自 `/opt/munch-firmware/modem-image/qca6390/`）：
  - `amss20.bin` → `/lib/firmware/ath11k/QCA6390/hw2.0/amss.bin`
  - `m3.bin` → 同名 `m3.bin`
  - `bd_l11r.elf` → `board.bin`，**必须保留完整 ELF**。先尝试仅提取 ELF `.data` 段会导致 `qmi failed to load CAL data file` / `failed to load board data file: -2`；使用完整 ELF 后 ath11k 识别为 `ATH11K_QMI_BDF_TYPE_ELF` 并跳过 QCA6390 不支持的 CAL 数据，成功创建 `wlp1s0`。
- 原厂 `wlan_mac.bin` 未在 persist 找到；DTS 的 `wifi@0` 加入本地管理 MAC `local-mac-address = [ 02 37 c8 cf e0 02 ]`（Ethernet 属性为大端地址序），`wlp1s0` 地址为 **02:37:c8:cf:e0:02**。不写此属性时接口 MAC 为全零，`ip link set up` 失败 `EADDRNOTAVAIL`。
- 安装 `network-manager` 及缺失依赖 `libndp0`、`libteamdctl0`；`NetworkManager` active，管理 `wlp1s0`，`usb0` 保持外部/networkd 管理。原 networkd 配置仍保留，USB SSH 不受影响。
- 实机：扫描可见 `ttslow`/`ttslowV`/`ttslow5G` 等；用户连接 **ttslow5G** 成功，`wlp1s0` 获得 **172.16.1.68/24**，默认网关 172.16.1.1，`ping 1.1.1.1` 成功；Windows 也可经 WiFi 路由 SSH 到 172.16.1.68。

## 3. 电池电量与充电

### 3.1 硬件与驱动来源

- 原厂 overlay16：`qcom,qpnp-smb5`（PM8150B SMB5 charger）+ **外部 TI BQ27Z561**（i2c16@0x55，原厂 `qpnp,fg` 是 disabled）。原厂 `qcom,battery-data` 中 munch 实际 profile 为 `qcom,psyche`，其中 `qcom,max-voltage-uv = 0x43bfc0` = **4,440,000 µV**，`qcom,fastchg-current-ma = 0x3070` = **12,400 mA**（仅配合原厂充电泵/热管理/step-charge 使用）。原厂 overlay 中 `qcom,smb1390@10` master 为 disabled，同时启用了 `ti,bq2597x-master/slave`（BQ25970）与 `lionsemi,ln8000` 备选节点；SMB5/电池 profile 的 `mi,use-bq-pump`/`qcom,use-bq-pump` 指向 BQ 泵。具体实装是 BQ25970 还是 LN8000 尚未通过 I2C 读写确认（本轮未向充电泵写寄存器）；无论哪种，主线 7.3.10 都没有对应驱动。
- 主线 `qcom_smbx` 原本只有 SMB2。引入 linux-pm 列表 **v4 SMB5 support**（Robin Snyders / Casey Connolly；补丁保存在 `artifacts/enhancement-round/patches/smbx-v4.mbox`），并保留本树已有的 charge-enable-after-software-control 修复。`CONFIG_CHARGER_QCOM_SMB2=y`、`CONFIG_QCOM_VADC_COMMON=y`、`CONFIG_QCOM_SPMI_VADC=y`、`CONFIG_QCOM_SPMI_ADC5=y`。
- 新增 PM8150B charger 节点（reg 0x1000）：中断 usb-plugin/bat-ov/wdog-bark/usbin-icl-change；ADC5 `usbin_i`=ADC5_USB_IN_I(0x07)、`usbin_v`=ADC5_USB_IN_V_16(0x08)；`monitored-battery=<&battery>`。
- 电量计：主线 `bq27xxx` 原生支持 `ti,bq27z561`；DTS 在 `&i2c16` 加 `fuel-gauge@55`，绑定 `battery`。`CONFIG_BATTERY_BQ27XXX=y`/`I2C=y` 已内置。

### 3.2 安全边界与实测

- **当前写入的电池参数只取自原厂**：浮充电压 `constant-charge-voltage-max-microvolt = 4440000`（原厂 `qcom,max-voltage-uv`）；`voltage-max-design-microvolt = 4440000`。
- **没有直接采用原厂 12.4 A FCC**：原厂 12.4 A 依赖 BQ25970/LN8000（或备选 SMB1390）电荷泵、完整热管理/step-charge/JEITA 软件与 Xiaomi `usbpd_pm`。主线当前不具备这些保护。因此首次 bring-up 的 `constant-charge-current-max-microamp` 设为 **2,200,000 µA**（原厂 JEITA 冷档 2.2 A），且 SMB5 默认输入仅 SDP 500 mA / DCP 1.5 A；这是刻意保守，不是最终快充能力。
- 实测 `pm8150b-charger`：`Generation SMB5`、`charge limits: float=4440000 uV fast=2200000 uA input=500000 uA`；USB Hub/DCP 时 `status=Charging`、`online=1`、输入约 1.26 A@5V、`health=Good`。`bq27z561-0`：`type=Battery`、`capacity=100`、`voltage_now≈4.43–4.44V`、`current_now` 随输入/负载在 -0.58A（PC SDP 负载大于输入）到 +0.58A（DCP 输入）之间变化、`temp≈36–37°C`、`health=Good`、`charge_full_design=4.5Ah`；UPower 识别 `battery_bq27z561_0`，用户确认 GNOME 已显示电池/充电图标。
- **快充**：DTS 已加入保守 PD sink PDO 子集 `5V/1.5A`、`9V/1.5A`、`12V/1.5A`（最高 18 W），`op-sink-microwatt=18,000,000`。12 V 是原厂 `mi,pd-bus-volt-max=0x2ee0`（12 V）上限，1.5 A 远低于原厂 `mi,pd-bus-curr-max=0x1838`（6.2 A），电池 FCC 2.2 A 也远低于原厂 12.4 A；已确认 DTB 中 PDO 生效。**尚未用 PD 充电器实测**（用户当时不方便插充电器）。
- **67 W 超级快充尚未启用**：需要原厂 BQ25970/BQ2597x（或 LN8000/SMB1390 备选）电荷泵驱动、Xiaomi `usbpd_pm`/`cp_qc30`、JEITA/step-charge/thermal-mitigation 等一整套下游框架；主线 7.3.10 没有这些驱动。官方参考源码中确实有 `bq2597x_charger_munch.c`（2720 行，含大量 downstream API/NEON 依赖），本轮只做了源码审计，未移植、未写寄存器。在未完成前不会把 SMB5 FCC/ICL 直接提高到原厂 12.4 A/6.2 A，以免缺少热保护/电荷泵控制造成风险。
- 已知无害提示：`bq27xxx-battery 16-0055: data memory update not supported for chip`（驱动尝试用 simple-battery 更新 NVM，但 BQ27Z561 不支持；容量/电压/电流/温度正常）。此前 `qcom_vadc_common: exports duplicate symbol` 是首次安装旧模块目录导致的重复加载；更新模块目录并重启后不再出现。

## 4. Dock 内置分区图标

- 用户环境（munch uid1000）`org.gnome.shell.extensions.dash-to-dock show-mounts` 从 true 设为 **false**（`show-mounts-only-mounted=true` 保留），Dock 不再显示挂载卷/内置分区图标。
- 另加 `/etc/udev/rules.d/90-munch-hide-internal-ufs.rules`：
  `SUBSYSTEM=="block", ENV{ID_PATH}=="platform-1d84000.ufshc-scsi-*", ENV{UDISKS_IGNORE}="1"`
  仅隐藏内部 UFS 的 sda/sdb/sdc… 及其分区，USB 存储不受影响；`udevadm` 确认 sda/sda34/sdb 均带 `UDISKS_IGNORE=1`，udisks2 重启后生效。
- 用户目视确认“Dock 磁盘图标已消失”。

## 5. 终端字体

- 根因：`org.gnome.desktop.interface monospace-font-name` 指向 **Ubuntu Sans Mono**，但根文件系统没有 `fonts-ubuntu`，fontconfig 回退到比例字体 **DejaVu Sans**，终端看起来难看且不等宽。
- 安装 Ubuntu 26.04 的 `fonts-ubuntu` 0.869+git20240321-0ubuntu2（`artifacts/enhancement-round/debs/fonts-ubuntu_...deb`），`fc-match "Ubuntu Sans Mono"` 现在命中 `UbuntuSansMono[wght].ttf`。
- munch 的 GNOME Terminal profile（`b1dcc9dd-5262-4d8d-a863-c897e6d979b9`）设置 `use-system-font=false`、`font='Ubuntu Sans Mono 12'`；系统 monospace 为 `Ubuntu Sans Mono 11`。用户目视确认终端字体已变好看/等宽。

## 6. 中文字体与中文界面（目录保持英文）

- 下载并安装（来源 archive.ubuntu.com resolute 仓库，deb 保存在 `artifacts/enhancement-round/debs/`）：
  - `fonts-noto-cjk`（Noto Sans/Serif CJK 基础）、`fonts-noto-cjk-extra`
  - `fonts-wqy-microhei`、`fonts-wqy-zenhei`
  - `fonts-arphic-ukai`、`fonts-arphic-uming`
  - `language-pack-zh-hans`、`language-pack-zh-hans-base`
  - `language-pack-gnome-zh-hans`、`language-pack-gnome-zh-hans-base`
- `locale-gen zh_CN.UTF-8` 成功；`localectl set-locale LANG=zh_CN.UTF-8`；AccountsService munch `Language=zh_CN`；munch gsettings `org.gnome.system.locale region='zh_CN'`；重启 GDM 后 munch 会话环境为 `LANG=zh_CN.UTF-8`、`LANGUAGE=zh_CN:en`、`XDG_CURRENT_DESKTOP=ubuntu:GNOME`。
- 保持英文目录名：`/home/munch/.config/user-dirs.dirs` 仍为 `Desktop/Downloads/Documents/...`；写入 `/home/munch/.config/user-dirs.locale`=`zh_CN`，`xdg-user-dir DESKTOP` 返回 `/home/munch/Desktop`，不存在 `桌面` 等中文目录。用户确认界面已变中文。
- 用户目视确认：中文界面、终端字体、Dock 清理、电池图标四项均正常。

## 7. 当前产物与提交

- 当前运行：`Linux munch-ubuntu 7.3.10-munch-ubuntu #82 SMP PREEMPT Tue Dec 22 01:29:39 CST 2026 aarch64`；systemd running、GDM active、WiFi 连接 `ttslow5G`（172.16.1.68）、蓝牙 hci0 powered、UPower 电量正常。
- 当前镜像：`artifacts/enhancement-round/slot-a-pd18w/`
  - boot `fd15aea57937437ec50046f2f58d280182fc0b98cb8f31877506001850f0e5fe`
  - vendor_boot `87404f097177c0704e65d6065e875db72e3cc7217fb4c542ea5aed006a0cf4f3`
  - Image `7429aa292cd59e0fe3cef42de4b688171cd50e04f91b202842a09bb428358c8f`
  - DTB `84ae109f2f82257e89838b6f5d72c4476f8de24157ec6ce05d61f6482f6a4200`
  - modules tar `7afb255645fa934f26e791fbe4cb55bd408ca2af3a9766501b46c15688d05cb4`（`artifacts/enhancement-round/modules-7.3.10-munch-ubuntu.tar.gz`）
  - initramfs 仍是 `artifacts/rootfs/k40s-ubuntu-26.04.1-disk-initramfs-final.cpio.gz`（307f4a08…）
- 内核提交（`D:\GitHub\linux-7.3.10` 分支 `k40s-munch-7.3`）：
  - `e7d8a5e4f75e` display blueblock fix
  - `24e11bf4cf81` PCIe0 WiFi + local MACs
  - `889f6d4ca4f5` qcom_smbx SMB5 support
  - `6ac7f1fd89b9` SMB5 charger + BQ27Z561 fuel gauge
  - `a9b34e9b5bd1` conservative USB PD sink PDOs
- 证据：`artifacts/enhancement-round/wifi-bt-first-boot.txt`、`battery-first-boot.txt`、`battery-gauge-first-boot.txt`、`newgoals-final-runtime.txt`、`terminal-state.txt`、`locale-dirs-state.txt`、`dock-udisks-state.txt`。

## 8. 尚未完成 / 下一步

1. 用 PD 充电器实测已加入的 18 W PD PDO 子集，确认握手到 9 V/12 V 后输入不超过 18 W、电池电流/温度正常。
2. 若需要原厂 67 W 超级快充，需继续审计并移植原厂 BQ25970/BQ2597x（或 LN8000/SMB1390 备选）电荷泵、Xiaomi `usbpd_pm`/`cp_qc30`、JEITA/step-charge/thermal-mitigation；在此之前保持 4.44 V、2.2 A FCC、1.5 A 输入上限，绝不直接写原厂 12.4 A。用户已明确“快充先放一放”，此项目前暂停。
3. 可选：修复 `gnome-bluetooth-sendto` 的可选依赖（bluez-obexd/libebook），或移除该未完成的可选包；蓝牙控制器与扫描已正常。
4. 蓝牙可进一步做用户实际外设配对测试；WiFi 已连接 `ttslow5G` 并访问互联网。
