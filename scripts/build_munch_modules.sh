#!/usr/bin/env bash
set -euo pipefail
export PATH="/usr/lib/llvm-23/bin:$PATH"
SRC="${SRC:-/home/river/k40s/linux-7.3.10}"
OUT="${OUT:-/home/river/k40s/out/linux-7.3.10-munch-enhance}"
make -C "$SRC" O="$OUT" ARCH=arm64 LLVM=1 -j16 modules
