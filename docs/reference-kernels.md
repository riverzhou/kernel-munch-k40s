# K40S 内核参考仓库清单

所有 Git 仓库统一放在 `D:\GitHub\`（WSL 路径 `/mnt/d/GitHub/`）。主内核目录名固定为 `linux-7.3.10`；参考内核目录名统一以 `-ref` 结尾。克隆使用完整历史（非 `--depth` 浅克隆）；大型 Linux 参考仓库按单一分支/标签克隆以控制体积。

核对基准时间：2026-12-21（Asia/Shanghai）。

| 角色 | 本地目录（`D:\GitHub\` 下） | 上游仓库 | 固定 ref / 提交 | 说明与用途 |
| --- | --- | --- | --- | --- |
| **主地基（唯一编译主线）** | `linux-7.3.10` | https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git | tag `v7.3.10` → `ea5adf2e9e933a41805de530979d773340ee0cc0` | Linux 官方 7.3.10，计划中的 2026 LTS 轨道；K40S 开发分支将从此 tag 创建 |
| 小米官方原厂内核 | `xiaomi-munch-kernel-official-ref` | https://github.com/MiCode/Xiaomi_Kernel_OpenSource.git | `munch-s-oss` @ `9aba441cf6cd86f1e81ee6a2608e9102b05c52a7` | 小米官方开源的 munch Android S 内核，Makefile 4.19.157；K40S 硬件事实/面板/触控/固件/供电的首要厂商对照。完整历史 |
| Qualcomm 官方 QLI mainline | `qualcomm-linux-kernel-official-ref` | https://github.com/qualcomm-linux/kernel.git | `qcom-7.3` @ `5b53a9aac8a976555198ad9a55bbfaac4dd42949` | Qualcomm 官方维护的 mainline 型分支（Makefile 7.3.0），参考 Qualcomm 对 7.x 的补丁与配置；不是 munch BSP，未含 munch DTS。完整单分支历史 |
| Qualcomm 官方 Android BSP（Kona） | `qualcomm-msm-5.15-kona-bsp-ref` | https://git.codelinaro.org/clo/la/kernel/msm-5.15.git | `kernel.lnx.5.15.r63-rel` @ `e164fc16a62f75382ebc410d5e3e86fc4ff6c4fe` | CodeLinaro 最新一代下游厂商分支，Makefile 5.15.206，含 `build.config.msm.kona`、`CONFIG_ARCH_KONA=y`；参考 Kona 的时钟、供电、驱动与固件加载。完整单分支历史 |
| 社区 SM8250 mainline 移植 | `nura-sm8250-linux-community-ref` | https://gitlab.nura.eco/soc/qualcomm-sm8250/linux.git （原postmarketOS地址重定向） | tag `sm8250-7.3.0` → `b483ab5235518cada49a23867023f47ded7aae94` | Nura 的 “Mainline kernel for Qualcomm SM8250 devices”，Makefile7.3.0，含 Xiaomi elish/enuma/pipa 等大量板级与驱动补丁；无 munch，用作补丁矿。**完整提交历史但 blobless 部分克隆**（见下） |
| munch 社区原生 Linux 方案 | `baredroid-munch-community-ref` | https://github.com/Rubencsku/BareDroid.git | `master` @ `b842a4cb31d54647e531ba1205bc81a34d4023e8` | BareDroid v1.0.2-munch：自述主线6.19.6自定义 munch DTS 启动 Ubuntu26.04 minimal server；提供 munch DTS、initramfs/BusyBox、打包脚本与实验记录。第三方实验，不是上游/官方 |
| munch 实验移植脚手架（未验证） | `nura-munch-experimental-ref` | https://github.com/Sucharek233/nura-munch.git | `main` @ `245f8519e3b6e9236a0f1503261df7cf5d34214b` | 2026-12-20 新建，把 BareDroid munch 资料用于 Nura/postmarketOS 7.2 路线；含配置、DTS、补丁包，但自标 scaffold，不能当已证实结果 |
| 小米 K30 Pro（`lmi`）社区 mainline 内核 | `xiaomi-k30-pro-lmi-kernel-community-ref` | https://github.com/ccc007ccc/linux-sm8250-xiaomi-lmi.git | `master` @ `3a8409fb1020b5952310072713ce97edea5e65d7` | 同一 SM8250/Kona 家族（K30 Pro/POCO F2 Pro，骁龙865），带 lmi DTS/GPU/显示/USB/根文件系统适配。实际 Makefile 为 **7.1.0**（README宣传与Makefile不一致，以源码为准）；commit日期2026-06-17。对照参考，不是7.3.10。完整单分支历史 |
| 小米 K30 Pro（`lmi`）bring-up 文档 | `xiaomi-k30-pro-lmi-bringup-ref` | https://github.com/ikinet/lmi-bringup.git | `main` @ `b536962eb4c9060f233ed154f79e72c6712027e2` | K30 Pro mainline7.3.0 的实机 bring-up 文档、构建/刷写/恢复、WiFi/RTC/双系统经验，不替代内核源码 |

## 选择理由与边界

- **主仓库必须唯一**：编译、打补丁、提交 munch 改动只在 `linux-7.3.10` 的 `k40s-munch-7.3` 分支进行；参考目录只读，不直接混改。
- **小米官方 munch** 最贴近本机硬件，但为 Android 4.19 下游树；只提取硬件事实/驱动实现，不回退地基。
- **Qualcomm 两条官方线**：`qcom-7.3` 是新版 mainline 型，但无 munch，只作为 Qualcomm 7.x 补丁对照；`msm-5.15` 是最后一代下游 Android BSP，含 Kona 通用配置，适合查时钟/电源/固件/外设。二者都不是 munch 整机 Ubuntu 的现成解决方案。
- **Nura SM8250 fork** 是同 SoC 的社区主线增强，适合挑选可审计补丁回移到 7.3.10；它自身没有 munch DTS。
- **BareDroid** 是当前唯一公开可取得、直接面向 munch 的主线 Linux+Ubuntu26.04 参考，但为第三方实验项目、使用自定义树外 DTS，且基线是6.19.6；需审计并在7.3.10重新编译实测。
- **K30 Pro `lmi`** 与 K40S 同为 SM8250/Kona（865/870 近亲），其主线7.3设备移植和 bring-up 经验可借鉴，但设备树/面板/音频/触控等不能直接互换。
- 未克隆完整 postmarketOS `pmaports`、仅文档/镜像/对目标无增量价值的仓库；不将未经核实的第三方预编译镜像直接刷入手机。

## 克隆状态与 Windows 注意事项（2026-12-21 最终）

| 目录 | 完整历史 | 工作树 | 最终核验 |
| --- | --- | --- | --- |
| `linux-7.3.10` | 完整对象、非浅 clone；1,493,829 commits | 96,108 files；13个NTFS大小写冲突项显示modified | branch `k40s-munch-7.3`, HEAD b6645f584039；约5.2GB |
| `xiaomi-munch-kernel-official-ref` | 完整、非浅；821,324 commits | 61,404 files；13个NTFS冲突显示modified | HEAD9aba441…；4.19.157；2.4GB |
| `qualcomm-linux-kernel-official-ref` | 完整单分支、非浅；1,487,358 commits | 96,377 files；13个NTFS冲突 | qcom-7.3 HEAD5b53a9…；7.3.0；4.7GB |
| `qualcomm-msm-5.15-kona-bsp-ref` | 完整单分支、非浅；1,103,062 commits | 71,328 files；15个冲突显示modified | HEAD e164fc…；5.15.206；3.3GB |
| `nura-sm8250-linux-community-ref` | **历史完整非浅**：1,485,513 commits；但为 `--filter=blob:none` blobless partial clone，`remote.origin.promisor=true`、`partialclonefilter=blob:none`；对象按需向远端获取 | tag `sm8250-7.3.0` detached HEAD b483ab…；96,112 tracked files已检出（约1.7GB，.git约2.3GB）；无munch DTS，有pipa/elish/enuma | 多次全量传4GB在GitLab约25%处断线；最终blobless完整历史+checkout成功。不是完全离线全对象镜像，需要离线完整历史时待补全。 |
| `xiaomi-k30-pro-lmi-kernel-community-ref` | 完整单分支、非浅；1,449,931 commits | 94,060 tracked files | HEAD3a8409…；实际7.1.0；7.9GB |
| `baredroid-munch-community-ref` | 完整非浅；5 commits | 113 files；工作树在WSL显示权限/换行差异属NTFS | HEADb842a4…；12MB；release v1.0.2-munch另存artifacts/community |
| `nura-munch-experimental-ref` | 完整非浅；20 commits | 57 files clean | HEAD245f85…；1.4MB；自标 scaffold |
| `xiaomi-k30-pro-lmi-bringup-ref` | 完整非浅；1 commit | 60 files clean | HEADb53696…；2.2MB；文档/脚本 |

- GitHub/kernel.org 大克隆并发时遇 schannel TLS 中断，已改用 WSL1 Git（OpenSSL）重试；K30 Pro lmi full clone通过。Nura远端多次完整克隆早期EOF，最后采用blobless；其checkout成功后仍有13个NTFS大小写冲突modified（与Linux树同样原因）。
- Git for Windows 无法检出 Linux 的 `aux.c` 等 Windows 保留设备名；小米官方、Qualcomm msm-5.15 的对象在 Windows clone 已完整接收，随后用 WSL1 `git restore` 补全工作树；这些目录不会用于编译。
- NTFS 默认不区分大小写，Linux源码极少数大小写同名文件（如 `xt_CONNMARK.h`/`xt_connmark.h`）会有一项覆盖另一项并显示modified；Git历史/对象完整。主内核编译用 WSL1 ext4从官方tarball/源码副本，所有正式克隆仍在 `D:\GitHub`。
