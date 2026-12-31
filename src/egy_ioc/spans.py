"""Which characters of a message are already part of a finding."""

from __future__ import annotations


class Spans:
    """One byte per character, so a check costs the length of the span and not the number of
    earlier findings. A long chat export stays fast."""

    def __init__(self, length: int) -> None:
        self._taken = bytearray(length)

    def free(self, start: int, end: int) -> bool:
        return self._taken.find(1, start, end) < 0

    def claim(self, start: int, end: int) -> None:
        self._taken[start:end] = b"\x01" * (end - start)
