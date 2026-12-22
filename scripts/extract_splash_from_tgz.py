#!/usr/bin/env python3
"""Stream a fastboot-ROM .tgz on stdin and extract only images/splash.img."""
import hashlib
import os
import sys
import tarfile

out_path = sys.argv[1]
os.makedirs(os.path.dirname(out_path), exist_ok=True)
seen = 0
with tarfile.open(fileobj=sys.stdin.buffer, mode='r|gz') as tf:
    for member in tf:
        seen += 1
        if member.name.endswith('/splash.img') or member.name == 'splash.img':
            print(f'FOUND {member.name} size={member.size} after {seen} entries', flush=True)
            src = tf.extractfile(member)
            h = hashlib.sha256()
            total = 0
            with open(out_path + '.part', 'wb') as dst:
                while True:
                    chunk = src.read(1024 * 1024)
                    if not chunk:
                        break
                    dst.write(chunk)
                    h.update(chunk)
                    total += len(chunk)
            os.replace(out_path + '.part', out_path)
            print(f'EXTRACTED bytes={total} sha256={h.hexdigest()}', flush=True)
            break
        if seen <= 40 or seen % 10 == 0:
            print(f'{seen}: {member.name} {member.size}', flush=True)
    else:
        print(f'NOT FOUND after {seen} entries', flush=True)
        sys.exit(2)
