"""Hashing helpers shared by the Chord and Pastry simulations."""

from __future__ import annotations

import hashlib


def sha1_int(value: str) -> int:
    """Return the SHA-1 digest of a string as a non-negative integer."""
    if not isinstance(value, str):
        raise TypeError("value must be a string.")
    return int.from_bytes(hashlib.sha1(value.encode("utf-8")).digest(), "big")


def mask_mbits(value: int, m: int) -> int:
    """Restrict an integer to the lowest m bits."""
    if m <= 0:
        raise ValueError("m must be a positive integer.")
    return value & ((1 << m) - 1)


def node_id(name: str, m: int) -> int:
    """Map a node name to an identifier in an m-bit namespace."""
    return mask_mbits(sha1_int(name), m)


def key_id(key: str, m: int) -> int:
    """Map a data key to an identifier in an m-bit namespace."""
    return mask_mbits(sha1_int(key), m)
