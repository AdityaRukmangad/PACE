"""Exact Python ports of the hash functions the Flink job and the baselines use.

* Flink ``keyBy``: ``KeyGroupRangeAssignment`` (flink-runtime 1.20): keyGroup =
  MathUtils.murmurHash(key.hashCode()) % maxParallelism; operator = keyGroup * P / maxParallelism.
  Keys are Java Strings, so ``key.hashCode()`` is ``String.hashCode`` over UTF-16 code units.
  The default maxParallelism is min(max(roundUpToPowerOfTwo(P + P/2), 128), 32768); with few key
  groups per worker (2 at P = 64) the key-group granularity itself adds imbalance, so the
  simulator must model it rather than use ``hash mod P``.
* PKG two choices, as in the authors' Storm implementation (github.com/gdfm/partial-key-grouping,
  ``PartialKeyGrouping.chooseTasks``): Guava ``murmur3_128(seed)`` over the key's bytes,
  ``asLong()``, ``Math.abs(..) % n``, seeds 13 and 17. We hash UTF-8 bytes explicitly.

Golden values produced by real Flink/Guava code live in ``tests/golden/`` (written and checked by
``java/job/.../GoldenHashesTest``); ``tests/python/test_sim_hashing.py`` checks this port
against them.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

import numpy as np

M32 = 0xFFFFFFFF
M64 = 0xFFFFFFFFFFFFFFFF


# ------------------------------------------------------------------ Java semantics helpers
def _to_int32(x: int) -> int:
    x &= M32
    return x - (1 << 32) if x >= 1 << 31 else x


def _to_int64(x: int) -> int:
    x &= M64
    return x - (1 << 64) if x >= 1 << 63 else x


def java_abs_rem(a: int, n: int) -> int:
    """Java ``Math.abs(a) % n`` for a long ``a`` (abs(MIN_VALUE) stays negative)."""
    if a == -(1 << 63):
        return -((1 << 63) % n)
    return abs(a) % n


# ------------------------------------------------------------------ Flink keyBy
def java_string_hash(s: str) -> int:
    """``java.lang.String.hashCode()`` (int32)."""
    units = s.encode("utf-16-be")
    h = 0
    for i in range(0, len(units), 2):
        h = (31 * h + ((units[i] << 8) | units[i + 1])) & M32
    return _to_int32(h)


def flink_murmur_hash(codes: np.ndarray) -> np.ndarray:
    """``org.apache.flink.util.MathUtils.murmurHash(int)``, vectorised; non-negative ints."""
    c = np.asarray(codes, dtype=np.int64).astype(np.uint64) & np.uint64(M32)
    m = np.uint64(M32)

    def rotl(x, r):
        return ((x << np.uint64(r)) | (x >> np.uint64(32 - r))) & m

    c = (c * np.uint64(0xCC9E2D51)) & m
    c = rotl(c, 15)
    c = (c * np.uint64(0x1B873593)) & m
    c = rotl(c, 13)
    c = (c * np.uint64(5) + np.uint64(0xE6546B64)) & m
    c ^= np.uint64(4)
    c ^= c >> np.uint64(16)  # bitMix
    c = (c * np.uint64(0x85EBCA6B)) & m
    c ^= c >> np.uint64(13)
    c = (c * np.uint64(0xC2B2AE35)) & m
    c ^= c >> np.uint64(16)
    signed = c.astype(np.int64)
    signed = np.where(signed >= 1 << 31, signed - (1 << 32), signed)
    return np.where(signed >= 0, signed, np.where(signed != -(1 << 31), -signed, 0))


def round_up_pow2(x: int) -> int:
    return 1 if x <= 1 else 1 << (x - 1).bit_length()


def default_max_parallelism(p: int) -> int:
    return min(max(round_up_pow2(p + p // 2), 128), 32768)


def flink_key_groups(keys: Sequence[str], max_parallelism: int) -> np.ndarray:
    codes = np.fromiter((java_string_hash(k) for k in keys), dtype=np.int64, count=len(keys))
    return flink_murmur_hash(codes) % max_parallelism


def flink_operator_index(
    keys: Sequence[str], p: int, max_parallelism: int | None = None
) -> np.ndarray:
    """Worker index Flink's ``keyBy`` gives each String key at parallelism ``p``."""
    mp = max_parallelism or default_max_parallelism(p)
    return flink_key_groups(keys, mp) * p // mp


# ------------------------------------------------------------------ Guava murmur3_128
def _rotl64(x: int, r: int) -> int:
    return ((x << r) | (x >> (64 - r))) & M64


def _fmix64(k: int) -> int:
    k ^= k >> 33
    k = (k * 0xFF51AFD7ED558CCD) & M64
    k ^= k >> 33
    k = (k * 0xC4CEB9FE1A85EC53) & M64
    k ^= k >> 33
    return k


def murmur3_128_as_long(data: bytes, seed: int) -> int:
    """Guava ``Hashing.murmur3_128(seed).hashBytes(data).asLong()`` (MurmurHash3_x64_128, h1)."""
    c1, c2 = 0x87C37B91114253D5, 0x4CF5AD432745937F
    h1 = h2 = seed & M64  # Guava widens the int seed to long (sign-extending)
    n = len(data)
    nblocks = n // 16
    for i in range(nblocks):
        k1 = int.from_bytes(data[16 * i : 16 * i + 8], "little")
        k2 = int.from_bytes(data[16 * i + 8 : 16 * i + 16], "little")
        k1 = _rotl64((k1 * c1) & M64, 31) * c2 & M64
        h1 ^= k1
        h1 = (_rotl64(h1, 27) + h2) & M64
        h1 = (h1 * 5 + 0x52DCE729) & M64
        k2 = _rotl64((k2 * c2) & M64, 33) * c1 & M64
        h2 ^= k2
        h2 = (_rotl64(h2, 31) + h1) & M64
        h2 = (h2 * 5 + 0x38495AB5) & M64
    tail = data[16 * nblocks :]
    k1 = k2 = 0
    for i in range(len(tail) - 1, -1, -1):
        if i >= 8:
            k2 ^= tail[i] << ((i - 8) * 8)
        else:
            k1 ^= tail[i] << (i * 8)
    if len(tail) > 8:
        h2 ^= _rotl64((k2 * c2) & M64, 33) * c1 & M64
    if len(tail) > 0:
        h1 ^= _rotl64((k1 * c1) & M64, 31) * c2 & M64
    h1 ^= n
    h2 ^= n
    h1 = (h1 + h2) & M64
    h2 = (h2 + h1) & M64
    h1, h2 = _fmix64(h1), _fmix64(h2)
    h1 = (h1 + h2) & M64
    return _to_int64(h1)


def murmur_choices(keys: Iterable[str], n: int, seeds: Sequence[int]) -> np.ndarray:
    """``Math.abs(murmur3_128(seed).hashBytes(key).asLong()) % n`` per key and seed:
    shape (len(keys), len(seeds))."""
    rows = [
        [java_abs_rem(murmur3_128_as_long(k.encode("utf-8"), s), n) for s in seeds] for k in keys
    ]
    return np.asarray(rows, dtype=np.int64).reshape(-1, len(seeds))
