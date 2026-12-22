# munch L11R 显示硬件参数审计（2026-12-21）

用户要求：硬件相关电压/电流/时钟/时序/GPIO必须和**本机小米原厂内核/DTB/配置**核对，禁止猜测或靠试错拉高，避免损坏硬件。

## 权威源（只读提取）

- 原厂`dtbo_b`从手机提取，32MiB，SHA256见`artifacts/firmware-local/stock-slot-b-SHA256SUMS.txt`。解出27个DTBO FDT entry到`artifacts/enhancement-round/stock-dtbo-b/`。
- **entry 16才是本机munch**：`model = "Qualcomm Technologies, Inc. xiaomi munch"`、`qcom,board-id=<0x32 0>`(50)。WoA参考文档说的entry21在本机提取结果是`xiaomi thyme`board-id45，**不能用于munch**；以后只引用entry16/实际原厂base。
- entry16 FDT原始SHA256 `ec57a0a8eea46eafb52d2f00a8e5fe6735f2beaeb2bbe4b763fa52cb6fe0e4d8`；WoA命令头标注的DT SHA不同，不能据此称同文件；但命令字节经逐条独立比对确一致（见下）。
- 原厂`vendor_boot_b`备份解包得到base DTB1,613,352B，dtc到`artifacts/enhancement-round/stock-vendorboot-b/munch-vendor-base.dts`；它含PMIC实际初始电压/范围/外部供电路径，作为上级约束证据（原始model为kona v2.1 SoC base，需叠加entry16）。

## 实际发现：vddio欠压，已只改到原厂目标值

原厂entry16 L11R节点`qcom,panel-supply-entries` phandle0x24 -> `dsi_panel_k11a_pwr_supply_vci`：
- `vddio`: min=max=0x1cafc0=**1,880,000µV**；enable-load0xf230=62,000µA，disable-load0x50=80µA，各sleep0。
- `vci`: min=max=0x2dc6c0=**3,000,000µV**；enable-load0x186a0=100,000µA，disable-load0x64=100µA，各sleep0。
- 原厂base dtbo引用：vddio->`pm8150_l14`(L14A)，vci->`pm8150a_l11`(L11C)。S5A base范围1824000–2040000µV、init1824000；L14范围1800000–1880000、init1800000。**不能为了vddio擅改共享S5A上限/其它电源，保持原厂/firmware状态；未证实前不写。**

第一次硬件启动后通过只读`/sys/kernel/debug/regulator/regulator_summary`发现：
- `vreg_l14a_1p88`实际 **1800mV**，范围1800–1880；RPMH日志`Bringing 1800000uV into 1880000-1880000uV`只在改后出现。原因是继承BareDroid的DTS范围起点1800mV，驱动只enable、不set target，硬件留在1800mV。
- `vci=3000mV (3000–3000)`、`DSI vdda=1200mV`、`PHY vdds=880mV` 实测均等于目标。
- 用户实测此时已有屏幕显示但**亮度闪烁**；vddio spec1880却只给1800，是具体且可验证的欠压异常，高度疑似闪烁根因。

修复：canonical `arch/arm64/boot/dts/qcom/sm8250-xiaomi-munch.dts`只把`vreg_l14a_1p88` min从1800000改1880000（max原本1880000），加原厂overlay16依据注释；未改其他电压/上限/GPIO。只重建DTB，重打包`slot-a-vddio-fix/vendor_boot...img`，只写slot a vendor_boot（boot_a相同未重写），启动后实测：
```
vreg_l14a_1p88  1 1 0 normal 1880mV ... 1880mV 1880mV
 ae94000.dsi.0-vddio 1
vreg_l11c_3p0 3000mV; vreg_l9a_1p2 1200mV; vreg_l5a_0p88 880mV
dmesg: vreg_l14a_1p88: Bringing 1800000uV into 1880000-1880000uV
```
证据`artifacts/enhancement-round/vddio-fix-runtime-check.txt`。**是否彻底消除闪烁需用户目视确认；未确认前不称已解决。**

### 后续实测：1880mV后仍闪，根因另在每次fbcon帧提交

- 用户确认修正后“屏幕亮度还是闪烁”，补充“大约1秒闪一次”“整块屏幕均匀明暗闪一下”。
- 只读抓两块`/dev/fb0`（10,444,800 bytes，stride4352、RGBA，实际RGB为首三字节）转PNG `artifacts/enhancement-round/fb1.png/fb2.png`：控制台文字实际正确显示（Ubuntu26.04.1、系统启动日志、munch-ubuntu login、sshd日志）。两帧差异只在底部新SSH日志行，没有内容整屏跳变/颜色乱码。**屏幕文字目标已满足。**
- `/sys/kernel/debug/regulator/regulator_summary`更正后仍是`vddio=1880mV(1880–1880)`、`vci=3000mV`、`dsi vdda=1200mV`、`vdds=880mV`；亮度`brightness/actual_brightness=536`持续稳定。ftrace过滤`l11r_backlight_update`连续3秒**0次调用**，因此非Linux重复写背光。
- DPU debugfs `core_irq`空闲时`ctl_start/pp_tx_done`每4秒增20次、TE read ptr增108次、`underrun=0`；DSI IRQ同频。不是显示欠压/underrun报错。
- **因果诊断（纯软件）**：把`/sys/class/graphics/fbcon/cursor_blink`从1写0临时关光标闪烁；之后连续4秒`ctl_start/pp_tx_done`计数完全冻结1453不动、TE计数也冻结，背光未变。**用户目视确认：闪动消失了。** 证据`cursor-blink-off-test.txt`。因此触发源是**fbcon光标约每200ms重绘触发一次command-mode DPU提交，每一帧提交令整个OLED亮度跳一下**；不是PWM背光单独脉动，也不是电压仍在欠压。
- 当前安全基线：不改任何显示电压/电流/亮度来掩盖；以纯软件设置关闭fbcon光标闪烁。已写`/etc/tmpfiles.d/k40s-fbcon.conf`：`w /sys/class/graphics/fbcon/cursor_blink - - - - 0`，`systemd-tmpfiles --create`成功，当前`cursor_blink=0`、亮度稳定536，重复采样DPU计数静止。开机由systemd-tmpfiles-setup自动应用；会再重启回归确认。文字/登录提示仍显示，光标静态可见。
- **早启仍闪的后续修复**：用户确认#4开机最初几秒仍闪、之后稳定，说明用户态tmpfiles生效太晚。已在canonical `drivers/video/fbdev/core/fbcon.c`把`fbcon_cursor_blink`默认值从true改为false（纯软件，见`artifacts/enhancement-round/patches/munch-fbcon-default-no-blink.patch`），使fbcon首次注册就不排队blink worker；tmpfiles保留作为用户态配置。构建`#5`：`Linux ... #5 SMP PREEMPT Mon Dec 21 14:37:35 CST 2026`，Image SHA `6f8643793b3966d0c49c72b68317e49f5b0b905ac3109e131f7f1782b06a9104`，镜像`artifacts/enhancement-round/slot-a-early-noblink/`（boot `a8bb1ef66d8f7c1a180100afe96a118b6fa54a530c273e1bf698fa238c8629c3`, vendor_boot `57adff5b...`）。runtime `CURSOR=0`无需用户态即成立，空闲3秒DPU ctl_start/te_rd_ptr计数冻结128/230，VDDIO1880、DSI connected/enabled。**用户目视确认从最早启动文字到systemd/登录全程不再闪烁、稳定。**
- 剩余根因：为什么一次command-mode DPU帧提交会让整屏亮度跳变（cmd-mode帧提交/TE/DSC时序或encoder power-state），目前通过禁止周期性光标提交得到视觉稳定，是软件规避，不声称底层提交异常已根治。将来若恢复光标闪烁，应查DPU cmd-mode commit与面板亮度保持，而非动供电。
- 主line RPMH驱动尚无set_load回调；原厂load是下游regulator mode/aggregation vote，不直接代表强制恒流限值。不能把load伪写为voltage/hardware寄存器；当前保持，不超原厂enable/disable sleep。若将来做电源细化再对照官方driver。

## 初始化命令/模式核对（本机entry16，不是alioth/thyme）

- 已用脚本将overlay16 L11R节点timing@0(60Hz)/timing@2(120Hz)的`qcom,mdss-dsi-on-command`按Qualcomm 7字节命令头拆成55条。移植头`munch-l11r-init.h`/`munch-l11r-120.h`每条type、channel、ack、delay、len、payload逐项完全一致；`l11r_off`3条也与stock off完全一致。各timing stock raw on byte669，归一化payload header总量559。
- stock on结尾`... 53 20, 51 00 00, 29 00, 60 00/10`；driver在prepare发on序列但亮度由backlight class另发`0x51`二字节大端。原厂`mi,mdss-dsi-bl-dcs-big-endian-type`确认大端，mainline `mipi_dsi_dcs_set_display_brightness_large`正是`{brightness>>8, brightness&0xff}`；亮度min1/max0x7ff=2047/init0x218=536与driver props一致，`actual_brightness=536`读回稳定。没有证据支持把亮度临时拉高来“试好”。
- stock reset `<0x00 0x0c 0x01 0x0a>`(0电平12ms→1电平10ms)，复位GPIO12 `ACTIVE_LOW`，driver set1→physicallow12ms→set0→high10ms；reset-powerdown-delay10ms已含高后10ms。GPIO12/66/电源顺序与原厂一致。
- stock DSC：version1.1、slice width540、slice height8、slice contiguous2、bpc8、bpp8、block_pred；driver字段匹配（其余DRM/msm共享配置由mainline填充/编程，kernel同源）。PPS字节在stock on-command0x9e里原样由driver发送。

## 仍待审计（不写硬件）

- **时钟差异**：stock L11R每个timing的`qcom,mdss-dsi-panel-clockrate=0x4190ab00=1,100,000,000`（三个刷新率均同值）；mainline当前60Hz选择以DSC有效pclk算出的VCO `dsi0vco_clk≈1.013805GHz`、bitclk≈506.9MHz、byteclk≈63.36MHz、pclk≈84.48MHz（由mainline dsi_host.c实际计算与clk_summary证实）。stock PHY timing表`[00 24 0a 0a 26 24 0a 0a 06 02 04 00 1e 1a]`带preemphasis/clk-post等DQ，mainline7nmPHY使用自有hardcodedtiming，并未照搬原厂表。虽然显示已工作，尚不能声称时钟/PHY参数“全部到位”，也不在vddio问题确认前调高clock试错。后续需先理解mainline的PLL rate含义/对照原厂参数，再决定是否只读测量或安全测试。
- **USB/Type-C**：刚改的PDO/VBUS来源是WoA在munch实测过的配置，不是本机stock `qcom,typec@1500`原厂PDO直译。stock Android用qcom charger Type-C驱动与mainline TCPM不同。当前PC直连时TCPM显示当前sink/device（花括号为当前）、`usb_vbus` regulator enable count0、UDC configured high-speed，未对外供电。**在进一步对照原厂反向OTG输出限流/温控/GPIO46 gate前，不做host/OTG带载测试，不再改VBUS/PDO电流。** 之前把source max3A改成0.5A是参考WoA且有硬件实测的保守值，属于降低上限；仍需审计后才能说完全符合原厂。
- dmesg剩余PLL lock warnings出现后panel仍probe、显示工作，属启动早期provider reparent告警，尚未修；GPU cooling registration、dummy GPU vdd/vddcx、PCIE dummy、UFS vdd-hba、audio/cpufreq deferred等仍未清理，不得掩盖/静默打印当作修复。

## 写入原则执行

1. 先读原厂DTB/官方源码/运行时只读summary，列证据，不凭别的机型/网络资料猜。
2. 只改明确有原厂依据的最小目标；不抬高上限，不改共享电源/GPIO，不动bootloader/modem/persist等。
3. 每次只变一个硬件变量、保留前镜像和回滚；改后读取实际regulator/时钟/日志核验并让用户目视确认。
4. 出现闪烁/欠压/异常先停新增硬件写入；已证实欠压就恢复到stock目标值，未核实参数保持原厂/firmware状态。
