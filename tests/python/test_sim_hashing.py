"""The simulator's hash ports must match real Flink/Guava (golden files from GoldenHashesTest)."""

import csv
from pathlib import Path

import numpy as np
import pytest

from sim.hashing import (
    default_max_parallelism,
    flink_key_groups,
    flink_operator_index,
    java_abs_rem,
    java_string_hash,
    murmur3_128_as_long,
    murmur_choices,
)

GOLDEN = Path(__file__).resolve().parents[1] / "golden"


def _rows(name):
    with open(GOLDEN / name, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            r["key"] = "" if r["key"] == "<empty>" else r["key"]
            yield r


def test_flink_key_groups_match_golden():
    rows = list(_rows("flink_keygroup.tsv"))
    assert len(rows) > 2000
    for p in sorted({int(r["parallelism"]) for r in rows}):
        sel = [r for r in rows if int(r["parallelism"]) == p]
        keys = [r["key"] for r in sel]
        mp = int(sel[0]["max_parallelism"])
        assert mp == default_max_parallelism(p)
        assert list(flink_key_groups(keys, mp)) == [int(r["key_group"]) for r in sel]
        assert list(flink_operator_index(keys, p)) == [int(r["operator_index"]) for r in sel]


def test_guava_murmur3_128_matches_golden():
    rows = list(_rows("guava_murmur3_128.tsv"))
    assert len(rows) > 1000
    for r in rows:
        assert murmur3_128_as_long(r["key"].encode("utf-8"), int(r["seed"])) == int(r["as_long"])


def test_java_string_hash_known_values():
    assert java_string_hash("") == 0
    assert java_string_hash("a") == 97
    assert java_string_hash("hello") == 99162322
    assert java_string_hash("polygenelubricants") == -(2**31)  # classic Integer.MIN_VALUE hash


def test_java_abs_rem():
    assert java_abs_rem(-7, 3) == 1 and java_abs_rem(7, 3) == 1
    assert java_abs_rem(-(2**63), 10) == -8  # Math.abs(Long.MIN_VALUE) stays negative


def test_murmur_choices_shape_and_range():
    c = murmur_choices(["a", "b", "c"], 16, (13, 17))
    assert c.shape == (3, 2) and np.all((c >= 0) & (c < 16))


@pytest.mark.parametrize("p,mp", [(1, 128), (64, 128), (100, 256), (128, 256), (30000, 32768)])
def test_default_max_parallelism(p, mp):
    assert default_max_parallelism(p) == mp
