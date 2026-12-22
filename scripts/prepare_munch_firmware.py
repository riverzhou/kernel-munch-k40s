#!/usr/bin/env python3
"""Build a mainline Linux /lib/firmware tree from the stock munch dump.

Source is the extracted stock firmware data, never an alioth download.
PIL split images (.mdt + .bNN sections) are concatenated into the single .mbn
blob consumed by the mainline remoteproc drivers.
"""
import argparse
import glob
import os
import re
import shutil
from pathlib import Path


def concat_pil(src: Path, stem: str) -> bytes:
    mdt = src / f"{stem}.mdt"
    if not mdt.is_file():
        raise FileNotFoundError(mdt)
    sections = []
    for path in src.glob(f"{stem}.b*"):
        suffix = path.name[len(stem) + 1 :]
        if re.fullmatch(r"b[0-9a-fA-F]+", suffix):
            sections.append((int(suffix[1:], 16), path))
    data = bytearray(mdt.read_bytes())
    for _, path in sorted(sections):
        data.extend(path.read_bytes())
    print(f"PIL {stem}: {len(data)} bytes ({len(sections)} sections)")
    return bytes(data)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True, type=Path)
    ap.add_argument("--output", required=True, type=Path)
    a = ap.parse_args()
    src, out = a.source, a.output
    vendor = src / "vendor-firmware"
    modem = src / "modem-image"
    fw = out / "lib" / "firmware"
    for d in (fw / "qcom", fw / "qcom/sm8250/xiaomi/munch", fw / "awinic"):
        d.mkdir(parents=True, exist_ok=True)
    # GPU: upstream msm/adreno requests these generic GPU blobs.
    for name in ("a650_gmu.bin", "a650_sqe.fw"):
        shutil.copy2(vendor / name, fw / "qcom" / name)
        print("copy", name)
    # munch-specific GPU zap shader.
    (fw / "qcom/sm8250/xiaomi/munch/a650_zap.mbn").write_bytes(
        concat_pil(vendor, "a650_zap")
    )
    # Remote processors from the stock modem image (FAT).
    target = fw / "qcom/sm8250/xiaomi/munch"
    for stem, pil_dir in (
        ("adsp", modem),
        ("cdsp", modem),
        ("slpi", modem),
        ("venus", modem),
        ("ipa_fws", vendor),  # IPA FW lives in vendor/firmware on munch.
    ):
        (target / f"{stem}.mbn").write_bytes(concat_pil(pil_dir, stem))
    for name in ("adspr.jsn", "adspua.jsn", "cdspr.jsn", "slpir.jsn", "slpius.jsn"):
        if (modem / name).is_file():
            shutil.copy2(modem / name, target / name)
            print("copy", name)
    # Other stock accelerators kept in original form for later ports.
    for name in ("CAMERA_ICP.elf",):
        shutil.copy2(vendor / name, target / name)
        print("copy", name)
    if (vendor / "aw8697_haptic.bin").is_file():
        shutil.copy2(vendor / "aw8697_haptic.bin", fw / "awinic/aw8697_haptic.bin")
        print("copy haptic firmware")
    print("prepared firmware files:")
    for p in sorted(fw.rglob("*")):
        if p.is_file():
            print(f"  /{p.relative_to(out)} {p.stat().st_size}")


if __name__ == "__main__":
    main()
