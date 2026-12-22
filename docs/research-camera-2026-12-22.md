# 相机模组、CAMSS 与开工路径调研（K40S / munch，2026-12-22）

> 只读调研；对应目标 6（修复相机）。没有修改 CAMCC/CAMSS/CCI、相机 DTS、
> rootfs 或任何相机供电寄存器。#101 运行时相机路径仍为 disabled，`dmesg` 0。

## 1. 结论摘要

- munch 的相机不是当前 DTS 里借来的 `S5K5E9` / `IMX355` / `S5K3T2` 组合。
  本机原厂 vendor 相机库明确列出了：
  - **宽幅（后置主摄）工厂二选一：Sony IMX582（48MP，Ofilm）或 OmniVision
    OV64B40（64MP，Sunny）**；两者各有自己的 sensor/eeprom/actuator 库，
    需要确认这台机子实际是哪一种，不能同时当默认；
  - **超广角：OmniVision OV8856（8MP，AAC / Sunny 两个模组厂）**；
  - **微距：GalaxyCore GC02M1（2MP，Ofilm / Sunny）**；
  - **前置：Sony IMX596（20MP，Ofilm / Sunny）**。
  另有 ToF? 原厂库里的 `truly_cmb433`、`s5k5e8yx_depth` 等属于通用/其它项目，
  不能据此认定 munch 有它们；munch 专属命名是 `munch_*`。
- mainline v7.3.10 已有 SM8250 的 CAMCC、CAMSS（Titan VFE480 / CSID gen3 /
  CSIPHY 3ph）和一些 sensor 驱动，但本机最终 lean 配置把它们关掉了；且现有
  mainline 传感器驱动只覆盖 **OV8856、IMX355、DW9807-VCM**，没有
  IMX582/OV64B40/GC02M1/IMX596。当前 DTS 中很多节点与供电属于早期借来的
  未验证模板，不能直接 `status=okay` 打开就期待可用。
- 相机是七项里距离“完整可用相机”最远的一项：**sensor 点亮/raw V4L2 捕获**、
  **ISP/3A/调试**、**Android CamX 等价功能** 是三层不同目标。先做
  “mainline 已有驱动的 OV8856 在 CAMSS/CAMCC 上点亮并抓取 raw 帧”，再考虑宽幅
  sensor 驱动和用户态相机应用；不要一次承诺原厂相机功能全部等价。

## 2. 原厂硬件/模组证据

### 2.1 原厂 vendor 相机库

从原厂 `vendor_b.img` 解出的 `/lib64/camera/`（本地 WSL
`/home/river/k40s/vendor-b-extract/lib64/camera`）：

| 角色 | sensor 库（`.so`） | 模组/EEPROM 变体（库文件名） |
|---|---|---|
| 宽幅主摄 A | `com.qti.sensor.munch_imx582.so` | `munch_ofilm_imx582_gt24p128e_wide_eeprom.so`，actuator `munch_ofilm_imx582_dw9800v_wide_actuator.so` |
| 宽幅主摄 B | `com.qti.sensor.munch_ov64b40.so` | `munch_sunny_ov64b40_gt24p128e_wide_eeprom.so`，actuator `munch_sunny_ov64b40_dw9800v_wide_actuator.so` |
| 超广角 | `com.qti.sensor.munch_ov8856.so` | AAC / Sunny，`ov8856_gt24p64e_ultra_eeprom.so`、`munch_aac_ov8856_ultra.bin` |
| 微距 | `com.qti.sensor.munch_gc02m1.so` | Ofilm / Sunny，`gc02m1_gt24p64e_macro_eeprom.so`、`munch_ofilm/sunny_gc02m1_macro.bin` |
| 前摄 | `com.qti.sensor.munch_imx596.so` | Ofilm / Sunny，`imx596_gt24p64e_front_eeprom.so` / `imx596_p24c64_front_eeprom.so` |

同一目录还有 `com.qti.sensormodule.munch_*`、`com.qti.tuned.munch_*` 等调优数据。
**真正 populated 的宽幅是 A 还是 B，当前证据不足以从文件列表区分**；可能是
Redmi K40S / POCO F4 或工厂批次差异。开工前需确认（读取模组信息/原厂相机
实际识别结果），否则会选错 sensor 驱动/调优。

### 2.2 原厂 DTBO 的四颗 sensor（`overlay-16.dts` fragment@132–134）

stock munch overlay 的 AP 相机节点为 `qcom,cam-sensor@0/1/2/3`，其 CCI/CSIPHY/
MCLK/RESET 关系如下（GPIO 来自 overlay 解码后的数值，单位是 TLMM 编号）：

| 原厂 cell-index | 对应角色（依据 sensor driver/节点顺序） | CSIPHY | CCI / master | MCLK GPIO | RESET GPIO | 方向 |
|---|---|---|---|---|---|---|
| 0 | 宽幅主摄（IMX582 或 OV64B40） | csiphy1 | CCI0 / master0 | GPIO94 (0x5e) | GPIO93 (0x5d) | 后置 roll=90° |
| 3 | 微距 GC02M1 | csiphy0 | CCI0 / master1 | GPIO95 (0x5f) | GPIO92 (0x5c) | 后置 roll=90° |
| 1 | 前摄 IMX596 | csiphy4 | CCI1 / master1 | GPIO97 (0x61) | GPIO109 (0x6d) | 前摄 roll=270° |
| 2 | 超广角 OV8856 | csiphy2 | CCI1 / master0 | GPIO96 (0x60) | GPIO78 (0x4e) | 后置 roll=90° |

原厂每个 sensor 还有对应的 `qcom,eeprom0/1/2/3`、主摄 VCM（`dw9800v`/DW9800V
系列）和 `qcom,camera-flash@0/1/2`（三个相机 flash 节点）。宽幅还有两个 GPIO
regulator：`camera_wide_vana_ldo`（2,900,000uV，GPIO13）和
`camera_wide_vana1_ldo`（1,800,000uV，GPIO22），以及原厂多路 PMIC LDO
（`cam_vio`/`cam_vana`/`cam_vdig` 等）。**具体每个 regulator 对应哪个 phandle
必须在开工时按原厂 base/overlay 的 `__symbols__`/phandle 逐项解析，不能沿用当前
munch DTS 里的猜测。**

原厂 DTBO 的 eeprom sensor 节点（`sensor-position-roll` 等）也说明四个 sensor
不是同一 port。当前 #101 DTS 的 camera 段只有 `csiphy0 <- s5k5e9`、
`csiphy1 <- imx582`、`csiphy2 <- imx355`，缺少真正的 csiphy4 前摄、GC02M1 微距
与 OV8856 超广节点；`s5k5e9@2d`/`s5k3t2` 注释不是 munch vendor 的 sensor 库名。
**当前相机 DTS 只能列入待重写模板，不可作为硬件事实。**

### 2.3 原厂配置/内核

- 原厂 `munch_user_defconfig` 有 camera/CAMCC/CAMSS/CCI 相关配置（vendor kernel
  的相机驱动不在 mainline；`CONFIG_MEDIA_CAMERA_SUPPORT=y` 等）。
- 原厂 `overlay-16.dts` 的 camera fragment@132/133/134 是 AP 侧 sensor 电源/
  时钟/复位、EEPROM、flash 与 VCM 的原始硬件表；实际拍摄由 Android 的
  Camera HAL/CHI 经 CCI/CAMSS 配 sensor，并在 ISP/DSP 上运行 3A/后期算法。
- vendor 里有 `vendor/etc/camera/`（`camxoverridesettings.txt`、`model*.dlc`、
  调优 bin、`com.qti.*munch*` 库）；这些是私有 Android CamX/CHI 资产，不能直接
  当成 mainline V4L2 驱动或开源 ISP 库。

## 3. 原厂相机的软件栈 vs mainline 差距

### 3.1 mainline v7.3.10 已有

- `drivers/clk/qcom/camcc-sm8250.c`：SM8250 camera clock controller，mainline
  有 `qcom,sm8250-camcc` 驱动；本机最终 lean config 中是 `CONFIG_SM_CAMCC_8250=m`
  （driver 在，但 DTS `&camcc status=disabled`）。
- `drivers/media/platform/qcom/camss/`：已有 SM8250 resources（Titan VFE480、
  CSID gen3、CSIPHY 3ph、CCI 等）；mainline DTS `camss`/`cci0`/`cci1` 节点存在，
  但最终 munch DTS 将它们 disabled，最终 lean config 的
  `CONFIG_VIDEO_QCOM_CAMSS` 为 not set、`CONFIG_VIDEO_CAMERA_SENSOR` 为 not
  set（按本轮只读 config 检查；实现时会重新按需开启）。
- 现有 mainline media sensor 驱动：
  - `drivers/media/i2c/ov8856.c`（OmniVision OV8856，超广角）；
  - `drivers/media/i2c/imx355.c`（不是 munch 的 ultra 模组，但 mainline 存在；
    当前 munch DTS 的 IMX355 节点不能用）；
  - `drivers/media/i2c/ov64b40`/`imx582`/`gc02m1`/`imx596`：在 v7.3.10 的
    `drivers/media/i2c/` 中**没有对应驱动**（本轮 grep 确认）；需要补
    sensor driver（或确认外部已有可移植的 upstream 版本）。
  - `drivers/media/i2c/dw9807-vcm.c`：compatible 仅 `dongwoon,dw9807-vcm` /
    `dongwoon,dw9807`；原厂主摄/前摄使用 `dw9800v`（DW9800V）系列，
    不能假设直接匹配，需核对寄存器/兼容性。
- mainline 控制总线：SM8250 `cci`/`camss` 的 CCI 控制器和 camera clock 有
  upstream 节点，但当前 munch 代码未把它们按 stock sensor 配置完整建好。

### 3.2 当前 #101 运行时证据

- `/sys/class/video4linux/video0` = `qcom-venus-decoder`、`video1` =
  `qcom-venus-encoder`。**没有 camera capture video node**。
- `#101` dmesg 0 是因为 camera 路径被 disabled（之前启用会导致 CCI/时钟/probe
  超时以及 sync_state pending 警告）；不能把 disabled 状态当成“相机已修好”。
- 当前 DTS 的 CAMCC/CAMSS/CCI 都被 `status="disabled"`；没有 CSI/CCI probe，
  没有 sensor/EEPROM/VCM 驱动加载。

## 4. 开工建议：分层目标与路线

### 4.0 先确认硬件变体与目标

1. 确认本机宽幅到底是 IMX582 还是 OV64B40（必要时读取原厂模组信息/相机
   debug；不要在未确认时同时启用两个 driver）。
2. 确认是否只要求“能拍照/视频预览”还是“原厂级相机质量”。mainline 后三层
   差距很大：sensor raw capture → ISP/3A → Android CHI 功能，需分别验收。
3. 准备回退：#101 的 camera disabled 配置和原始 DTB、当前 dmesg 0 基线；
   任何 CAMCC/CCI probe 失败后不反复重启临时改供电，先恢复已知状态。

### 4.1 Phase 1：OV8856（超广角，mainline 有驱动）+ CAMSS raw

- 用原厂 overlay 的 csiphy2 / CCI1 master0 / MCLK2 GPIO96 / reset78 / regulator
  供电，把 OV8856 单独建成一个 sensor 节点（先不启用其他三颗）。
- 核实原厂 regulator 名称与电压、lane count/link frequency；检查 mainline
  `qcom-camss` 的 SM8250 CSIPHY port2 和 `ov8856` endpoint 的 `data-lanes`/
  `link-frequencies` 是否匹配；只开启 `camcc`、`camss`、`cci1` 与 OV8856 所需
  clocks。
- 用户态用 v4l2/media-ctl/libcamera（视该内核支持的 pipeline）抓 raw 帧；
  先验证 sensor ID、I2C/CCI 读写、MCLK/复位时序、供电，再逐步开流。
- 验收：sensor probe 成功、无 dmesg err/warn、能够捕获非黑/非重复的 raw 帧
  （例如测试灯光下统计值变化）；不要求 ISP 成片质量。

### 4.2 Phase 2：主摄（根据变体选择）+ 微距/前摄

- 若实际为 IMX582：需新增/移植 IMX582 mainline sensor driver，核对它的
  MIPI lane、link frequency、regulator、reset/VCM 和原厂调优参数要求；若实际是
  OV64B40，则需要 OV64B40 driver，难度类似或更高。
- 微距 GC02M1 和前置 IMX596 同样没有 mainline driver；各自需要 sensor 初始化
  序列（可从原厂 `com.qti.sensor.munch_*` 反推/或找同芯片 upstream 驱动）、
  正确 CSIPHY port/CCI 通道/供电/复位时序。
- 主摄 VCM（DW9800V）自动对焦和 EEPROM 校准先作为第二阶段，避免 sensor probe
  阶段被 I2C 错误干扰；flash 节点/驱动可作为非核心后续。
- 一次只开一颗 sensor，每增加一颗都重新确认时钟/CCI 状态和 dmesg 0，避免重现
  之前多 sensor 同时使能导致的 CCI timeout / sync_state pending。

### 4.3 Phase 3：ISP/3A 与可用相机

- 仅 CAMSS raw capture 不等于手机可用的“拍照”：需要 ISP/3A（AE/AWB/AF）、
  demosaic、降噪、HDR、多摄切换、 JPEG/视频编码与相机应用；`libcamera` 在新
  Qualcomm 平台的 ISP pipeline 支持要另做可行性评估。
- 原厂 vendor 的 CamX/CHI/tuning `.so` 和 DLC 不是 mainline 可直接调用的接口；
  不能用“把原厂库复制过去”假称完成。
- 因此建议把目标拆成明确里程碑：
  1. 一颗 sensor 在 mainline CAMSS 上可 probe、raw capture；
  2. 有基本 3A/输出的可用相机（可以评估简单 ISP 软件路径或 CPU/GPU 后期）；
  3. 全部四摄、对焦、闪光灯、高像素/防抖/人像等原厂功能（长期，风险高）。

## 5. 风险与待确认事项

- **宽幅变体未知**：必须实机确认 IMX582 vs OV64B40；当前 DTS 没有有效执行过任何
  munch sensor probe。
- **DTS 电源/时钟来源不能沿用早期模板**：原厂 overlay 的 regulator phandle、
  CCI master、csiphy 编号、lane 数需逐项核对，不能照搬其它 Xiaomi SM8250 机型。
- **sensor driver 缺口大**：mainline 只对 OV8856 现成，其它三颗需付出驱动开发
  与标定工作；这不是只改 DTS。
- **CAMCC/CCI 时钟副作用**：之前开启未匹配 sensor 时导致 CCI timeout、
  sync_state pending；每次启用新节点都验证时钟消费者完整、dmesg 0。
- **ISP/相机体验**：主线没有模组厂/原厂 CamX 全套调优；不要把“点亮sensor”
  宣传成原厂相机体验。
- **数据/私有库**：vendor camera tuning 二进制是原厂资产，原样复制到 rootfs
  供测试前需确认许可/用途，不得提交到公共仓库。

## 6. 调研来源

- 原厂 `vendor_b.img` → `/lib64/camera/` 文件列表（本地 WSL 解出）与
  `etc/camera/`；原厂相机 `sensor`/`eeprom`/`actuator` 库名。
- 原厂 DTBO：`artifacts/enhancement-round/stock-dtbo-b/overlay-16.dts`，
  fragment@132/133/134；原厂 base DTB：
  `artifacts/enhancement-round/stock-vendorboot-b/munch-vendor-base.dts`。
- mainline：`D:\GitHub\linux-7.3.10` 的
  `drivers/media/platform/qcom/camss/`、`drivers/clk/qcom/camcc-sm8250.c`、
  `drivers/media/i2c/`（`ov8856.c`、`imx355.c`、`dw9807-vcm.c`）、
  `arch/arm64/boot/dts/qcom/sm8250.dtsi` 的 camss/camcc 节点。
- 当前 #101：`kernel/dts/sm8250-xiaomi-munch.dts` camera 段、
  `kernel/configs/k40s-munch-7.3.effective.config`、实机 `video4linux` 设备名。
