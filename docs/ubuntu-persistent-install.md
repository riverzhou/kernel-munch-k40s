# K40S 持久化 Ubuntu 26.04.1 LTS + 主线 Linux 7.3.10 安装结果

完成时间：2026-12-21 13:29（Asia/Shanghai）。**已实机持久安装，并经过重启重新连入验证。**

## 最终状态

- 手机：Redmi K40S `22021211RC / munch`，Bootloader unlocked。
- 活动槽：**slot a**，`boot_a`/`vendor_boot_a`为自定义Linux磁盘启动initramfs，`dtbo_a`为空；bootloader等未动。
- **userdata `/dev/sda34` 为完整 Ubuntu 26.04.1 ARM64 ext4根，挂载在 `/` rw。** 初始写入4GiB ext4（绕开Windows fastboot大镜像内存缺陷），首次进入后在线 `resize2fs -p /dev/sda34` 扩到整块设备：224.8GiB、59,931,195个4K块，约222GiB文件系统容量，已用1.2GiB，可用约220GiB。
- 内核：`Linux munch-ubuntu 7.3.10-munch-ubuntu #1 SMP PREEMPT Mon Dec 21 12:07:09 CST 2026 aarch64 GNU/Linux`，Clang/LLD23.1.8构建；主源码D:\GitHub\linux-7.3.10分支`k40s-munch-7.3`。
- `/etc/os-release`：`PRETTY_NAME="Ubuntu 26.04.1 LTS"`、`VERSION="26.04.1 LTS (Resolute Raccoon)"`、`VERSION_ID=26.04`。
- 完整官方cloud rootfs619个dpkg包；systemd `259.5-0ubuntu3.4`、`base-files 14ubuntu6.2`、OpenSSH `10.2p1-2ubuntu3.6`、curl/cloud-init等。不是之前手工拼的极简Base。
- **重启后最终实测**：`cat /proc/1/comm = systemd`，`/proc/1/exe=/usr/lib/systemd/systemd`；`systemctl is-system-running = running`；`systemctl --failed` 0个；`findmnt /` `/dev/sda34 ext4 rw,noatime,errors=remount-ro`；ssh.socket/systemd-networkd/systemd-resolved/systemd-udevd/systemd-journald均active；Windows RNDIS ping 3/3成功并通过SSH再次登录。证据 `artifacts/rootfs/persistent-ubuntu-final-proof.txt`、`persistent-reboot-ping.txt`、`persistent-ubuntu-resize-proof.txt`、`systemd-cleanup.txt`。

## 使用的镜像与来源（均可复核）

- 官方完整rootfs快照：https://cloud-images.ubuntu.com/releases/resolute/release-20260918/ubuntu-26.04-server-cloudimg-arm64-root.tar.xz
- 下载保存：`artifacts/rootfs/full-26.04.1/ubuntu-26.04-server-cloudimg-arm64-root.tar.xz`，241,xxx,xxx字节，SHA-256 **`722bea491c5dfe058fb29a44a5d28380648e68ad0359a030c7af89961e41298b`**，官方SHA256SUMS校验OK。
- `...root.manifest`留档，显示cloud-init`26.1-0ubuntu3~26.04.1`、base-files`14ubuntu6.2`、openssh-server`1:10.2p1-2ubuntu3.6`、systemd`259.5-0ubuntu3.4`；tar内os-release确为26.04.1 LTS（此前从ubuntu-base下载的极简基底只是26.04容器root、无systemd，已不再作为主根）。
- 完整rootfs解压于WSL ext4 `/home/river/k40s/rootfs-work/full-rootfs`，约1.2GB、619包。WSL1的ARM chroot/proot不可用，但不需要运行目标包管理；完整cloud rootfs已经自带正确配置。

## 对完整rootfs做的本地配置

1. 主机名 `munch-ubuntu`，`/etc/hosts`本地解析。
2. `/etc/fstab`：`LABEL=munch-ubuntu / ext4 defaults,noatime,errors=remount-ro 0 1`；ext4卷标`munch-ubuntu`。
3. `/etc/systemd/network/10-usb0.network`：匹配`usb0`，静态`172.16.42.1/24`和`169.254.42.1/16`、`ConfigureWithoutCarrier=yes`、IPv6 link-local；cloud image自带networkd已启用。
4. 本地调试凭据：root密码 **`k40s`**（仅可信USB直连调试，明文/弱口令不可暴露到不可信网络，后续应改密码/换SSH密钥）。SSH host keys由主机预生成。`/etc/ssh/sshd_config.d/10-k40s-debug.conf`允许root密码登录。RNDIS SSH实际banner `SSH-2.0-OpenSSH_10.2p1 Ubuntu-2ubuntu3.6`。
5. 因无云metadata/seed，创建`/etc/cloud/cloud-init.disabled`禁用cloud-init。屏蔽通用云/VM/手机不需要的snapd、open-vm-tools、lxd-installer、ModemManager、ubuntu-advantage等单元，避免无意义失败。
6. systemd启动后屏蔽本机不适用且失败的`multipathd.service/.socket`、`proc-sys-fs-binfmt_misc.mount`、`systemd-binfmt.service`；`daemon-reload; reset-failed`后状态running、0失败。
7. 未安装我们内核的额外外部模块到`/lib/modules/7.3.10-munch-ubuntu`，当前核心驱动内建足够启动/systemd/SSH。后续WiFi/GPU等应编译匹配模块并安装，勿混用cloud image自带的其它内核版本模块。

## 实际写入与启动流程

1. 用户明确表示Android不再需要，授权完整Ubuntu直接写userdata。原Android数据/加密userdata已覆盖；slot b的boot_b等原厂镜像未擦，但Android因userdata已变Linux ext4默认无法照常启动，不再作为可直接回退的原厂系统。原厂slot b启动四件套仍备份在`artifacts/firmware-local/`，若恢复Android需要重做userdata并另获确认。
2. WSL `mkfs.ext4 -F -L munch-ubuntu -m1 -d full-rootfs`生成16GiB与4GiB镜像。16GiB镜像用于试验但fastboot在宿主读取大镜像失败，最终交付时已删除以省空间（其试验SHA-256为`1892ad425060393ab5df875ca24c2deba743204e71b2bcd8bee83e91a5a7b1a5`）。
   - **实际写入4GiB** `k40s-ubuntu-26.04.1-arm64-4GiB.ext4`，ext4/total1,048,576块/已用338,191块，SHA-256 **`d8ba1ecbec159d21ed6ea3caa2a5fb473f1029a0aa6dece060dd6fe84759810d`**，e2fsck -fn clean；gzip -1后425,481,240字节，SHA-256 `64486d8558c1c3e9470a3963b76fd28d1b0f57c552d9fe2ea3dc6b3759c65b8b`。
3. fastboot `-S256M flash userdata`与普通raw flash都在主机`std::bad_alloc`失败，没有写完用户数据；日志`userdata-flash.log`。改用RNDIS本地传输：
   - 启动slot a的磁盘启动init（小initramfs含静态BusyBox，先建RNDIS-first+ACM与网络；userdata尚未格式化时挂载失败就停在root调试shell）。
   - 手机root `nc -l -p4444 > /tmp/ubuntu.img.gz`接收压缩镜像：Windows Python TCP发送425,481,240字节，18.8s、约21.9MiB/s，nc退出0；文件在手机tmpfs RAM。
   - 手机后台 `gzip -dc /tmp/ubuntu.img.gz | dd of=/dev/sda34 bs=1M`，`DD_STATUS=0`、`SYNC_DONE`（约1分钟）；挂载检查成功看到Ubuntu26.04.1/systemd/sshd。
   - `reboot -f`；随后init挂载`/dev/sda34`，move dev/proc/sys/run，`switch_root /sysroot /usr/lib/systemd/systemd`。持久系统启动成功。
4. 在线resize：`resize2fs -p /dev/sda34` exit0；`old_desc_blocks=1,new_desc_blocks=29`；`The filesystem on /dev/sda34 is now 58931195 (4k) blocks long`。随后`systemctl reboot`实际重启，20s后Windows ping3/3、SSH重新登录，uptime0、根容量222GiB仍正常，验证持久化。

## 最终启动镜像（slot a）

- `artifacts/rootfs/slot-a-disk/boot_a_linux-7.3.10-munch.img`，约44MB，SHA-256 **`45f3a2af5cb4ad718c7d6c242e3f42203ae172a202d38e5e5eea3f94fb5b8976`**。
- `artifacts/rootfs/slot-a-disk/vendor_boot_a_linux-7.3.10-munch.img`，约1.2MB，SHA-256 **`ee63da82e9302c5d74c5b81b920b670b94f67449d10de5f56a9eec3b1e0873e7`**。
- 磁盘启动initramfs：`artifacts/rootfs/k40s-ubuntu-26.04.1-disk-initramfs.cpio.gz`，SHA-256 `51fa068740977e3482ebed205969421de8cade9f73c0716c9cc203c66b3db859`；源码`kernel/initramfs/k40s-disk-init`（由已验证RNDIS-first+ACM init改造，串口shell用initramfs自带`/bin/busybox sh`）。打包脚本 `scripts/package_munch_v3_slot_a.sh`。内核`Image`/DTB仍为实机验证的refcfg产物（哈希见`docs/kernel-port.md`）。
- 内核cmdline沿用`console=tty0 console=ttyMSM0,115200 earlycon androidboot.hardware=qcom root=/dev/sda34 rw rootwait rootfstype=ext4 swiotlb=2048 loop.max_part=7 loglevel=7 ignore_loglevel systemd.journald.forward_to_console=1`。

## 当前如何使用

- 正常上电默认从slot a进入磁盘Ubuntu systemd。Windows直连USB后应出现`Remote NDIS Compatible Device #2`（RNDIS-first）与`USB 串行设备 (COM7)`（ACM）；RNDIS网卡可能APIPA `169.254.162.43/16`，Ubuntu `usb0`同时有`169.254.42.1/16`和`172.16.42.1/24`。
- 已验证访问命令（PowerShell/cmd）：`ssh root@169.254.42.1`，密码`k40s`。Windows若首次询问host key，核对本机当前公钥fingerprint `SHA256:asgfiuZR1ixP57D69u1uHnP2wsh/y6ERzdEEtxVmdVc`（`artifacts/rootfs/ubuntu-ssh-hostkey-fingerprint.txt`）。
- RNDIS ping `169.254.42.1`成功。telnetd是pre-switch_root的临时调试进程，持久systemd下主力是SSH（22）；不要依赖无认证telnet。串口旧BusyBox shell在switch_root后只能看旧根，系统管理请用SSH。
- 因RNDIS是本地链路无默认路由，APT更新当前不能直接访问外网；要安装包需先让WiFi/蜂窝工作，或后续临时用主机路由/NAT/USB共享网络。硬件显示DSI PLL/音频/cpufreq等仍未适配，headless SSH服务器目前可用。root弱密码仅调试；任何共享/不可信网络前必须换强密码/密钥并关闭密码登录。
- 屏幕大概率仍黑/无桌面，这是显示驱动未完成而非系统没启动；可用SSH/RNDIS确认。

## 下一阶段

- 将最终有效内核配置、initramfs/打包和rootfs配置脚本正式版本化；编译安装与7.3.10匹配的modules到`/lib/modules/7.3.10-munch-ubuntu`。
- 逐项适配显示/触控/GPU/Zap、WiFi QCA6390/ath11k、蓝牙、音频ADSP/CS35L41、电源/充电/电量计、热管理、Modem等；厂商firmware可从本机super提取（见`docs/firmware-local-extraction.md`）。PQ3主线内核移植已是运行中的7.3.10+设备树初始版本，后续做上游化和硬件完善。
