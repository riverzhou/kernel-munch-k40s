#!/usr/bin/env python3
"""Download one large HTTP file using parallel, resumable byte ranges.

Only use this for servers that advertise Accept-Ranges and support ETag/Last-Modified
consistency checks. Each range is verified before the assembled file replaces the
destination. Partial ranges are kept in a sibling parts directory so an interrupted
download can resume.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import os
import shutil
import sys
import threading
import time
from pathlib import Path

import requests


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("url")
    parser.add_argument("output", type=Path)
    parser.add_argument("--proxy")
    parser.add_argument("--workers", type=int, default=24)
    parser.add_argument("--chunk-mib", type=int, default=32)
    args = parser.parse_args()

    proxies = {"http": args.proxy, "https": args.proxy} if args.proxy else None
    expected_size = 5310990817 if args.url.startswith("https://cdnorg.d.miui.com/") else None
    chunk_size = args.chunk_mib * 1024 * 1024
    output: Path = args.output
    parts_dir = output.parent / (output.name + ".parts")
    parts_dir.mkdir(parents=True, exist_ok=True)
    output.parent.mkdir(parents=True, exist_ok=True)

    head = requests.head(args.url, proxies=proxies, timeout=(15, 30), allow_redirects=True)
    head.raise_for_status()
    total = int(head.headers["Content-Length"])
    if expected_size is not None and total != expected_size:
        raise RuntimeError(f"Unexpected Content-Length {total}, expected {expected_size}")
    if head.headers.get("Accept-Ranges", "").lower() != "bytes":
        raise RuntimeError("Server does not advertise byte ranges")
    validator = head.headers.get("ETag") or head.headers.get("Last-Modified")
    if not validator:
        raise RuntimeError("No ETag/Last-Modified validator for range consistency")
    print(f"HEAD ok: {total} bytes, ETag={head.headers.get('ETag')}, range chunks={chunk_size}", flush=True)

    ranges: list[tuple[int, int, int]] = []
    start = 0
    index = 0
    while start < total:
        end = min(start + chunk_size, total) - 1
        ranges.append((index, start, end))
        start = end + 1
        index += 1
    print(f"{len(ranges)} chunks, {args.workers} workers, proxy={args.proxy}", flush=True)

    thread_state = threading.local()
    state_lock = threading.Lock()
    completed_bytes = 0
    started = time.monotonic()

    def session() -> requests.Session:
        s = getattr(thread_state, "session", None)
        if s is None:
            s = requests.Session()
            s.headers.update({"Accept-Encoding": "identity"})
            thread_state.session = s
        return s

    def fetch(item: tuple[int, int, int]) -> None:
        nonlocal completed_bytes
        idx, lo, hi = item
        expected = hi - lo + 1
        final_part = parts_dir / f"{idx:04d}.part"
        if final_part.exists() and final_part.stat().st_size == expected:
            with state_lock:
                completed_bytes += expected
            return
        temp_part = final_part.with_suffix(".tmp")
        for attempt in range(1, 16):
            try:
                headers = {"Range": f"bytes={lo}-{hi}", "Accept-Encoding": "identity"}
                with session().get(args.url, headers=headers, proxies=proxies, stream=True, timeout=(20, 100)) as r:
                    if r.status_code != 206:
                        raise RuntimeError(f"expected HTTP 206, got {r.status_code}")
                    content_range = r.headers.get("Content-Range", "")
                    if not content_range.startswith(f"bytes {lo}-{hi}/{total}"):
                        raise RuntimeError(f"unexpected Content-Range {content_range!r}")
                    remote_validator = r.headers.get("ETag") or r.headers.get("Last-Modified")
                    if validator and remote_validator and remote_validator != validator:
                        raise RuntimeError(f"validator changed: {validator!r} -> {remote_validator!r}")
                    written = 0
                    with open(temp_part, "wb") as f:
                        for block in r.iter_content(4 * 1024 * 1024):
                            if block:
                                f.write(block)
                                written += len(block)
                    if written != expected:
                        raise RuntimeError(f"short range: {written}/{expected}")
                os.replace(temp_part, final_part)
                with state_lock:
                    completed_bytes += expected
                    elapsed = max(time.monotonic() - started, 0.001)
                    print(
                        f"progress {completed_bytes}/{total} ({completed_bytes / total:.1%}) "
                        f"avg={completed_bytes / elapsed / 1048576:.2f} MiB/s",
                        flush=True,
                    )
                return
            except Exception as exc:  # retry individual range; other ranges keep running
                try:
                    temp_part.unlink(missing_ok=True)
                except OSError:
                    pass
                if attempt == 15:
                    raise RuntimeError(f"chunk {idx} bytes {lo}-{hi} failed after retries: {exc}") from exc
                print(f"retry chunk {idx} attempt {attempt}: {exc}", flush=True)
                time.sleep(min(2 * attempt, 15))

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(fetch, item) for item in ranges]
        for fut in concurrent.futures.as_completed(futures):
            fut.result()

    assembled = output.with_name(output.name + ".assembling")
    digest = hashlib.sha256()
    with open(assembled, "wb") as dst:
        for idx, lo, hi in ranges:
            part = parts_dir / f"{idx:04d}.part"
            expected = hi - lo + 1
            got = 0
            with open(part, "rb") as src:
                while True:
                    block = src.read(4 * 1024 * 1024)
                    if not block:
                        break
                    dst.write(block)
                    digest.update(block)
                    got += len(block)
            if got != expected:
                raise RuntimeError(f"part {idx}: {got} bytes, expected {expected}")
    if assembled.stat().st_size != total:
        raise RuntimeError("assembled file size mismatch")
    os.replace(assembled, output)
    print(f"DONE {output} bytes={total} sha256={digest.hexdigest()}", flush=True)
    shutil.rmtree(parts_dir)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print(f"ERROR: {error}", file=sys.stderr, flush=True)
        sys.exit(1)
