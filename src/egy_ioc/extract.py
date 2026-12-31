"""Find every indicator in one message.

Passes run in a fixed order and later passes skip spans that earlier ones claimed: links first
(so digits inside a URL aren't read as a phone number), then emails, InstaPay handles, IBANs,
cards, national IDs, phone numbers, amounts, hotlines and file names. Brand mentions skip links
and handles too. Wallets and signals are added on top and may overlap other indicators.
"""

from __future__ import annotations

import re
from bisect import bisect_left, bisect_right
from collections.abc import Collection
from dataclasses import dataclass
from functools import cache
from urllib.parse import unquote

from egy_ioc.amounts import find_amounts
from egy_ioc.brands import BRANDS_BY_ID, folded_aliases, folded_wallet_keywords
from egy_ioc.domains import MESSAGING_HOSTS, analyze_host
from egy_ioc.hotlines import find_hotlines
from egy_ioc.keywords import compile_alternation, find_words
from egy_ioc.model import Indicator, IndicatorType
from egy_ioc.normalize import Normalized, normalize
from egy_ioc.personal import find_personal
from egy_ioc.phones import egyptian_e164, find_phones, operator_of
from egy_ioc.signals import find_mixed_script, find_otp_requests
from egy_ioc.spans import Spans

_ARABIC = "\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff\ufb50-\ufdff\ufe70-\ufeff"
# Curly quotes, dashes, bullets, arrows and emoji end a link: "https://evil.test👇" is common.
# U+2100 to U+218F is left out: it holds the Kelvin sign, which equals "k" when case is ignored.
_SYMBOLS = "«»\u2000-\u206f\u2190-\u2bff\u3000-\u303f\ufe00-\ufe0f\U0001f000-\U0001faff"
_URL_CHAR = rf"[^\s<>\"'`{_SYMBOLS}{_ARABIC}]"
_DOT = r"(?:\.|\[\.\]|\(\.\)|\{\.\}|\[dot\]|\(dot\))"
# Not in the middle of a defanged name, so a long "a[.]b[.]c..." is read once and not from each dot.
_NOT_AFTER_DOT = r"(?<!\[\.\])(?<!\(\.\))(?<!\{\.\})(?<!\[dot\])(?<!\(dot\))"
_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_TLD = r"(?:[a-z]{2,24}|xn--[a-z0-9-]{2,59})"
_AR_LABEL = r"[\u0621-\u064a0-9-]+"

_ARABIC_URL = re.compile(
    rf"(?<![\u0621-\u064a0-9.-])(?:https?://)?(?:{_AR_LABEL}\.)+مصر(?![\u0621-\u064a])"
    rf"(?:/{_URL_CHAR}*)?",
    re.I,
)
# "https:\\evil.test" too: a browser reads a backslash as a slash.
_SCHEME_URL = re.compile(
    rf"(?<![A-Za-z0-9])h(?:tt|xx)ps?(?:\[://\]|(?::|\[:\])[/\\]{{2,}}){_URL_CHAR}+", re.I
)
_WWW_URL = re.compile(rf"(?<![A-Za-z0-9@./-])www{_DOT}{_URL_CHAR}+", re.I)
# Not followed by "@": "first.last@x.com" and "fake.shop@instapay" are an email and a handle.
_BARE = re.compile(
    rf"(?<![A-Za-z0-9@./_-]){_NOT_AFTER_DOT}(?:{_LABEL}{_DOT})+{_TLD}"
    rf"(?![A-Za-z0-9@-]|{_DOT}[A-Za-z0-9])"
    rf"(?:[/?]{_URL_CHAR}*)?",
    re.I,
)
_EMAIL = re.compile(
    rf"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+(?:@|\[@\]|\[at\]|\(at\))"
    rf"(?:{_LABEL}{_DOT})+{_TLD}(?![A-Za-z0-9-])",
    re.I,
)
_HANDLE = re.compile(
    r"(?<![A-Za-z0-9._@-])[A-Za-z0-9][A-Za-z0-9._-]{1,63}@instapay(?![A-Za-z0-9]|\.[A-Za-z0-9])",
    re.I,
)
_FILE = re.compile(
    r"(?<![A-Za-z0-9_./-])[A-Za-z0-9_\-\u0621-\u064a.]{1,80}\.(?:apk|xapk|apks|exe|scr|msi|jar)"
    r"(?![A-Za-z0-9])",
    re.I,
)
# wa.me/2010..., ...?phone=2010... and t.me/+2010... (but not the invite t.me/+AbC123).
_LINK_PHONE = re.compile(
    rf"(?:(?<![a-z0-9])wa{_DOT}me/|(?<![a-z0-9])t{_DOT}me/(?=\+|%2b)|[?&]phone=)(?:%2b|\+|00)?"
    r"(\d{8,15})(?![\w-])",
    re.I,
)
_RISKY_EXT = re.compile(r"\.(apk|xapk|apks|exe|scr|msi|jar)(?:$|[?#])", re.I)

_DEFANG_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bhxxp(s?)", re.I), r"http\1"),
    (re.compile(r"\[\s*(?:\.|dot)\s*\]|\(\s*(?:\.|dot)\s*\)|\{\s*(?:\.|dot)\s*\}", re.I), "."),
    (re.compile(r"\[://\]"), "://"),
    (re.compile(r"\[:\]"), ":"),
    (re.compile(r"\[\s*(?:@|at)\s*\]|\(\s*(?:@|at)\s*\)", re.I), "@"),
)
_TRAILING = ".,;:!?)]}>'\"*"
_OPENING = {")": "(", "]": "[", "}": "{"}
_DEFANG_MARK = re.compile(r"\[\.\]|\(\.\)|\{\.\}|\[dot\]|\(dot\)|hxxp|\[:\]|\[://\]|\[@\]", re.I)
_FILE_LIKE_TLDS = frozenset({"py", "sh", "md", "rs", "pl", "ps", "js", "go", "cs", "zip", "mov"})
_ORDER: dict[str, int] = {"url": 0, "messaging_link": 0, "instapay_link": 0, "domain": 0}


def refang(text: str) -> str:
    for pattern, repl in _DEFANG_RULES:
        text = pattern.sub(repl, text)
    return text


@cache
def _brand_pattern() -> re.Pattern[str]:
    return compile_alternation(a for a, _ in folded_aliases())


@cache
def _brand_lookup() -> dict[str, str]:
    return {re.sub(r"\s+", " ", a): b for a, b in folded_aliases()}


@cache
def _wallet_pattern() -> re.Pattern[str]:
    return compile_alternation(k for k, _ in folded_wallet_keywords())


@cache
def _wallet_lookup() -> dict[str, str]:
    return {re.sub(r"\s+", " ", k): p for k, p in folded_wallet_keywords()}


class _Builder:
    def __init__(self, n: Normalized) -> None:
        self.n = n
        self.found: list[Indicator] = []
        self.taken = Spans(len(n.text))
        self.links = Spans(len(n.text))

    def free(self, start: int, end: int) -> bool:
        return self.taken.free(start, end)

    def add(
        self,
        kind: IndicatorType,
        value: str,
        start: int,
        end: int,
        attrs: dict[str, str] | None = None,
        claim: bool = True,
    ) -> None:
        s, e = self.n.span(start, end)
        self.found.append(Indicator(kind, value, self.n.source[s:e], s, e, attrs or {}))
        if claim:
            self.taken.claim(start, end)
            if kind in {"url", "domain", "messaging_link"}:
                self.links.claim(start, end)


def _strip_trailing(text: str, start: int, end: int) -> int:
    """Leave out the punctuation of the sentence, but keep a bracket the link itself opened, as in
    /wiki/Name_(city)."""
    unopened = {
        c: text.count(c, start, end) - text.count(o, start, end) for c, o in _OPENING.items()
    }
    while end > start and text[end - 1] in _TRAILING:
        c = text[end - 1]
        if c in _OPENING:
            if unopened[c] <= 0 or _DEFANG_MARK.search(text[max(start, end - 6) : end]):
                break
            unopened[c] -= 1
        end -= 1
    return end


@dataclass(frozen=True, slots=True)
class _Url:
    scheme: str  # with "://", or ""
    userinfo: str  # with "@", or ""
    host: str  # decoded, lowercase
    port: str  # with ":", or ""
    rest: str  # path, query and fragment
    backslash: bool


def _split_url(url: str) -> _Url:
    """The parts of a refanged URL as a browser reads them: a backslash is a slash, everything
    before the last "@" is a user name, and %-codes in the host are decoded."""
    scheme = ""
    m = re.match(r"([a-z]+):[/\\]{2,}", url, re.I)
    slashes = ""
    if m:
        scheme, slashes = m.group(1).lower() + "://", m.group(0)
        url = url[m.end() :]
    cut = re.search(r"[/\\?#]", url)
    authority, rest = (url[: cut.start()], url[cut.start() :]) if cut else (url, "")
    path = re.match(r"[^?#]*", rest)
    end = path.end() if path else 0
    userinfo, at, host = authority.rpartition("@")
    name = re.sub(r":\d*$", "", host)
    return _Url(
        scheme=scheme,
        userinfo=userinfo + at,
        host=unquote(name).lower(),
        port=host[len(name) :],
        rest=rest[:end].replace("\\", "/") + rest[end:],
        backslash="\\" in slashes or "\\" in rest[:end],
    )


def _links(b: _Builder) -> None:
    text = b.n.text
    for pattern in (_ARABIC_URL, _SCHEME_URL, _WWW_URL, _BARE):
        for m in pattern.finditer(text):
            start = m.start()
            end = _strip_trailing(text, start, m.end())
            if end <= start or not b.free(start, end):
                continue
            raw = text[start:end]
            whole = refang(raw)
            url = _split_url(whole)
            info = analyze_host(url.host)
            if info is None:
                continue
            tld = info.host.rsplit(".", 1)[-1]
            defanged = whole != raw
            if pattern is _BARE and not url.rest and tld in _FILE_LIKE_TLDS and not defanged:
                continue
            attrs = info.attrs()
            if defanged:
                attrs["defanged"] = "true"
            if url.userinfo:  # https://instapay.eg@evil.test/ goes to evil.test
                attrs["userinfo_in_url"] = "true"
            if url.backslash:  # so does https://evil.test\.instapay.eg/
                attrs["backslash_in_url"] = "true"
            ext = _RISKY_EXT.search(url.rest)
            if ext:
                attrs["file_ext"] = ext.group(1).lower()
            host = url.host
            if info.ip_address:
                host = f"[{info.host}]" if ":" in info.host else info.host
            value = url.scheme + url.userinfo.lower() + host + url.port + url.rest
            platform = MESSAGING_HOSTS.get(info.host)
            if platform is not None:
                attrs["platform"] = platform
                b.add("messaging_link", value, start, end, attrs)
                _messaging_phone(b, start, raw)
            elif info.host == "ipn.eg":
                b.add("instapay_link", value, start, end, attrs)
            elif url.scheme or url.rest:
                b.add("url", value, start, end, attrs)
            else:
                b.add("domain", info.host, start, end, attrs)


def _messaging_phone(b: _Builder, url_start: int, raw: str) -> None:
    m = _LINK_PHONE.search(raw)
    if m is None:
        return
    digits = m.group(1)
    e164 = egyptian_e164(digits)
    start, end = url_start + m.start(1), url_start + m.end(1)
    if e164 is not None:
        attrs = {"country": "EG", "operator": operator_of(e164), "in_link": "true"}
        b.add("phone", e164, start, end, attrs, claim=False)
    else:
        attrs = {"country": "intl", "in_link": "true"}
        b.add("phone", "+" + digits, start, end, attrs, claim=False)


def _emails_and_handles(b: _Builder) -> None:
    text = b.n.text
    for m in _EMAIL.finditer(text):
        if not b.free(m.start(), m.end()):
            continue
        value = refang(m.group(0)).lower()
        info = analyze_host(value.rsplit("@", 1)[-1])
        if info is not None:
            b.add("email", value, m.start(), m.end(), info.attrs())
    for m in _HANDLE.finditer(text):
        if b.free(m.start(), m.end()):
            b.add("instapay_handle", m.group(0).lower(), m.start(), m.end())


def _personal(b: _Builder) -> None:
    for p in find_personal(b.n.text):
        if b.free(p.start, p.end):
            attrs = {"country": "EG", "bank_code": p.value[4:8]} if p.type == "iban" else {}
            b.add(p.type, p.value, p.start, p.end, attrs)


def _phones(b: _Builder) -> None:
    for p in find_phones(b.n.text):
        if not b.free(p.start, p.end):
            continue
        attrs = {"country": p.country}
        if p.operator:
            attrs["operator"] = p.operator
        b.add("phone", p.e164, p.start, p.end, attrs)


def _wallets(b: _Builder) -> None:
    """A mobile number is a wallet when a wallet word is near it. The nearest word decides."""
    lookup = _wallet_lookup()
    words = [  # in order, and never overlapping
        (*b.n.span(m.start(), m.end()), lookup[re.sub(r"\s+", " ", m.group(0))])
        for m in find_words(b.n.folded, _wallet_pattern())
        if b.links.free(m.start(), m.end())
    ]
    starts, ends = [w[0] for w in words], [w[1] for w in words]
    for p in [i for i in b.found if i.type == "phone" and "operator" in i.attrs]:
        near: list[tuple[int, str]] = []
        before, after = bisect_right(ends, p.start) - 1, bisect_left(starts, p.end)
        if before >= 0 and p.start - ends[before] <= 60:
            near.append((p.start - ends[before], words[before][2]))
        if after < len(words) and starts[after] - p.end <= 40:
            near.append((starts[after] - p.end, words[after][2]))
        if near:
            provider = min(near, key=lambda x: x[0])[1]
            b.found.append(
                Indicator("wallet", p.value, p.raw, p.start, p.end, {"provider": provider})
            )


def _amounts_hotlines_files(b: _Builder) -> None:
    for a in find_amounts(b.n.folded):
        if b.free(a.start, a.end):
            b.add("amount", a.value, a.start, a.end, {"currency": "EGP"})
    for h in find_hotlines(b.n.folded):
        if b.free(h.start, h.end):
            b.add("hotline", h.number, h.start, h.end, {"country": "EG"})
    for m in _FILE.finditer(b.n.text):
        if b.free(m.start(), m.end()):
            ext = m.group(0).rsplit(".", 1)[-1].lower()
            b.add("file", m.group(0), m.start(), m.end(), {"ext": ext})


def _brands(b: _Builder) -> None:
    lookup = _brand_lookup()
    for m in find_words(b.n.folded, _brand_pattern()):
        if b.free(m.start(), m.end()):
            brand = lookup[re.sub(r"\s+", " ", m.group(0))]
            b.add("brand", brand, m.start(), m.end(), {"name": BRANDS_BY_ID[brand].name}, False)


def _signals(b: _Builder) -> None:
    for s in find_otp_requests(b.n.folded) + find_mixed_script(b.n.text):
        b.add("signal", s.name, s.start, s.end, {"detail": s.detail}, claim=False)


def extract(text: str, types: Collection[IndicatorType] | None = None) -> list[Indicator]:
    """All indicators in `text`, ordered by position. `types` keeps only those types."""
    b = _Builder(normalize(text))
    if b.n.text:
        _links(b)
        _emails_and_handles(b)
        _personal(b)
        _phones(b)
        _wallets(b)
        _amounts_hotlines_files(b)
        _brands(b)
        _signals(b)
    found = b.found if types is None else [i for i in b.found if i.type in types]
    return sorted(found, key=lambda i: (i.start, _ORDER.get(i.type, 1), i.type))
