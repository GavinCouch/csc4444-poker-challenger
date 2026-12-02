"""Seeded, range-aware Monte Carlo. Build the local C99 kernel once per version."""
from __future__ import annotations

import ctypes
import hashlib
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
from functools import lru_cache

SUITS = ("clubs", "diamonds", "hearts", "spades")
Ints = ctypes.POINTER(ctypes.c_int)


def encode(card: dict) -> int:
    return SUITS.index(card["suit"]) * 13 + int(card["rank"]) - 2


@lru_cache(maxsize=1)
def kernel():
    source = Path(__file__).with_name("equity.c")
    fingerprint = hashlib.sha256(source.read_bytes()).hexdigest()[:20]
    cache = Path.home() / ".cache" / "csc4444-poker" / platform.machine()
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / (fingerprint + (".dylib" if sys.platform == "darwin" else ".so"))
    if not path.exists():
        with tempfile.TemporaryDirectory(dir=cache) as work:
            build = Path(work) / path.name
            flag = "-dynamiclib" if sys.platform == "darwin" else "-shared"
            subprocess.run([os.environ.get("CC", "cc"), "-O3", "-std=c99", "-fPIC",
                            flag, str(source), "-o", str(build)], check=True)
            build.replace(path)
    dll = ctypes.CDLL(str(path))
    dll.estimate.argtypes = [Ints, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                             Ints, Ints, Ints, ctypes.c_int, ctypes.c_uint64]
    dll.estimate.restype = ctypes.c_double
    dll.hand_rank.argtypes = [Ints, ctypes.c_int, ctypes.c_int, ctypes.c_int]
    dll.hand_rank.restype = ctypes.c_uint
    return dll


def array(values):
    return (ctypes.c_int * len(values))(*values)


def estimate(hole, board, ranges, iterations, seed):
    """Each range is (preflop strength, postflop strength, observed board length).
    Strength is a candidate count in tenths, e.g. 10 is uniform, 30 best of three.
    """
    cards = list(hole) + list(board)
    if (len(hole) != 2 or len(board) not in (0, 3, 4, 5)
            or len(set(cards)) != len(cards) or any(c < 0 or c >= 52 for c in cards)
            or not 1 <= len(ranges) <= 19 or iterations <= 0):
        raise ValueError("Invalid Hold'em cards, opponent count, or iteration count")
    if any(pre < 10 or post < 10 or street not in (0, 3, 4, 5)
           or street > len(board) or (post > 10 and street == 0)
           for pre, post, street in ranges):
        raise ValueError("Invalid opponent range")
    pre, post, street = map(array, zip(*ranges))
    return kernel().estimate(array(board), len(board), *hole, len(ranges),
                             pre, post, street, iterations, seed)
