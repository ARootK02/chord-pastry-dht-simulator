"""Mathematical helpers for modular identifier rings."""

from __future__ import annotations


def in_interval(
    value: int,
    start: int,
    end: int,
    modulus: int,
    *,
    inclusive_left: bool = False,
    inclusive_right: bool = False,
) -> bool:
    """Return whether value lies in a clockwise interval on a ring.

    The interval begins at ``start`` and proceeds clockwise to ``end``.
    When both endpoints are equal, any interval with an inclusive endpoint
    represents the full ring; an interval with two exclusive endpoints
    contains every identifier except that endpoint.
    """
    if modulus <= 0:
        raise ValueError("modulus must be a positive integer.")

    value %= modulus
    start %= modulus
    end %= modulus

    distance_to_end = (end - start) % modulus
    distance_to_value = (value - start) % modulus

    if distance_to_end == 0:
        if inclusive_left or inclusive_right:
            return True
        return value != start

    left_ok = distance_to_value > 0 or (
        inclusive_left and distance_to_value == 0
    )
    right_ok = distance_to_value < distance_to_end or (
        inclusive_right and distance_to_value == distance_to_end
    )
    return left_ok and right_ok
