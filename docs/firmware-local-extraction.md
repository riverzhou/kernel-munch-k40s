# 从 K40S 本机提取固件/原始启动分区（2026-12-21）

## 结论

**可以，不必为了拿原厂镜像先下载整套ROM。** 原厂 Android 的普通 `adb shell`（uid shell）拒绝访问 `/vendor/firmware_mnt`、`/proc/partitions`。但本机已有 slot a 的 Linux 7.3.10 root 调试内核：启动它后可 `uid=0` 读取原始 UFS 块设备，把需要的分区只读 `dd` 出来，经 RNDIS HTTP 拉回 PC。已实际验证并提取原厂 slot b 启动链四件套。

## 已完成的本机提取

1. 原厂 Android 在 slot b 正常时，用 `adb reboot bootloader`，仅 `fastboot --set-active=a`，重启进入我们的 root debug initramfs。RNDIS网卡+ACM串口工作。
2. root shell：`id`为uid=0 gid=0；`/proc/partitions`列出 UFS 多个LUN。内核原生块设备为 `/dev/sda`（GPT34项，含super/userdata/persist等）、`/dev/sdb`、`/dev/sdc`、`/dev/sdd`、`/dev/sde`（GPT65项，含boot_a/b、vendor_boot_a/b、dtbo_a/b、modem_a/b、xbl/abl等大多固件）、`/dev/sdf`（modemst/fsg等）。逻辑扇区4096字节。
3. `dd if=/dev/sda bs=4096 count=34 ...`等导出各磁盘GPT；gzip→base64/serial只读查看，随后在手机tmpfs `/tmp/www` 放gzip文件，用BusyBox `httpd -p8080 -h /tmp/www`，Windows `curl --noproxy '*' http://169.254.42.1:8080/...`经RNDIS HTTP取回。未挂载原厂分区、未写任何手机分区。
4. 从 `/dev/sde` 用 `dd bs=4096 skip=<first_lba> count=<sectors>`只读导出当前原厂slot b：

| 分区 | sde GPT index | 起始LBA | 扇区数 | 原始大小 | 原始镜像 SHA-256 |
| --- | --- | --- | --- | --- | --- |
| boot_b | 37 | 393654 | 49152 | 201,326,592 (192MiB) | `c2611fe763b25f007fe638c9d8ee1a82cf7f5dbf077c52fa5161510a15f2c511` |
| vendor_boot_b | 49 | 460390 | 24576 | 100,663,296 (96MiB) | `a5d0bafe80d6beaf95fcf8b30d05ef845e06349ed437aaad27e7b23b8d0abeb4` |
| dtbo_b | 43 | 443446 | 8192 | 33,554,432 (32MiB) | `69634ba4cd8c47a7ade2ad22d70c36a173a8e2bf7e6746c0d5960765fc6e9bf0` |
| vbmeta_b | 42 | 443414 | 32 | 131,072 (128KiB) | `f65ec1535c26b6d66a113e59e341e7cb943969d95fbc215393f45da5aab7e9ce` |

- PC保存位置 `artifacts/firmware-local/{boot_b,vendor_boot_b,dtbo_b,vbmeta_b}-stock.img`，以及从手机拉回的 `.img.gz`压缩件。`stock-slot-b-SHA256SUMS.txt`记录哈希。
- 校验：boot_b magic `ANDROID!`、header version3、kernel_size50,628,624、ramdisk18,670,984、os version13.0.0；vendor_boot_b magic `VNDRBOOT`；dtbo magic`0xd7b7ab1e`；vbmeta魔数`AVB0`。这些是原厂未修改slot b分区，均与本机原厂Android `OS1.0.15.0.ULMCNXM`对应。
- 手机端提取日志 `artifacts/bringup/root-extract-stock-b.txt`；HTTP/RNDIS头见 `artifacts/bringup/http-fetch-headers.txt`。

## GPT清单与敏感信息边界

- `artifacts/firmware-local/sd{a,b,c,d,e,f}-gpt.bin.gz/.bin`为各UFS LUN前34x4096字节GPT原始导出；`sd?-gpt-partitions.tsv`为解析后的index/name/起始LBA/sectors/bytes。
- 全量分区映射只在本地，不把IMEI、efs/modemst校准内容、persist或userdata输出到回复。未提取persist/persistbak/modemst/fsg/fsc/userdata等敏感校准/用户数据分区。
- sde含 `modem_a/b`、xbl/tz/hyp/aop/abl等；如需恢复/研究，可按清单本地读取，但不要随意刷写bootloader或校准分区。

## 尚未做但可行的部分：Android vendor 固件 blobs

- 高通/小米GPU Zap、ADSP/CDSP/SLPI、Venus、QCA6390/WiFi board、Modem等主要运行时固件在Android dynamic partition（产品/odm/vendor等），都属于 `sda` 的 **`super`**: index29，起始LBA679936，sectors2228224，原始大小 **9,126,805,504 bytes（8.5GiB）**。`vbmeta_system_a/b`也在sda；boot_a/b等静态启动镜像则在sde。
- 本机root可读 `/dev/sda`，所以可从本机提取super到PC：只读dd该范围→gzip/HTTP（或直接流式）→PC用 `lpunpack`（AOSP工具）解析super内逻辑分区→只取 vendor/odm 下 `/firmware*` 所需文件。也可直接在root环境用设备mapper方式挂只读，但需相应工具。当前尚未dump整份9GB super（没必要为回答可行性先占大量RAM/磁盘）；路径/偏移已确认。
- 直接从本机取vendor blobs的优势：与当前 `OS1.0.15.0.ULMCNXM`固件精确匹配、无需大ROM下载。局限：只包含运行固件/配置文件，不包含源码；部分固件是split `.mdt/.bNN`，mainline remoteproc可能需要合并为 `.mbn`；许可/再分发仍受厂商条款约束，仅作本机移植使用前需核对。

## 当前手机状态

- 提取结束后已由用户物理进入 FASTBOOT，`fastboot --set-active=b`并重启，原厂 Android 正常：`sys.boot_completed=1`、slot `_b`、HyperOS `OS1.0.15.0.ULMCNXM`、原厂内核4.19.157。记录 `artifacts/bringup/slot-a-flash.log`尾部。
- slot a仍是我们最终Linux7.3.10调试镜像、dtbo_a为空；原slot a原厂内容已被覆盖，不能从slot a本体恢复；但现有原厂slot b的四件套镜像已备份到PC，它们可作为同型号同固件恢复slot a的候选（未经用户新授权不写回）。
