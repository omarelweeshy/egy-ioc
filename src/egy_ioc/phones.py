"""Phone numbers: Egyptian mobiles in any common format, and other international numbers.

Patterns run on the normalized text, where Arabic-Indic digits are already ASCII. A number may
be split by spaces, dots, dashes or underscores ("0100 000 0001", "010 - 0000 0001"), may have its
prefix in brackets ("(010) 0000 0001"), and may touch Arabic letters ("رقمي01000000001"), which
sloppy messages often do. The prefix itself is never split, so a date with a number after it
("01-10-2026 123") isn't a phone.

The operator comes from the prefix the number was issued with. Egypt has mobile number
portability, so the current operator can differ.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from egy_ioc.spans import Spans

_DASH = r"\-\u2010-\u2015\u2212"
_SEP = rf"(?:[ ]{{0,2}}[._{_DASH}][ ]{{0,2}}|[ ]{{1,3}})?"
_EG_MOBILE = re.compile(
    r"(?<![0-9A-Za-z+])"
    r"(?:"
    rf"(?:\+|00)[ ]?20{_SEP}(?:\(0\){_SEP}|0{_SEP})?(?:\(0?1[0125]\)|1{_SEP}[0125])"
    r"|201[0125](?=\d{8}(?!\d))"  # bare 20 only when written as one 12-digit run
    r"|(?:\(01[0125]\)|01[0125])(?:[ ]?/[ ]?)?"
    r")"
    rf"(?:{_SEP}\d){{8}}"
    r"(?![0-9A-Za-z])"
)
# "0 1 0 0 0 ...": every digit apart, to slip past a filter.
_SPACED = re.compile(
    r"(?<![0-9A-Za-z+])0(?P<s>[ ._-])1(?P=s)[0125](?:(?P=s)\d){8}(?![0-9A-Za-z]|(?P=s)\d)"
)
_INTL = re.compile(
    rf"(?<![0-9A-Za-z+])(?:\+|00)[ ]?[1-9]\d{{0,2}}{_SEP}"  # country
    rf"(?:\(0\){_SEP})?(?:\(\d{{1,4}}\)|\d{{1,4}}){_SEP}"  # area or operator
    rf"\d(?:[ .{_DASH}]?\d){{3,12}}(?![0-9A-Za-z])"
)
_EG_LANDLINE = re.compile(r"20(?:2\d{8}|3\d{7}|(?:13|15|[4-689]\d)\d{7})")

OPERATORS = {"0": "vodafone", "1": "etisalat", "2": "orange", "5": "we"}


@dataclass(frozen=True, slots=True)
class PhoneMatch:
    start: int
    end: int
    e164: str
    country: str  # "EG" or "intl" (the country of other numbers isn't resolved)
    operator: str | None  # None for a landline or a number outside Egypt


def operator_of(e164: str) -> str:
    """Issuing operator of an Egyptian mobile in E.164 form (+20 1X ...)."""
    return OPERATORS[e164[4]]


def egyptian_e164(digits: str) -> str | None:
    """+201XXXXXXXXX for any digit-only form of an Egyptian mobile number, else None."""
    m = re.fullmatch(r"(?:0020|20)?0?(1[0125]\d{8})", digits)
    return f"+20{m.group(1)}" if m else None


def find_phones(text: str) -> list[PhoneMatch]:
    out: list[PhoneMatch] = []
    taken = Spans(len(text))
    for pattern in (_EG_MOBILE, _SPACED):
        for m in pattern.finditer(text):
            e164 = egyptian_e164(re.sub(r"\D", "", m.group(0)))
            if e164 is not None and taken.free(m.start(), m.end()):
                out.append(PhoneMatch(m.start(), m.end(), e164, "EG", operator_of(e164)))
                taken.claim(m.start(), m.end())
    for m in _INTL.finditer(text):
        if not taken.free(m.start(), m.end()):
            continue
        digits = re.sub(r"\D", "", m.group(0).replace("(0)", "")).removeprefix("00")
        if digits.startswith("20"):
            digits = re.sub(r"^200", "20", digits)
            if _EG_LANDLINE.fullmatch(digits):
                out.append(PhoneMatch(m.start(), m.end(), "+" + digits, "EG", None))
        elif 8 <= len(digits) <= 15:
            out.append(PhoneMatch(m.start(), m.end(), "+" + digits, "intl", None))
    return sorted(out, key=lambda p: p.start)
