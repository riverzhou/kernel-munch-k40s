# K40S munch 显示问题交接（新会话用）

> **2026-12-22 更新（优先）**：问题(1)开机蓝块/蓝条已彻底解决。根因是 `dispcc-sm8250` probe 在面板驱动复位前改写显示 PLL/时钟，破坏仍在扫描的 bootloader Redmi Logo 上半屏；已在 `disp_cc_sm8250_probe()` 最前面直接通过 SM8250 TLMM north tile 输出寄存器拉低 GPIO12 reset（active-low）。最终清理版 `artifacts/enhancement-round/slot-a-final/`（#81）用户确认蓝块消失、启动正常；所有冻结/纯色帧/PPDONE/调试日志已移除。附带修复了无 USB 主机时 initramfs 打开 `/dev/ttyGS0` 阻塞导致裸启动卡死（86.5s→约6.5s）。详见 `docs/display-blueblock-rootcause-2026-12-22.md` 与 `docs/enhancement-round-status.md` 第15节。下方为历史交接记录。

日期：2026-12-21。目标：解决 Redmi K40S munch Ubuntu 26.04.1 / Linux 7.3.10 / GNOME Wayland / FD650 的两项显示问题——(1) 开机早期上半屏短暂蓝块/花屏；(2) GNOME 每次触摸/内容更新后约2秒轻微亮度闪。音乐驱动暂缓。工作区 `D:\GitHub\K40S`，源码 `D:\GitHub\linux-7.3.10`，WSL Ubuntu-26.04 构建副本 `/home/river/k40s/linux-7.3.10`。

## 最重要：先看结论

- **问题(2)已解决并可回滚验证**：把 L11R 面板从60Hz改为**原厂120Hz timing/初始化序列**后，用户确认 GNOME 和文字 Console 都不再逐帧明暗交替。当前先用120Hz顶着；以后要支持60/90Hz，研究文档已写路线。
- **问题(1)未彻底解决**：原上半屏大蓝块经两个正规修复后，变成开机第一行文字之前随机的一闪蓝块/蓝条，位置/大小不固定。后来已通过大量事件同步实验排除背光、fbdev、PPS、DSC配置、单帧/双帧warm-up等方向，剩余最可能在首个实际DSC/OLED输出或面板内部状态。
- 手机当前运行**#57 PPDONE N=2 诊断实验版**（功能正常但有残余蓝块），**稳定回滚首选 #40**。源码canonical当前也带#57实验hook和诊断日志，不是干净#40源码，新会话若要重建稳定版需先移除或从已保存#40镜像回滚。

## 目标工具状态

- Goal id: `goal-9842f909-ef39-4e44-80a9-bd3246954634`。
- 最后状态：**blocked**（多次标记/恢复过）。阻塞点不是硬件参数，而是**Writeback取证客户端未完成**。新会话用户要求继续时可 resume/recreate goal；不要把目标标记complete，因为开机蓝块仍在。
- 已持久化任务文档：`docs/munch-l11r-refresh-flicker-research.md`（包含120Hz发现、排除实验、60/90Hz未来路线）。

## 手机/运行状态与回滚

- SSH：`ssh -F "$HOME/.ssh/config" -o BatchMode=yes munch-usb '...'`，Git Bash 下可用；手机 active slot a，Ubuntu根 `/dev/sda34` ext4；运行内存/启动镜像用 fastboot 写 `boot_a` + `vendor_boot_a`。
- 当前运行：内核 `#57`，boot SHA `2c120c109bb9ddf92385f8e04a6f6745209b1611a30b1ca33f27a11f801263fb`，包目录 `artifacts/enhancement-round/slot-a-ppdone-n2/`。这是 #56 PPDONE sync + first_frame_tx_count<2 实验 + 诊断日志；GDM/GNOME正常，WARN0，但蓝块仍在。
- **稳定回滚首选**：`artifacts/enhancement-round/slot-a-freshfb-orphanfix/`，内核 `#40`，boot SHA `e3c6f588900e3068387311e569432d56665090e2083b749999277b91e0a008c1`，vendor SHA `430501f01bf8e6b1b4498e113f404cf0194ea12e655b293e0b6c1da0205b1b9a`。功能正常；有残余蓝块但不是实验hook版。
- 更早干净60Hz快速基线：`slot-a-nologo-final/` #19，boot约7.26s；没有音频实验。**不要回刷带17MB音频initramfs的#27/#30**，启动会慢到23s且与本问题无关。
- 刷机工具：`$LOCALAPPDATA/Android/Sdk/platform-tools/fastboot.exe -s b37c8cfe flash boot_a ...` + `flash vendor_boot_a ...` + `reboot`。刷前用户物理进FASTBOOT（此前每次都通过 ask_user_question 确认）。fastboot后等约32–35s SSH恢复；`systemctl is-system-running`应running，GDM active。

## 已解决：(2) 逐帧亮度交替 → 原厂120Hz

60Hz证据链：
- 交互时 ftrace `msm_atomic_commit_tail=162`、`l11r_backlight_update=0`；brightness/actual_brightness恒536，bl_power0。
- 最大亮度2047仍闪，排除低亮度PWM/DC dimming。
- TE正常：程序化顶栏更新 `dpu_encoder_phys_cmd_te_rd_ptr_irq=60` / commit12；空闲TE=0。
- 相同帧反复写fb0也闪；DPU两次commit的pp=0/ctl_idx=1/flush mask=0x4208c0/clk rate一致，排除软件资源交替。
- 原厂L11R DTS供60/90/120三套timing与on序列；主线原只选60，改成120→用户确认Console/GNOME都稳定不闪。
- 120Hz下DSI bit clock约681,891,650Hz，byte clock85,236,456，pixel113,648,609；60Hz约506,902,515/63,362,814。
- 120Hz镜像：`slot-a-l11r120/` #33 boot `515638c3f466752aef07f8abb4c89651e9ec9eb4ff17a05cba1506030b3e10a5`（当时无clock根因修复，后续#40含120+clock修复）。
- 60/90未来：原厂overlay16 L11R节点有三套timing；90Hz中间套尚未生成on序列。不要盲试高bpp：DSC16无RC表花屏、DSC15虽合法也花屏，均撤回。不要用continuous DSI clock（黑屏）。

## 已解决/保留：clock orphan错误启动

- dmesg `DSI PLL(0) lock failed`、clk WARN。新增只读`MUNCH-ORPHAN`日志发现：
  `disp_cc_mdss_pclk0_clk_src -> disp...` 实际条目 `disp_cc_mdss_pclk0_clk_src -> dsi0_phy_pll_out_dsiclk prepare=0 enable=0 flags=1004`。
- `flags=0x1004`含 `CLK_OPS_PARENT_ENABLE`；clk core的reparent helpers即使prepare_count=0，也临时enable新parent DSI PLL再disable，导致未配置的PLL lock失败。
- 修复：`drivers/clk/clk.c:clk_core_reparent_orphans_nolock()`，仅当`orphan->prepare_count==0`时临时清`CLK_OPS_PARENT_ENABLE`，reparent拓扑后恢复flags。正规状态修复，不关背光。实机#39后 `WARNING=0`、`DSI PLL lock failed=0`；用户确认大半屏蓝块消失，但残余小蓝块仍存在。
- `MUNCH-ORPHAN`日志仍在canonical clk.c（127行左右）；最终清理时移除或保留只读无妨。

## 已解决/缓解：fresh fbdev GEM

- 原 `msm_fbdev_driver_fbdev_probe()` 优先 `MSM_BO_SCANOUT|MSM_BO_WC|MSM_BO_STOLEN` 复用无交接约定的stolen旧显存，容易残留bootloader像素。
- 改为 `MSM_BO_SCANOUT|MSM_BO_WC` 新GEM（shmem zero）并保留 `memset(screen_buffer,0,bo->size)`。`msm_fbdev.c`已有改动、memset。
- #40用户确认大蓝块缩成蓝条；后续实验仍反复出现随机大小/位置的蓝块或蓝条，均在首行文字之前。不能称解决。
- 文件 `drivers/gpu/drm/msm/msm_fbdev.c` canonical 还可能有#54诊断`MUNCH-FB-DIRTY`与#57 full-damage pending hook；当前源码不是纯#40。

## 失败/已撤回的假方向（不要重复）

1. **MIPI_DSI_CLOCK_NON_CONTINUOUS 移除/continuous clock**：黑屏/合成器卡，回滚。canonical原始已恢复 flags=`MIPI_DSI_MODE_LPM|MIPI_DSI_CLOCK_NON_CONTINUOUS`。
2. **dimming-on 53 28**：下游源码确有 `mi,mdss-dsi-dimmingon-command=39..02 53 28`、panel-on dimming delay120ms。但#29在prepare中发→黑屏；#30背光首次后120ms发→可显示但仍闪/启动呼吸。最大亮度也闪，证明不是root。源码已撤。
3. **DSC bpp提高**：16bpp报缺DSC1.1 pre-SCR RC参数+花屏；15bpp无报错但用户确认彻底花屏。#31/#32已回滚#19；canonical恢复`.bits_per_pixel=8<<4`。原厂RC表与主线逐项一致，不要改RC。
4. **固定200ms display/dimming等待、backlight hold200ms(#36)**：无效；#36 backlight hold在clock修复前，后来数据也证明不是简单提前亮屏。已撤。
5. **提前在fbdev probe全屏damage flush #42**：大到上半屏蓝块回归，反弹后回滚。
6. **提前display-off/延时display-on**：多版本均失败并多次大蓝块回归，最终撤。尤其#41先on后off/28、#45仅跳过29、#46 reset后28但sleep-in时无效、#49 sleep-out后28仍蓝条，全部回滚#40或#19。
7. **fbdev首屏前局部damage门控 #44**：蓝条仍一样，撤回。
8. **硬编码PPDONE N=1/N=2首次背光**：#56等真实PPDONE#3后才写536仍蓝；#57等第二个符合条件的全屏PPDONE(#7)才写536仍一样。说明不是提前亮屏、也不是单帧warm-up。相关hook目前仅在#56/#57实验版/当前源码，#40无。
9. **改帧首显示模式/强制全屏black commit**：没有做成功；不要盲改。

## 关键诊断日志/证据（都在 artifacts/enhancement-round/）

- `bounded-display-debug-runtime.txt` #50：L11R cmd序列、fbdev dirty、commit、backlight。关键：
  - `fbdev cleared bo.size=10444800 buffer0=00 bufferlast=00`
  - commit#0开始3.579→ l11r序列/tx/背光#0 value536在commit#0内部→Console switching→fb damage#0 8x16→full damage #1→commit#3 finish...
  - 但后来#51精确同步commit finish仍蓝，#56真实PPDONE后仍蓝。
- `dsi-pps-debug-runtime.txt` #52：`MUNCH-PPS`与`MUNCH-DSI-TX`。实际PPS128字节与**原厂120Hz/60Hz on-command 0x9e payload逐字节零差异**。DSI普通命令路径只看到初始化/PPS/backlight，无压缩帧（图像走DPU硬件）。
  - MUNCH-DSI-TX #0=05 11；#3=39 9e PPS；#51=39 53 20；#52=39 51 0000；#53=05 29；#55/#56=39 510218。
- `dpu-trigger-debug-runtime.txt` #53：`MUNCH-DPU-DSC`/TRIG/PPDONE。两个DSC idx1/2，mode3 initial_lines2 bpc8 bpp8 pred1 slice540x8 chunk540 delay512/526 offsets6144/4336 rc8192——首帧/后续相同。`TRIG#0→PPDONE#0约16µs`，后续数百µs。
- `unified-display-debug-runtime.txt` #54：三组统一时间线。首full damage对应TRIG#3/PPDONE#3；`MUNCH-COMMIT finish#3`在trigger后但早于PPDONE#3，所以commit finish不是物理完成。
- `ppdone-sync-runtime.txt` #56：full damage→TRIG#3→PPDONE#3→`TX#55 51 02 18`，用户确认蓝块仍在。
- `ppdone-n2-runtime.txt` #57：first full frame PPDONE仍保持，第2个符合条件全屏帧到PPDONE#7后才TX#55 brightness536，用户确认蓝块一样。
- `commit-timing-runtime.txt` #47、`fb-dirty-debug-runtime.txt` #43、`orphan-active-display.txt` #38/#39 等。
- 120/clock/old tests也在同目录（`*rollback*.txt`）。详细叙述见 research文档。

## 当前最关键的下一步：DPU Writeback取证

目的：抓到DPU合成后、DSC前的实际帧，判断蓝块是否在DPU前级，还是DSC/面板内部：
- 若writeback帧正常→问题在DSC/DSI/panel接收；
- 若writeback帧首帧就蓝→问题在DPU合成/plane/FB前级。

已确认：
- `/sys/kernel/debug/dri/1/Writeback-1`与`/sys/class/drm/card1-Writeback-1`存在；connector对象ID在debugfs state是`38`，但`drmModeGetResources()`普通资源只返回connector36。`drmSetClientCap(fd, DRM_CLIENT_CAP_WRITEBACK_CONNECTORS=4)`后仍只[36]；可直接按ID38访问。
- 驱动`drivers/gpu/drm/msm/disp/dpu1/dpu_writeback.c`存在，要求目标FB fmode：width=mode.hdisplay(1080), height=vdisplay(2400), modifier=LINEAR, width≤maxlinewidth（GetModes max_mixer_width的）；驱动默认可能会列ARGB/XRGB等format，需读connector支持的format。
- **`modetest`路线已走过**：从ports.ubuntu.com离线装了`libdrm-tests_2.4.134-3~ubuntu0.26.04.1_arm64`到手机（`/usr/bin/modetest`，还装了`libdrm-etnaviv1`、`libdrm-tegra0`依赖；dpkg-tests可能仍unpacked? 依赖安装后audit还有libdrm-tests未configure，可`dpkg --configure libdrm-tests`）。该版本支持`-o <file>` dump writeback。但`-M msm`总选无KMS的GPU card0报`Operation not supported`；`-D`只当PCI busid，不接受设备路径；临时隐藏/交换`/dev/dri/card0/card1`节点也无效，已恢复并重启GDM。**不要再改节点**。
- 自己写了Python ctypes直连路线，无需编译器：
  - `scripts/munch_drm_resources.py`：直接`os.open('/dev/dri/card1')`、CDLL `/usr/lib/aarch64-linux-gnu/libdrm.so.2`、drmModeGetResources成功返回 CRTCS[91,92]、CONNECTORS[36]、ENCODERS[35,37]、FB[]；已scp到手机`/tmp/`，跑法是 `ssh ... munch-usb 'python3 /tmp/munch_drm_resources.py'`。
  - `scripts/munch_connector38_props.py`：尝试ctypes读connector38的props，**发生segfault(exit139)**，原因未最终确认，很可能`drmModeConnector`/`drmModeProperty`结构布局与libdrm2.4.134不匹配；没有成功拿到 `WRITEBACK_FB_ID`、`WRITEBACK_OUT_FENCE_PTR` 属性ID，也没发起任何writeback job。**必须先对照libdrm头文件修ctypes ABI，或交叉编译最小ARM64 C客户端**。
  - 已知libdrm导出符号都可用：drmModeGetResources/GetConnector/GetEncoder/GetCrtc/GetPlaneResources/GetPlane/AddFB2/AtomicAlloc/AtomicAddProperty/AtomicCommit/CreateDumb/MapDumb/FreeResources/drmIoctl等（详见对话log/可用nm验证）。
- 建议下一步：
  1. 获取Ubuntu 24/26对应libdrm-dev头文件（主机WSL apt install libdrm-dev 可查结构，同版本ABI相同）；正确ctypes或直接编译到手机并打补丁让modetest直接打开card1。
  2. 最简单先只读connector38属性ID。若ctypes不稳，别硬撑。
  3. 创建linear 1080x2400 fb/drmModeAddFB2，设置writeback connector的ENCODER_ID/CRTC_ID? 通常writeback connector需链接当前CRTC；看`drmModeGetConnector(38)`返回encoders、encoder的possible_crtcs；`WRITEBACK_FB_ID`设FB id、`WRITEBACK_OUT_FENCE_PTR`设用户指针，atomic commit允许modeset/nonblock。当前GDM持master，需要停GDM或用drmSetMaster/lease；停GDM会断Wayland，可先只跑query，发job时再停。
  4. writeback完成后mmap导出raw/PPM，比首帧/正常帧。
  5. 若正常帧writeback跑通，再写内核首帧自动挂job（fbdev首个全屏damage时attach writeback到同commit；不能只靠用户态启动时机，首帧已过）。

## 构建/源码状态提醒

- 主内核源码 `D:\GitHub\linux-7.3.10` canonical当前含：120Hz默认、clk orphan fix、fresh fbdev GEM、DSI/PPS/DPU/COMMIT诊断日志（#52-#57系列）、PPDONE sync/`munch_full_frame_inflight`、`msm_fbdev_consume_full_damage`、panel `boot_backlight_hold/first_frame_tx_count<2`等#57实验hook。WSL源码已同步当前状态；未来若要做干净#40需撤销所有这些后编，或直接用`slot-a-freshfb-orphanfix`镜像；不要误以为canonical等于#40。
- 构建命令（参考历史）：
  ```
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu-26.04 -- env WORKSPACE=/mnt/d/GitHub/K40S SRC=/home/river/k40s/linux-7.3.10 OUT=/home/river/k40s/out/linux-7.3.10-munch-enhance BASE_CONFIG=/mnt/d/GitHub/K40S/artifacts/build/linux-7.3.10-munch-refcfg/config EXTRA_FRAGMENT=/mnt/d/GitHub/K40S/kernel/configs/k40s-enhancement.fragment ARTIFACT_DIR=/mnt/d/GitHub/K40S/artifacts/enhancement-round/build JOBS=16 bash /mnt/d/GitHub/K40S/scripts/build_munch_kernel.sh
  ```
  打包：
  ```
  ... env BUILD=.../artifacts/enhancement-round/build INITRAMFS=.../artifacts/rootfs/k40s-ubuntu-26.04.1-disk-initramfs.cpio.gz OUTDIR=.../slot-a-NEW bash .../scripts/package_munch_v3_slot_a.sh
  ```
- 还存在的调试内核：#50 `slot-a-bounded-display-debug` #51 `slot-a-first-frame-sync` #52 `slot-a-dsi-pps-debug` #53 `slot-a-dpu-trigger-debug` #54 `slot-a-unified-display-debug` #56 `slot-a-ppdone-sync` #57 `slot-a-ppdone-n2`。全部是诊断/实验，不是最终版；#40是建议稳定版。
- 近几十轮很多自动重试反复只是在blocked/输出状态，没有新工作；新会话请直接做writeback客户端，不要再无目标重复自动round。

## 复现/继续所需命令速查

```bash
# SSH
ssh -F "$HOME/.ssh/config" -o BatchMode=yes munch-usb 'uname -a; systemctl is-running'

# 当前核心证据文件
ls artifacts/enhancement-round/{unified-display-debug-runtime.txt,dsi-pps-debug-runtime.txt,dpu-trigger-debug-runtime.txt,ppdone-sync-runtime.txt,ppdone-n2-runtime.txt}

# 安装过的手机文件
/tmp/munch_drm_resources.py
/tmp/munch_connector38_props.py
/usr/bin/modetest (libdrm-tests 2.4.134; -o dump support, but cannot choose card1)
```

## 不要重新试的无效方向

改DSC PPS/RC/bpp/15/16；改DSI continuous clock；dimming 53 28；背光hold固定延时/事件等（已证明非根因且时序改动失败多次）；fbdev提前全屏damage；display-off-first/后置display-on；节点交换/改card节点。

## 判断优先级

先修Writeback客户端并跑通**正常帧**抓取→再决定是否值得实现内核首帧自动writeback。为了继续节省时间，先看主机libdrm-dev头文件以修正ctypes ABI是最高收益。若做不了Writeback，需转向逻辑分析仪/面板厂商资料，不要再盲调参数。
