#!/usr/bin/env bash
# Package the newly built Linux 7.3.10 Image + munch DTB + diagnostic initramfs
# as an Android header-v0 single boot image for non-destructive `fastboot boot`.
# Run inside WSL1; mkbootimg.py is from the pinned BareDroid reference clone.
set -euo pipefail

WORKSPACE="${WORKSPACE:-/mnt/d/GitHub/K40S}"
BUILD="${BUILD:-$WORKSPACE/artifacts/build/linux-7.3.10-munch}"
INITRAMFS="${INITRAMFS:-$WORKSPACE/artifacts/bringup/k40s-debug-initramfs.cpio.gz}"
MKBOOTIMG="${MKBOOTIMG:-/mnt/d/GitHub/baredroid-munch-community-ref/mkbootimg.py}"
OUT="${OUT:-$WORKSPACE/artifacts/bringup/linux-7.3.10-munch-single-boot.img}"
KERNEL="$BUILD/Image"
DTB="$BUILD/sm8250-xiaomi-munch.dtb"
CMDLINE="console=tty0 console=ttyMSM0,115200 earlycon androidboot.hardware=qcom root=/dev/sda34 rw rootwait rootfstype=ext4 swiotlb=2048 loop.max_part=7 loglevel=7 ignore_loglevel systemd.journald.forward_to_console=1"

test -s "$KERNEL"
test -s "$DTB"
test -s "$INITRAMFS"
test -s "$MKBOOTIMG"
file "$KERNEL" "$DTB" "$INITRAMFS"
mkdir -p "$WORKSPACE/artifacts/bringup"

APPENDED="$WORKSPACE/artifacts/bringup/linux-7.3.10-munch-Image-dtb"
cat "$KERNEL" "$DTB" > "$APPENDED"

python3 "$MKBOOTIMG" \
    --header_version 0 \
    --pagesize 4096 \
    --base 0 \
    --kernel_offset 0x8000 \
    --ramdisk_offset 0x1000000 \
    --tags_offset 0x100 \
    --cmdline "$CMDLINE" \
    --kernel "$APPENDED" \
    --ramdisk "$INITRAMFS" \
    -o "$OUT"

ls -lh "$OUT" "$APPENDED"
sha256sum "$OUT" "$APPENDED" "$INITRAMFS" > "$WORKSPACE/artifacts/bringup/SHA256SUMS.txt"
cat "$WORKSPACE/artifacts/bringup/SHA256SUMS.txt"
python3 "$(dirname "$MKBOOTIMG")/unpack_bootimg.py" --boot_img "$OUT" --out "$WORKSPACE/artifacts/bringup/packaged-inspect" >/dev/null
echo "PACKAGED_OK"
