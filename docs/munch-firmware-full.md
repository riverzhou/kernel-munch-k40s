# K40S 本机原厂固件全量归档与 mainline 安装（2026-12-21）

## 两份归档位置

**PC端：** `D:\GitHub\K40S\artifacts\firmware-full\`
- `vendor_a.img`、`vendor_b.img`：从原厂 `super` LP元数据只读重建的完整可挂载EROFS镜像（各约1.05GiB）。
- `odm_a.img`、`odm_b.img`：各128MiB。
- `modem_a.img`：448MiB FAT16，含ADSP/CDSP/SLPI/Venus/IPA/MSM等PIL固件、QCA6390 WiFi、SDX55M Modem及GCFG。
- `dsp_a.img`：64MiB ext4，含ADSP/CDSP/SDSP用户空间DSP库。
- `bluetooth_a.img`：1MiB FAT，含htbtfw20.tlv/htnv20.bin等。
- `extracted/`：从EROFS/FAT/ext4解出的实际文件：`vendor-firmware/`、`modem-image/`、`dsp/`、`bluetooth-image/`、`odm-etc/`。
- `munch-stock-firmware-files.tar.zst`（约129MB，SHA-256 `e68bd489a4cea1bb2d4f235e7e3cac2822df7addfeb8383d7be00954e9d4e580`）：上述实际文件打包。
- `prepared/usr/lib/firmware/`及 `munch-mainline-firmware-prepared-v2.tar.zst`（约18MB SHA-256 `660fc79013aa749a53e234b2c073a06ce0817e5d2e3854abf7c802e4682c06f3`）：mainline可直接用的布局，解到`/`只会写`/usr/lib/firmware`，**不再含顶层`/lib`**。
- LP元数据/解析清单在`artifacts/firmware-full/lp-metadata-*.json`及`super-head-32MiB.bin`；原始super留在手机 `/dev/sda29`，没有再次写它。

**手机端（Ubuntu根fs）：**
- `/var/tmp/munch-stock/`：`vendor_a/b.img`、`odm_a/b.img`、`modem_a/b.img`、`dsp_a/b.img`、`bluetooth_a/b.img`（A/B均保存），各样张归档、`lp-a/b.json`、`sha256-*.txt`。
- `/opt/munch-firmware/`：解出的原厂文件树（1549个文件，`vendor-firmware/`、`modem-image/`、`dsp/`、`bluetooth-image/`、`odm-etc/`），与PC的`extracted/`同源归档；手机归档sha与PC归档一致。
- `/usr/lib/firmware/`（通过`/lib -> usr/lib`访问）：已安装并校验的mainline运行固件。

## 为什么 vendor A/B “不一样”，该用哪个

这是从原厂`super` **只读**解析LP元数据得出的原始结果：

- `vendor_a.img`大小1,127,698,432字节；`vendor_b.img`大小1,127,686,144字节，A比B长12,288字节。
- 两者在super中的物理起始扇区相同：`target_data=12613632`个512B扇区；LP将同一物理vendor内容暴露给A/B两个逻辑名字，只有末尾长度不同。
- 实测共同前缀1,127,686,144字节 **逐字节完全相同**：`cmp`返回0，两者共同前缀SHA-256都是 **`8c2e52e2fe2aee06b252ae822b23ff2b7bc5b0a525c74cf0a29d9fb0a26f10d2`**。该值也就是完整`vendor_b.img`的SHA-256。
- A额外12,288字节仅末尾含AVB footer（`AVBf`，13个非零字节），主体不是另一套文件系统；EROFS超级块两者都是266,852块、UUID/root nid/check一致，`fsck.erofs`均exit0。
- 因此 **B是原厂此前实际运行的槽（原`ro.boot.slot_suffix=_b`），作为原厂基线首选**；A只是同一payload的长度/padding与AVB封装差异，实际可提取文件内容不成另一版本。保留A作备份/核对，不因哈希不同就混用或恐慌。
- `odm_a/b.img`哈希都为`04e813b1d73327cd8cc888f92485145b3a5c1bb0cfb25e0ba78d3df8c88a0653`。
- 静态固件A/B哈希分别一致：`modem_a/b` `5cb660a387989f465fd46124ad367abac957e226d3e75959c58f2bb607b996ca`；`dsp_a/b` `94b2c2075a513437235d57c7a7eb2e7f50f4d92328bb1f94dc2351f5459f2243`；`bluetooth_a/b` `61ba2727e7b058fb6e27989634ab9c4a761d50ffc641015cdd6caae65e77f313`。

## 实际原厂munch固件发现（非alioth下载）

- GPU：`a650_gmu.bin`41548B、`a650_sqe.fw`31632B、split `a650_zap.mdt/.b00/.b01/.b02/.elf`。已拼接为`a650_zap.mbn`15396B，GMU/SQE放到`qcom/`，zap放到`qcom/sm8250/xiaomi/munch/`。
- DSP远程处理器：原厂`modem`FAT内 `adsp.mdt+.b00..b18`、`cdsp.mdt+.b00..b11(缺号跳过)`、`slpi.mdt+.b00..b20`、`venus.mdt+...`、`ipa_fws`（实际在vendor firmware）。已正确数值排序拼接为单`.mbn`，安装到`qcom/sm8250/xiaomi/munch/`：
  - `adsp.mbn`21,077,688B；`cdsp.mbn`6,078,910B；`slpi.mbn`7,890,244B；`venus.mbn`946,028B；`ipa_fws.mbn`33,928B。
  - 同目录安装原厂`adspr.jsn/adspua.jsn/cdspr.jsn/slpir.jsn/slpius.jsn`及`CAMERA_ICP.elf`。
- 触觉：`awinic/aw8697_haptic.bin`3622B（原厂`vendor/firmware/aw8697_haptic.bin`）。
- WiFi QCA6390原厂文件在`modem-image/qca6390/`：`amss20.bin`4.3MB、`m3.bin`、`regdb.bin`、`Data.msc`、`bdwlan.*`、`bd_l10a/l11r/l11rgl/l11rin*.elf`（本机面板/板型L11R相关）。原始文件手机 `/opt/munch-firmware/modem-image/qca6390` 与PC extracted均有；**还没转换成ath11k mainline的最终`ath11k/QCA6390/hw2.0`加载布局，也还没验证WiFi驱动**。
- Modem SDX55M原厂文件在`modem-image/sdx55m/`：`qdsp6sw.mbn`80MB、sbl1、xbl config、tz等；`modem_pr`含运营商mcfg等。尚未做mainline MHI/QRTR适配。
- 触控/扬声器等可能还需driver firmware，原厂`vendor/firmware`当前未发现FT8756/CS35L41 DSP独立文件；后续结合原厂`product/system`和驱动需求继续核对，不凭空猜。

## 校验与一次安装事故修复

- 手机端运行`cd /; sha256sum -c /SHA256SUMS`：15个文件全部`OK`。证据`artifacts/enhancement-round/firmware-install-verified.txt`。
- 第一次准备的tar曾含顶层`lib/firmware/...`。在Ubuntu根解到`/`时，把合并usr根的`/lib -> usr/lib`符号链接替换为真实目录，导致新进程找不到动态加载器（原始固件/现有内核没坏）。已在`kernel/initramfs/k40s-disk-init`加入精确自愈（只在该异常布局时把`/sysroot/lib/firmware`迁到`/sysroot/usr/lib/firmware`并恢复`/lib -> usr/lib`），重打包initramfs并写入已授权slot a，重启后系统恢复：`/lib -> usr/lib`、systemd running、SSH可用、固件哈希全OK。
- **以后安装任何归档只用修复后的`prepared-v2.tar.zst`（路径`usr/lib/firmware/...`），或在`tar -C /`前用`--no-overwrite-dir`并确认不含`lib`目录条目。** PC端旧危险归档已删除；手机旧归档仅留作事故证据，不再用于解包。
- 最新自愈启动镜像：`artifacts/rootfs/slot-a-disk/boot_a...img` SHA-256 `6e9def20a25f0bc39b38b7d67e44e64a0fd480ffb7df501e003f33ce578a9806`；`vendor_boot_a...img` SHA `feb54da5b9074bbeb3a6b594b36448f290fce882f52213c92649af09c6217594`；initramfs gz SHA `971eced38b46e96bbd733b9344e82676a6c6db27f7a0da7c233ddf850bee3148`。
- 安装后重启dmesg尚未出现a650/adreno probe日志，因为当前DTB仍指`qcom/sm8250/xiaomi/alioth/a650_zap.mbn`且GPU/显示DTS仍需修正；固件已到位并不等于驱动已点亮。
