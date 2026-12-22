#!/usr/bin/env bash
set -euo pipefail
export PATH="/usr/lib/llvm-23/bin:$PATH"
SRC=/home/river/k40s/linux-7.3.10
OUT=/home/river/k40s/out/linux-7.3.10-munch-enhance
WS=/mnt/d/GitHub/K40S
cp -f "$WS/kernel/configs/k40s-munch-7.3-enhance.config" "$OUT/.config"
cp -f "$OUT/.config" /home/river/k40s/pre-lean.config
cat "$WS/kernel/configs/k40s-lean.fragment" >> "$OUT/.config"
make -C "$SRC" O="$OUT" ARCH=arm64 LLVM=1 olddefconfig > /tmp/k40s-lean-olddefconfig.log 2>&1
cp -f "$OUT/.config" "$WS/kernel/configs/k40s-munch-7.3.effective.config"
echo "Y=$(grep -c '=y$' "$OUT/.config") M=$(grep -c '=m$' "$OUT/.config") NOTSET=$(grep -c '^# CONFIG_.* is not set' "$OUT/.config")"
echo "--- leftover selected removed symbols"
grep -E '^CONFIG_(CLK_ELIZA|CLK_GLYMUR|CLK_KAANAPALI|CLK_NORD|CLK_SHIKRA|CLK_X1|CLK_HAWI|SM_GCC_8750|IPQ_GCC_5210|IPQ_GCC_9650|PINCTRL_ELIZA|PINCTRL_NORD|PINCTRL_HAWI|PINCTRL_MAILI|SERIAL_8250|MTD=|ACPI=|EFI=|HW_RANDOM_TPM|TCG_TPM|SND_SOC_FSL|HID_PICOLCD|HID_WACOM|USB_VIDEO_CLASS|QCOM_Q6V5_PAS|RTC_DRV_PM8XXX|SM_CAMCC_8250|SM_VIDEOCC_8250|USB_STORAGE|USB_UAS|USB_VIDEO_CLASS_INPUT_EVDEV|CAN_GS_USB)' "$OUT/.config" | head -80
echo "--- warnings in olddefconfig"
grep -iE 'warning|error' /tmp/k40s-lean-olddefconfig.log | head -20 || true
