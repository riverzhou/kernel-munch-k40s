#!/usr/bin/env bash
# Build the curated K40S disk initramfs inside WSL1.
# Contents: static BusyBox, the init script, mount-point dirs, and only the
# ADSP firmware required by the built-in PAS driver. CDSP is disabled in DTS,
# SLPI was already disabled, and Venus (module) loads its firmware from rootfs.
# No modules, extra firmware, telnetd, DHCP server or debugging shells.
set -euo pipefail
WS=/mnt/d/GitHub/K40S
OLD="$WS/artifacts/rootfs/k40s-ubuntu-26.04.1-disk-initramfs-audio.cpio.gz"
OUT="$WS/artifacts/rootfs/k40s-initramfs-slim.cpio.gz"
MAN="$WS/artifacts/rootfs/k40s-initramfs-slim.manifest.txt"
STAGE=/home/river/k40s/rootfs-work/slim-initramfs-stage

case "$STAGE" in
    /home/river/k40s/rootfs-work/slim-initramfs-stage) ;;
    *) echo "unexpected stage path: $STAGE" >&2; exit 2 ;;
esac
rm -rf -- "$STAGE"
FW=lib/firmware/qcom/sm8250/xiaomi/munch
mkdir -p "$STAGE/bin" "$STAGE/dev" "$STAGE/proc" "$STAGE/sys" "$STAGE/run" "$STAGE/sysroot" "$STAGE/$FW"

# Reuse the exact BusyBox and ADSP firmware bytes that were validated on munch.
(cd "$STAGE" && gzip -dc "$OLD" | cpio -id --no-absolute-filenames --quiet \
    bin/busybox "$FW/adsp.*" "$FW/adspr.jsn" "$FW/adspua.jsn")
chmod 755 "$STAGE/bin/busybox"
ln -s busybox "$STAGE/bin/sh"
install -m 755 "$WS/kernel/initramfs/k40s-disk-init" "$STAGE/init"

# Keep directory modes explicit and the archive reproducible.
chmod 755 "$STAGE" "$STAGE/bin" "$STAGE/dev" "$STAGE/proc" "$STAGE/sys" "$STAGE/run" "$STAGE/sysroot"
find "$STAGE/$FW" -type f -exec chmod 644 {} +
(cd "$STAGE" && find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 --reproducible --quiet | gzip -n -9 > "$OUT")
chmod 644 "$OUT"
gzip -dc "$OUT" | cpio -itv --quiet > "$MAN" 2>&1
sha256sum "$OUT" | tee -a "$MAN"
echo "entries: $(wc -l < "$MAN")"
ls -lh "$OUT"
