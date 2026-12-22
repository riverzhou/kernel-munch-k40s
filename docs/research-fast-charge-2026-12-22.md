# 充电与安全快充调研（K40S / munch，2026-12-22）

> 只读调研，不代表实现方案已获准执行。目标 1 = “修复原厂充电驱动，安全的快充”。
> 本文件列出已查明的硬件、原厂实现、主线现状、缺件、验证门槛和安全红线。

## 1. 已查明的充电硬件链

原厂固件证据来自：

- `artifacts/enhancement-round/stock-dtbo-b/overlay-16.dts`：munch 的 DTBO overlay，
  fragment@7（PM8150B / qpnp-smb5）、fragment@79（SMB1390）、fragment@113
  （BQ25970 master）、fragment@114（BQ27Z561）、fragment@116（BQ25970 slave）。
- `D:\GitHub\xiaomi-munch-kernel-official-ref/arch/arm64/configs/vendor/munch_user_defconfig`。
- 原厂 munch 专属驱动 `drivers/power/supply/qcom/*munch*` 与
  `drivers/power/supply/ti/*munch*`。

| 器件 | 总线和地址/中断（原厂 DTBO） | 角色 | 原厂 config 结论 |
|---|---|---|---|
| PM8150B SMB5 | PM8150B SPMI；`qcom,qpnp-smb5` | 主充电器 / USB 输入路径、充电算法和安全限制的总控 | `CONFIG_QPNP_SMB5_MUNCH=y` |
| TI BQ27Z561 | I2C16（AP `i2c@888000`）@ `0x55`；驱动 `ti,bq27z561` | 电量计、电池电压/电流/温度/健康 | `CONFIG_FUEL_GAUGE_BQ27Z561_MUNCH=y` |
| BQ2597x master | 原厂 `qupv3_se15_i2c` 上的 `bq25970-master@66`（`0x66`）；DT 有中断属性 | 主 charge pump（原厂 master 角色） | `CONFIG_BQ2597X_CHARGE_PUMP_STANDALONE_MUNCH=y` |
| BQ2597x slave | 原厂 `qupv3_se11_i2c` 上的 `bq25970-slave@66`（`0x66`） | 从 charge pump（原厂 slave 角色） | 同一 BQ2597x MUNCH 驱动 |
| SMB1390（仅对照） | 原厂 DTBO 有 `qcom,smb1390@10`；master 节点 `status="disabled"` | 不是本机启用的 pump | `CONFIG_SMB1390_CHARGE_PUMP_PSY is not set` |
| LN8000（仅对照） | DTBO 有 `ln8000@51`、`ln8000-secondary@51` | 二供/其他变体的 pump；本机原厂 defconfig 未编它 | `CONFIG_CHARGER_LN8000 is not set` |

**关键结论：本机原厂配置启用的是 SMB5 + BQ27Z561 + BQ2597x 两路 pump，
不是 SMB1390 或 LN8000。** 串口/总线仍须在实机用只读 chip-ID 再确认，因为 DTBO
同时保留了二供节点属于 Android 常见做法。不能仅凭 DT 节点存在就认为该器件 populated。

### 原厂 SMB5 的硬件/算法属性

原厂 overlay 的 `qcom,qpnp-smb5` 节点（换算后的十进制）包括：

- `qcom,usb-icl-ua = 0x5e9ac0` → **6,200,000 uA** 输入限流上限；
- `qcom,fcc-max-ua = 0xbd3580` → **12,400,000 uA** 充电限流上限（这是上限数组的
  起点，由算法按下表和历史温度/电量降到更低，不是无条件稳态工作点）；
- `qcom,fv-max-uv` 等 FV/FFC 相关值；`mi,support-ffc`、`mi,use-bq-pump`、
  `qcom,sw-jeita-enable`、`qcom,step-charging-enable`、`qcom,disable-suspend-on-collapse`；
- `qcom,thermal-mitigation`（16 档，3.0A 递减到 0.5A）；
  `qcom,thermal-mitigation-icl`（16 档，2.8A→1.0A 左右）；
  `qcom,thermal-fcc-qc3-normal`、`-qc3-cp`、`-qc3-classb-cp`、`-pps-bq`
  等一系列按适配器类型和温度档位的降流表；`-pps-bq` 首档为 0xbd3580 (12.4A)，
  低档降到 0x7a120 (0.5A)。原厂算法会综合 PPS/QC3、温度、电池电压/SOC、JEITA
  选择电流，而非单写一个寄存器。
- `mi,use-bq-pump` 在原厂 `smb5-lib-munch.c`/`qpnp-smb5-munch.c` 中被大量分支读取；
  原厂还区分 `use_bq_pump`、`six_pin_step_charge_enable`、`system_temp_level`、PPS
  温控档位等（见原厂 `smb5-lib-munch.c` 约 3375–3650 行）。

### 原厂 BQ2597x 驱动

- 文件：`drivers/power/supply/ti/bq2597x_charger_munch.c`（约 65KB）、
  `bq25970_reg.h`、`cp_qc30_munch.c` 等。
- 支持的 compatible：`ti,bq2597x-standalone`、`ti,bq2597x-master`、
  `ti,bq2597x-slave`（同时定义 BQ25970/SC8551/NU2105 等变体，角色枚举有
  `BQ25970_ROLE_MASTER/SLAVE`）。
- 驱动暴露 regulator/charger power_supply、HVDCP/QC3 识别、ADC 扫描
  （IBUS/VBUS/VAC/VOUT/VBAT/IBAT/TBUS/TBAT/TDIE）、OVP/OCP/UCP/THERM 警报、
  WDT、set ibus/vbat 等；原厂 SMB5 通过 vote/psy 机制协调主芯片与 pump。
- 原厂 DTS 的 master/slave 保护阈值是重要基线数据（例如 bat-ovp-threshold
  `0x11c6`、bus-ovp-threshold `0x2ee0`、bus-ocp-threshold `0xea6` 等；
  应在实现前对照 `bq25970_reg.h` 确认每一位/单位和适用的 master vs slave
  阈值，不应复制到一个未经核对的新驱动里）。
- 原厂还提供 `ln8000_charger_munch.c`，但本机 defconfig 没开 LN8000；不要因为
  DT 里出现 LN8000 节点就误选。

## 2. #101 当前主线实际状态（只读）

内核配置与系统状态：

- 最终 `kernel/configs/k40s-munch-7.3.effective.config` 中 `CONFIG_CHARGER_QCOM_SMB2=y`
  （源码 `drivers/power/supply/qcom_smbx.c`，匹配 `qcom,pm8150b-charger`）、
  `CONFIG_BATTERY_BQ27XXX=y`、`CONFIG_BATTERY_BQ27XXX_I2C=y`；
  没有加载原厂 MUNCH 的 SMB5/BQ2597x/BQ27Z561 专用驱动，也没有 charge pump 驱动。
- 当前 sysfs：
  - `bq27z561-0`：type=Battery，present=1，voltage_now=4.441V，current_now=143mA，
    capacity=100%，charge_now=4.32Ah，constant_charge_current_max=2.2A，
    health=Good；UPower 曾读到 energy=19.18Wh（设计 19.98Wh）、4.439V、96%、
    29.9°C、9 cycles。数值语义/汇报需校准（100% vs 96% 的差异）。
  - `pm8150b-charger`：type=USB，online=1，voltage_now≈4.877V，
    current_now≈490mA，status=Charging；当前是接了 USB 的满电电池，不能代表
    快充状态。
  - Type-C `tcpm-source-psy-...` 存在，TCPM Sink 路径与 `qcom,pm8150b` TCPM 工作。
- munch DTS 当前只有保守电池参数：`constant-charge-current-max = 2.2A`、
  `constant-charge-voltage-max = 4.44V` 等（最终 #101），注释明确写着在 pump 和
  热保护未验证前只开 2.2A。
- 现有 mainline `qcom_smbx.c` 的 PM8150B match data：
  `fcc_max_ua=8,000,000`、`icl_max_ua=5,000,000`、`fv_max_uv=4,790,000`；
  它能管理 SMB5 的基本充电/输入限流，但**没有**原厂的双泵 orchestration、
  FFC、QC3+/PPS 策略、原厂系统温控档位。`CONFIG_CHARGER_QCOM_SMB2` 是源码里
  SMB2/SMB5 的配置名，不代表当前只支持 SMB2；不要被名字误导。
- mainline 已有 `drivers/power/supply/bq25980_charger.c`，但其 compat/reg 定义是
  BQ25980/BQ25975 家族（`BQ25980`/`BQ25975` 枚举），**不是**原厂的 BQ2597x
  master/slave MUNCH 驱动；寄存器表、双泵协调、极性/中断和电流设置流程需要逐项
  比较，不能假定可直接绑定 `ti,bq2597x-*`。
- mainline IIO/thermal 可看到 PMIC ADC 与温度 zone；但原厂 `system_temp_level`
  与充电温控投票（thermal mitigation tables）尚未复刻，不能只依赖一个热区读数。

## 3. 为什么不能直接“把 12.4A 写进 FCC”

原厂 67W 能力的本质是：

1. 适配器先通过 USB-PD/PPS 或小米 QC3+/QC3.5 类协议升压/调压；
2. SMB5 主充与外侧 BQ2597x 电荷泵串联/并联合成合适 VPH/VBAT/IBAT 路径；
3. 原厂 PD policy manager、SMB5 vote 框架、pump driver 和温控/JEITA 持续闭环；
4. 原厂最大 12.4A 是动态表的上限，不是所有温度、电量、适配器下都可写的常量。

因此，仅将 `qcom_smbx` 的 FCC/ICL 提高只会让 SMB5 内部路径过流/过温，既拿不到
charge pump 的高效率，也可能超过电池/连接器安全限制。安全快充应先把输入路径、
charge pump、反馈遥测、温控降档和异常关断做成完整的闭环，再逐级验证功率。

## 4. 建议的开工路径（等用户指令后实施）

### Phase 0：只读基线与硬件身份（先于代码）

- 记录真实电池状态（SOC/电压/温度/健康/循环），读 BQ27Z561 寄存器与 BQ2597x
  chip ID（只读 I2C；不在这一步改充电配置）。
- 核对 I2C11/I2C15 是否实际有 0x66 应答，以及 master 的 GPIO 中断是否触发；
  核对 `bq2597x-master`/`slave` 与 `ln8000` 哪个实际 populated。
- 把原厂 `bq25970_reg.h`/`bq2597x_charger_munch.c`、`qpnp-smb5-munch.c`、
  `smb5-lib-munch.c` 的寄存器字段、阈值、状态机和 vote 依赖做对照表。
- 准备原装匹配充电器/线材；确认电量窗口、环境温度、USB 电压电流表（和红外测温
  工具如有）。记录当前无快充基线：USB 5V、SMB5 FCC 2.2A 上限、实际电流。
- 回退：任何实验异常立即恢复 #101 的 boot/vendor_boot（原厂充电 IC 的硬件保护
  不应被改动），不在未验证时写 OVP/OCP 最大值。

### Phase 1：SMB5 基本通路/电量计一致性（不启用 pump）

- 让 `qcom_smbx` 正确报告 charger type/ICL/FCC/电池状态；修正 BQ27xxx 与
  munch battery profile 的 SOC/容量/电流方向等语义差异。
- 使用原厂 DTS 的 SMB5 输入限流与保守 FCC，在 5V 普通 USB 适配器上验证
  拔插、限流、热降、充满终止、suspend/resume；坚持不超当前 2.2A 基线。
- 确认 battery/charger 的 thermal zone 与 ADC 通道对应，建立软件只读遥测日志。

### Phase 2：BQ2597x 识别与保守接入

- 为 BQ2597x 增加/移植主线驱动（或经逐寄存器验证后复用可兼容部分）；只探针、
  读 ID/ADC、初始化硬件保护；不改变原厂 SMB5 安全限额。
- 先验证 master/slave 的 I2C、IRQ、寄存器读写；核对原厂 DTS 的 OVP/OCP/Therm/
  WDT 初始化值与 datasheet。
- 只有在 pump 驱动能保证 fault 立即关断、WDT/看门狗可控、ADC 可信后，才做低功率
  的 pump 使能测试。

### Phase 3：PD/PPS 与温控闭环

- 复核当前 mainline TCPM 固定 5/9/12V@1.5A Sink capability 与 `qcom_pmic_typec`；
  原厂 `pd_policy_manager_munch.c`/`policy_engine_munch.c` 是行为参考，不是直接
  可移植的简单库。需要决定：用 mainline TCPM 的 PPS/固定 PDO 能力，还是增加一个
  受控的 charger policy 层；不得在无 adapter 协商的情况下强拉高 VBUS。
- 把原厂温控表/系统温度档位转成可审计的降档策略；先小步验证 5V/9V 低功率，
  再验证 PPS；同时监控 VBUS/IBUS/VBAT/IBAT/TBAT/TDIE/连接器温度。
- 原厂 `mi,support-ffc`、step-charging、PPS thermal levels 是参考行为；默认先
  不启用 12.4A/FFC 最高档，待硬件遥测稳定再逐级放开到保守上限。

### Phase 4：高功率验收

- 目标不是“把常量改大”，而是：在适配器、电池温度、电量、屏亮/使用状态和
  热降档条件下稳定限流；拔线/过温/过流/通信丢失都能安全降功率或截止。
- 验收需记录至少：输入/输出功率、FCC/ICL 实际值、电池温度/电压/SOC 曲线、
  BQ2597x 温度与故障位、无 WDT reset、无 dmesg 错误/警告、suspend/resume 后
  充电仍正常。67W 峰值只作为最终目标，若硬件/热条件不满足则安全停留在较低档。

## 5. 需要避免的错误

- 不要把原厂 `qcom,fcc-max-ua=12.4A` 直接当成安全常量写进新 driver。
- 不要因为 DTBO 里有 LN8000/SMB1390 节点就假设它们 populated 或去使能它们；
  本机原厂 defconfig 只编了 BQ2597x MUNCH。
- 不要只靠一个 `constant_charge_current_max` sysfs 写入就宣称快充；它无法覆盖
  pump、适配器协议、温度和硬件保护。
- 不要在没有拆机/遥测证据前把任意 Xiaomi 其它机型的充电阈值套到 munch。
- 不要把本轮只读调研写成已经实现；当前实际功率仍只是保守 SMB5 2.2A 上限的
  USB 充电。
