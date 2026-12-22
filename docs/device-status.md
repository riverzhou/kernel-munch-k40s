# K40S（munch）实测状态 — 2026-12-21

## 结论（最新）

- **Bootloader 最初实测为锁定，随后已按用户明确授权的小米官方流程成功解锁。** 解锁前 `unlocked: no`；官方 Mi Unlock 7.6.727.43 显示 `Unlocked successfully`；重启后 `fastboot getvar unlocked` 返回 **`unlocked: yes`**，Android 属性为 `orange / flash.locked=0 / vbmeta.device_state=unlocked / secureboot.lockstate=unlocked`。
- 官方解锁已清除手机数据；用户确认机内没有需保留的数据，明确表示不用备份。手机已重新完成开机向导、开启 USB 调试并授权 ADB。
- **P1 已按用户要求暂停：** 尚未写入任何自定义镜像或固件分区。用户询问了跳过固件版本对齐的风险，随后明确表示“那我不刷 LOS 了”，并确认只需 Bootloader 解锁完成。手机目前正常运行已解锁的原厂 HyperOS `OS1.0.15.0.ULMCNXM`，数据已在官方解锁时清空。

下面的“解锁前”记录保留作审计证据；当前状态见本节与“解锁执行记录”。

## 设备信息（实测）

| 项目 | 值 | 来源 |
| --- | --- | --- |
| 序列号 | `b37c8cfe` | `adb devices -l` / `fastboot devices` |
| 厂商 / 型号 | Xiaomi / `22021211RC` | `getprop` |
| 设备代号 | `munch` | `getprop` / `fastboot getvar product` |
| Android | 14；安全补丁 2025-03-01 | `getprop` |
| 原厂系统 | HyperOS `OS1.0.15.0.ULMCNXM` | `getprop ro.mi.os.version.incremental` |
| 构建增量版本 | `V816.0.15.0.ULMCNXM` | `getprop ro.build.version.incremental` |
| 当前槽位 | `_b`（`current-slot: b`，`slot-count: 2`） | `getprop` / `fastboot getvar` |
| RAM/存储变体 | `variant: SM8 UFS` | `fastboot getvar variant` |
| 电池 | 100%，充电中；`battery-voltage: 4400` mV | `dumpsys battery` / `fastboot getvar` |
| 数据分区 | 225 GB 总量，约 215 GB 可用（刷机/解锁会清空） | `adb shell df -h /data` |

## Bootloader 解锁状态证据

Bootloader 模式，连接正常后执行：

```text
$ fastboot getvar unlocked
unlocked: no
Finished. Total time: 0.004s

$ fastboot getvar secure
secure: yes
Finished. Total time: 0.003s

$ fastboot getvar product
product: munch

$ fastboot getvar current-slot
current-slot: b
```

回到 Android 后，以下属性相互印证：

```text
ro.boot.flash.locked           = 1
ro.boot.verifiedbootstate      = green
ro.boot.vbmeta.device_state    = locked
ro.secureboot.lockstate        = locked
```

因此用户记忆中的“之前可能解锁过”与当前实测状态不符：**现在的状态是锁定**。检测期间只是重启到 Bootloader、读取变量并重启回 Android；没有尝试绕过或更改锁状态。

## Windows Fastboot 驱动

- 重启到 Bootloader 后，设备首次枚举为 `USB\VID_18D1&PID_D00D\B37C8CFE`，PnP 问题码 28（`CM_PROB_FAILED_INSTALL`）；SDK 自带的旧 USB 驱动 INF 不含该硬件 ID。
- 通过用户提供的代理 `http://192.168.3.251:8888` 从 Microsoft Update Catalog 下载了官方 **Google Android Bootloader Interface** 驱动包（更新 ID `76f2c233-6100-4a64-8bee-113c2da0991d`）。
- 包内 `androidwinusb.cat` 的 Authenticode 状态为 `Valid`，签名者 `CN=Microsoft Windows Hardware Compatibility Publisher`；`android_winusb.inf` 含 `USB\VID_18D1&PID_D00D`；版本 `11.0.0.0`。
- 经用户同意并完成 UAC 后安装为 `oem81.inf`。安装结果：`Status=OK`、`Class=AndroidUsbDeviceClass`、`FriendlyName=Android Bootloader Interface`、`Service=WinUSB`。完整日志见 `fastboot-driver-install-2026-12-21.log`。
- 之后 `fastboot devices` 返回 `b37c8cfe	 fastboot`，并成功读取变量、执行 `fastboot reboot`。Android 已重新上线，`sys.boot_completed=1`。

## P1：LineageOS 最新版调研（待解锁后执行）

### 官方来源

- 设备选择页：https://wiki.lineageos.org/devices/munch/ （Redmi K40S 为 `variant2`；官方说明 POCO F4 与 Redmi K40S 共用构建）
- 安装页（页面标注 LineageOS 23.2，2026-12-18 生成）：https://wiki.lineageos.org/devices/munch/install/variant2/
- 固件要求/更新页：https://wiki.lineageos.org/devices/munch/fw_update/variant2/
- 官方下载 API（2026-12-21 查询）：https://download.lineageos.org/api/v2/devices/munch/builds
- 官方设备下载页：https://download.lineageos.org/devices/munch

### 当前最新官方构建

- 版本：**LineageOS 23.2**
- 日期：**2026-12-14**
- 文件：`lineage-23.2-20261214-nightly-munch-signed.zip`
- 大小：`1419712727` 字节
- SHA-256：`175a8bb68a0154fc0f19ba7243624320c8e05762bb6d0a9d577fae6d57928783`
- 官方 URL：https://mirrorbits.lineageos.org/full/munch/20261214/lineage-23.2-20261214-nightly-munch-signed.zip
- 完整官方 API 元数据：`artifacts/munch-lineageos-23.2-20261214-metadata.json`。刷机前要再次检查是否已有更新构建。

### 硬性前置条件与风险

1. **先解锁 Bootloader。** 官方安装页的解锁步骤需要 Mi 账号、绑定设备等，且解锁会完全清除设备数据。LineageOS Wiki 列出的官方 Mi Unlock 下载入口为 https://en.miui.com/unlock/download_en.html 。实际资格/等待时间以官方工具为准；不要使用来源不明的解锁器或绕过授权。解锁还会带来保修、数据丢失和启动链安全变化，需用户明确确认。
2. **固件版本必须精确匹配。** 当前官方安装页的表格要求 Redmi K40S China 固件为 **`OS1.0.2.0.ULMCNXM`**，并明确要求与当前版本不同则先升/降级到要求版本，否则可能安装失败、崩溃或永久损坏。本机是 **`OS1.0.15.0.ULMCNXM`**，版本不同。解锁并备份后，应重新核对最新页面与所用构建的固件要求，再按官方固件更新页的说明仅处理列出的固件镜像；不要直接照抄旧命令，不要动无关关键分区，不要在未核实防回滚状态时盲目降级。
3. 官方解锁和首次安装都会清除数据，用户需先自行备份照片、联系人、聊天记录、验证器等；若保留 Google 账号，安装前须先移除以避免 FRP。刷机前确认能收发短信/通话。
4. 官方页面提示该设备需要额外分区步骤：先 `fastboot flash boot boot.img`，安装 Lineage Recovery 到 `vendor_boot`，sideload `copy-partitions-20261011-signed.zip` 统一两个槽位，再进 Recovery 格式化 data 并 sideload LineageOS zip。实际执行前重新逐段阅读最新官方指南并核对每个文件名、槽位与结果。

### 官方安装页提到的主要文件（尚未刷入/尚未下载完整包）

| 文件 | 用途 | 2026-12-14 构建 SHA-256 |
| --- | --- | --- |
| `boot.img` | 先刷入的 boot 镜像 | `0d2a52b1b23ba70a044ad176b447bd12359738c30efa5d18804318cb291fe5eb` |
| `vendor_boot.img` | Lineage Recovery | `cd0774b52fe7c431b8cf606b56f13e29dd4b80ea7dcde95b5c34e768ac28f73b` |
| `lineage-23.2-20261214-nightly-munch-signed.zip` | 系统包 | `175a8bb68a0154fc0f19ba7243624320c8e05762bb6d0a9d577fae6d57928783` |
| `copy-partitions-20261011-signed.zip` | 将活动槽位分区复制到非活动槽位 | 下载后按官方提供的校验信息核对 |

## 解锁执行记录

1. 实测锁定后，取得用户对官方解锁路线的明确同意。
2. 从 LineageOS Wiki 链接的 Xiaomi 官方 CDN 下载 Mi Flash Unlock `7.6.727.43`（`downloads/tools/miflash_unlock_en_7.6.727.43.zip`，SHA-256 `6bb390bddaaff3e75a6a2b1ecafa3f49bf6e4d93747302a6870698fb26285a32`）；解压后的 `miflash_unlock.exe` Authenticode `Valid`，证书指纹 `9CDC9B2694987667CB2B85813E5FFF328ABECEBD`。用户本人完成免责声明、登录与手机端账号绑定，自己点击了应用内的警告确认。
3. 用户再次确认已备份并授权立即解锁后，官方工具对 Bootloader 模式的 `munch` 执行解锁。工具画面显示 **Unlocked successfully**，证据截图 `mi-unlock-success-2026-12-21.png`。
4. 解锁后手机自动重启、数据被清空，Windows 枚举为 `WPD / Redmi K40S`（`VID_2717&PID_FF40`），ADB 调试因此关闭。用户完成全新开机向导并重新开启 USB 调试，ADB 重新在线后复查：`ro.boot.flash.locked=0`、`ro.boot.verifiedbootstate=orange`、`ro.boot.vbmeta.device_state=unlocked`、`ro.secureboot.lockstate=unlocked`。随后重启到 Bootloader 复查：**`unlocked: yes`**、`secure: yes`、`product: munch`、`current-slot: b`、`battery-voltage: 4406`、`anti: 1`。原始输出保存在 `logs/fastboot-unlocked-after-official-unlock.txt` 与 `logs/fastboot-getvar-all-post-unlock.txt`。
5. 解锁后系统仍是 HyperOS `OS1.0.15.0.ULMCNXM`（Android 14，安全补丁 2025-03-01），尚未开始刷固件或 LineageOS。

## P1 下载与校验记录（刷机已取消）

- 已下载到 `downloads/munch-lineageos-23.2-20261214/`：
  - `lineage-23.2-20261214-nightly-munch-signed.zip`：1,419,712,727 字节，SHA-256 `175a8bb68a0154fc0f19ba7243624320c8e05762bb6d0a9d577fae6d57928783`，与官方 API **匹配**。
  - `boot.img`：201,326,592 字节，SHA-256 `0d2a52b1b23ba70a044ad176b447bd12359738c30efa5d18804318cb291fe5eb`，与官方 API **匹配**。
  - `vendor_boot.img`：100,663,296 字节，SHA-256 `cd0774b52fe7c431b8cf606b56f13e29dd4b80ea7dcde95b5c34e768ac28f73b`，与官方 API **匹配**。
  - `copy-partitions-20261011-signed.zip`：4,097 字节，SHA-256 `98634a47553f4424642e269fd0e47713358266cd23e5797b4b27b8325be91103`（LineageOS 官方工具地址下载；官方页面未给独立哈希）。
- 曾通过用户提供的代理 `http://192.168.3.251:8888` 分段并行下载官方固件更新页链接的 `OS1.0.2.0.ULMCNXM` 完整官方包 `miui_MUNCH_OS1.0.2.0.ULMCNXM_6438305cc0_14.0.zip`（5,310,990,817 字节），但用户取消刷机时只下载到约四分之三，**没有完成或校验整包**。已终止全部下载进程并清理未完成的分段，未执行任何固件写入，也未解包使用。
- 已下载官方推荐的开源 `payload-dumper-go 2.1.0`：从 GitHub Releases 下载，压缩包 SHA-256 与发布方 `SHA256SUMS.txt` 匹配，解压至 `downloads/tools/payload-dumper-go-2.1.0/`；同样仅作为准备，没有用于刷机。

## 后续优先级与状态

- **P1 LineageOS：已取消/暂停，未刷入。** Bootloader 已解锁，手机保持在已解锁的原厂 HyperOS；没有写入 LineageOS 或降级固件。若以后恢复，需重新核对官方要求，尤其是当前 `OS1.0.15.0.ULMCNXM` 与要求的 `OS1.0.2.0.ULMCNXM` 之间的版本差异。
- **P2 Ubuntu 26.04.1：未开始。** 先完成 P1，再核查 `munch` 是否存在可用的 26.04.1 移植及安装路径；目前无已验证方案。
- **P3 主线内核移植：未开始。** 等 P1/P2 完成后推进设备树、启动链和内核适配。
