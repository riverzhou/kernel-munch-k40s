#!/usr/bin/env python3
"""Download a parallel byte-range prefix of the Xiaomi fastboot tgz and scan
the gzip/tar stream for images/splash.img without fetching the full 6 GB."""
import concurrent.futures
import gzip
import hashlib
import io
import os
import sys
import tarfile
import threading
import time
import urllib.request

URL = os.environ.get(
    'ROM_URL',
    'https://bn.d.miui.com/OS1.0.15.0.ULMCNXM/'
    'munch_images_OS1.0.15.0.ULMCNXM_20260306.0000.00_14.0_cn_2f6342532f.tgz')
PREFIX = os.environ.get(
    'ROM_PREFIX',
    r'D:\GitHub\K40S\artifacts\enhancement-round\munch_tgz_prefix.bin')
OUT = os.environ.get(
    'ROM_SPLASH_OUT',
    r'D:\GitHub\K40S\artifacts\enhancement-round\stock-splash.img')
CHUNK = 2 * 1024 * 1024
WORKERS = 16
write_lock = threading.Lock()


def fetch_range(start, end):
    req = urllib.request.Request(URL, headers={
        'Range': f'bytes={start}-{end}',
        'User-Agent': 'Mozilla/5.0',
    })
    with urllib.request.urlopen(req, timeout=120) as r:
        data = r.read()
    if len(data) != end - start + 1:
        raise RuntimeError(f'short range {start}-{end}: {len(data)}')
    return start, data


def download_prefix(size):
    os.makedirs(os.path.dirname(PREFIX), exist_ok=True)
    fd = os.open(PREFIX, os.O_RDWR | os.O_CREAT | getattr(os, 'O_BINARY', 0), 0o644)
    try:
        os.ftruncate(fd, size)
        ranges = [(i, min(i + CHUNK - 1, size - 1))
                  for i in range(0, size, CHUNK)]
        done = 0
        t0 = time.time()
        with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as ex:
            futs = [ex.submit(fetch_range, a, b) for a, b in ranges]
            for fut in concurrent.futures.as_completed(futs):
                start, data = fut.result()
                with write_lock:
                    os.lseek(fd, start, os.SEEK_SET)
                    written = 0
                    while written < len(data):
                        written += os.write(fd, data[written:])
                done += len(data)
                if done % (64 * 1024 * 1024) < CHUNK or done == size:
                    print(f'downloaded {done}/{size} in {time.time()-t0:.1f}s',
                          flush=True)
    finally:
        os.close(fd)


def scan():
    count = 0
    last = None
    try:
        with tarfile.open(PREFIX, mode='r|gz') as tf:
            for m in tf:
                count += 1
                last = (m.name, m.size)
                if m.name.endswith('/splash.img') or m.name == 'splash.img':
                    print(f'FOUND {m.name} size={m.size} entry={count}', flush=True)
                    src = tf.extractfile(m)
                    h = hashlib.sha256()
                    total = 0
                    with open(OUT + '.part', 'wb') as dst:
                        while True:
                            b = src.read(1024 * 1024)
                            if not b:
                                break
                            dst.write(b)
                            h.update(b)
                            total += len(b)
                    os.replace(OUT + '.part', OUT)
                    print(f'EXTRACTED {total} sha256={h.hexdigest()}', flush=True)
                    return True
    except (EOFError, OSError, tarfile.ReadError, gzip.BadGzipFile) as e:
        print(f'scan stopped at entry {count}: {type(e).__name__}: {e}', flush=True)
    print(f'LAST {last}', flush=True)
    return False


def main():
    size = int(sys.argv[1]) if len(sys.argv) > 1 else 256 * 1024 * 1024
    print(f'prefix size {size}', flush=True)
    download_prefix(size)
    if not scan():
        sys.exit(3)


if __name__ == '__main__':
    main()
