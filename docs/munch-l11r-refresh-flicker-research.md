# Redmi K40S munch L11R 逐帧亮度交替调查与120Hz临时方案

日期：2026-12-21。范围：显示；音频实验当时暂缓。

## 结论先行

- 原厂 L11R 支持 60/90/120Hz 三套 timing 与各自初始化序列。
- 当前 **120Hz 原厂 timing 已实机解决“每次画面更新后亮度交替/约2秒轻闪”**：用户确认 GNOME 和文字滚动都稳定不闪。
- 120Hz 只是已验证的临时方案，不是根因修复；未来仍要支持并验证 60/90Hz。
- **开机早期上半屏短暂蓝块仍在**；首帧前抑制背光200ms的实验未解决。
- 120Hz成功镜像：`artifacts/enhancement-round/slot-a-l11r120/`，内核 `#33`，boot SHA `515638c3f466752aef07f8abb4c89651e9ec9eb4ff17a05cba1506030b3e10a5`。当时initramfs为原始1MB，不含音频调试。
- 更早的干净60Hz基线：`slot-a-nologo-final/`，内核 `#19`，启动约7.26s。
- 不建议直接采用早期失败实验：#29/#30 dimming、continuous-clock、DSC15/16，均已回滚，详见下。

## 现象与可重复性

最终稳定用户描述（60Hz时）：

> 不管文字 Console 还是 GNOME，只要画面动一下，明暗就交替一次；画面不动亮度不变。

还确认：

- 完全相同的中灰帧通过 `/dev/fb0` 每秒重复写入（GDM暂停）仍一亮一暗；
- GNOME点空白处每次提交只增加一次 `msm_atomic_commit_tail`；
- GNOME 默认 300s 闲置变暗会另产生“暗→亮”现象，已用 idle-delay/idle-dim 设置与日志区分，不能当硬件故障；`actual_brightness` 不变。

因此根因判断为**每次新帧commit的奇偶状态**，不是内容自适应，不是软件调光。

## 已取得的证据（60Hz基线）

### 背光软件未改值

持续触摸滑动期间 ftrace：

```text
msm_atomic_commit_tail = 162
l11r_backlight_update = 0
brightness = 536, actual_brightness = 536, bl_power = 0
```

单次点击触发一次 commit 时同样未调用 `l11r_backlight_update`。

### 最大亮度仍发

通过 sysfs 把 brightness 536 → 2047、actual 2047：

- 用户确认**最大亮度下仍然闪**；
- 恢复536。
- 排除低亮度 PWM/DC dimming 方向。

### 硬件 TE 正常

程序化触发 GNOME 顶栏重绘时 ftrace：

```text
dpu_encoder_phys_cmd_te_rd_ptr_irq = 60
msm_atomic_commit_tail = 12
```

空闲时TE回调0，更新时约60Hz。说明 command-mode tearcheck 有收到硬件TE，不是TE缺失。

### DPU 两次commit软件状态一致

开启 `dpu` / `drm_msm_atomic` tracepoints，连续两次 gsettings 更新：

```text
dpu_perf_crtc_update: bw_ctl=1117255680, clk_rate=244399680（两次相同）
dpu_enc_trigger_flush: pp=0, ctl_idx=1, pending_flush_ret=0x4208c0
dpu_hw_ctl_trigger_start: pending_mask=0x4208c0, CTL_FLUSH=0x4208c0
dpu_enc_phys_cmd_pp_tx_done: pp=0
```

排除软件层 CTL/ping-pong 索引/带宽时钟交替。7.3.10 git历史已包含上游 `drm/msm/dpu: don't select single flush for active CTL blocks` 修复；current `needs_single_flush=false`。

### DSC/时序参数核对

原厂L11R 60Hz：1112 ht, 3592 vt；主线一致。
DSC：1.1, slice540×8, slices2, 8bpc/8bpp, block prediction enabled；主线driver字段一致。
big-endian brightness helper实际发 `brightness>>8, brightness&0xff`，536=0x0218，正确。

### 实际DSI时钟差异

60Hz主线：

```text
dsi0_pll_bit_clk       506,902,515 Hz
dsi0_phy_pll_out_byteclk 63,362,814 Hz
disp_cc_mdss_pclk0_clk    84,483,753 Hz
```

原厂L11R节点：

```text
qcom,mdss-dsi-panel-clockrate = 0x4190ab00 = 1,100,000,000
```

原厂60/90/120三个timing都声明1.1GHz bit clock；主线依模式与DSC bpp推导，60Hz仅约507MHz。

120Hz主线运行值：

```text
dsi0_pll_bit_clk       681,891,650 Hz
byte clk                  85,236,456 Hz
pixel clk                113,648,609 Hz
```

到达此值后逐帧亮度交替消失。

## 120Hz成功实验

修改：`panel-xiaomi-munch-l11r.c` 的 `ctx->refresh_rate` 默认60→120。使用仓库已有的原厂 `munch-l11r-120.h` on/off序列与原厂120Hz mode，不改电压/8bpp DSC。

实机结果：

- GDM/GNOME Wayland、FD650加速正常；
- 用户确认文字与GNOME逐帧明暗交替消失；
- 120Hz显示正常，无DSC错误/underrun；
- **开机早期上半屏蓝块仍在**。

当前canonical源码在120Hz实验后又叠加了200ms首帧背光hold实验；该hold对蓝块无效，不是必要修复。选用稳定版应优先 `slot-a-l11r120`（#33）；若要保留#36，应知它仅是#33+无效hold。最终整理/提交前应把hold移除并保留120Hz。

## 60/90Hz后续支持路线

1. 从本机原厂 `stock-dtbo-b/overlay-16.dts` L11R节点复制原来的90Hz timing（第二套，framerate 0x5a）并生成 `munch-l11r-90.h` on/off序列；不要自己算新init。
2. 主线driver目前只接受60/120；需新增90Hz mode table与对应 `l11r_on_90/l11r_off_90` 选择。
3. 90Hz原厂vtotal约2996，mode clock约299.7MHz，DSC8bpp下DSI bit clock预计约634MHz（高于60Hz507，低于120Hz682）。应验证是否足以避免亮度交替。
4. 60Hz要真正支持，需查清其低DSI速率与面板内部帧亮度状态不兼容的根因，比如把DSI link提升到原厂1.1GHz而保持60fps——主线当前以DSC bpp推导时钟，直接bpp提高已导致花屏，不能简单照做。
5. 验证矩阵：60/90/120下分别测Console同灰commit、Console滚动、GNOME连续触摸/窗口动画、静态10分钟、亮/暗背光变化与开机蓝块。每套保留回滚镜像。

## 失败的显示实验（不要重复）

1. **移除 MIPI_DSI_CLOCK_NON_CONTINUOUS（continuous clock）**：系统SSH仍在但屏幕黑/合成器卡，已回滚。结论：不能直接改连续时钟。
2. **L11R dimming-on `53 28`**：
   - 下游Xiaomi源码确实显示panel-on上背光后延时120ms发 `mi,mdss-dsi-dimmingon-command=39... 53 28`；当前主线只发53 20。
   - #29在prepare中提前发53 28导致黑屏，已回滚。
   - #30改为首次非零背光写入后延时120ms发53 28；屏幕可显示，但启动呼吸仍在、Console滚屏仍逐帧变，最大亮度仍闪。已撤回源码并回滚。
   - 结论：dimming不是本问题根因。
3. **高DSC bpp**：16bpp无DSC1.1 RC参数并花屏；15bpp虽合法、bit clock约914MHz，但面板解码花屏。已回滚，#19恢复8bpp。不要以人为提高bpp方式改链路率。
4. **fbdev memset(0)**：仅使残留蓝块从下半/上半移动，未消除早期蓝块；不是修复。
5. **首帧前backlight hold 200ms**（#36）：120Hz仍正常不闪，但用户确认开机早期蓝块仍在。未解决问题，仅实验。

## 当前未解：开机早期上半屏蓝块

- 屏上电到首个有效帧之间的早期残留；去掉Linux logo后明显。
- 与GNOME逐帧闪是独立问题；120Hz解决后者，不解决前者。
- 下一步方向：DSI早期PLL lock/clk WARN与provider reparent时序、首个有效DPU帧提交前GRM内容、面板上电序列中display-on/backlight相对时序。不要再靠fbdev memset或延迟200ms。

## 证据文件

- `artifacts/enhancement-round/gnome-interaction-trace-result.txt`
- `te-rdptr-programmatic-trace.txt`
- `dpu-full-trace-two-commits.txt`
- `l11r120-runtime.txt`、`dsc16-runtime.txt`、`dsc15-runtime.txt`
- `dsc16-rollback19.txt`、`dsc15-rollback19.txt`
- `l11r120-hold-runtime.txt`
- `l11r-dimming-deferred-runtime.txt`、`l11r-dimming-deferred-rollback27.txt`
- `dsi-contclk-runtime.txt`、`dsi-contclk-rollback-proof.txt`
- `clean19-boot-speed.txt`
- 下游源码参考：`artifacts/enhancement-round/dsi_panel_mi_downstream.c`、`dsi_mi_feature_downstream.c`（仅数据，不是本主线驱动）

## 更新（Round53-54）：clock orphan根因修复与剩余小蓝条

### 1. 正规根因一：未prepare的orphan reparent不应硬件开关parent

`MUNCH-ORPHAN`日志确认：

```text
MUNCH-ORPHAN reparent disp_cc_mdss_pclk0_clk_src -> dsi0_phy_pll_out_dsiclk prepare=0 enable=0 flags=1004
MUNCH-ORPHAN reparent disp_cc_mdss_byte0_clk_src -> dsi0_phy_pll_out_byteclk prepare=0 enable=0 flags=4
```

`flags=0x1004`含`CLK_OPS_PARENT_ENABLE`。即使prepare/enable=0，clk core reparent helpers仍临时enable新parent DSI PLL再disable，触发：

```text
DSI PLL(0) lock failed, status=0x00000000
dsi0_phy_pll_out_dsiclk already disabled
dsi0_phy_pll_out_dsiclk already unprepared
```

修复在`drivers/clk/clk.c:clk_core_reparent_orphans_nolock()`：仅对`prepare_count==0`的orphan，在reparent期间临时清除`CLK_OPS_PARENT_ENABLE`，只迁移拓扑，完成后恢复flags。这是正确的clock状态管理，不关背光。

实机#39：#39的120Hz+clock修复后日志中`DSI PLL lock failed=0`、`WARNING:=0`；用户确认原先**上半屏大半蓝块消失**，但剩下一闪而过的小蓝块；120Hz逐帧闪仍被修复。

### 2. 正规根因二：fbdev不再复用stolen旧显存

munch无continuous-splash/bootloader framebuffer交接，原`MSM_BO_STOLEN`优先会复用旧bootloader像素。`msm_fbdev_driver_fbdev_probe()`改为仅用新分配`MSM_BO_SCANOUT|MSM_BO_WC` GEM并保留memset零化。

实机#40（120Hz+clock修复+fresh GEM）：用户确认大蓝屏消失，剩余小蓝块缩成“一闪而过的蓝条”。该小蓝条仍存在，不得称完全解决。

当前最佳候选：#40 `slot-a-freshfb-orphanfix/`，boot SHA `e3c6f588900e3068387311e569432d56665090e2083b749999277b91e0a008c1`。时钟诊断`MUNCH-ORPHAN`仍为临时日志，最终提交前移除或保留只读合理日志。

### 3. 后续失败实验（已全部回滚#40）

- **首次prepare后display off28，再延时200ms display on29**：导致上半屏大蓝块回归（#41），失败撤销。不能用提前display-off等待首帧。
- **fbdev probe提前调用`drm_fb_helper_damage_area`整屏flush**（#42）：同样导致上半屏大蓝块回归，失败撤销。DRM客户端尚未ready时不能强制commit。
- 两者均未作为默认保留。当前canonical源码已移除display_on_work和full damage调用，保留clock fix/freshGEM/120Hz。

### 4. 剩余小蓝条下一步

- 残留为GRM首次有效帧前的一条短蓝色块，已从大半屏缩小至短条。
- 禁止用关背光/遮盖当作根因修复；用户明确要求正规初始化顺序解决。
- 可能方向：在DRM/fbdev完全ready后由正规消费者首次damage刷新整个清屏区域；或确认面板命令模式GRAM清除/display-on在stock bootloader handoff下的正确顺序；应先抓DPU首个commit覆盖坐标及显示timeline。
