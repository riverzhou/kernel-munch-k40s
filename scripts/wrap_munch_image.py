#!/usr/bin/env python3
"""Place the munch arm64 Image at a 2 MiB-aligned physical address.

Qualcomm ABL loads our boot image's kernel at 0xa0080000.  The arm64 kernel
then records ``_text`` 0x80000 bytes past a 2 MiB boundary and warns.  Prepend
0x180000 bytes so that a tiny AArch64 branch at the load address lands the real
Image at 0xa0200000.  The wrapper carries a valid arm64 Image header so the
Android bootloader still recognizes the kernel blob.
"""
import struct
import sys
from pathlib import Path

LOAD_OFFSET = 0x80000          # observed ABL placement inside 2 MiB region
PREFIX = 0x200000 - LOAD_OFFSET  # 0x180000 -> align real _text at +2 MiB


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("usage: wrap_munch_image.py <Image> <wrapped-Image>")
    src = Path(sys.argv[1])
    dst = Path(sys.argv[2])
    real = src.read_bytes()
    if real[0x38:0x3c] != b"ARMd":
        raise SystemExit("not an arm64 Image")
    orig_size = struct.unpack_from("<Q", real, 0x10)[0]
    if orig_size < len(real):
        raise SystemExit("Image header image_size smaller than file")
    out = bytearray(PREFIX) + real
    # Reuse the real Image header fields, but replace the entry sequence with
    # an unconditional branch to the real Image at PREFIX and a NOP.
    out[0:64] = real[0:64]
    struct.pack_into("<I", out, 0, 0x14000000 | (PREFIX >> 2))
    struct.pack_into("<I", out, 4, 0xD503201F)  # NOP
    struct.pack_into("<Q", out, 0x10, PREFIX + orig_size)
    dst.write_bytes(out)
    print(f"{dst}: prefix=0x{PREFIX:x} real_size=0x{len(real):x} "
          f"wrapped_size=0x{len(out):x} image_size=0x{PREFIX + orig_size:x}")
    print(f"branch=0x{0x14000000 | (PREFIX >> 2):08x} -> physical "
          f"0xa0080000+0x{PREFIX:x}=0xa0200000")


if __name__ == "__main__":
    main()
