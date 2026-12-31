"""Numbers that identify a person or their money: Egyptian IBANs, bank cards and national IDs.

Each one is checked beyond its length, so an order number is not mistaken for one of them: the
IBAN and the card by their check digits, the national ID by its birth date and governorate. The
last digit of a national ID is not checked, because no official rule for it is published and a
wrong guess would leave somebody's ID in the text.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from typing import Literal

_IBAN = re.compile(r"(?<![0-9a-z])eg(?:[ -]?\d){27}(?![0-9a-z])", re.I)
_CARD = re.compile(
    r"(?<![0-9A-Za-z])(?:"
    r"\d{4}(?P<sep>[ -]?)\d{4}(?P=sep)\d{4}(?P=sep)\d{4}"
    r"|3[47]\d{2}(?P<amex>[ -]?)\d{6}(?P=amex)\d{5}"
    r")(?![0-9A-Za-z])"
)
_NATIONAL_ID = re.compile(r"(?<![0-9A-Za-z+])[23](?:[ -]?\d){13}(?![0-9A-Za-z])")
_GOVERNORATES = frozenset(
    {*range(1, 5), *range(11, 20), *range(21, 30), *range(31, 36), 88}  # 88: born abroad
)


@dataclass(frozen=True, slots=True)
class PersonalMatch:
    type: Literal["iban", "card", "national_id"]
    start: int
    end: int
    value: str


def _iban_ok(digits: str) -> bool:
    """ISO 13616: EG moved to the end as 1416, then the whole number is 1 modulo 97."""
    return int(digits[2:] + "1416" + digits[:2]) % 97 == 1


def _card_ok(digits: str) -> bool:
    """A Visa, Mastercard, Meeza, Amex or similar prefix, and the Luhn check digit."""
    if digits[0] not in "3456" and not 2221 <= int(digits[:4]) <= 2720:
        return False
    total = 0
    for i, c in enumerate(reversed(digits)):
        n = int(c) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0


def _national_id_ok(digits: str) -> bool:
    """A century digit, a real birth date and a governorate code."""
    year = (1900 if digits[0] == "2" else 2000) + int(digits[1:3])
    try:
        date(year, int(digits[3:5]), int(digits[5:7]))
    except ValueError:
        return False
    return int(digits[7:9]) in _GOVERNORATES


def find_personal(text: str) -> Iterator[PersonalMatch]:
    for m in _IBAN.finditer(text):
        digits = re.sub(r"\D", "", m.group(0))
        if _iban_ok(digits):
            yield PersonalMatch("iban", m.start(), m.end(), "EG" + digits)
    for m in _CARD.finditer(text):
        digits = re.sub(r"\D", "", m.group(0))
        if _card_ok(digits):
            yield PersonalMatch("card", m.start(), m.end(), digits)
    for m in _NATIONAL_ID.finditer(text):
        digits = re.sub(r"\D", "", m.group(0))
        if _national_id_ok(digits):
            yield PersonalMatch("national_id", m.start(), m.end(), digits)
