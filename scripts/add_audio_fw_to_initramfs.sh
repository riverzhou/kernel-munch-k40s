#!/usr/bin/env bash
set -euo pipefail
STAGE=/home/river/k40s/rootfs-work/disk-initramfs-stage
SRC=/mnt/d/GitHub/K40S/artifacts/firmware-full/extracted/modem-image
FW="$STAGE/lib/firmware/qcom/sm8250/xiaomi/munch"
rm -rf "$FW"
mkdir -p "$FW"
for n in adsp cdsp slpi venus; do
    cp "$SRC/$n.mdt" "$FW/$n.mbn"
    cp "$SRC/$n.b"* "$FW/"
done
cp "$SRC"/*.jsn "$FW/" 2>/dev/null || true
cd "$STAGE"
find . -print0 | cpio --null -o -H newc 2>/dev/null | gzip -9 > /mnt/d/GitHub/K40S/artifacts/rootfs/k40s-ubuntu-26.04.1-disk-initramfs-audio.cpio.gz
ls -lh /mnt/d/GitHub/K40S/artifacts/rootfs/k40s-ubuntu-26.04.1-disk-initramfs-audio.cpio.gz
sha256sum /mnt/d/GitHub/K40S/artifacts/rootfs/k40s-ubuntu-26.04.1-disk-initramfs-audio.cpio.gz
