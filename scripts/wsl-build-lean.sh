#!/usr/bin/env bash
set -euo pipefail
export PATH="/usr/lib/llvm-23/bin:$PATH"
SRC=/home/river/k40s/linux-7.3.10
OUT=/home/river/k40s/out/linux-7.3.10-munch-enhance
WS=/mnt/d/GitHub/K40S/artifacts/enhancement-round
mkdir -p "$WS/build-lean"
make -C "$SRC" O="$OUT" ARCH=arm64 LLVM=1 olddefconfig > "$WS/build-lean/olddefconfig.log" 2>&1
make -C "$SRC" O="$OUT" ARCH=arm64 LLVM=1 -j16 Image qcom/sm8250-xiaomi-munch.dtb modules > "$WS/build-lean/build.log" 2>&1
cp -f "$OUT/arch/arm64/boot/Image" "$WS/build-lean/Image"
cp -f "$OUT/arch/arm64/boot/dts/qcom/sm8250-xiaomi-munch.dtb" "$WS/build-lean/sm8250-xiaomi-munch.dtb"
cp -f "$OUT/.config" "$WS/build-lean/config"
cp -f "$WS/build-lean/config" /mnt/d/GitHub/K40S/kernel/configs/k40s-munch-7.3.effective.config
ls -lh "$WS/build-lean/Image" "$WS/build-lean/sm8250-xiaomi-munch.dtb"
sha256sum "$WS/build-lean/Image" "$WS/build-lean/sm8250-xiaomi-munch.dtb" | tee "$WS/build-lean/SHA256SUMS.txt"
