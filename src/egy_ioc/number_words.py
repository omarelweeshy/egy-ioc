"""Numbers written in Egyptian or standard Arabic words: "خمسمية", "ألف وميتين", "نص مليون".

Works on the folded text (أ is ا, ة is ه, ئ is ي). Digits may be mixed in ("3 مليون و200 ألف").
A group of words that doesn't make one number gives nothing rather than a guess.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal

_UNITS: dict[str, int] = {
    **dict.fromkeys(("واحد", "واحده"), 1),
    **dict.fromkeys(("اتنين", "اثنين", "اثنان"), 2),
    **dict.fromkeys(("تلاته", "تلات", "تلت", "ثلاثه", "ثلاث"), 3),
    **dict.fromkeys(("اربعه", "اربع"), 4),
    **dict.fromkeys(("خمسه", "خمس"), 5),
    **dict.fromkeys(("سته", "ست"), 6),
    **dict.fromkeys(("سبعه", "سبع"), 7),
    **dict.fromkeys(("تمانيه", "تمنيه", "تمان", "تمن", "ثمانيه", "ثماني", "ثمان"), 8),
    **dict.fromkeys(("تسعه", "تسع"), 9),
}
_TEENS: dict[str, int] = {
    **dict.fromkeys(("عشره", "عشر"), 10),
    **dict.fromkeys(("حداشر", "احداشر"), 11),
    **dict.fromkeys(("اتناشر", "اطناشر"), 12),
    **dict.fromkeys(("تلتاشر", "تلاتاشر", "تلطاشر"), 13),
    **dict.fromkeys(("اربعتاشر", "اربعطاشر"), 14),
    **dict.fromkeys(("خمستاشر", "خمسطاشر"), 15),
    **dict.fromkeys(("ستاشر", "سطاشر"), 16),
    **dict.fromkeys(("سبعتاشر", "سبعطاشر"), 17),
    **dict.fromkeys(("تمنتاشر", "تمانتاشر", "تمنطاشر"), 18),
    **dict.fromkeys(("تسعتاشر", "تسعطاشر"), 19),
}
_TENS: dict[str, int] = {
    **dict.fromkeys(("عشرين", "عشرون"), 20),
    **dict.fromkeys(("تلاتين", "ثلاثين", "ثلاثون"), 30),
    **dict.fromkeys(("اربعين", "اربعون"), 40),
    **dict.fromkeys(("خمسين", "خمسون"), 50),
    **dict.fromkeys(("ستين", "ستون"), 60),
    **dict.fromkeys(("سبعين", "سبعون"), 70),
    **dict.fromkeys(("تمانين", "ثمانين", "ثمانون"), 80),
    **dict.fromkeys(("تسعين", "تسعون"), 90),
}
_HUNDRED: tuple[str, ...] = ("ميه", "مايه", "ميت", "مايت")  # مية, مئة, مائة, and "ميت جنيه"
_HUNDRED_STEMS: dict[str, int] = {
    **dict.fromkeys(("تلت", "تلات", "تلاته", "ثلاث"), 3),
    **dict.fromkeys(("ربع", "اربع"), 4),
    "خمس": 5,
    **dict.fromkeys(("ست", "سته"), 6),
    "سبع": 7,
    **dict.fromkeys(("تمن", "تمان", "ثمان", "ثماني"), 8),
    "تسع": 9,
}
_HUNDREDS: dict[str, int] = {
    **dict.fromkeys(("ميتين", "مايتين", "ميتان", "مايتان"), 200),
    **{s + h: v * 100 for s, v in _HUNDRED_STEMS.items() for h in _HUNDRED},
}
# One word that already holds its thousands or millions.
_WHOLE: dict[str, tuple[int, int]] = {
    **dict.fromkeys(("الفين", "الفان"), (2000, 1000)),
    **dict.fromkeys(("مليونين", "مليونان"), (2_000_000, 1_000_000)),
    **dict.fromkeys(("تلتلاف", "تلاتلاف"), (3000, 1000)),
    "اربعتلاف": (4000, 1000),
    "خمستلاف": (5000, 1000),
    **dict.fromkeys(("ستلاف", "ستتلاف"), (6000, 1000)),
    "سبعتلاف": (7000, 1000),
    "تمنتلاف": (8000, 1000),
    "تسعتلاف": (9000, 1000),
    "عشرتلاف": (10_000, 1000),
}
_SCALES: dict[str, int] = {"الف": 1000, "مليون": 1_000_000}
_PLURAL_SCALES: dict[str, int] = {"الاف": 1000, "تلاف": 1000, "ملايين": 1_000_000}
_PARTS: dict[str, Decimal] = {
    **dict.fromkeys(("نص", "نصف"), Decimal("0.5")),
    "ربع": Decimal("0.25"),
}
_LESS = "الا"  # "مليون إلا ربع": not worked out, and must not be read as "ربع"

_ALL = {
    *_UNITS,
    *_TEENS,
    *_TENS,
    *_HUNDRED,
    *_HUNDREDS,
    *_WHOLE,
    *_SCALES,
    *_PLURAL_SCALES,
    *_PARTS,
    _LESS,
}
_TOKEN = re.compile(
    r"(?:(?P<and>و)[ ]?)?"
    rf"(?:(?P<word>{'|'.join(sorted(_ALL, key=len, reverse=True))})(?![^\W_])"
    r"|(?P<num>\d{1,3}(?:,\d{3})+|\d{1,9})(?P<frac>\.\d{1,2})?(?![0-9A-Za-z.,]))"
)
_GAP = re.compile(r"[ ]{1,3}")


@dataclass(frozen=True, slots=True)
class _Token:
    start: int
    end: int
    joined: bool  # written with "و" before it
    word: str  # "" for digits
    number: Decimal


@dataclass(frozen=True, slots=True)
class NumberMatch:
    start: int
    end: int
    value: Decimal


def _value(tokens: list[_Token]) -> Decimal | None:
    """The number the tokens spell, or None if they don't spell exactly one."""
    total = Decimal(0)
    below = Decimal(0)  # the part under the next thousand or million
    slots: set[str] = set()  # which of units, tens and hundreds `below` already has
    scale: int | None = None  # the last thousand or million seen
    part = False  # a half or a quarter that still needs its "مليون"

    for i, t in enumerate(tokens):
        first = i == 0
        started = below > 0 or total > 0
        w = t.word
        if part and w not in _SCALES:
            return None

        if not w:
            if below > 0 or (started and not t.joined):
                return None
            below, slots = t.number, {"digits"}
            continue

        if w in _HUNDRED and slots == {"units"} and not t.joined and 3 <= below <= 9:
            below, slots = below * 100, {"hundreds"}
            continue

        small = (
            (_UNITS, {"units"}),
            (_TEENS, {"units", "tens"}),
            (_TENS, {"tens"}),
            (_HUNDREDS, {"hundreds"}),
            (dict.fromkeys(_HUNDRED, 100), {"hundreds"}),
        )
        hit = next(((table[w], uses) for table, uses in small if w in table), None)
        if hit is not None:
            value, uses = hit
            ordered = not (slots & uses) and "digits" not in slots
            ordered = ordered and not ("hundreds" in uses and slots)  # hundreds are said first
            ordered = ordered and not (uses == {"units"} and "tens" in slots)  # خمسة وعشرين
            if not ordered or (started and not t.joined):
                return None
            below, slots = below + value, slots | uses
            continue

        if w in _WHOLE:
            value, size = _WHOLE[w]
            if below > 0 or (scale is not None and size >= scale) or (started and not t.joined):
                return None
            total, scale = total + value, size
            continue

        if w in _SCALES or w in _PLURAL_SCALES:
            size = _SCALES.get(w) or _PLURAL_SCALES[w]
            if scale is not None and size >= scale:
                return None
            if below > 0:
                if t.joined:
                    return None
            elif w in _PLURAL_SCALES or (started and not t.joined):
                return None  # "آلاف" alone is not a number
            total += (below or 1) * size
            below, slots, scale, part = Decimal(0), set[str](), size, False
            continue

        if w in _PARTS:
            if first:
                below, slots, part = _PARTS[w], {"digits"}, len(tokens) > 1
            elif not t.joined or i != len(tokens) - 1:
                return None
            elif below == 0 and scale is not None:  # "ألف ونص" is 1500
                total += _PARTS[w] * scale
            elif slots & {"units", "tens"}:  # "خمسة ونص"
                below += _PARTS[w]
            else:
                return None  # "مية ونص" can mean 150 or 100.5
            continue

        return None  # إلا
    return total + below


def _groups(folded: str) -> Iterator[list[_Token]]:
    """Runs of number words and digits with only spaces between them."""
    group: list[_Token] = []
    pos = 0
    while m := _TOKEN.search(folded, pos):
        near = bool(group) and _GAP.fullmatch(folded, group[-1].end, m.start()) is not None
        before = folded[m.start() - 1] if m.start() else " "
        # Inside a longer word or number, unless what comes before is a short prefix (بخمسين).
        if not near and (before.isalnum() or before in ".,"):
            prefix = re.search(
                r"(?<![^\W_])(?:ب|ل|ف|ك|وب|ول|ال|بال|وال|لل)$",
                folded[max(0, m.start() - 5) : m.start()],
            )
            if m["num"] or m["and"] or prefix is None:
                pos = m.start() + 1
                continue
        if group and not near:
            yield group
            group = []
        number = Decimal(m["num"].replace(",", "") + (m["frac"] or "")) if m["num"] else Decimal(0)
        start = m.start("word") if m["word"] else m.start("num")
        group.append(_Token(start, m.end(), m["and"] is not None, m["word"] or "", number))
        pos = m.end()
    if group:
        yield group


def find_numbers(folded: str) -> Iterator[NumberMatch]:
    """Numbers with at least one word in them, each ending where its group of words ends."""
    for group in _groups(folded):
        # Digits before the first word either multiply it ("5 آلاف") or belong to something else
        # ("شقة 3 خمسين ألف"). Words are never left out: the rest alone would be a wrong number.
        word = next((i for i, t in enumerate(group) if t.word), None)
        if word is None:
            continue
        starts = [word - 1] if word else []
        if not (word and group[word].joined):
            starts.append(word)
        for i in starts:
            value = _value(group[i:])
            if value is not None:
                yield NumberMatch(group[i].start, group[-1].end, value)
                break
