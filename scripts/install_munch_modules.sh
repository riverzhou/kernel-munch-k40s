#!/usr/bin/env bash
set -euo pipefail
export PATH="/usr/lib/llvm-23/bin:$PATH"
SRC="${SRC:-/home/river/k40s/linux-7.3.10}"
OUT="${OUT:-/home/river/k40s/out/linux-7.3.10-munch-enhance}"
STAGE="${STAGE:-/home/river/k40s/modules-install}"
ART="${ART:-/mnt/d/GitHub/K40S/artifacts/enhancement-round}"
rm -rf "$STAGE"
mkdir -p "$STAGE"
make -C "$SRC" O="$OUT" ARCH=arm64 LLVM=1 INSTALL_MOD_PATH="$STAGE" INSTALL_MOD_STRIP=1 modules_install > "$ART/modules-install.log" 2>&1
rm -f "$STAGE"/lib/modules/*/build "$STAGE"/lib/modules/*/source
du -sh "$STAGE"/lib/modules/*
(cd "$STAGE" && tar czf "$ART/modules-7.3.10-munch-ubuntu.tar.gz" lib/modules)
tail -5 "$ART/modules-install.log"
ls -lh "$ART/modules-7.3.10-munch-ubuntu.tar.gz"
