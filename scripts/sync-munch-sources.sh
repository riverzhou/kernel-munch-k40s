#!/usr/bin/env bash
# Sync the modified munch kernel sources from the canonical D: repository into
# the WSL1 ext4 build tree.  Explicit file list avoids touching unrelated
# NTFS case-conflict files or build outputs.
set -euo pipefail
SRC=/mnt/d/GitHub/linux-7.3.10
DST=/home/river/k40s/linux-7.3.10
FILES=(
  arch/arm64/boot/dts/qcom/sm8250-xiaomi-munch.dts
  drivers/pci/controller/dwc/pcie-qcom.c
  drivers/misc/fastrpc.c
  drivers/usb/dwc3/dwc3-qcom-legacy.c
  drivers/usb/typec/tcpm/qcom/qcom_pmic_typec_pdphy.c
  drivers/gpu/drm/msm/adreno/adreno_device.c
  drivers/power/supply/bq27xxx_battery.c
  drivers/bluetooth/hci_qca.c
  drivers/bluetooth/hci_h4.c
  drivers/soundwire/qcom.c
  sound/soc/qcom/qdsp6/q6adm.c
  sound/soc/soc-pcm.c
  sound/soc/codecs/wcd938x.c
  sound/soc/codecs/lpass-rx-macro.c
  sound/soc/codecs/lpass-tx-macro.c
  sound/soc/codecs/lpass-wsa-macro.c
  sound/soc/qcom/qdsp6/q6routing.c
  sound/soc/qcom/qdsp6/q6afe.c
  sound/soc/qcom/qdsp6/q6asm.c
  sound/soc/qcom/qdsp6/q6asm-dai.c
  sound/soc/qcom/sm8250.c
  sound/soc/codecs/tfa9873.c
  sound/soc/codecs/Kconfig
  sound/soc/codecs/Makefile
  drivers/input/touchscreen/munch-ft3658u.c
  drivers/input/touchscreen/munch-touch-protocol.h
  drivers/clk/qcom/dispcc-sm8250.c
  drivers/gpu/drm/msm/msm_fbdev.c
  drivers/gpu/drm/panel/panel-xiaomi-munch-l11r.c
  drivers/power/supply/qcom_smbx.c
  drivers/power/reset/qcom-pon.c
  net/qrtr/ns.c
)
for rel in "${FILES[@]}"; do
  if [ -f "$SRC/$rel" ]; then
    mkdir -p "$(dirname "$DST/$rel")"
    cp -f "$SRC/$rel" "$DST/$rel"
    sed -i 's/\r$//' "$DST/$rel"
  else
    echo "WARN missing $SRC/$rel" >&2
  fi
done
echo "synced ${#FILES[@]} paths"
