# 重力 / 陀螺仪 / 光线传感器与 SLPI 调研（K40S / munch，2026-12-22）

> 只读调研；不包含实现。对应目标 2（重力/加速度计）、3（陀螺仪）、5（光线传感器）。
> 本机的事实来自原厂 `vendor_b.img` 的 `etc/sensors/config/`、原厂 persist sensor
> registry、原厂 `munch_user_defconfig`、#101 实机只读状态，以及已有 SLPI 故障日志。

## 1. 先给结论

1. munch 的 accel + gyro 是**同一颗 ST LSM6DSO**；不是两个独立芯片。
2. 原厂实际还 populated（由 persist registry + vendor config 确认）：
   - **ams TCS3701**：前置/屏下环境光 + 接近（ALS/proximity）；
   - **ROHM BU27030（back）**：背面环境光（亮度/LCD lux 校准）；
   - **AK0991x**：磁力计（不在这七项内，但同一 SLPI 平台可顺带解锁）；
   - **SX932x / SX933x**：SAR（具体哪颗 populated 待确认；不在本次七项内）。
3. **不能按“给 AP 的 I2C/SPI 总线加一个 mainline IIO 驱动”来理解。** Qualcomm
   Sensor Core 把这些物理传感器交给 SLPI（Sensor Low Power Island DSP）管理；
   libssc 项目明确指出这些 SoC 上直接访问传感器被 hypervisor 禁止，唯一正确通道
   是跟 DSP 的 SSC/SNS 服务通信。应走 SLPI + FastRPC + hexagonrpcd +
   libssc + iio-sensor-proxy 的架构。
4. 之前 #101 的 DTS 把 SLPI 关闭是有原因的：曾启用 stock SLPI 时约 41 秒出现
   `USER-PD DOG detects stalled initialization` / `sensor_process` watchdog，
   恢复失败（`error -22 initializing firmware`），并观察到随后 WiFi/蓝牙掉线。
   当前最强假设是 **没有 hexagonrpcd 提供 SLPI 需要的 HexagonFS（尤其 sensor
   registry/config）**；它还没有被本轮实机验证，是开工第一项验证目标。
5. 当前 Ubuntu 候选包 `iio-sensor-proxy 3.8-1` 及其依赖不含 libssc/SSC backend；
   SSC 支持在上游 `3.9`（Debian unstable 3.9-1 changelog 明列 “SSC sensor
   support”）。Ubuntu 26.04 universe 有 `hexagonrpcd 0.4.0-1`，但当前 apt 索引里
   没有 libssc/libssc-bin；后续需从源码/打包构建 libssc。

## 2. 本机硬件证据

### 2.1 原厂 sensor 配置与 persist registry

从原厂 `vendor_b.img` 的 `/etc/sensors/`（本地 WSL 解出路径
`/home/river/k40s/vendor-b-extract/etc/sensors`）和只读 `persist` 分区
（`/dev/sda22`）字符串得到：

| 用途 | 专用芯片 | 原厂 SNS owner / 注册名 | 原厂 JSON 的关键字段 |
|---|---|---|---|
| 加速度计 + 陀螺仪 + 温度 | **ST LSM6DSO** | `lsm6dso_0` / `lsm6dso_0_platform`，含 `.accel`、`.gyro`、`.md`、`.temp` | `bus_type=1`, `bus_instance=3`, `slave_config=0`, `i3c_address=0`, `dri_irq_num=122`, `max_bus_speed_khz=9600`, `min_odr=20`, `max_odr=500`, `vddio_rail=/pmic/client/sensor_vddio`, `orient x=-x,y=-y,z=+z` |
| 前置环境光/接近 | **ams TCS3701** | `sns_tcs3701` / `tcs3701_platform` | I2C (`bus_type=0`), `bus_instance=5`, `slave_config=57` = **0x39**, `dri_irq_num=126`, 400kHz, `.als` + `.prox`, near/far 阈值 700/680（原厂校准量，单位须对照 sensor 校准语义） |
| 背面环境光 | **ROHM BU27030_back** | `sns_bu27030_back` / `bu27030_back_0_platform` | I2C (`bus_type=0`), `bus_instance=4`, `slave_config=56` = **0x38**, `dri_irq_num=162`, 400kHz；有 ambient_light、lcd_lux、prx2lux 等校准 |
| 磁力计（附加） | **AK0991x** | `ak0991x_0` / `ak0991x_0_platform` | I2C (`bus_type=0`), `bus_instance=1`, `slave_config=14` = **0x0c**, `dri_irq_num=119`, 400kHz；orient `x=-y,y=-x,z=-z` |
| SAR（附加） | **SX932x / SX933x** | `sx932x_0` / `sx933x_0` 两种配置均在原厂树/persist 字符串中出现 | SX932x: bus_instance 5 addr 44=0x2c IRQ91；SX933x: bus_instance 5 addr 40=0x28 IRQ120；实际 populated 需再确认 |

注意：

- 原厂 JSON 的 `bus_type` / `bus_instance` 是 **SLPI/SSC 的数字枚举**，不能不看
  定义就直接当作 AP Linux 的 `i2c-3/4/5`。尤其原厂 AP `qupv3_se3_i2c`（Linux
  i2c3）在 stock overlay 中是两颗 TFA98xx 的扬声器总线；因此 LSM6DSO 的
  `bus_type=1,bus_instance=3` 不能粗暴解释为“挂在 Linux i2c-3”。在 SLPI 路线中
  这些数值主要用来对照 SSC sensor driver；实现阶段如尝试直接 AP 驱动必须先
  证明总线和 hypervisor 所有权，而不是猜。
- 原厂 vendor 里存在多个 MUNCH 候选配置（例如 AK0991x、SX932x、SX933x 均有
  MUNCH 条件），仅凭 JSON 文件存在不能证明每一颗都在本机 populated；**persist
  registry 的实际校准条目**是本轮用来判断实际关键芯片的证据。LSM6DSO、
  TCS3701、BU27030_back、AK0991x、SX932x/SX933x 字符串在 registry 中均出现。
- 原厂 `etc/sensors/hals.conf` 是 `sensors.elliptic.so`、`sensors.ssc.so`、
  `sensors.touch.so`；Android 上提供传感器数据的是 Qualcomm SSC HAL，而不是
  一组 AP 侧 IIO 驱动。原厂 sensor 配置副本见本地 `artifacts/research-stock-sensors/`。

### 2.2 原厂内核配置

`D:\GitHub\xiaomi-munch-kernel-official-ref/arch/arm64/configs/vendor/munch_user_defconfig` 中：

- `CONFIG_SENSORS_SSC=y`、`CONFIG_QTI_QMI_SENSOR=y`、`CONFIG_QTI_VIRTUAL_SENSOR=y`；
- `CONFIG_QCOM_Q6V5_PAS=y`（含 SLPI PAS）；
- 原厂 4.19 内核使用 downstream 的 **`CONFIG_MSM_ADSPRPC=y`**（`drivers/char/adsprpc.c`，
  即旧版 FastRPC）；主线对应实现是 `CONFIG_QCOM_FASTRPC`，不是同一个配置名。
- `CONFIG_QRTR=y`、`CONFIG_QRTR_SMD=y`、`CONFIG_MHI_*` 等。

这与 munch 的 sensor 由 SLPI/SSC + QMI 管理的架构一致。

## 3. #101 当前状态与之前 SLPI 故障

### 3.1 当前运行时（只读）

- `/sys/class/remoteproc/` 只有 `remoteproc0` = **adsp running**；没有 slpi。
- `/sys/bus/iio/devices` 只有 3 个 PMIC ADC（`c440000.spmi:pmic@*:adc@3100`），
  没有 accel/gyro/als/prox。
- 没有 `/dev/fastrpc*`，没有 `/dev/gnss`；PCI 只有 WiFi PCIe0 和 bridge。
- `CONFIG_I3C`、`CONFIG_IIO_ST_LSM6DSX`、`CONFIG_ROHM_BU27034`、`CONFIG_TCS3472`、
  `CONFIG_AK09911` 等在最终 #101 lean config 中为 not set；`CONFIG_QCOM_FASTRPC`
  也被关闭（最初为清理警告/精简配置）。
- 当前 `kernel/dts/sm8250-xiaomi-munch.dts` 的 `&slpi` 注释：
  “Stock SLPI crashes in sensor_process watchdog every ~40s; the recovery path
  resets PCIe and takes down WiFi/Bluetooth. SLPI is not needed for ADSP audio path,
  so keep it offline as before.” DTS 中 `slpi_mem` 区域为
  `0x88c00000, 0x2f00000`，和原厂 `pil_slpi_region@88c00000`（0x2f00000）一致；
  SLPI 固件 `slpi.mbn` 已在设备上的
  `/lib/firmware/qcom/sm8250/xiaomi/munch/slpi.mbn`（8.2KB split 入口 + b00…b20）。
- 当前 `CONFIG_QCOM_PD_MAPPER=y`，`QRTR=y`、`QRTR_SMD=m` 等基础在；问题不在
  “没有 QRTR 驱动”这么简单。

### 3.2 之前 SLPI 启动时的真实日志（仅作调查证据，不是本轮重现）

`artifacts/enhancement-round/apr-pdr-rebind-debug.txt`、`audio-wsa-wcd-runtime.txt`
等保留了之前的异常：

```text
[41.385269] qcom_q6v5_pas 5c00000.remoteproc: fatal error received:
err_qdi.c:1038:EF:sensor_process:0x1:TMR_CLNT_1:0x87:dog_virtual_user.c:240:
USER-PD DOG detects stalled initialization, triage with IMAGE OWNER
[41.385300] remoteproc remoteproc0: crash detected in slpi: type fatal error
[41.385497] remoteproc remoteproc0: recovering slpi
[41.447950] remoteproc remoteproc0: stopped remote processor slpi
[41.495957] qcom_q6v5_pas 5c00000.remoteproc: error -22 initializing firmware
qcom/sm8250/xiaomi/munch/slpi.mbn
[41.496069] remoteproc remoteproc0: can't start rproc slpi: -22
[175.772466] PDR: SERVICE LOCATOR service not available
```

这证明 SLPI 当时确实加载到了能运行 `sensor_process` 的程度，然后 user-PD
watchdog 报初始化停滞；恢复时再次初始化固件失败。**不是“固件路径不存在”
（那只会是 error -2，早期日志也出现过缺 slpi.mbn，但已后来安装）**。

### 3.3 最可能的根因：没有 hexagonrpcd / HexagonFS 的 Sensor Registry

本轮对 libssc/hexagonrpc 的源码与文档调查（见下节）显示：

- 原厂 `sensors.ssc.so` 和 `libssc` 都需要向 SLPI 发 SSC QMI；
- libssc 在枚举物理传感器前会等待一个 data_type 为 `"registry"` 的虚拟传感器，
  代码在发射 registry 请求失败时明确警告
  “`registry` sensor unavailable, is hexagonrpcd running?”；
- hexagonrpc 的 `hexagonrpcd` 负责通过 FastRPC 反隧道向 DSP 提供 Host 文件；
  其 README 的 HexagonFS 映射明确列出：

  | hexagonrpcd 目录（在固件根下） | 原 Android 路径 |
  |---|---|
  | `acdb` | `/vendor/etc/acdbdata` |
  | `dsp` | `/vendor/dsp` |
  | `sensors/config` | `/vendor/etc/sensors/config` |
  | `sensors/registry` | `/mnt/vendor/persist/sensors/registry/registry` |
  | `sensors/sns_reg.conf` | `/vendor/etc/sensors/sns_reg_config` |
  | `socinfo` | `/sys/devices/soc0` |

- 这些文件都存在原厂 Android 分区里（本机已只读提取 vendor 数据；persist 的
  strings 也显示完整 registry），我们当时启动 SLPI 时却**没有启动 hexagonrpcd、
  没有配置这些文件，也没有启用 FastRPC**。所以 `sensor_process` 等 registry
  初始化而超时，最终被 watchdog 杀死，这是与全部症状一致的根因候选。
- 这仍是**假设**，需在授权后用 hexagonrpcd 验证：不能只读一句“libssc 这么说”
  就声称已解决；若启用 hexagonrpcd 后仍 watchdog，再依次查 SLPI 固件 split
  完整性、glink/rpmsg/IPCRTR 通道、QMI 服务发现、pd-mapper/PDR、内存区域。

## 4. 正确实现所需的全链路（开工后）

### 4.1 内核层

1. **`&slpi status = "okay"`**，固件路径 `slpi.mbn` 已在位；保留与 stock 一致的
   slpi memory；`qcom_q6v5_pas` / glink / smp2p 相关 DTS 已在 mainline sm8250。
2. **重新启用 FastRPC** 并只保留必要节点。原厂 SLPI 的 glink-edge 下就有
   `fastrpc`/`compute-cb@1..3`；mainline `QCOM_FASTRPC` 必须先开启，才能出现
   `/dev/fastrpc-sdsp`（供 hexagonrpcd 使用）。先前我们因 FastRPC 刷屏而关掉它，
   并曾修复 `fastrpc.c` 的 DMA/reserved memory 顺序；重新启用时要验证不再重复
   `reserved memory beyond DMA range`/probe 刷屏，并确认不影响已有 ADSP 音频。
3. `QRTR` 的 **`qrtr_smd`**（实际匹配 `rpmsg:IPCRTR`，不是旧 SMD 专用）必须可用；
   SLPI GLINK 的 IPCRTR 通道才能注册 QRTR endpoint。当前 config 中 `QRTR_SMD=m`，
   需确认 finite load与 SLPI 启动顺序。
4. **不建议**先恢复 `IIO_ST_LSM6DSX`/I3C 的 AP 直连路线作为主方案；hypervisor
   架构与 libssc 文档均表明应走 DSP。保留 lean 配置时，需把 FastRPC/可能
   `QCOM_Q6V5_PAS` 相关依赖加回，绝不能把整个 lean 配置重置为 #94。

### 4.2 固件/文件系统与用户态

- 需要安装或构建：
  - **hexagonrpcd**：Ubuntu 26.04 universe 当前候选 **0.4.0-1**；
  - **libssc**：当前 Ubuntu apt index 中无 `libssc`/`libssc-bin`；Debian sid 有
    0.4.4，源码为 [DylanVanAssche/libssc](https://codeberg.org/DylanVanAssche/libssc)
    （本轮只读的 GitHub 镜像为 `GUF296/libssc`）；需要 libqmi ≥1.33.4（且带 QRTR 支持）、
    glib、protobuf-c 构建；
  - **iio-sensor-proxy ≥3.9**：Ubuntu 26.04 当前 `3.8-1` 上游 3.8 没有 SSC backend；
    Debian 3.9-1 changelog 明确写入 “SSC sensor support”；Debian experimental
    3.8-1.ssc0 的包说明还提醒当时 SSC accelerometer/proximity 有 issue，因此
    必须用 3.9 或更新版本并在本机实测，不能默认 3.8 能工作。
- **HexagonFS 文件准备**（只复制，不写原分区）：
  - 建议本地目标根 `/usr/share/qcom/sm8250/Xiaomi/munch/`；把原厂 vendor 解出的
    `etc/sensors/config/` 复制到 `sensors/config/`；
    `etc/sensors/sns_reg_config` → `sensors/sns_reg.conf`；
    从 persist 分区**只读导出** `/mnt/vendor/persist/sensors/registry/registry`
    到 `sensors/registry`（该文件含本机校准/唯一数据，不能提交到公共仓库）；
    `/vendor/dsp` → `dsp/`；`/vendor/etc/acdbdata` → `acdb/`；`socinfo` 用
    `/sys/devices/soc0` 的只读快照/符号链接按 hexagonrpcd 支持方式提供。
  - **原厂 persist registry 仍在本机 `/dev/sda22`**；不要格式化、覆盖或误把
    用户数据写进去。只需要读取导出。
- **hexagonrpcd 配置**：
  - Ubuntu 0.4.0 package 的 systemd `hexagonrpcd.service` 默认是
    `/dev/fastrpc-adsp`、dsp=`adsp`、fw_dir=`/var/lib/droid-juicer/sensors/`；
    对 SLPI/Sensor Core 必须在 `/etc/systemd/system/hexagonrpcd.service.d/`
    覆盖到 `/dev/fastrpc-sdsp`、`dsp=sdsp`、`fw_dir=/usr/share/qcom/sm8250/Xiaomi/munch`
    （以实际 udev/fastrpc 设备节点名字为准，需在实机确认）。
  - 包内还有 `hexagonrpcd-suspend/resume.service`；PostmarketOS 有设备需要
    suspend 前停止 hexagonrpcd 以避免恢复崩；本机必须在 s2idle 测试中验证。
  - libssc/iio-sensor-proxy 需允许 `AF_QIPCRTR`（libssc README 明确提到），
    systemd sandbox 的 `RestrictAddressFamilies` 不能把它挡掉。
- iio-sensor-proxy 3.9 的 SSC 传感器发现/挂载矩阵：PostmarketOS 的 Fairphone 4
  示例在 `/usr/lib/udev/rules.d/81-libssc-...rules` 给 `fastrpc-*` 设
  `ACCEL_MOUNT_MATRIX`。munch 的 LSM6DSO 原厂 `.orient` 是 `x=-x,y=-y,z=+z`；
  但 libssc/iio-sensor-proxy 的坐标、旋屏方向和 Android 的 mount matrix 不一定
  同一转动约定，必须实测六个朝向（±X/±Y/±Z）后再写 udev，不能直接抄 FP4 矩阵。

## 5. 分阶段验证计划

### Phase A：先证明 SLPI 稳定（不碰传感器值）

1. 构建仅含 SLPI + FastRPC 的测试内核/DT，保留 roots/其它设备不变；启动后读
   `/sys/class/remoteproc/*/state`、`/sys/class/remoteproc` glink/rpmsg、dmesg。
2. 启动 hexagonrpcd（先确认 `/dev/fastrpc-sdsp` 出现；没有就先修 FastRPC 绑定，
   而非怀疑 sensor）。
3. 观察 ≥120 秒（至少跨过之前 ~41 秒 watchdog）：
   - SLPI 保持 running，无 fatal error/watchdog；
   - WiFi/Bluetooth 仍在；
   - `dmesg --level=err,warn` 仍 0（若要查 SLPI 日志，临时 debug 级不改变
     永久日志等级）；
   - suspend/resume 一次后仍正常。
4. 只有 SLPI 稳定后才继续；若仍失败，记录完整 `remoteproc`/glink/rpmsg/SLPI
   log，对照 hexagonrpcd fw_dir 内容与权限、slpi.mbn split 完整性、pd-mapper。

### Phase B：libssc / sensor proxy

- 用 libssc CLI 或测试程序枚举 SUID；先看 `registry` 是否可用，再列
  accel/gyro/light/prox 的 data_type 与 rate。
- 构建/安装 iio-sensor-proxy 3.9（或对应 Debian 源的可信构建）；不要直接装旧
  `3.8-1` 后误判“SSC 不支持”。
- `iio-sensor-proxy Monitor` 检查 Accel/Gyro/Light/Proximity；对照原厂 stock
  数据/方向（能读 Android 校准量则作为参考）。

### Phase C：逐项验收

| 目标 | 验收数据 | 判定 |
|---|---|---|
| 重力（accel） | `iio-sensor-proxy Monitor` 的 X/Y/Z 随六面翻转变化；幅度约 ±1g；静止被识别为 1g；GNOME 方向正确 | 静止/翻面/旋转设备、suspend/resume 后稳定；无 SLPI watchdog；无 dmesg err/warn |
| 陀螺仪 | 对应 rate/角速度随旋转变化、静止接近 0；与 accel 同芯片、无明显轴错/符号错 | 与 accel 同一次 SLPI 链路，无需第二颗芯片；退出/重进无残留 stream |
| 光线（ALS） | 遮住/手电/室内外变化时 TCS3701 前传感器 lux 变化；BU27030 back 的读数识别与校准概念正确 | iio-sensor-proxy 暴露 light；GNOME 自动亮度可选测试；不同亮度下无持续 latitude/漂移；原厂校准数据不混淆 |
| 附加（可选） | 接近、磁力计、SAR 的 SUID 可见性 | 只作为额外验证，不在本次三项验收内 |

## 6. 仍需确认/风险

- **根因未最终证实**：hexagonrpcd/registry 缺失是目前最强解释，但未在本轮
  许可下重跑 SLPI 实验；需要先按 Phase A 验证。之前 SLPI 崩溃后 WiFi/BT 受影响的
  确切因果也需在隔离实验中确认。
- **包来源与版本**：Ubuntu 26.04 候选 iio-sensor-proxy 3.8-1 没 SSC；libssc 不在
  当前 apt index；后续若从 Debian unstable/源码构建需记录版本、依赖和许可证，
  避免把混合发行版依赖污染系统。可先只编译安装在 `/opt`/独立前缀做验证，再决定
  是否打包安装。
- **权限**：hexagonrpcd 用户/组 `fastrpc`、/dev/fastrpc* 设备权限、AF_QIPCRTR
  systemd sandbox、sensor registry 文件的 FastRPC 路径映射必须正确。
- **校准/坐标**：stock JSON 的 orient/placement 和 cal 数据是方向参考；不要直接把
  Android 数值硬编码成 Linux mount matrix；使用原厂校准数据时不能写回原分区。
- **热/suspend 耦合**：SLPI 常驻可能改变 WiFi/BT 与 s2idle 的电源状态；Phase A
  必须包含 suspend/resume、长时间空闲、无传感器客户端等场景。
- **直接驱动替代方案的否定理由**：libssc README 明说 direct access prohibited；
  当前 AP DTS 的 I2C3 是 TFA 音频总线且 sensor bus 数字映射未知。除非后续证明
  本机 firmware/hypervisor 与通用平台不同，否则不要投入多颗 mainline IIO 驱动。

## 7. 调研参考（外部项目，仅作技术资料）

- libssc — [项目文档](https://libssc.dylanvanassche.be)，
  [源码 Codeberg](https://codeberg.org/DylanVanAssche/libssc)
  （本轮只读镜像 `GUF296/libssc`）。
- hexagonrpc / hexagonrpcd — [linux-msm/hexagonrpc](https://github.com/linux-msm/hexagonrpc)；
  其 README 的 HexagonFS 表是本轮路径映射依据。
- Debian `iio-sensor-proxy 3.9-1` changelog：
  <https://metadata.ftp-master.debian.org/changelogs/main/i/iio-sensor-proxy/iio-sensor-proxy_3.9-1_changelog>；
  Debian experimental `3.8-1.ssc0` 的提示见对应 changelog。
- PostmarketOS Fairphone 4 sensor enablement（示例，不是 munch 配置）：
  <https://gitlab.postmarketos.org/postmarketOS/pmaports/-/commit/f1767d7dbd149997434468088219acd855f9294c.patch>。
- 原厂证据（只读）：
  - `artifacts/enhancement-round/stock-dtbo-b/overlay-16.dts`；
  - `artifacts/firmware-full/vendor_b.img` 的 `/etc/sensors/`（已解出到本地 WSL）；
  - `artifacts/firmware-full/vendor_b.img` → `lib64/sensors.ssc.so`、`lib64/sensors.mius.proximity.so` 等；
  - `artifacts/firmware-full/extracted/modem-image/slpi*`/已安装 `/lib/firmware/qcom/sm8250/xiaomi/munch/slpi.*`；
  - `artifacts/enhancement-round/apr-pdr-rebind-debug.txt`、`audio-wsa-wcd-runtime.txt`。
