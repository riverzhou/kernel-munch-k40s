# 开机蓝块/蓝条根因与修复（2026-12-22）

## 结论

**根因不是 bootloader 加载 logo 失败，也不是面板初始化序列或 GRAM 残留。** 根因是主线显示时钟控制器 `dispcc-sm8250` 的 probe 发生得太早：它在面板驱动 probe 之前就重新配置了显示 PLL/时钟门控，而此时 bootloader 留下的 L11R 面板仍在扫描 Redmi Logo。面板驱动此时还没 probe，GPIO12 reset 也未拉低（dispcc 里用 gpiod 提前复位返回 `-517 / -EPROBE_DEFER`，因为 TLMM GPIO 控制器尚未 probe）。结果 Redmi Logo 的上半屏被破坏成蓝/紫条纹，随后面板驱动 probe 把面板复位成黑屏，再显示内核文字——用户看到的正是“开机第一行文字前一闪而过的蓝块/蓝条”。

修复：在 `drivers/clk/qcom/dispcc-sm8250.c` 的 `disp_cc_sm8250_probe()` 最前面、任何 PLL/时钟寄存器写入之前，通过 SM8250 TLMM north tile 的 GPIO12 输出寄存器把面板 reset 物理拉低（active-low）。偏移按本机 `pinctrl-sm8250.c` 核对：north tile 为 DT `reg` index 2，`io_reg = 0x1000 * 12 + 0x4 = 0xc004`，输出位为 bit 1。实机日志 `MUNCH-EARLY-RESET TLMM gpio12 io 00000003 -> 00000000 before dispcc PLL writes`。只清 GPIO12 输出位，不改 pinmux、电压、时钟频率或其它硬件参数。之后面板驱动正常 probe/prepare，蓝块彻底消失。

## 定位证据（冻结法）

- `#74`：在 `start_kernel()` 第一行死循环，完全不初始化 console/DRM/DSI。屏幕保持**正常的 Redmi Logo**，没有蓝块 → 排除 bootloader/logo 加载失败。
- `#76`：冻结在 `dsi_phy_driver_probe()` 入口（任何 DSI PHY/面板硬件操作之前）。用户拍照 `artifacts/enhancement-round/photo-freeze-phy-entry.jpg`：**上半屏是蓝/紫条纹花屏，下半屏仍是正常的 Redmi Logo**。此时 `mdss_probe()` 已运行（它先调用 `msm_mdss_reset()`，再枚举 DSI PHY 子设备）。
- `#78`：冻结在 `msm_drm_register()`（所有 MSM DRM 平台驱动 probe 之前）入口：蓝屏已先闪过，随后黑屏 → 蓝屏发生在任何 MSM DRM 平台驱动 probe 之前。
- `#79`：在 `disp_cc_sm8250_probe()` 开头尝试用 gpiod 提前 reset，日志返回 `-517 (EPROBE_DEFER)`；随后仍出现蓝块。证明 dispcc probe 早于 TLMM GPIO 控制器可用，无法用 gpiod 在此时复位。
- `#80`：改为直接写 TLMM GPIO12 输出寄存器，日志 `0x00000003 -> 0x00000000`；用户确认“蓝块完全消失，开机干净”。之后在 `#81` 清理版及最终版上多次启动复核仍干净。
- `#77`（在 `mdss_probe` 开头用 gpiod 提前 reset）无效；说明仅早于 MDSS reset 还不够，必须早于 dispcc 的 PLL/时钟改写。
- bootloader logo 加载失败假设已核对：`splash` 是共享非 A/B 分区（无 `splash_b`），当前 32 MiB 全零；官方最新/旧版 fastboot ROM 的 `rawprogram0.xml` 里 `splash` 项 `filename=""`，线刷包本身不提供 splash.img。冻结在 `start_kernel` 第一行时正常显示 Redmi Logo，故问题不在 splash/logo 加载。

## 保留的 BUG 修复（清理后相对 HEAD 的显示源码改动只剩 4 个文件）

1. `drivers/clk/qcom/dispcc-sm8250.c`：dispcc probe 最前面通过 TLMM GPIO12 提前拉低面板 reset（本次根因修复）。
2. `drivers/clk/clk.c`：`clk_core_reparent_orphans_nolock()` 对 `prepare_count==0` 的 orphan 在 reparent 期间临时清 `CLK_OPS_PARENT_ENABLE`，避免未配置的 DSI PLL 被临时 enable/disable，消除 `DSI PLL lock failed` 及 clock 不平衡告警。
3. `drivers/gpu/drm/msm/msm_fbdev.c`：fbdev 不再优先复用 `MSM_BO_STOLEN` 旧显存，改为新分配 `MSM_BO_SCANOUT | MSM_BO_WC` GEM，并 `memset` 清零，避免 bootloader/旧显存像素回放。
4. `drivers/gpu/drm/panel/panel-xiaomi-munch-l11r.c`：默认使用原厂 120Hz timing（解决逐帧亮度交替），并在 on 序列后按原厂 `mdss_dsi_panel_on()` 补发 MIPI PPS（type 0x0a，LP 模式，10ms wait）。

另外，早先已经提交的 `drivers/video/fbdev/core/fbcon.c` 默认关闭光标闪烁（修复 1Hz 整屏闪）保持不动；`vddio=1880mV` 等既有 DTS 修复保持不动。

## 已移除的测试/调试代码

清理时逐文件对照 HEAD，以下仅属于实验/调试的内容已全部移除，相关文件已恢复到基线：

- DPU/DSI/fbdev 调试日志：`MUNCH-COMMIT`、`MUNCH-DPU-TRIG`、`MUNCH-DPU-PPDONE`、`MUNCH-FB-DIRTY`、`MUNCH-DPU-DSC`、`MUNCH-DSI-TX`、`MUNCH-PPS` 等。
- 亮度 hold/PPDONE hook：`munch_display_first_frame_tx_done()`、`munch_full_frame_inflight`、`munch_full_damage_pending`/`msm_fbdev_consume_full_damage()`、`first_frame_work`/`first_frame_tx_count`。
- 冻结/纯色帧取证：`munch_freeze_display_commits`、`munch_fbdev_fill_solid()`、DPU trigger_start 跳过逻辑、solid black/green 帧、`display_off_until_frame`、0x28/0x29 延后实验、LP/HS 亮度 0 实验、`start_kernel`/`msm_drm_register`/`dsi_phy_driver_probe` 的死循环冻结点。
- `msm_mdss.c`、`msm_atomic.c`、`dpu_encoder.c`、`dpu_encoder_phys_cmd.c`、`dpu_hw_dsc.c`、`dsi_host.c`、`dsi_phy.c`、`msm_drv.c`、`init/main.c` 已全部恢复到 HEAD。
- initramfs 的 `K40S_STEP` 调试标记已移除；仅保留功能性的 USB 启动阻塞修复（见下）。

清理后的 `git diff --stat`（仅显示相关文件）：

```
 drivers/clk/clk.c                               | 14 ++++++
 drivers/clk/qcom/dispcc-sm8250.c                | 38 +++++++++++++++++
 drivers/gpu/drm/msm/msm_fbdev.c                 | 28 ++++++++----
 drivers/gpu/drm/panel/panel-xiaomi-munch-l11r.c | 57 +++++++++++++++++++++----
```

## 附带修复：拔 USB 裸启动卡死

用户反馈清理后蓝块消失，但拔掉 USB 裸启动特别慢/卡住。实测：

- 插 USB：`systemd-analyze` kernel 2.480s + userspace 4.938s = 7.418s。
- 拔 USB 裸启动：kernel **86.5s** + userspace 5.1s；initramfs 阶段标记显示 `K40S_STEP 6_telnetd_started` 在 1.288s，而 `K40S_STEP 7_debug_shell_started` 到 171.108s 插回 USB 才出现。
- 根因：`kernel/initramfs/k40s-disk-init` 在启动调试 shell 时执行 `echo ... > /dev/ttyGS0` / `setsid ... </dev/ttyGS0`；**没有 USB 主机连接时打开 `/dev/ttyGS0` 会阻塞**，导致主 init 脚本卡在 mount userdata / switch_root 之前。不是循环次数，也不是显示修复造成。
- 修复：把 ACM 调试 shell 的打开/写入全部放进后台子 shell，不再阻塞主流程；删除 ttyGS0 等待循环；`udhcpd` 改为后台运行；UDC/网卡等待从 20s 缩短为 5s。`K40S_STEP` 仅用于验证，最终已移除。
- 验证：修复后裸启动 kernel 1.418s + userspace 5.130s = 6.548s；插 USB kernel 1.371s + userspace 4.918s = 6.290s；最终清理版插 USB 1.386s + 4.828s = 6.214s。用户确认“启动正常了”；仅剩进入 GNOME 前正常 userspace/GDM 启动耗时（graphical.target 约 3.5–3.7s），不再有 86s 卡死。

## 最终产物

目录：`artifacts/enhancement-round/slot-a-final/`

- `boot_a_linux-7.3.10-munch.img` SHA-256：`101d0e5e068b835be475f2863667ad4c86993e3e5a247625f57f390a8e2cd0ef`
- `vendor_boot_a_linux-7.3.10-munch.img` SHA-256：`9f5a543d08bbe0600cdc3350ab8bc874e6ee864724c04f56b0517916a986f25f`
- 内核 Image：`artifacts/enhancement-round/build-clean-final/Image` SHA-256：`fae62063df5300e66a19ab3939641c1f0a996275c41091030aa2eeeb3ae5579a`（`#81 SMP PREEMPT Tue Dec 22 00:39:45 CST 2026`）
- 最终 initramfs：`artifacts/rootfs/k40s-ubuntu-26.04.1-disk-initramfs-final.cpio.gz` SHA-256：`307f4a08984eb3b11d0bf827dc4d06ac0afdb87e61fec249c1d393ebe6c2250a`
- 内核源码提交：`e7d8a5e4f75e drm/msm: fix L11R boot logo corruption and display bring-up`（仅包含上述 4 个源码文件；测试/调试文件均已恢复并排除在提交外）。

最终启动证据：`artifacts/enhancement-round/final-runtime.txt`（systemd running、GDM active、DSI connected、brightness 536、启动 6.214s；无调试标记）；裸启动修复证据：`bootfix-v2-plugged.txt`、`bootfix-v2-unplugged.txt`、`unplugged-boot-timing.txt`、`photo-unplugged-boot.jpg`。

回滚：`artifacts/enhancement-round/slot-a-freshfb-orphanfix/`（#40，修显示蓝块前的稳定显示基线）；原 initramfs 备份 `artifacts/rootfs/k40s-ubuntu-26.04.1-disk-initramfs.cpio.gz`；原始 init 脚本备份 `kernel/initramfs/k40s-disk-init.bak-before-bootfix`。
