"""Behaviour signals that aren't indicators but matter for triage.

- ``otp_request``: the message asks the reader to send or tell a code, OTP or password. Built for
  precision: a request verb and a code word on the same line, close together, and not negated.
  Banks' own "don't share this code" and "we will never ask you to send us your password" are
  skipped. Paraphrases are missed.
- ``mixed_script``: a word mixes Latin letters with Cyrillic or Greek lookalikes ("Instаpay" with
  a Cyrillic "а"), a common way to slip past keyword filters.
"""

from __future__ import annotations

import re
from bisect import bisect_left, bisect_right
from dataclasses import dataclass

from egy_ioc.keywords import compile_alternation, find_words
from egy_ioc.normalize import fold

_CODE_WORDS = compile_alternation(
    fold(w)
    for w in (
        "كود",
        "الكود",
        "رمز التحقق",
        "رمز التفعيل",
        "الرمز",
        "رقم سري",
        "الرقم السري",
        "باسورد",
        "الباسورد",
        "كلمة السر",
        "كلمة المرور",
        "otp",
        "code",
        "verification code",
        "activation code",
        "password",
        "pin code",
    )
)
# Imperatives only. Arabic verbs take Egyptian suffixes (ابعتلي, ابعتهولي, قوليلي). The noun
# "ارسال" is left out because legit messages say "سيتم ارسال رمز التحقق" (a code will be sent),
# and English needs an object, so "we will send you a code" doesn't fire.
_VERBS = re.compile(
    r"(?:ابعت|ارسل|اكتب|قول)[^\W\d_]*|ادي(?:ني|لي|نا)|هات(?:ي|وا)?"
    r"|(?:send|tell|give|forward)\s+(?:me|us)|(?:send|share)\s+(?:the|your|it|this)"
)
_NEGATIONS = frozenset(
    {"لا", "مش", "ممنوع", "متشاركش", "بلاش", "اوعي", "محدش", "لن", "don't", "dont", "not", "never"}
)
# Words that may stand between a negation and its verb: "never ask you to send us", "محدش من البنك
# هيقولك ابعتلي". Any other word ends the search, so "لا تقلق ابعتلي الكود" ("don't worry, send me
# the code") is still a request.
_BRIDGE = re.compile(
    r"ever|please|to|or|and|the|by|via|phone|sms|you|your|them|their|us|me|will|would"
    r"|ask(?:s|ing)?|requests?|customers?|clients?|users|anyone|share|send|give|tell"
    r"|codes?|otp|pin|password"
    r"|من|منك|حد|ابدا|(?:ال)?بنك|موظف(?:ين)?|خدمه|العملاء|ه?يقول(?:ك)?|ه?يطلب|تقول(?:ي)?"
)
_LOOK_BACK = 120
_MAX_GAP = 30
_LONGEST = 40  # longer than any code word
_MIXED = re.compile(r"[A-Za-z\u0370-\u03ff\u0400-\u04ff]+")


@dataclass(frozen=True, slots=True)
class SignalMatch:
    name: str
    start: int
    end: int
    detail: str


def _negated(folded: str, verb_start: int) -> bool:
    """True for "never ask you to send us ...", but not for "لا خلاص، ابعتلي الكود" ("no wait,
    send me the code"): a comma or a full stop ends what a negation covers."""
    before = folded[max(0, verb_start - _LOOK_BACK) : verb_start].rpartition("\n")[2]
    for word in reversed(before.replace("never, ever", "never ever").split()):
        if word in _NEGATIONS:
            return True
        if not _BRIDGE.fullmatch(word):
            return False
    return False


def find_otp_requests(folded: str) -> list[SignalMatch]:
    out: list[SignalMatch] = []
    verbs = list(find_words(folded, _VERBS))
    codes = list(find_words(folded, _CODE_WORDS))
    starts = [c.start() for c in codes]
    for v in verbs:
        if _negated(folded, v.start()):
            continue
        first = bisect_left(starts, v.start() - _MAX_GAP - _LONGEST)
        for c in codes[first : bisect_right(starts, v.end() + _MAX_GAP)]:
            lo, hi = min(v.start(), c.start()), max(v.end(), c.end())
            gap = max(c.start() - v.end(), v.start() - c.end())
            if gap <= _MAX_GAP and "\n" not in folded[lo:hi]:
                out.append(SignalMatch("otp_request", lo, hi, f"{v.group(0)} / {c.group(0)}"))
                break
    return out


def find_mixed_script(text: str) -> list[SignalMatch]:
    out: list[SignalMatch] = []
    for m in _MIXED.finditer(text):
        word = m.group(0)
        latin = any("a" <= c.lower() <= "z" for c in word)
        other = any("\u0370" <= c <= "\u04ff" for c in word)
        if latin and other:
            out.append(SignalMatch("mixed_script", m.start(), m.end(), word))
    return out
