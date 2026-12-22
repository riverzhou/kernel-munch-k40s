# K40S 七项硬件开工前调研（2026-12-22）

> **本轮性质：只读调研 + 写文档。** 没有修改内核源码、DTS、rootfs、固件或分区，
> 没有安装软件、刷写、重启或写设备寄存器。实机仍是 #101 `7.3.10-munch-ubuntu-lean`，
> `systemctl is-system-running=running`、`dmesg --level=err,warn=0`。后续动手前会再次
> 确认用户明确授权和每项的测试窗口。

七项目标的硬件结论、当前状态、真正要改的层和开工前准备，分别见：

| 目标 | 实机硬件/通路（已查证） | #101 现状 | 主要缺口 | 详细文档 |
|---|---|---|---|---|
| 1 原厂充电、安全快充 | PM8150B SMB5 主充 + BQ27Z561 电量计 + 两颗 BQ2597x charge pump（master/slave） | SMB5 与电量计驱动已工作，DTS 保守限制 2.2A FCC/4.44V；无 charge pump，未协商 67W | BQ2597x 驱动、PPS/QC3+ 协商、温控/限流联动、安全验收 | [充电调研](research-fast-charge-2026-12-22.md) |
| 2 重力感应 | ST LSM6DSO 的 accelerometer，经 SLPI Sensor Core/SSC | SLPI 关闭，无 sensor 设备，无 `/dev/fastrpc*` | SLPI 稳定启动 + FastRPC + hexagonrpcd + libssc + iio-sensor-proxy | [传感器/SLPI 调研](research-sensors-slpi-2026-12-22.md) |
| 3 陀螺仪 | 同一颗 LSM6DSO 的 gyroscope | 同上，与重力感应同一阻塞 | 同一套 SLPI/用户态链路；再验证轴向、标定 | [传感器/SLPI 调研](research-sensors-slpi-2026-12-22.md) |
| 4 GPS | **不是独立 GNSS 芯片**；外部 SDX55M modem 的 GNSS Engine，经 MHI/QMI LOC | modem 未上电/枚举，无 `/dev/gnss`、无 gpsd | 先接通 SDX55M 的 PCIe2/MHI/QRTR/QMI，再用 libqmi LOC | [modem/GPS 调研](research-modem-gnss-2026-12-22.md) |
| 5 光线传感器 | 前/屏下 TCS3701（ALS+proximity）+ 背面 BU27030（ambient light），均通过 SLPI SSC | 同 sensor 平台全部缺失；主内核也没有 TCS3701/BU27030 驱动 | 同一套 SLPI 链路；验证 ALS 真实数据、自动亮度 | [传感器/SLPI 调研](research-sensors-slpi-2026-12-22.md) |
| 6 相机 | 宽幅 IMX582 **或** OV64B40 工厂变体；超广 OV8856；微距 GC02M1；前摄 IMX596 | CAMCC/CAMSS/CCI 在 #101 被有意 disabled；当前 DTS 的几个 sensor 命名不对 | 先确认宽幅变体；选一颗 mainline 已有驱动（OV8856）做 raw 通路；其余 3 颗需补驱动/调电源/时序 | [相机调研](research-camera-2026-12-22.md) |
| 7 modem | 外部 **Qualcomm SDX55M**，PCIe2 + MHI；`modem_a` 448MB vfat 保持原厂 | 只有 PCIe0 的 QCA6390 WiFi；PCIe2/modem 没枚举；ModemManager 被 mask | DTS/PCIe2 供电与 pinctrl、SDX55M 固件路径、MHI/QRTR/QMI、再是 SIM/数据/VoLTE | [modem/GPS 调研](research-modem-gnss-2026-12-22.md) |

## 1. 建议的动工顺序与依赖

依赖关系不是简单按用户列出的 1→7 顺序：

1. **先做“传感器平台”一组：目标 2 + 3 + 5。** 三项目标共用同一颗 SLPI
   Sensor Core（LSM6DSO 同时给 accel/gyro；TCS3701/BU27030 给 ALS），一次把
   SLPI + FastRPC + hexagonrpcd + libssc + iio-sensor-proxy 链路打通可同时解三项，
   投入产出最高。但必须先解决先前 SLPI 在约 41 秒 watchdog 挂掉的问题；
   我们已有强证据指向缺少 hexagonrpcd/Sensor Registry，而非传感器芯片本身。
2. **目标 7 + 4 一组：modem/GNSS。** GPS 没有独立硬件，必须先让 SDX55M 正常走
   PCIe2/MHI/QMI。主线和 Ubuntu 用户态对此支持比预期好（MHI generic 直接有 SDX55
   支持，libqmi 1.38 已有 LOC），但要把 PCIe2 电源/reset/pinctrl 和 SDX55M 启动
   状态验证清楚。modem 的“能枚举/能读 SIM”与“能上网/能打电话”是不同阶段，
   不要一次承诺 VoLTE。
3. **目标 6：相机。** 这是工程量最大、离“拍照可用”最远的一项；可先用已有 mainline
   驱动的 OV8856（超广）验证 CAMSS/CAMCC raw 管线，再补宽幅/前摄/微距 sensor
   driver。不要把现有 DTS 中借来的 S5K5E9/IMX355 当成 munch 真实硬件。
4. **目标 1：充电。** 建议先做只读遥测/基线，再做低风险限流验证；**绝不能在
   charge pump、温控、OVP/OCP 均未验证时只把 FCC 写成 12.4A 或写 stock 最大值。**
   工作量大、风险最高，需要用户在场并在合适温度/电量窗口做接入测试。

## 2. 调研证据来源（均只读）

- **实机运行时**：`#101`，只读 SSH 快照保存在本地 `artifacts/research-seven-baseline.txt`。
  当前没有多余的 sensor IIO、`/dev/gnss`、`/dev/fastrpc*`，remoteproc 只有 ADSP；
  PCI 只有 WiFi 控制器；V4L2 只有 Venus 编解码器。
- **本机原厂固件**：`artifacts/firmware-full/vendor_b.img`（EROFS）、
  `artifacts/firmware-full/extracted/`、原厂 DTBO 反编译
  `artifacts/enhancement-round/stock-dtbo-b/overlay-16.dts`（munch）和
  `artifacts/enhancement-round/stock-vendorboot-b/munch-vendor-base.dts`（vendor_boot
  的 base DTB）、`artifacts/firmware-full/extracted/odm-etc/`。
- **原厂内核**：`D:\GitHub\xiaomi-munch-kernel-official-ref` 里的 `munch_user_defconfig`、
  munch 专属 charger/BQ/fuel-gauge driver 等。
- **原厂 vendor 文件系统解出副本**：本轮从本地只读的 `vendor_b.img` 解到 WSL
  `/home/river/k40s/vendor-b-extract`（2.4GB，仅在 WSL 本地，用来读取
  `/etc/sensors/` 与 `lib64/camera/`，不是设备写入）。关键 sensor 配置副本在
  `artifacts/research-stock-sensors/`（本地忽略目录）。
- **当前 mainline 源码**：`D:\GitHub\linux-7.3.10`，v7.3.10 内核树。
- **外部项目参考**：libssc、hexagonrpc、iio-sensor-proxy、postmarketOS 的
  Fairphone 4 sensor 启用示例（仅作数据参考；具体链接见各专项文档）。

## 3. 共同的安全边界与回退

- 当前 #101/boot/vendor_boot 是已验证回滚镜像；本轮不动它。任何后续内核实验先构建到
  独立 artifact，先在设备可回退的测试窗口验证；保留 dmesg 0/err warn 基线。
- **禁止在未经核对时写**：电池充电电流/电压上限、charge pump OVP/OCP、电源使能
  GPIO、modem 分区、SLPI/ADSP 固件覆盖、相机供电/时钟脚。硬件值以本机原厂固件和
  原厂驱动为唯一基线，不能从其它手机/其它 Xiaomi 型号猜。
- modem_a/modem_b、dsp_a/dsp_b、persist 等原厂分区只读留存，不覆盖、不格式化。
  sensor registry/persist 校准数据要**复制到用户态服务目录**，不能反向写回。
- 高功耗充电测试要使用与设备匹配的原装/同协议充电器和线材，先空载/低电量/低温升；
  有冒烟、异常发热、异味立即断电，不继续自动化写寄存器。
- 本轮的结论有明确置信度：芯片名/bus/GPIO 来自本机原厂 DTBO + vendor 文件或
  persist registry 的为高置信；宽幅相机具体变体、传感器 bus_type 枚举语义、
  SLPI watchdog 根因等标为“待验证假设”，不能被实现阶段当作事实。

## 4. 开工前还缺的实机确认（需用户授权后才做）

- 充电：确认实际 populated 的是 BQ2597x（读芯片 ID，不写配置）；确认原装 67W
  充电器/线材；记录 0%、30%、60%、80% 电量下的 stock 功率曲线不可得时，仅以
  datasheet/原厂表为上限，绝不直接套 12.4A。
- 传感器：在非破坏性实验前确认 `persist/sensors/registry/registry` 只读副本可取得、
  SLPI 固件 split 完整；hexagonrpcd 启动后至少观察 2 分钟无 watchdog、WiFi 不掉。
- 相机：确认宽幅实际是 IMX582 还是 OV64B40（可能由出厂批次决定）；读取相机 EEPROM
  前先保证供电和 CCI；一次只启用一颗 sensor，避免再次把 CAMCC/CCI 时钟状态弄脏。
- modem/GPS：室内先只验证 PCIe2/MHI 枚举和 QRTR 服务；GPS 冷启动需靠窗/室外，
  不能把室内无定位误判为驱动失败。

## 5. 各专项文档

- [充电与安全快充调研](research-fast-charge-2026-12-22.md)
- [重力/陀螺/光线传感器与 SLPI 调研](research-sensors-slpi-2026-12-22.md)
- [相机模组、CAMSS 与开工路径调研](research-camera-2026-12-22.md)
- [SDX55M modem 与 GPS 调研](research-modem-gnss-2026-12-22.md)

**本轮到此只做调研和文档，等用户明确指令后才写实现代码/改 DTS/改 rootfs。**
