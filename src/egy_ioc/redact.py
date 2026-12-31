"""Replace personal identifiers in a message with placeholders, for datasets and reports.

Without a key, each distinct value gets a numbered placeholder ([PHONE_1], [PHONE_2], ...) that
is only stable within one message. With a key, placeholders carry a keyed hash ([PHONE:3f9a...])
that is stable across messages, so campaigns can still be linked after redaction.

Links are kept, because they are the evidence, but a phone number, an email, a card, an IBAN or a
national ID written inside a link is replaced too ("https://.../pay?to=[PHONE_1]").

Why a key: Egypt has about 400 million possible mobile numbers (4 prefixes x 10^8). A plain
SHA-256 of a number is reversed by hashing all of them, which takes minutes on a laptop. An HMAC
can't be reversed without the key, so keep the key secret and out of the repository.
"""

from __future__ import annotations

import hashlib
import hmac
import re
from collections.abc import Collection, Iterator
from urllib.parse import unquote

from egy_ioc.extract import extract
from egy_ioc.model import Indicator, IndicatorType
from egy_ioc.normalize import normalize
from egy_ioc.personal import find_personal
from egy_ioc.phones import egyptian_e164

DEFAULT_TYPES: frozenset[IndicatorType] = frozenset(
    {
        "phone",
        "wallet",
        "email",
        "instapay_handle",
        "instapay_link",
        "iban",
        "card",
        "national_id",
    }
)
_LABELS: dict[str, str] = {
    "phone": "PHONE",
    "wallet": "PHONE",
    "email": "EMAIL",
    "instapay_handle": "INSTAPAY",
    "instapay_link": "INSTAPAY_LINK",
    "iban": "IBAN",
    "card": "CARD",
    "national_id": "NATIONAL_ID",
    "url": "URL",
    "domain": "DOMAIN",
    "messaging_link": "LINK",
}
_LINKS = frozenset({"url", "messaging_link"})
_LINK_PHONE = re.compile(
    r"(?<!\d)(?:(?:(?:%2b|\+|00)?20|0)1[0125]\d{8}|(?:%2b|\+)[1-9]\d{7,14})(?!\d)", re.I
)
_LINK_EMAIL = re.compile(r"[a-z0-9._+-]+(?:@|%40)[a-z0-9-]+(?:\.[a-z0-9-]+)+", re.I)

_Span = tuple[int, int, IndicatorType, str]  # start, end, type, value


def keyed_id(value: str, key: bytes, length: int = 12) -> str:
    return hmac.new(key, value.encode("utf-8"), hashlib.sha256).hexdigest()[:length]


def _inside(link: Indicator) -> Iterator[_Span]:
    """Personal data in the path, query or fragment of a link. The host stays readable."""
    n = normalize(link.raw)
    after_host = re.match(r"(?:[a-z]+\S{0,3}[/\\]{2,}|)[^/\\?#]*", n.text, re.I)
    skip = after_host.end() if after_host else 0
    found: list[tuple[int, int, IndicatorType, str]] = [
        (p.start, p.end, p.type, p.value) for p in find_personal(n.text)
    ]
    for m in _LINK_PHONE.finditer(n.text):
        digits = re.sub(r"\D", "", unquote(m.group(0)))
        found.append((m.start(), m.end(), "phone", egyptian_e164(digits) or "+" + digits))
    for m in _LINK_EMAIL.finditer(n.text, skip):
        found.append((m.start(), m.end(), "email", unquote(m.group(0)).lower()))
    for start, end, kind, value in found:
        if start >= skip:
            s, e = n.span(start, end)
            yield link.start + s, link.start + e, kind, value


def redact(
    text: str,
    types: Collection[IndicatorType] = DEFAULT_TYPES,
    key: bytes | None = None,
) -> str:
    chosen: list[_Span] = []
    for i in extract(text):
        chosen.append((i.start, i.end, i.type, i.value))
        if i.type in _LINKS:
            chosen.extend(_inside(i))
    chosen = [c for c in chosen if c[2] in types and c[2] in _LABELS]
    chosen.sort(key=lambda c: (c[0], -c[1]))
    spans: list[tuple[int, int, str, str]] = []  # start, end, label, value
    for start, end, kind, value in chosen:
        if spans and start < spans[-1][1]:  # inside an earlier one, or overlapping its end
            first = spans[-1]
            spans[-1] = (first[0], max(first[1], end), first[2], first[3])
            continue
        spans.append((start, end, _LABELS[kind], value))
    numbers: dict[tuple[str, str], int] = {}
    counts: dict[str, int] = {}
    out: list[str] = []
    pos = 0
    for start, end, label, value in spans:
        if key is not None:
            placeholder = f"[{label}:{keyed_id(value, key)}]"
        else:
            if (label, value) not in numbers:
                numbers[label, value] = counts[label] = counts.get(label, 0) + 1
            placeholder = f"[{label}_{numbers[label, value]}]"
        out.append(text[pos:start])
        out.append(placeholder)
        pos = end
    out.append(text[pos:])
    return "".join(out)
