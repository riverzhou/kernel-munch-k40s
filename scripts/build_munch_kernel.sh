#!/usr/bin/env bash
# Build Linux 7.3.10 for Xiaomi Redmi K40S (munch) inside WSL1.
# Usage: wsl.exe -d Ubuntu-26.04 -- bash /mnt/d/GitHub/K40S/scripts/build_munch_kernel.sh
set -euo pipefail

export PATH="/usr/lib/llvm-23/bin:$PATH"
WORKSPACE="${WORKSPACE:-/mnt/d/GitHub/K40S}"
SRC="${SRC:-/home/river/k40s/linux-7.3.10}"
OUT="${OUT:-/home/river/k40s/out/linux-7.3.10-munch}"
JOBS="${JOBS:-16}"
BASE_CONFIG="${BASE_CONFIG:-$WORKSPACE/kernel/configs/k40s-munch-baredroid-6.19.base.config}"
ARTIFACT_DIR="${ARTIFACT_DIR:-$WORKSPACE/artifacts/build/linux-7.3.10-munch}"

echo "== K40S munch Linux 7.3.10 build =="
echo "source: $SRC"
echo "output: $OUT"
echo "workspace: $WORKSPACE"
command -v clang
clang --version | head -n 1
test -f "$SRC/Makefile"
if git -C "$SRC" rev-parse --git-dir >/dev/null 2>&1; then
    git -C "$SRC" rev-parse --is-shallow-repository | grep -qx false
else
    echo "note: source is the checksummed official v7.3.10 tarball bootstrap (no .git)"
fi

mkdir -p "$OUT"
cp "$BASE_CONFIG" "$OUT/.config"
cat "$WORKSPACE/kernel/configs/k40s-munch.fragment" >> "$OUT/.config"
# Optional feature fragment, e.g. k40s-enhancement.fragment for display/USB.
if [ -n "${EXTRA_FRAGMENT:-}" ]; then
    test -f "$EXTRA_FRAGMENT"
    cat "$EXTRA_FRAGMENT" >> "$OUT/.config"
fi

MAKE=(make -C "$SRC" O="$OUT" ARCH=arm64 LLVM=1)
"${MAKE[@]}" olddefconfig

echo "== effective compiler/config checks =="
grep -E '^CONFIG_(CC_IS_CLANG|CC_VERSION_TEXT|LOCALVERSION|DEBUG_INFO_NONE|USB_CONFIGFS|USB_CONFIGFS_RNDIS|USB_CONFIGFS_ECM|USB_F_RNDIS|USB_F_ECM|USB_DWC3_QCOM|SCSI_UFS_QCOM|PINCTRL_SM8250)=' "$OUT/.config" || true
test "$(grep -c '^CONFIG_CC_IS_CLANG=y$' "$OUT/.config")" -eq 1
for required in CONFIG_USB_CONFIGFS=y CONFIG_USB_CONFIGFS_RNDIS=y CONFIG_USB_F_RNDIS=y CONFIG_USB_U_ETHER=y CONFIG_USB_LIBCOMPOSITE=y CONFIG_USB_DWC3_QCOM=y CONFIG_SCSI_UFS_QCOM=y CONFIG_PINCTRL_SM8250=y CONFIG_QCOM_RPMH=y CONFIG_REGULATOR_QCOM_RPMH=y CONFIG_SERIAL_QCOM_GENI_CONSOLE=y; do
    grep -qx "$required" "$OUT/.config" || { echo "missing required config: $required"; exit 2; }
done
cp "$OUT/.config" "$WORKSPACE/kernel/configs/k40s-munch-7.3.effective.config"

echo "== compiling Image + munch DTB with Clang/LLVM 23 =="
"${MAKE[@]}" -j"$JOBS" Image qcom/sm8250-xiaomi-munch.dtb

echo "== build artifacts =="
mkdir -p "$ARTIFACT_DIR"
ls -lh "$OUT/arch/arm64/boot/Image" "$OUT/arch/arm64/boot/dts/qcom/sm8250-xiaomi-munch.dtb"
file "$OUT/arch/arm64/boot/Image" "$OUT/arch/arm64/boot/dts/qcom/sm8250-xiaomi-munch.dtb"
cp -f "$OUT/arch/arm64/boot/Image" "$ARTIFACT_DIR/Image"
cp -f "$OUT/arch/arm64/boot/dts/qcom/sm8250-xiaomi-munch.dtb" "$ARTIFACT_DIR/sm8250-xiaomi-munch.dtb"
cp -f "$OUT/.config" "$ARTIFACT_DIR/config"
if git -C "$SRC" rev-parse --git-dir >/dev/null 2>&1; then
    git -C "$SRC" describe --always --dirty > "$ARTIFACT_DIR/git-describe.txt"
else
    echo "tarball-sha256:$(sha256sum "$WORKSPACE/artifacts/build/linux-7.3.10.tar.xz" | awk '{print $1}')" > "$ARTIFACT_DIR/git-describe.txt"
fi
clang --version > "$ARTIFACT_DIR/compiler-version.txt"
sha256sum "$ARTIFACT_DIR/Image" "$ARTIFACT_DIR/sm8250-xiaomi-munch.dtb" > "$ARTIFACT_DIR/SHA256SUMS.txt"
cat "$ARTIFACT_DIR/SHA256SUMS.txt"
