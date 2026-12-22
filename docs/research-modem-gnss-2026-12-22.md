# SDX55M modem 与 GPS 调研（K40S / munch，2026-12-22）

> 只读调研；对应目标 7（modem）和目标 4（GPS）。没有改 modem 分区、固件、
> PCIe/MHI DTS、ModemManager 或 SIM/网络配置。当前设备仍是 #101。

## 1. 结论摘要

1. munch 使用**外置 Qualcomm SDX55M** modem，通过 **PCIe2（`pcie@1c10000`）+ MHI**
   接到 AP；不是仅靠 SoC 内置基带。原厂 `qcom,ext-sdx55m` 节点 + `pcie2` +
   MHI + IPA + QRTR/QMI 栈在 base DTB/overlay/config 中均可查。
2. **GPS 没有独立 GNSS 芯片或独立 Linux GNSS 驱动**：GNSS 是 SDX55M 的一部分，
   原厂 Android 通过 `vendor.qti.gnss@4.0` / `libgnss.so` 经 QMI LOC 访问 modem
   的定位引擎。因此 GPS 必须建立在 modem/MHI/QRTR/QMI 正常工作的前提下。
3. mainline v7.3.10 对这条路线的支持相当完整：
   - SM8250 的 `pcie2`/`pcie2_phy` 已存在；
   - `drivers/bus/mhi/host/pci_generic.c` 有 `qcom-sdx55m` MHI PCI 设备表
     （`PCI_VENDOR_ID_QCOM 0x0306`），有 QMI/IPCR/MBIM/IP_SW0/IP_HW0 等通道；
   - `qrtr_mhi`、`MHI WWAN`、`mhi_wwan_mbim`、`mhi_net` 存在；
   - IPA v4.11（原厂 `qcom,ipa-hw-ver=0x11`）在 `drivers/net/ipa` 有支持；
   - Ubuntu 已装 `libqmi 1.38` 的 `qmicli`（LOC 命令齐全）、`mbimcli`、
     `ModemManager 1.25`（当前 masked）。
4. mainline **没有**原厂 `qcom,ext-sdx55m` ESOC/power driver；主线 Sony SM8250
   Xperia `edo` 的 DTS 是现成参考：它只把 `pcie2`、`pcie2_phy` 和 `slpi` 设 okay，
   配合 pinctrl 使用，说明“modem 由 bootloader 保持启动，AP 做 PCIe2 枚举”是一条
   可先验证的路线；若本机 modem 未被 bootloader 启动/需要显式上电，才需要再研究
   原厂 `ext-sdx55m` 的 GPIO/ESOC 控制。**不要在没有验证前改 modem 供电/
   reset GPIO。**
5. 当前 #101 的限制不是“mainline 不支持 modem”而是：**PCIe2 未启用、
   SDX55M 未被枚举、固件路径未准备、ModemManager masked**。GPS 同样尚未开始。

## 2. 原厂证据：SDX55M 和控制路径

### 2.1 原厂 DTBO/base DTB

`artifacts/enhancement-round/stock-vendorboot-b/munch-vendor-base.dts`：

- `qcom,mdm0`：`compatible = "qcom,ext-sdx55m"`，`qcom,sysmon-id=<0x14>`、
  `ssctl-instance-id=<0x10>`、`qcom,sfr-query`、`qcom,support-shutdown`、
  `qcom,pil-force-shutdown` 等；GPIO/IRQ（原厂 pinctrl）：
  - AP→MDM status / err_fatal = GPIO56/57；
  - MDM→AP status / err_fatal = GPIO3/1；
- `qcom,pcie@1c10000`（PCIe2，原厂 cell-index=2、linux,pci-domain=2，2 lanes）：
  - `perst-gpio = TLMM 85`（active low，由 phandle 0x65 解码）；
  - `wake-gpio = TLMM 87`；
  - `vreg-1p8`、`vreg-0p9`、`vreg-cx` 等电源，pinctrl `default`，`qcom,drv-supported`；
  - 子节点 `pcie2_rp/qcom,mhi@0`（`esoc-0=<mdm0>`、`mhi,max-channels=<0x6f>`、
    许多通道；`mhi_0` 中断/IOMMU）；
- `qcom,ipa@1e00000`：`compatible="qcom,ipa"`、`qcom,ipa-hw-ver=<0x11>`、
  `qcom,ipa-hw-mode=<0x00>`、IPA/GSI regs、SMMU domains、`qcom,rmnet-ipa` 等；
- `qcom,slpi_qrtr` GLINK 通道 `IPCRTR`（net-id 2）等，说明原厂 SLPI/modem 的
  QMI/QRTR 服务采用 Qualcomm 体系。

原厂 `vendor_b.img` 的 `modem_a` / `modem_b`（各 448MB，当前设备上 vfat）包含
`sdx55m/`（18 个文件，约 82MB）：

| 文件 | 大小/用途 |
|---|---|
| `qdsp6sw.mbn` | 约 77MB，Modem DSP 主固件镜像 |
| `sbl1.mbn` | 约 540KB，SDX55M 引导段；mainline MHI qcom-sdx55m 所需的 `.fw` 文件名 |
| `xbl_cfg.elf`、`tz.mbn`、`aop.mbn`、`hyp.mbn`、`apps.mbn`、`devcfg.mbn`、`acdb.mbn` 等 | SDX55M 启动/安全/DSP 附属镜像 |
| `modemr.jsn` | 原厂固件索引 |
| `modem_pr/`、`qca6390/` | 运营商 MCFG/基带配置，及 QCA6390 的本地文件（WiFi 已在用别的布局）

**没有在已提取的 stock `sdx55m/` 中找到 `edl.mbn`**；而 mainline
`mhi_qcom_sdx55_info` 同时声明 `.fw="qcom/sdx55m/sbl1.mbn"` 与
`.edl="qcom/sdx55m/edl.mbn"`、`edl_trigger=true`。正常 mission-mode 启动通常
先加载 `.fw`（`sbl1.mbn`）；`.edl` 是错误恢复/EDL 触发时需要。若后续发现
`edl.mbn` 缺失导致恢复路径报错，先记录而不随意触发 EDL，也**不要从不明来源
下载替代 modem 固件**。

原厂 `arch/arm64/configs/vendor/munch_user_defconfig` 确认启用了：
`QRTR`、`QRTR_SMD`、`QRTR_MHI`、`MHI_BUS`、`MHI_QCOM`、`MHI_NETDEV`、
`MHI_UCI`、`MHI_SATELLITE`、`RMNET`、`QCOM_QMI_*`、`IPA3`、`IPA_WDI_UNIFIED_API`、
`RMNET_IPA3`、`QCOM_QMI_RMNET`、`QCOM_QMI_DFC`、`QCOM_QMI_POWER_COLLAPSE`、
`CNSS2_QMI` 等；这是完整原厂 modem/网络栈，不是只打开 PCIe 就行。

原厂 Android 用户态的 GNSS 证据：

- `vendor_b.img` `/lib64/`：`vendor.qti.gnss@4.0-service.so`、`vendor.qti.gnss@4.0-impl.so`、
  `android.hardware.gnss@2.1-impl-qti.so`、`libgnss.so`、`libgnsspps.so`、`liblocation_api.so` 等；
- `/etc/gps.conf`：SUPL/XTRA/定位配置，`NMEA_PROVIDER=0`、`SUPL_VER=0x20000`、
  `CAPABILITIES=0x17` 等；没有独立 GNSS 芯片的配置。
- stock overlay 里只有 `gps_clk` pinctrl/clock 项，没有 GNSS serdev 设备。

## 3. #101 当前状态（只读）

- `/sys/bus/pci/devices/` 只有：
  - `0000:00:00.0` 17cb:010b pcieport；
  - `0000:01:00.0` 17cb:1101 `ath11k_pci`（QCA6390 WiFi，PCIe0）。
  没有 PCIe2 下的 SDX55M 设备。
- `/sys/bus/mhi/devices/` 只有 `mhi0` / `mhi0_IPCR`（当前 QCA6390 WiFi 使用的
  MHI 实例）；没有 modem MHI 设备节点。
- `/sys/class/remoteproc` 只有 ADSP；SLPI 关闭（与 sensor 调研同一问题）。
- 没有 `/dev/wwan*`、`/dev/mhi*`、`/dev/gnss*`；`ModemManager.service` 是
  **masked**；Geoclue 2.7.2 已安装但未处于服务；`gpsd` 未安装（apt 候选
  3.27.5-0.1）。
- 当前没有 `qcom/sdx55m/sbl1.mbn` 在 `/lib/firmware`；`linux-firmware` 包
  当前也未提供 `qcom/sdx55m/`（本机 `ls` 无该目录）。原厂 `sdx55m` 文件在
  归档/`modem_a` 分区，未复制到 `/lib/firmware`。
- 当前 `kernel/configs/k40s-munch-7.3.effective.config` 中
  `CONFIG_MHI_BUS=m`、`CONFIG_MHI_BUS_PCI_GENERIC=m`、`CONFIG_QRTR_MHI=m`；
  因此只需要加载/绑定正确设备并准备 firmware；`CONFIG_PCIE_QCOM=y`。
  原厂独有的 `QCOM_Q6V5_PAS` 的 modem 相关 code 并未在主线配置里；不要混淆
  内置 ADSP PAS 与外置 SDX55M 的 MHI 路径。
- `qmicli --help-all` 输出中 LOC 服务命令齐全（本机 libqmi 1.38.0）：
  `--loc-start`、`--loc-stop`、`--loc-get-position-report`、
  `--loc-follow-position-report`、`--loc-get-gnss-sv-info`、
  `--loc-set-operation-mode=[default|msb|msa|standalone|cellid|wwan]`、
  `--loc-follow-nmea` 等；`mbimcli` 也在。

## 4. mainline 支持清单（v7.3.10）

| 层 | mainline 现状 | 本机落地要做什么 |
|---|---|---|
| PCIe2 controller/PHY | `sm8250.dtsi` 有 `pcie2`/`pcie2_phy`；已有 perst-gpios GPIO85、wake-gpios GPIO87；`qcom,pcie-sm8250` + QMP PHY | 在 munch DTS 启用 pcie2/phy，按原厂/edo 配好 `pinctrl` 与电源；先只读确认枚举 |
| SDX55M 供电/复位（ESOC） | **无**原厂 `qcom,ext-sdx55m` 主线等价驱动；Sony edo 不依赖显式控制，假设 modem 已由 bootloader 启动 | 先按 edo 路线验证；若 modem 未启动再设计最小 reset/power/ESOC 方案；不盲写 GPIO |
| MHI PCI | `pci_generic.c` `mhi_qcom_sdx55_info`，vendor/device `0x0306`；`fw=qcom/sdx55m/sbl1.mbn`、`edl=.../edl.mbn`；通道含 IPCR/QMI/MBIM/IP_SW0/IP_HW0 等 | 复制正确 `sbl1.mbn` 到 `/lib/firmware/qcom/sdx55m/`；`edl.mbn` 不在现有 stock 提取；观察 MHI probe 与 `mhi0` 之后的 modem MHI 节点 |
| QRTR/MHI 控制 | `CONFIG_QRTR_MHI=m`、`qrtr-mhi.c` 绑 `rpmsg? / mhi` 的 IPCR device | 验证 QRTR node 与 QMI 服务广播；ModemManager/qmicli 走 QRTR |
| MHI 数据/控制 | `drivers/net/mhi_net.c`、`drivers/net/wwan/mhi_wwan_ctrl.c`、`mhi_wwan_mbim.c`；SDX55 v1 通道含 MBIM/QMI/IP_SW0/IP_HW0 | 先看 QMI 管理面；数据面优先评估 MBIM WWAN（ModemManager+NetworkManager），不要一开始就啃 IPA offload |
| IPA | `drivers/net/ipa` 有 IPA v4.11；原厂有 `qcom,ipa` v4.11 与 RMNET/DFC | 仅在 MHI/MBIM 基础可用后再评估 IPA；需要核对 DTS、IPA FW、rmnet 绑定，非第一步阻塞 |
| GPS/GNSS | 主线和内核 **没有**针对 SDX55M GNSS 的 `drivers/gnss` 驱动；使用 QMI LOC 用户态协议 | modem 控制面正常后，以 libqmi 1.38 `qmicli --loc-*` 做 standalone 验证；之后才谈 ModemManager/Geoclue/gpsd/SUPL |
| 用户态 | Ubuntu 已装 ModemManager 1.25、libqmi 1.38、libmbim 1.32、geoclue；`gpsd` 可装但未装；MM masked | 先解除 mask 并让 MM 识别 modem；GPS 可用 `qmicli` 独立验证再用 gpsd/geoclue |

### 4.1 主要参考：mainline Sony SM8250 Xperia edo

`arch/arm64/boot/dts/qcom/sm8250-sony-xperia-edo.dtsi` 在同为 SM8250 且外部
SDX55M 的 Sony 设备上：

- `&pcie2 { status="okay"; pinctrl-0 = <&pcie2_default_state &mdm2ap_default &ap2mdm_default>; }`
- `&pcie2_phy { status="okay"; vdda-phy-supply=...; vdda-pll-supply=...; }`
- `&slpi { status="okay"; }`；GPIO1/3（MDM2AP）、GPIO56/57（AP2MDM）pinctrl；
- 没有额外的 `qcom,ext-sdx55m` driver 节点；依赖 bootloader 已启动 modem。

这不能证明 munch 完全相同（GPIO 和电源要按 munch 原厂 DTS 核对），但它给出
了 mainline 上最近似、可逐项对照的参考实现。munch 的原厂 GPIO 与 edo 相符
（AP2MDM GPIO56/57、MDM2AP GPIO1/3、PCIe2 PERST85/wake87），是强正向证据。

## 5. 开工后的分阶段计划（先 modem，后 GPS）

### Phase M0：准备与保存现状

- 只读核对 `modem_a` 内容/SHA、当前 `/lib/firmware`、PCIe2 DTS/电源/pinctrl；
  保存 #101 回退镜像；记录 modem 未启用前的 WiFi/睡眠/dmesg 基线。
- 只用 stock `modem_a` 中的 `sdx55m` 文件准备 `/lib/firmware/qcom/sdx55m/`
  （先复制 `sbl1.mbn`；`edl.mbn` 缺失先不伪造，不触发 EDL）。不要写 modem_a/b。

### Phase M1：PCIe2 + MHI 枚举

- 在测试 DTS 启用 `pcie2` 和 `pcie2_phy`，按 munch 原厂/edo 配置 pinmux
  （PERST85/Wake87、AP2MDM56/57、MDM2AP1/3）与电源；确认不碰 WiFi PCIe0。
- 冷启动后只读观察：`lspci`/sysfs 是否出现 QCOM 0x0306 设备；`dmesg` 是否有
  PCIe link up、MHI probe、firmware load；`/sys/bus/mhi/devices` 是否新增 modem
  MHI；是否出现 `qcom-sdx55m` 绑定错误或 EDL 请求。
- 若 modem 已在 mission mode：应能进入 MHI power up；若报 EDL/firmware 缺失，
  暂停并核对 stock modem 启动状态/固件，不贸然写电源 GPIO 或重刷 modem。
- 验收：MHI 节点/通道建立，dmesg 无 err/warn（调试 stage 的临时日志除外，
  最终恢复 0），WiFi/BT/sleep 不回归。

### Phase M2：QRTR/QMI 管理面与 SIM/网络

- 确认验证 `qrtr_lookup`/QMI 服务被发现；`qmicli -d qrtr://... --dms-get-ids`
  或同类只读查询应得来 modem 型号/IMEI/版本；`ModemManager` unmask 后
  `mmcli -L` 识别 modem。
- 先只读 SIM/注册状态（`--uim-get-card-status`、`--nas-get-serving-system`）。
  不修改 SIM PIN/PUK、不写 modem NV。
- 数据面先测试 mainline MHI WWAN/MBIM（`mhi_wwan_mbim` + `mbimcli`/ModemManager）
  的可用性；如果 MBIM 通，则先得到基本数据，不把 IPA offload 作为前置。
- 再评估拨号/APN/VoLTE：VoLTE/IMS 需要运营商 MCFG、IMS/QMI、音频路由和
  Android telephony 以外的大量工作；应作为长远阶段，先明确“modem 识别/注册”
  与“通话”不同。

### Phase G：GPS（必须在 modem MHI/QMI 可用之后）

1. 先确认 QRTR 上存在 LOC 服务/可创建 LOC client；以 `qmicli` 的 LOC 命令试：
   `--loc-set-operation-mode=standalone`、`--loc-start`、
   `--loc-get-position-report` / `--loc-follow-position-report`、
   `--loc-get-gnss-sv-info`、`--loc-follow-nmea`（具体设备 URI 用 QRTR node 写，
   先试 `qrtr://...`，实际用 `qrtr_lookup`/libqmi 文档确认）。
2. 在靠窗/室外进行冷启动，记录首次定位时间、SV 数、NMEA；区分“无信号”与
   “QMI LOC 不通”。
3. standalone 可用后再评估 A-GPS/SUPL/XTRA：原厂 `gps.conf` 使用 XTRA/SUPL
   服务器，网络不可用时只能 standalone；不要依赖不透明 XTRA 服务才能得到基线。
4. 用户态集成：可用 `gpsd`（需安装，从 QMI 读 NMEA/位置）或 ModemManager/Geoclue
   的定位接口；先验证 qmicli，再选常驻方案。GNOME/GeoClue 需要另配 location
   source。当前没有 `/dev/gnss`，也不需要为 SDX55M 写伪 GNSS 内核设备。
5. 回归：modem 工作时 s2idle resume、USB/WiFi、dmesg 0；若 modem 崩溃，
   保留完整 MHI dmesg，不自动重刷。

## 6. 风险与边界

- **不要把 `modem_a` 当空分区或覆盖**：它是原厂 448MB vfat，A/B 都保留；先只读。
- **不要把 mainline mhi generic 的 `fw` 路径理解成 modem 主固件刷写**：它是 PCIe
  MHI host 侧为 modem 启动/恢复加载的文件；缺文件是 host 侧问题，不等同于分区
  损坏。未知 EDL 行为前不要手动触发。
- **不要让 SLPI 的问题阻塞 modem**：两条控制路径不同（SLPI 是 remoteproc、
  modem 是 PCIe MHI），可分开验证；但两者都依赖 QRTR/QMI 用户态，调试时同时
  只开一个，避免日志互扰。
- **GNSS 天线/环境**：室内无 fix 不等于驱动失败；需靠窗/室外冷启动对照原厂
  软件在同环境的 SV/lock 才能判断。
- **ModemManager 被 mask** 是之前清理阶段为无菌弱网/失败服务刻意做的；接 modem
  时需在验证窗口内 unmask 并确认不会影响现有 USB/NetworkManager 配置。
- **不支持承诺**：VoLTE、5G NSA/SA、运营商配置、双卡、紧急呼叫、GPS+SLPI 融合
  等不是第一阶段验收，需单独立项。

## 7. 本轮依据

- `artifacts/enhancement-round/stock-vendorboot-b/munch-vendor-base.dts`：
  `qcom,mdm0`、`qcom,pcie@1c10000`、`qcom,ipa@1e00000`、`qcom,slpi_qrtr`；
- `artifacts/enhancement-round/stock-dtbo-b/overlay-16.dts`、原厂
  `vendor/munch_user_defconfig`、`artifacts/firmware-full/extracted/modem-image/sdx55m/`；
- mainline v7.3.10：`drivers/bus/mhi/host/pci_generic.c`（`mhi_qcom_sdx55_info`、
  `modem_qcom_v1_mhi_channels`）、`drivers/net/ipa/`、`net/qrtr/mhi.c`、
  `drivers/net/mhi_net.c`、`drivers/net/wwan/mhi_wwan_mbim.c`、
  `arch/arm64/boot/dts/qcom/sm8250.dtsi`、`sm8250-sony-xperia-edo.dtsi`；
- 实机只读快照 `artifacts/research-seven-baseline.txt`、Ubuntu 已装包清单
  （ModemManager 1.25.95、libqmi 1.38.0、libmbim 1.32、qmicli LOC 帮助输出）；
- 原厂 `vendor_b.img` 的 GNSS 用户态库与 `/etc/gps.conf`（本地解出只读）。
