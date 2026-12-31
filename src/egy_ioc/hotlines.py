"""Egyptian five-digit hotlines (15xxx to 19xxx), such as a bank's customer service number.

Five digits alone could be a price or an order number, so a hotline counts only with a word like
"الخط الساخن", "اتصل" or "hotline" close to it on the same line.
"""

from __future__ import annotations

import re
from bisect import bisect_left, bisect_right
from dataclasses import dataclass

from egy_ioc.keywords import compile_alternation, find_words
from egy_ioc.normalize import fold

_NUMBER = re.compile(r"(?<![0-9A-Za-z+.,/:-])(?<!\d[ -])1[5-9]\d{3}(?![0-9A-Za-z%]|[.,:/-]\d)")
_WORDS = compile_alternation(
    fold(w)
    for w in (
        "الخط الساخن",
        "خط ساخن",
        "اتصل",
        "اتصلوا",
        "اتصلي",
        "اتصال",
        "الاتصال",
        "كلمنا",
        "كلمونا",
        "كلم",
        "خدمة العملاء",
        "خدمة عملاء",
        "الرقم المختصر",
        "hotline",
        "hot line",
        "call",
        "customer service",
    )
)
_BEFORE, _AFTER = 40, 20
_LONGEST = 40  # longer than any of the words


@dataclass(frozen=True, slots=True)
class HotlineMatch:
    start: int
    end: int
    number: str


def find_hotlines(folded: str) -> list[HotlineMatch]:
    words = [(m.start(), m.end()) for m in find_words(folded, _WORDS)]
    starts = [start for start, _ in words]
    out: list[HotlineMatch] = []
    for m in _NUMBER.finditer(folded):
        first = bisect_left(starts, m.start() - _BEFORE - _LONGEST)
        for start, end in words[first : bisect_right(starts, m.end() + _AFTER)]:
            between = folded[end : m.start()] if end <= m.start() else folded[m.end() : start]
            limit = _BEFORE if end <= m.start() else _AFTER
            if len(between) <= limit and "\n" not in between:
                out.append(HotlineMatch(m.start(), m.end(), m.group(0)))
                break
    return out
