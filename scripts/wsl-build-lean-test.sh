#!/usr/bin/env bash
set -euo pipefail
export PATH="/usr/lib/llvm-23/bin:$PATH"
SRC=/home/river/k40s/linux-7.3.10
OUT=/home/river/k40s/out/linux-7.3.10-munch-enhance
WS=/mnt/d/GitHub/K40S
ART="$WS/artifacts/enhancement-round/build-lean-test"
mkdir -p "$ART"
# Make smoke kexec non-destructive for the installed -munch-ubuntu modules tree.
sed -i 's/^CONFIG_LOCALVERSION=.*/CONFIG_LOCALVERSION="-munch-ubuntu-lean"/' "$OUT/.config"
make -C "$SRC" O="$OUT" ARCH=arm64 LLVM=1 olddefconfig > "$ART/olddefconfig.log" 2>&1
make -C "$SRC" O="$OUT" ARCH=arm64 LLVM=1 -j16 Image qcom/sm8250-xiaomi-munch.dtb modules > "$ART/build.log" 2>&1
cp -f "$OUT/arch/arm64/boot/Image" "$ART/Image"
cp -f "$OUT/arch/arm64/boot/dts/qcom/sm8250-xiaomi-munch.dtb" "$ART/sm8250-xiaomi-munch.dtb"
cp -f "$OUT/.config" "$ART/config"
ls -lh "$ART/Image" "$ART/sm8250-xiaomi-munch.dtb"
sha256sum "$ART/Image" "$ART/sm8250-xiaomi-munch.dtb" | tee "$ART/SHA256SUMS.txt"
