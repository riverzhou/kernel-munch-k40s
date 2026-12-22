#!/usr/bin/env bash
# Package Android header-v3 boot + vendor_boot images for a staged A/B slot test.
# These are intentionally written only to an INACTIVE slot by the caller.
set -euo pipefail
WORKSPACE="${WORKSPACE:-/mnt/d/GitHub/K40S}"
BUILD="${BUILD:-$WORKSPACE/artifacts/build/linux-7.3.10-munch-refcfg}"
INITRAMFS="${INITRAMFS:-$WORKSPACE/artifacts/bringup/k40s-debug-initramfs.cpio.gz}"
MKBOOTIMG="${MKBOOTIMG:-/mnt/d/GitHub/baredroid-munch-community-ref/mkbootimg.py}"
OUTDIR="${OUTDIR:-$WORKSPACE/artifacts/bringup/slot-a-test}"
KERNEL="$BUILD/Image"
DTB="$BUILD/sm8250-xiaomi-munch.dtb"
# Render GPU and display DPU as separate DRM devices (verified approach for this
# GPU/display bring-up). This lets fbcon/DSI display initialize even if the GPU
# render component is unavailable.
# irqchip.gicv3_nolpi=1: SM8250 has no GIC ITS node; disable LPI probing.
# earlycon is omitted because ACPI support is disabled and the regular console
# already covers ttyMSM0 and tty0.
CMDLINE="console=tty0 console=ttyMSM0,115200 androidboot.hardware=qcom androidboot.slot_suffix=_a root=/dev/sda34 rw rootwait rootfstype=ext4 swiotlb=2048 loop.max_part=7 loglevel=7 ignore_loglevel systemd.journald.forward_to_console=1 msm.separate_gpu_kms=1 logo.nologo irqchip.gicv3_nolpi=1"
test -s "$KERNEL" && test -s "$DTB" && test -s "$INITRAMFS" && test -s "$MKBOOTIMG"
mkdir -p "$OUTDIR"

python3 "$MKBOOTIMG" \
    --header_version 3 \
    --os_version 14.0.0 \
    --os_patch_level 2025-01 \
    --kernel "$KERNEL" \
    --ramdisk "$INITRAMFS" \
    --pagesize 4096 \
    -o "$OUTDIR/boot_a_linux-7.3.10-munch.img"

python3 "$MKBOOTIMG" \
    --header_version 3 \
    --pagesize 4096 \
    --base 0 \
    --kernel_offset 0x8000 \
    --ramdisk_offset 0x1000000 \
    --tags_offset 0x100 \
    --dtb_offset 0x1f00000 \
    --vendor_cmdline "$CMDLINE" \
    --vendor_ramdisk "$INITRAMFS" \
    --dtb "$DTB" \
    --vendor_boot "$OUTDIR/vendor_boot_a_linux-7.3.10-munch.img"

ls -lh "$OUTDIR/"*.img
sha256sum "$OUTDIR/"*.img | tee "$OUTDIR/SHA256SUMS.txt"
