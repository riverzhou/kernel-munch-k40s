# Ubuntu 26.04.1 ARM64 rootfs 准备记录

日期：2026-12-21（**历史准备记录，已被最终持久安装取代**）

> 最终结果：用户授权直接用完整版 Ubuntu 写 userdata 后，已安装官方 Ubuntu 26.04.1 ARM64 cloud rootfs 到 `/dev/sda34`，systemd正在运行、ext4已扩至224.8GiB；本文早先的容器Base/ARM chroot试验不再是当前路径。最终状态和访问方式见 `docs/ubuntu-persistent-install.md`。

## 已取得并解压的官方用户态

- 官方发布目录：https://cdimage.ubuntu.com/ubuntu-base/releases/26.04.1/release/
- 下载文件（PC）：`D:\GitHub\K40S\artifacts\rootfs\downloads\ubuntu-base-26.04-base-arm64.tar.gz`
- 大小：34MB；官方 `SHA256SUMS` 的期望值 `b2b46a37324ea1954e93f293fe6d7c2241daf2fc298c4022e6e4caceeed74cab`，`sha256sum -c` **OK**。`SHA256SUMS.gpg` 也已下载备查（尚未本机导入Ubuntu签名密钥验证签名）。
- tar内 `usr/lib/os-release`：`NAME="Ubuntu"`, `VERSION_ID="26.04"`, `VERSION="26.04 (Resolute Raccoon)"`, `ID=ubuntu`。来自Canonical官方26.04.1发布目录；Base tarball内部os-release字符串仍写26.04 LTS，使用apt升级/安装后可核对实际包版本。
- 解压到 WSL1 ext4 工作目录 `/home/river/k40s/rootfs-work/rootfs`（非最终发布镜像；源tar在D盘）。解压约120MB，dpkg status中87个包，保留ownership/device节点等。WSL1 `wsl.exe -d Ubuntu-26.04 -- tar ...` 默认用户river，最终制作镜像时应root或保证ownership一致。

## 关键发现：Ubuntu Base 不是可启动 systemd 根

- 该官方Base是容器用极简rootfs：`usr/bin/apt`、`bash`、动态链接器存在，但 **没有 `/usr/lib/systemd/systemd`、`/usr/bin/systemctl`、`/usr/sbin/init`**（只含一些systemd unit/工具脚本）。所以不能直接把它当目标Ubuntu26.04.1 systemd根，必须补装 `systemd`/`systemd-sysv`、网络、SSH等包并正确配置。
- WSL1已安装 `qemu-user-static 8.2.2`、`proot 5.1.0`、`pigz`、`e2fsprogs`（日志 `artifacts/rootfs/wsl-qemu-install.log`、`wsl-proot-install.log`）。
- 尝试用 WSL1 user-mode仿真运行 ARM64 apt/dpkg 来配置chroot尚无成功：
  - `chroot ... /usr/bin/qemu-aarch64-static /bin/bash` 可启动bash，但bash再exec外部ARM命令报Exec format error（没有透明binfmt）。
  - `/proc/sys/fs/binfmt_misc/register` 注册 qemu-aarch64（原始字节magic/mask、flags F/OCF/空、官方wrapper/静态程序两种）均返回 EINVAL；WSL1当前只暴露WSLInterop。
  - `proot -R ... -q /usr/bin/qemu-aarch64-static`（含 `PROOT_NO_SECCOMP=1`）报qemu terminated signal11，无法使用。
- 未完成：安装systemd等arm64包、配置root账户/网络/SSH、把rootfs变可启动镜像并实机运行。以下路线可选：手动用apt下载arm64 .deb解包并按需配置；或用qemu-system-aarch64完整虚拟机引导rootfs做包管理/配置（需另装qemu-system-arm与合适内核）；不要声称当前Base已能启动Ubuntu。

## 目标启动方式与安全边界

- 首选下一原型：**完全RAM启动的Ubuntu rootfs**（rootfs/initramfs或其压缩形式装入slot a的boot ramdisk），不改userdata，避免破坏性或长期存储配置；需验证压缩包+kernel不超过boot_a 192MiB（kernel约44MB，余约148MB）。若放不下则需评估把rootfs放userdata/独立分区，但必须另获用户明确确认写入范围。
- 手机当前原厂slot b正常；slot a为已验证的Linux7.3.10 debug镜像（RNDIS-first+ACM；见`docs/kernel-port.md`）。没有新授权前不要擦写userdata或扩充分区写入。
- 最终Ubuntu应创建普通管理用户/SSH密钥或采用仅本地可信USB的无登录开发配置；调试root空密码/telnet不可暴露到不可信网络。
