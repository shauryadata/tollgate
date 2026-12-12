"""Fetch dataset files over HTTPS and check them against published hashes.

Small files are saved whole. Large JSONL files are streamed: bytes are hashed as
they arrive and each line is handed to the caller, so a 4.1 GB file never has to
fit on disk. A dropped connection resumes with an HTTP Range request.
"""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Iterator
from pathlib import Path

import requests

USER_AGENT = "tollgate-data-fetch/0.1"
CHUNK = 1 << 20
TIMEOUT = (30, 120)


class ChecksumError(RuntimeError):
    """A downloaded file does not match its published hash or size."""


def _headers(start: int = 0) -> dict[str, str]:
    h = {"User-Agent": USER_AGENT, "Accept-Encoding": "identity"}
    if start:
        h["Range"] = f"bytes={start}-"
    return h


def sha256_file(file: Path) -> str:
    h = hashlib.sha256()
    with open(file, "rb") as f:
        for block in iter(lambda: f.read(CHUNK), b""):
            h.update(block)
    return h.hexdigest()


def git_blob_sha1(file: Path) -> str:
    """Hash used by Hugging Face for files stored directly in git (not LFS)."""
    data = Path(file).read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def verify(file: Path, sha256: str | None = None, git_sha1: str | None = None, size: int | None = None) -> None:
    file = Path(file)
    if size is not None and file.stat().st_size != size:
        raise ChecksumError(f"{file.name}: size {file.stat().st_size} != expected {size}")
    if sha256 is not None and sha256_file(file) != sha256:
        raise ChecksumError(f"{file.name}: sha256 does not match {sha256}")
    if git_sha1 is not None and git_blob_sha1(file) != git_sha1:
        raise ChecksumError(f"{file.name}: git blob sha1 does not match {git_sha1}")


def fetch_file(url: str, dest: Path, sha256: str | None = None, git_sha1: str | None = None,
               size: int | None = None, retries: int = 4) -> Path:
    """Download url to dest unless a verified copy is already there."""
    dest = Path(dest)
    if dest.exists():
        try:
            verify(dest, sha256, git_sha1, size)
            return dest
        except ChecksumError:
            dest.unlink()
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    for attempt in range(retries + 1):
        try:
            with requests.get(url, headers=_headers(), stream=True, timeout=TIMEOUT) as r:
                r.raise_for_status()
                with open(part, "wb") as f:
                    for chunk in r.iter_content(CHUNK):
                        f.write(chunk)
            break
        except (requests.ConnectionError, requests.Timeout) as err:
            if attempt == retries:
                raise
            print(f"  retry {attempt + 1} after {type(err).__name__}")
            time.sleep(2 ** (attempt + 1))
    try:
        verify(part, sha256, git_sha1, size)
    except ChecksumError:
        part.unlink()
        raise
    part.rename(dest)
    return dest


def stream_jsonl(url: str, sha256: str | None = None, size: int | None = None,
                 retries: int = 6, progress_every: int = 500 << 20) -> Iterator[dict]:
    """Yield one parsed JSON object per line. Raises ChecksumError after the last line on a mismatch.

    Callers must treat their output as provisional until the generator finishes.
    """
    h = hashlib.sha256()
    pos, pending, attempt, next_report = 0, bytearray(), 0, progress_every
    t0 = time.time()
    while True:
        try:
            with requests.get(url, headers=_headers(pos), stream=True, timeout=TIMEOUT) as r:
                r.raise_for_status()
                if pos and r.status_code != 206:
                    raise RuntimeError("server ignored the Range header, cannot resume safely")
                for chunk in r.iter_content(CHUNK):
                    h.update(chunk)
                    pos += len(chunk)
                    pending += chunk
                    cut = pending.rfind(b"\n")
                    if cut >= 0:
                        complete = bytes(pending[:cut])
                        del pending[: cut + 1]
                        for line in complete.split(b"\n"):
                            if line.strip():
                                yield json.loads(line)
                    if pos >= next_report:
                        rate = pos / max(time.time() - t0, 1e-9) / 2**20
                        print(f"  {pos / 2**30:.2f} GiB read ({rate:.0f} MiB/s)", flush=True)
                        next_report += progress_every
            break
        except (requests.ConnectionError, requests.Timeout, requests.exceptions.ChunkedEncodingError) as err:
            attempt += 1
            if attempt > retries:
                raise
            print(f"  connection dropped at byte {pos} ({type(err).__name__}), resuming", flush=True)
            time.sleep(2 ** min(attempt, 5))
    if pending.strip():
        yield json.loads(bytes(pending))
    if size is not None and pos != size:
        raise ChecksumError(f"{url}: read {pos} bytes, expected {size}")
    if sha256 is not None and h.hexdigest() != sha256:
        raise ChecksumError(f"{url}: sha256 {h.hexdigest()} does not match {sha256}")
