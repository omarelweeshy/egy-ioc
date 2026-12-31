"""Money amounts in Egyptian pounds, in digits ("5 آلاف جنيه") or words ("خمسمية جنيه").

Runs on the folded text, so "جنيه" and "جنية" are one form and "EGP" is lowercase.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from egy_ioc.number_words import find_numbers
from egy_ioc.spans import Spans

_NUM = r"(?P<num>\d{1,3}(?:,\d{3})+|\d+)(?:\.(?P<frac>\d{1,2}))?"
_MULT = r"(?:\s?(?P<mult>الف|الاف|مليون|k|alf|t?alaf|million|milyon)(?![^\W\d_]))?"
_CUR = (
    r"(?P<cur>جنيه(?:ا|ات)?|ج\s?\.\s?م\.?|جم|ج|egp|l\.e\.?|le|pounds?|g[ei]?n[ei]{1,2}h)"
    r"(?![^\W\d_])"
)
_WORDS_CUR = re.compile(r"[ ]{0,3}جنيه(?:ا|ات)?(?![^\W\d_])")
_AFTER = re.compile(rf"(?<![0-9A-Za-z.,]){_NUM}{_MULT}\s?{_CUR}")
_BEFORE = re.compile(
    rf"(?<![0-9A-Za-z])(?P<cur>egp|l\.e\.?|le|ج\.م)\s?{_NUM}{_MULT}(?![0-9A-Za-z])"
)
_MULTIPLIERS = {
    **dict.fromkeys(("الف", "الاف", "k", "alf", "alaf", "talaf"), 1000),
    **dict.fromkeys(("مليون", "million", "milyon"), 1_000_000),
}


@dataclass(frozen=True, slots=True)
class AmountMatch:
    start: int
    end: int
    value: str  # decimal string in EGP, e.g. "5000" or "6.50"


def _text(amount: Decimal) -> str:
    return str(int(amount)) if amount == amount.to_integral_value() else f"{amount:.2f}"


def _value(m: re.Match[str]) -> str:
    amount = Decimal(m.group("num").replace(",", ""))
    if m.group("frac"):
        amount += Decimal(m.group("frac")) / Decimal(10 ** len(m.group("frac")))
    if m.group("mult"):
        amount *= _MULTIPLIERS[m.group("mult")]
    return _text(amount)


def find_amounts(folded: str) -> list[AmountMatch]:
    # Words first: in "3 مليون و200 ألف جنيه" the digits alone would give only the 200,000.
    out: list[AmountMatch] = []
    taken = Spans(len(folded))
    for n in find_numbers(folded):
        cur = _WORDS_CUR.match(folded, n.end)
        if cur is not None and n.value > 0:
            out.append(AmountMatch(n.start, cur.end(), _text(n.value)))
            taken.claim(n.start, cur.end())
    for pattern in (_AFTER, _BEFORE):
        for m in pattern.finditer(folded):
            if taken.free(m.start(), m.end()):
                out.append(AmountMatch(m.start(), m.end(), _value(m)))
                taken.claim(m.start(), m.end())
    return sorted(out, key=lambda a: a.start)
