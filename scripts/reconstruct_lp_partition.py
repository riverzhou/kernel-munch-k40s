#!/usr/bin/env python3
"""Read-only reconstruct an Android dynamic partition from a raw super device.

The JSON metadata is parsed locally from the stock super LP metadata header.
Only reads the block device and writes the requested output file.
Usage:
  reconstruct_lp_partition.py --device /dev/sda29 --metadata lp-a.json \
      --name vendor_a --out /var/tmp/munch-stock/vendor_a.img
"""
import argparse
import json
import os
import sys
import time


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--device", required=True)
    ap.add_argument("--metadata", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    meta = json.load(open(args.metadata, encoding="utf-8"))
    part = next((p for p in meta["partitions"] if p["name"] == args.name), None)
    if part is None:
        raise SystemExit("partition not found: " + args.name)
    total = sum(e[0] for e in part["extents"]) * 512
    print(f"{args.name}: extents={part['extents']} bytes={total}", flush=True)
    fd = os.open(args.device, os.O_RDONLY | os.O_CLOEXEC)
    t0 = time.time()
    done = 0
    chunk = 4 * 1024 * 1024
    try:
        with open(args.out, "wb", buffering=0) as out:
            for nsectors, target_type, target_sector, target_source in part["extents"]:
                if target_type != 0:
                    raise SystemExit("only linear extents supported")
                remain = nsectors * 512
                off = target_sector * 512
                while remain:
                    data = os.pread(fd, min(chunk, remain), off)
                    if not data:
                        raise SystemExit("unexpected EOF at " + str(off))
                    out.write(data)
                    done += len(data)
                    remain -= len(data)
                    off += len(data)
                    if done == total or done % (512 * 1024 * 1024) < chunk:
                        print(f"  {args.name} {done}/{total} ({done * 100 // total}%)", flush=True)
            os.fsync(out.fileno())
    finally:
        os.close(fd)
    print(f"DONE {args.name} bytes={done} seconds={time.time()-t0:.1f}", flush=True)


if __name__ == "__main__":
    main()
