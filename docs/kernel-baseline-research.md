# K40S（munch）Ubuntu 26.04.1 + 主线内核：地基版本调研

调研时间：2026-12-21（Asia/Shanghai）。目标设备：Xiaomi Redmi K40S `22021211RC` / `munch`，Snapdragon 870 / SM8250-AC，已解锁，当前原厂 HyperOS `OS1.0.15.0.ULMCNXM`。

## 一、先给结论

- **2026-12-21 二次核对并修订建议：优先选 Linux 7.3（当前 7.3.10，计划成为 2026 LTS），不再默认推荐 6.18 LTS。** Greg KH 在 2026-11-02 的 LKML 邮件 “Re: Linus 7.4-rc1” 中明确说原计划让 7.3 成为下一个 LTS，“let's just count on 7.3.y to be the next LTS unless something really crazy comes up”。但截至此次查询，kernel.org 的 `releases.json` 仍把 7.3.10 标为 `stable`、把 6.18.70 标为 `longterm`；`linux-7.3.y` 维护分支已存在，正式 LTS 标签尚待发布方落实。因此可先固定 7.3.10，待官方标记后切到 7.3.y。来源：https://lore.kernel.org/all/2026110241-yarn-tweak-084d@gregkh/ 。
- 6.18 的确是 2025-11-30 发布的 LTS；但截至 2026-12-21，6.18.70 与 7.3.10 的对照显示，骁龙870的基础支持两边都很成熟，munch 整机支持两边都没有。7.3 相比6.18.70包含进一步收紧的 SM8250 修复和新的 GPU/视频/音频支持，并更接近现有社区 munch/ SM8250 7.x 工作的代码基线。因此“6.18 更老所以现成东西更多、更省时间”对这台手机并不成立；6.18 只在极保守的长期稳定诉求下有优势。
- **最新的 Linux 主线是 v7.4**：Linus Torvalds 的签名 tag `v7.4` 时间为 2026-12-20 20:38 UTC，指向 commit `87b69755cfd3`；“Linux 7.4”。`kernel.org/releases.json` 在我核验时仍缓存为 `7.4-rc7`（2026-12-13），但上游 git tag 与 Qualcomm 的镜像 `main` 已到 v7.4。
- **主线对骁龙 870 的支持是 SoC 级的**：SM8250/Kona `sm8250.dtsi` 从 v5.7 就存在；v7.4 包含它、大量 Qualcomm 驱动和 Xiaomi Pad 6（`pipa`，SM8250 v2.1）DTS；2026 年仍有 SM8250 修复进入主线。但 **v7.4 没有 `sm8250-xiaomi-munch.dts`，即没有 K40S/POCO F4 的官方上游整机 DTS**。SoC 被支持不等于 K40S 可以开箱启动，更不等于相机、通话、音频等全部可用。
- **Qualcomm 官方有两类内核线，不能混为一谈**：
  1. `qualcomm-linux/kernel`（Qualcomm Linux / QLI mainline 官方 GitHub）：有 `qcom-7.3`、`qcom-7.2`、`qcom-6.18.y`、`qcom-next` 等，基于新版主线；但它是面向 Qualcomm 新平台的上游优先分支，**没有 munch DTS，也没有发现面向 Kona/SM8250 的专题移植分支**。
  2. CodeLinaro Android 厂商 BSP `clo/la/kernel/msm-5.15`：公有 CodeLinaro 内核仓库里最新的一代，仍然活跃，包含 Kona 配置；但它是 5.15 下游 Android BSP，版本老于主线 6.18/7.4，且不是 Ubuntu/主线代码风格。未发现 `msm-6.x` 公有仓库。
- **手机上实际运行的小米原厂内核是 4.19**：`4.19.157-perf-ge7d64d2c1baa`（2026-03-06 构建）；小米开源 `MiCode/Xiaomi_Kernel_OpenSource` 的 `munch-s-oss` Makefile 为 4.19.157。LineageOS 的 munch 系内核也只是 4.19.325。它们是最贴近 K40S 硬件的厂商代码，不是新内核地基。
- **已有最贴近目标的社区先例（均非官方支持、尚未由我们在本机验证）**：
  - `Rubencsku/BareDroid` 发布 `v1.0.2-munch`（2026-09-16），自述在 munch 上以 **主线 Linux 6.19.6 + 自定义 `sm8250-xiaomi-munch.dts`** 原生启动 Ubuntu 26.04 ARM64 minimal server/systemd；已验证范围偏无头服务器，Wi-Fi QCA6390/ath11k，不含完整 rootfs 成品，且项目自标 experimental，DTS 未进入上游。它是 DTS、启动镜像、initramfs、配置的重要参考来源。
  - Nura（`gitlab.postmarketos.org/soc/qualcomm-sm8250/linux`）是基于主线、补了大量 SM8250 设备支持的社区 fork；最新 tag `sm8250-7.3.0`（2026-12-10），有 Xiaomi `elish`、`pipa`、`enuma` 等，但 7.3.0 树里没有 munch DTS。它的补丁可作为硬件支持来源，不是官方主线，也不是现成 K40S 支持。
  - 2026-12-20 新建的 `Sucharek233/nura-munch` 自述尝试把 BareDroid munch DTS 搬到 7.2/7.3 路线，但 README 自标 scaffold，未见我们独立验证，不可直接当可靠基线或刷机包。

## 二、主线版本与支持核验

### 主线版本（kernel.org 与上游 tag）

| 轨道 | 核对时版本 | 日期 | 备注 |
| --- | --- | --- | --- |
| 主线最新 | v7.4 | 2026-12-20（tag 签名时间） | 刚发布；尚非 longterm |
| stable | 7.3.10 | 2026-12-19 | 最新 stable 点版本 |
| longterm LTS | 6.18.70 | 2026-12-20 | 当前最新 LTS 轨道 |
| 其他 LTS | 6.12.123 / 6.6.166 / 6.1.196 | 2026-12-19 | 更旧 LTS |
| linux-next | next-20261218 | 2026-12-18 | 集成测试树，不作产品地基 |

来源：https://www.kernel.org/releases.json 、https://www.kernel.org/ 、Torvalds v7.4 annotated tag。网页 JSON 有更新时间差，故以签名 tag 为准。

### 主线对 SM8250 / 骁龙 870 的支持

- 最早 `arch/arm64/boot/dts/qcom/sm8250.dtsi` 提交：`60378f1a17` “arm64: dts: qcom: sm8250: Add sm8250 dts file”（2020-03-10 作者日）；文件在 v5.7 存在，在 v5.6 不存在。
- 截至 v7.4，该文件仍在，累计 253 次提交（GitHub 对 `sm8250.dtsi` 路径历史）。2026 年仍有关键修复，例如：
  - `c5e78d1c30`：将 SM8250 ADSP remote heap 设为 no-map；
  - `389a0144c5`：为 SM8250 添加 GCC CX 电源域；
  - PCIe WAKE# GPIO 极性、PCIe `iommu-map`、PHY/GPIO 根端口修正；
  - Iris 视频引擎 OPP/电源域、音频 PD 内存区域、`cam_mclk3_default` pinctrl 等。
- v7.4 `arch/arm64/boot/dts/qcom/Makefile` 中 SM8250 相关 dtb：
  - `sm8250-hdk`, `sm8250-mtp`
  - `sm8250-samsung-r8q`, `sm8250-samsung-x1q`
  - `sm8250-sony-xperia-edo-pdx203`, `sm8250-sony-xperia-edo-pdx206`
  - `sm8250-xiaomi-elish-boe`, `sm8250-xiaomi-elish-csot`
  - `sm8250-xiaomi-pipa`
- `sm8250-xiaomi-pipa.dts` 自 v6.8 进入主线，model “Xiaomi Pad 6”，`compatible = "xiaomi,pipa", "qcom,sm8250"`，`qcom,msm-id = <QCOM_ID_SM8250 0x20001>`（SM8250 v2.1），是同一骁龙 870 家族的近亲硬件。可用于借鉴显示/触控/UFS 电源/PMIC 等，但外围器件和板级ID 不同，不能直接拿 pipa DTB 刷 munch。
- 在 Torvalds v7.4 的 qcom DTS 目录与 Makefile 中均没有 `munch`，原始 URL `.../v7.4/arch/arm64/boot/dts/qcom/sm8250-xiaomi-munch.dts` 返回 404；因此 **主线最新版尚无官方 munch 整机支持**。

## 三、Qualcomm 官方内核：两条线

### A. 官方 QLI mainline：`qualcomm-linux/kernel`

- 官方组织与仓库：https://github.com/qualcomm-linux/kernel （描述 “Linux Kernel for QLI mainline”）；文档：https://github.com/qualcomm-linux/kernel/wiki/Qualcomm-Linux-Kernel 。
- 工作流：`qcom-next` 跟随 upstream `-rc`，接收来自 `qualcomm-linux/kernel-topics` 的 Qualcomm 补丁；`qcom-next-staging` 是集成暂存。`main` 核对时为带签名的上游 v7.4 commit。
- 核对到的分支（提交日期为 GitHub committer date，2026-12-21 查询）：

| 分支 | Makefile 版本 | 最后提交 | 说明 |
| --- | --- | --- | --- |
| `main` / tag `v7.4` | 7.4.0 | 2026-12-20 | Linux 7.4，上游主线 |
| `qcom-7.3` | 7.3.0 | 2026-12-11 | 官方 QLI 7.3 维护分支 |
| `qcom-7.2` | 7.2.0 | 2026-10-05 | 旧版 QLI 分支 |
| `qcom-6.18.y` | 6.18.63（GitHub 镜像分支 HEAD） | 2026-12-13 | QLI 6.18.y |
| `qcom-next` | 7.4.0-rc7 | 2026-12-18 | 跟随上游 rc 的下一主线候选 |
| `qcom-next-staging` | 7.4.0-rc4 | 2026-11-22 | 集成暂存 |

- 在这些分支里，`arch/arm64/boot/dts/qcom/sm8250.dtsi` 与 `sm8250-xiaomi-pipa.dts` 存在（继承上游），但 `sm8250-xiaomi-munch.dts` 均为 404。
- `qcom-7.3` 相对 upstream v7.3 有 1938 个合并/补丁提交，主题集中在 Glymur、Mahua、Kalambo、Kaanapali 等新平台的外设/相机/GPU/USB/PCIe、以及 Qualcomm Linux 集成；没有找到名为 kona/sm8250/870 的 `kernel-topics` 分支（79 个 heads 中）或 `kernel-config` 分支（55 个 heads 中）。比较接口只返回前 300 个变更文件，其中仅一个路径涉及 sm8250 字样的通用 DT binding（sound/qcom,sm8250.yaml），没有看到 Kona 手机板级新增。
- 结论：**这是高通官方维护的、比 msm-5.15 更新的主线型内核基线，但不是“骁龙 870 手机 BSP 新版”**。用于 Ubuntu + 主线时可以作为带 Qualcomm 补丁的官方备选底座；不过手机外设支持不会因换它而自动齐全，仍要 munch DTS 和驱动适配。

### B. 传统 Android 厂商 BSP：CodeLinaro `clo/la/kernel/msm-5.15`

- https://git.codelinaro.org/clo/la/kernel/msm-5.15 ，项目创建 2023-02-17，最后活动 2026-12-18；共有 93 个分支，74 个分支树中含 `arch/arm64/configs/vendor/kona_GKI.config`（仅说明带 Kona 配置，不代表每个分支都是 Kona 产品分支）。
- 具体活跃分支 `kernel.lnx.5.15.r63-rel`：GitHub/GitLab API 分支 HEAD `e164fc16a62f`，提交日期 2026-12-05；根 `Makefile` 为 `VERSION=5, PATCHLEVEL=15, SUBLEVEL=206`（5.15.206）。同分支有 `build.config.msm.kona`（`MSM_ARCH=kona`、variants consolidate/gki）及 `CONFIG_ARCH_KONA=y`，有 `qcom,kona` 与 `qcom,sm8250` 兼容的 QRB5165 RB5 DTS。这证实 Qualcomm 仍在维护含 Kona 的 5.15 下游代码，但不等于对 Redmi K40S 零售机型的官方支持。
- 公开 CodeLinaro `clo/la/kernel` 中搜索 `msm-6*` 为 0；`msm-5.15` 是最高版本一代。`msm-5.10`、`msm-5.4`、`msm-4.19` 仍有各自活动（甚至安全补丁），但版本更旧。
- 适合用途：作为硬件逆向/对照的“厂商实现字典”（供电、时钟、面板、触控、modem/DSP 固件、热管理等等）；不适合直接当地基，因为下游 Android vendor hooks/API、可维护性及与主线用户态契合度均不如主线 6.18/7.x。

### C. 这台手机 / 小米 / LineageOS

- 本机实测内核：`4.19.157-perf-ge7d64d2c1baa #1 SMP PREEMPT Fri Mar 6 09:36:37 UTC 2026 aarch64`。
- 小米官方开源：`https://github.com/MiCode/Xiaomi_Kernel_OpenSource` 有分支 `munch-s-oss`（当前 SHA `9aba441cf6cd86f1e81ee6a2608e9102b05c52a7`），Makefile 4.19.157。
- LineageOS `LineageOS/android_kernel_xiaomi_sm8250` 分支多，`lineage-23.2` Makefile 4.19.325，另见`lineage-24.0`，都是基于 Qualcomm 4.19 的 Android 定制内核；不能解决主线 munch DTS 缺失。

## 四、与 munch 最接近的社区证据（非官方、需实机复核）

- `Rubencsku/BareDroid`：https://github.com/Rubencsku/BareDroid ，默认 `master` 最后 push 2026-09-16。README 自述“当前支持目标 munch”“Linux Mainline 6.19.6, custom munch device tree”“Ubuntu 26.04 ARM64 minimal server”，采用 Android A/B、装在 slot B，Wi-Fi 通过 `ath11k_pci`，USB Gadget Ethernet 恢复网络，是 headless server profile。v1.0.2-munch 发布页称内核 `6.19.6-munch-ubuntu`、配套 DTS/模块/initramfs；**不含完整 Ubuntu rootfs**，需自行准备；项目自标 experimental、无统一 licensing，恢复 Telnet 无认证只应直连可信 USB。该项目的 DTS 头显示 Copyright (c) 2025 Vitalii Skorkin，compatible `"xiaomi,munch", "qcom,kona-mtp", "qcom,kona", "qcom,sm8250"`，board-id `<50 0>, <0 0>`，是自定义树外 DTS，不是 upstream。
- Nura SM8250 fork：https://gitlab.postmarketos.org/soc/qualcomm-sm8250/linux ，项目描述 “Mainline kernel for Qualcomm SM8250 devices”，默认开发分支 `7.3.0-dev`，最新维护 tag `sm8250-7.3.0`（2026-12-10），Makefile 7.3.0；含 Xiaomi elish、enuma、pipa 等 DTS 和大量 SM8250 驱动修复；没有 munch。适合挑选和上游化驱动补丁。
- `Sucharek233/nura-munch`：https://github.com/Sucharek233/nura-munch ，2026-12-20 新建，README 标题“structures scaffold”，尝试做 munch 的 postmarketOS/Phosh 移植，引用 BareDroid DTS，APKBUILD pkgver 7.2.0；STATUS 自述部分功能在其设备可用但仓库和上游均自标未验证。仅作线索，不直接使用其镜像/脚本。

## 五、地基建议（已被 2026-12-21 二次调研修订）

### 旧建议：Linux 6.18 LTS（核对时 6.18.70）作为长期地基（现降为备选）

理由：

- LTS 轨道持续接收稳定/安全修复，适合一个需要数月到长期维护的手机移植项目，避免每 2–3 个月追新大版本。
- 6.18 已成熟包含 SM8250/Kona 的基础 DTS 和驱动；相比 4.19/5.15 厂商内核更接近主线 API 与现代 systemd/Ubuntu 用户态。
- munch 支持必然需要新增板级 DTS/驱动，不因选 6.18 而丧失；把 BareDroid 的 munch DTS、Nura 7.3 的 SM8250 修复按功能挑选/回移，作为独立补丁层，保持可维护与可审计。
- Ubuntu 26.04.1 用户态与主线 LTS 可以独立搭配；其发行版 GA 内核是 7.0.0 系列，不是必须使用同一版本才能运行 Ubuntu。若需要 Canonical 完整内核支持则应使用其官方 7.0 内核，但那是发行版内核，不是本项目的“主线自建”地基。

### 修订后的首选：Linux 7.3，以当前 7.3.10 为起点、跟随 linux-7.3.y

- **LTS 依据**：Greg KH 的邮件明确计划 7.3 为下一个 LTS；还不是 kernel.org JSON 中的正式 longterm 标签。风险是“计划”尚待正式落实；可在 7.3.10 上开始准备，正式标记后即切到 7.3.y。
- **版本时间线**：v6.18（2025-11-30，约 12 个月前）、v7.0（2026-04-12）、v7.1（2026-06-14）、v7.2（2026-08-16）、v7.3（2026-10-18）、v7.4（2026-12-20）。7.3 是每年 LTS 周期的成熟稳定点，不是旧到缺乏支持；7.4 虽然最新，但 Greg KH 明确没有计划让它成为今年 LTS。
- **6.18.70 → 7.3.10 的具体差别（主线源码实测）**：
  - `sm8250.dtsi`：6.18.70 为 7047 行、7.3.10 为 7073 行，差异 +42/-16 行；新增/调整包括最高 3.0912 GHz OPP、ADSP RPC remote heap、SMMU iommu-map、`gpu_zap_shader`、`refgen` regulator、Venus/Iris OPP与电源域、音频 PD 内存区域、display reset、cam_mclk3 pinctrl 等。两者基础支持都已完整；7.3 是增量修复/增强。
  - `sm8250-xiaomi-pipa.dts`（同为骁龙870的参考设备）：差异仅 +6/-7 行，增加 GPU zap firmware 路径及 USB QMP PHY vdda 供电修正。说明6.18的基础板级框架已很完整，但7.3更接近最新硬件描述。
  - `sm8250-xiaomi-elish-common.dtsi`：+159/-5 行，新增相机 CAMSS/CCI/OV8856、PM8008 供电、GPIO 等板级外设；这是社区可直接借鉴的增量，但 elish 的外设不能直接用于 munch。
- **对 munch 的实际省时判断**：
  - 6.18 和 7.3 的上游主线都**没有 munch DTS**，真正耗时的板级 DTS、固件、面板/触控、电池、DSP/Modem 适配不会因选6.18而消失。
  - 目前最接近的社区 munch 实现 BareDroid 是 Linux **6.19.6**（位于6.18之后的下一版本），Nura 的 SM8250维护线提供 `6.17.0`、`7.2.0`、`7.3.0`，没有观察到6.18 tag。7.3 与它们的代码/设备树写法更接近，回移 munch DTS 和 GPU/显示/音频补丁的摩擦更小，后续也更好获得上游修复。
  - 6.18.70 是已正式发布的 LTS，适合“只求尽可能保守、多年不动大版本”的备选；但不会比7.3明显省力，反而可能要把7.x才有的 munch/ SM8250修复往回搬。7.4最前沿但非计划LTS，不建议作为长期地基。
- **建议的工程做法**：以 Linux 7.3.10 tag（随后 7.3.y）为唯一主干；把 BareDroid munch DTS 审计后移植、Nura SM8250补丁挑选回移到7.3；固定内核 tag、构建工具链、配置与补丁并记录校验。如果只想尽快做第一次 bring-up，可暂在7.3分支工作，不必切换到7.4。

### 备选：若目标是尽快点亮/追新而非长期维护

- 以**主线 v7.4**作为 bring-up 试验分支：拥有最新 SM8250 修复，可直接参考 BareDroid 6.19.6 DTS 与 Nura 7.3.0 补丁进行移植；代价是刚发布、不是 LTS，需承担 rebase 与回移成本。
- 或者以 **Nura `sm8250-7.3.0`** 作短期开发树（已带大量 SM8250 补丁），但仍须新写/移植 munch DTS，且它并非官方主线；最终应把 munch 改动整理成可上报 upstream 的补丁集。
- **不建议**把 Qualcomm `msm-5.15` 或原厂 `4.19` 当地基；只作为硬件事实和驱动实现参考。也不建议选7.4-rc/next或刚发布且未经过验证的第三方 munch 仓库直接刷机。

### 下一步若用户同意 6.18 LTS 地基

1. 获取 Linux 6.18.70 源码并固定版本/校验，准备 aarch64 交叉编译工具链（LLVM/clang 或 GCC）。
2. 审计 BareDroid munch DTS 与启动打包流程，拆出纯设备树、驱动补丁、固件/rootfs需求；把 DTS 回移到6.18.
3. 先构建 `Image` + `sm8250-xiaomi-munch.dtb` + 必要模块；采用非破坏性 `fastboot boot` 单镜像测试（若设备支持）验证，再决定是否写槽位；任何写入前确认回滚与槽位。
4. 用串口/UEG/SSH等可达通道收集 dmesg，逐项点亮 UFS/显示/触摸/WiFi/USB/音频/电源管理/调制解调器等。

## 六、主要证据文件

- `artifacts/linux-upstream/v7.4-Makefile`, `v7.4-sm8250.dtsi`, `v7.4-sm8250-xiaomi-pipa.dts`
- `artifacts/linux-upstream/sm8250.dtsi-commits-all.json`
- `artifacts/qualcomm/qualcomm-linux-kernel-branches.json`
- `artifacts/qualcomm/msm-5.15-kona-branch-scan.json`, `msm-5.15-r63-Makefile`, `msm-5.15-r63-build.config.msm.kona`, `msm-5.15-r63-arch_arm64_configs_vendor_kona_GKI.config`
- `artifacts/community/baredroid-README.md`, `baredroid-dts_sm8250-xiaomi-munch.dts`, `baredroid-scripts_mainline_compile_kernel.sh`
