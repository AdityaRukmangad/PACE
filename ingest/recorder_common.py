"""Shared pieces of the W2/W3 stream recorders: rotating gzip JSONL output, resume state,
salted hashing of identities, and reconnect backoff (TASKS T0.3).

Output files: ``<prefix>-<UTC start>-<session>.jsonl.gz``. A file being written is named
``….jsonl.gz.part`` and renamed when it rotates or the recorder stops; ``finalize_stale_parts``
recovers the readable prefix of a ``.part`` left by a crash. Every record carries ``q``, a sequence
number within the recording session, so the prepare step can recover exact receive order.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import time
import zlib
from collections.abc import Callable
from pathlib import Path

SALT_ENV = "PACE_SALT"
MIN_SALT_BYTES = 16


# ---------------------------------------------------------------- identity hashing (rule 6)
def load_salt(salt_file: Path | None = None) -> bytes:
    """Salt from a file (preferred) or $PACE_SALT. Never written to any output."""
    if salt_file is not None:
        salt = Path(salt_file).read_bytes().strip()
    else:
        salt = os.environ.get(SALT_ENV, "").encode()
    if len(salt) < MIN_SALT_BYTES:
        raise SystemExit(
            f"a salt of >= {MIN_SALT_BYTES} bytes is required (--salt-file or ${SALT_ENV}); "
            'create one once with: python -c "import secrets; print(secrets.token_hex(32))"'
        )
    return salt


def salt_fingerprint(salt: bytes) -> str:
    """Identifies the salt, so a resumed recording can refuse a different one."""
    return hashlib.sha256(b"pace-salt-fp\x00" + salt).hexdigest()[:12]


def salted_hash(salt: bytes, value: str) -> str:
    """64-bit salted SHA-256 of an identity, as 16 hex chars."""
    return hashlib.sha256(salt + b"\x00" + value.encode()).hexdigest()[:16]


def hash53(hex16: str) -> int:
    """Map a hex hash to an integer that is exact in a double (52 bits), for trace column f3."""
    return int(hex16[:13], 16)


# ---------------------------------------------------------------- rotating output
class RotatingJsonlWriter:
    def __init__(
        self,
        out_dir: Path,
        prefix: str,
        rotate_s: int = 3600,
        flush_every: int = 1000,
        clock: Callable[[], float] = time.time,
    ):
        self.dir = Path(out_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.prefix = prefix
        self.rotate_s = rotate_s
        self.flush_every = flush_every
        self.clock = clock
        self.session = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(clock()))
        self.seq = 0
        self._fh: gzip.GzipFile | None = None
        self._path: Path | None = None
        self._boundary = 0.0
        self._since_flush = 0

    def write(self, rec: dict) -> None:
        now = self.clock()
        if self._fh is None or now >= self._boundary:
            self._rotate(now)
        rec["q"] = self.seq
        self.seq += 1
        self._fh.write((json.dumps(rec, separators=(",", ":"), ensure_ascii=False) + "\n").encode())
        self._since_flush += 1
        if self._since_flush >= self.flush_every:
            self.flush()

    def flush(self) -> None:
        if self._fh is not None:
            self._fh.flush(zlib.Z_SYNC_FLUSH)  # readable up to here after a crash
            self._since_flush = 0

    def _rotate(self, now: float) -> None:
        self._close_current()
        start = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(now))
        self._path = self.dir / f"{self.prefix}-{start}-s{self.session}.jsonl.gz.part"
        self._fh = gzip.open(self._path, "wb")
        self._boundary = (now // self.rotate_s + 1) * self.rotate_s

    def _close_current(self) -> None:
        if self._fh is not None:
            self._fh.close()
            self._path.rename(self._path.with_suffix(""))  # drop ".part"
            self._fh = None

    def close(self) -> None:
        self._close_current()

    def __enter__(self) -> RotatingJsonlWriter:
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def _gunzip_prefix(data: bytes) -> tuple[bytes, bool]:
    """Decompress every complete gzip member and the readable part of a cut-off last member."""
    out, truncated = [], False
    while data:
        d = zlib.decompressobj(wbits=31)
        try:
            out.append(d.decompress(data))
        except zlib.error:
            truncated = True
            break
        if not d.eof:
            truncated = True
            break
        data = d.unused_data
    return b"".join(out), truncated


def read_jsonl_gz_tolerant(path: Path) -> tuple[list[str], bool]:
    """Complete lines of a possibly truncated gzip JSONL file, and whether it was truncated."""
    raw, truncated = _gunzip_prefix(Path(path).read_bytes())
    text = raw.decode("utf-8", errors="replace")
    lines = text.splitlines(keepends=True)
    if lines and not lines[-1].endswith("\n"):
        lines.pop()
        truncated = True
    return lines, truncated


def finalize_stale_parts(out_dir: Path, prefix: str) -> list[Path]:
    """Turn ``.part`` files left by a crashed recorder into complete ``.jsonl.gz`` files.
    Only call when no recorder is writing to ``out_dir``."""
    fixed = []
    for part in sorted(Path(out_dir).glob(f"{prefix}-*.jsonl.gz.part")):
        lines, _ = read_jsonl_gz_tolerant(part)
        final = part.with_suffix("")
        with gzip.open(final, "wt", encoding="utf-8") as fh:
            fh.writelines(lines)
        part.unlink()
        fixed.append(final)
    return fixed


# ---------------------------------------------------------------- resume state
class ResumeState:
    """Small JSON file holding the resume token and the salt fingerprint; written atomically."""

    def __init__(self, path: Path, fingerprint: str):
        self.path = Path(path)
        self.fingerprint = fingerprint
        self.token: str | None = None
        if self.path.exists():
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if data.get("salt_fp") != fingerprint:
                raise SystemExit(
                    f"{self.path}: recorded with a different salt; use the original salt or a new "
                    "output directory (mixing salts would split identities)"
                )
            self.token = data.get("token")

    def save(self, token: str | None) -> None:
        self.token = token
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"token": token, "salt_fp": self.fingerprint}), encoding="utf-8")
        tmp.replace(self.path)


# ---------------------------------------------------------------- reconnect backoff
class Backoff:
    """Deterministic exponential backoff: base, 2·base, … capped; reset after progress."""

    def __init__(self, base_s: float = 1.0, cap_s: float = 60.0):
        self.base, self.cap, self.n = base_s, cap_s, 0

    def next_delay(self) -> float:
        d = min(self.cap, self.base * (2**self.n))
        self.n += 1
        return d

    def reset(self) -> None:
        self.n = 0
