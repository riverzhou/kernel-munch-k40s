#!/usr/bin/env bash
set -u
echo "=== UNAME"
uname -a
echo "=== ARCHIVE"
A=/mnt/d/GitHub/K40S/artifacts/rootfs/k40s-ubuntu-26.04.1-disk-initramfs-audio.cpio.gz
ls -lh "$A"
gzip -dc "$A" | cpio -itv 2>/dev/null > /tmp/k40s-audio-initramfs-list.txt
wc -l /tmp/k40s-audio-initramfs-list.txt
echo "=== NON-FIRMWARE-ENTRIES"
awk '{print $9}' /tmp/k40s-audio-initramfs-list.txt | grep -v '^lib/firmware/' | head -50
echo "=== FIRMWARE-FILES"
awk '{print $9}' /tmp/k40s-audio-initramfs-list.txt | grep '^lib/firmware/' | sort | head -80
echo "=== BIG"
sort -k5 -nr /tmp/k40s-audio-initramfs-list.txt | head -15
echo "=== CONFIG-COUNTS"
CFG=/home/river/k40s/out/linux-7.3.10-munch-enhance/.config
echo "CONFIG_LINES=$(wc -l < "$CFG")"
echo "SET=$(grep -c '^CONFIG_' "$CFG")"
echo "Y=$(grep -c '=y$' "$CFG")"
echo "M=$(grep -c '=m$' "$CFG")"
echo "NOTSET=$(grep -c '^# CONFIG_.* is not set' "$CFG")"
ls -lh /home/river/k40s/out/linux-7.3.10-munch-enhance/arch/arm64/boot/Image
echo "=== BUILTIN-BY-DIR"
sed 's|^kernel/||' /home/river/k40s/out/linux-7.3.10-munch-enhance/modules.builtin | cut -d/ -f1-3 | sort | uniq -c | sort -nr | head -30
echo "=== MODULE-BY-DIR"
sed 's|^kernel/||' /home/river/k40s/out/linux-7.3.10-munch-enhance/modules.order | sed 's|\.ko$||' | cut -d/ -f1-3 | sort | uniq -c | sort -nr | head -30
echo "=== OUT-CONFIG-DIFF"
diff -u /mnt/d/GitHub/K40S/kernel/configs/k40s-munch-7.3.effective.config "$CFG" | head -100 || true
echo "=== SOURCE-DIFF-DRIVERS"
diff -qr /mnt/d/GitHub/linux-7.3.10/drivers /home/river/k40s/linux-7.3.10/drivers 2>/dev/null | grep -v '^Only in /mnt/d' | head -30 || true
echo "=== SOURCE-DIFF-SOUND"
diff -qr /mnt/d/GitHub/linux-7.3.10/sound /home/river/k40s/linux-7.3.10/sound 2>/dev/null | head -30 || true
