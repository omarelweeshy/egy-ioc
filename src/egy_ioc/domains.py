"""Host analysis: valid TLD, rough registrable site, shorteners, free hosting, official brand
domains and lookalikes.

Lookalike checks are heuristics with known false positives (a real but unlisted brand domain)
and false negatives (a lookalike that shares no token with the brand). They say why they fired,
so a reviewer can judge each hit. The Public Suffix List isn't used, to stay dependency-free;
`site` is an approximation that knows common country suffixes such as com.eg and co.uk, and
common free hosts.
"""

from __future__ import annotations

import contextlib
import ipaddress
import re
from dataclasses import dataclass
from functools import cache
from importlib import resources

from egy_ioc.brands import BRANDS, CONTEXT_TOKENS, Brand
from egy_ioc.normalize import fold

_LABEL = re.compile(r"[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?")
_NUMBER = re.compile(r"0x[0-9a-f]*|[0-9]+")

# RFC 2606 reserved names: accepted so tests and docs never have to name a real domain.
_RESERVED_TLDS = frozenset({"test", "example", "invalid", "localhost"})

# "com.eg", "co.uk", "gov.ph": under a two-letter country code these words are almost always
# public suffixes, so the registered name is one label further left.
_SECOND_LEVEL_WORDS = frozenset(
    {"ac", "co", "com", "edu", "gob", "gouv", "gov", "mil", "net", "org"}
)
_SECOND_LEVEL = frozenset({"eun.eg", "info.eg", "name.eg", "sci.eg"})

SHORTENERS = frozenset(
    {
        "bit.ly",
        "bitly.com",
        "tinyurl.com",
        "t.ly",
        "cutt.ly",
        "rb.gy",
        "is.gd",
        "v.gd",
        "shorturl.at",
        "shorturl.asia",
        "tiny.cc",
        "ow.ly",
        "buff.ly",
        "s.id",
        "rebrand.ly",
        "goo.su",
        "surl.li",
        "clck.ru",
        "qrco.de",
        "lnkd.in",
        "forms.gle",
        "n9.cl",
        "linktr.ee",
    }
)

# Dynamic DNS and free hosting: anyone can get a subdomain in minutes.
FREE_HOSTING = frozenset(
    {
        "duckdns.org",
        "ddns.net",
        "hopto.org",
        "zapto.org",
        "sytes.net",
        "ngrok.io",
        "ngrok-free.app",
        "ngrok.app",
        "trycloudflare.com",
        "pages.dev",
        "workers.dev",
        "vercel.app",
        "netlify.app",
        "github.io",
        "gitlab.io",
        "web.app",
        "firebaseapp.com",
        "glitch.me",
        "replit.app",
        "repl.co",
        "onrender.com",
        "herokuapp.com",
        "blogspot.com",
        "wixsite.com",
        "weebly.com",
        "000webhostapp.com",
        "webflow.io",
        "framer.app",
        "godaddysites.com",
        "surge.sh",
        "azurewebsites.net",
        "sites.google.com",
        "amplifyapp.com",
        "base44.app",
        "carrd.co",
        "dynv6.net",
        "fly.dev",
        "hostingersite.com",
        "lovable.app",
        "mooo.com",
        "myshopify.com",
        "nip.io",
        "sslip.io",
        "square.site",
        "up.railway.app",
        "wixstudio.com",
        "wordpress.com",
        # DNSHE's free registration suffixes (its public README, 2026-12-23)
        "cc.cd",
        "ccwu.cc",
        "de5.net",
        "us.ci",
        # DigitalPlat FreeDomain's suffixes (its README, 2026-12-23)
        "dpdns.org",
        "qd.je",
        "qzz.io",
        "us.kg",
        "xx.kg",
    }
)

MESSAGING_HOSTS: dict[str, str] = {
    "wa.me": "whatsapp",
    "api.whatsapp.com": "whatsapp",
    "chat.whatsapp.com": "whatsapp",
    "web.whatsapp.com": "whatsapp",
    "whatsapp.com": "whatsapp",
    "t.me": "telegram",
    "telegram.me": "telegram",
    "telegram.dog": "telegram",
}

_SKELETON = str.maketrans(
    {"0": "o", "1": "l", "i": "l", "|": "l", "3": "e", "4": "a", "5": "s", "7": "t", "8": "b"}
)


@cache
def tlds() -> frozenset[str]:
    """IANA root zone TLDs (lowercase, IDN TLDs in punycode) plus RFC 2606 reserved names."""
    raw = resources.files("egy_ioc").joinpath("data/tlds-alpha-by-domain.txt").read_text("utf-8")
    names = {x.strip().lower() for x in raw.splitlines() if x.strip() and not x.startswith("#")}
    return frozenset(names | _RESERVED_TLDS)


def to_ascii(host: str) -> str | None:
    """Lowercase ASCII (punycode) form of a host, or None if it can't be encoded."""
    host = host.lower().rstrip(".")
    if host.isascii():
        return host
    try:
        return host.encode("idna").decode("ascii")
    except UnicodeError:
        return None


def to_unicode(host: str) -> str:
    labels: list[str] = []
    for label in host.split("."):
        if label.startswith("xn--"):
            with contextlib.suppress(UnicodeError):
                label = label.encode("ascii").decode("idna")
        labels.append(label)
    return ".".join(labels)


def has_valid_tld(host: str) -> bool:
    return host.rsplit(".", 1)[-1] in tlds()


def _suffix(host: str, suffixes: frozenset[str]) -> str | None:
    """The longest entry that `host` is or sits under."""
    while host:
        if host in suffixes:
            return host
        _, _, host = host.partition(".")
    return None


def _is_second_level(label: str, tld: str) -> bool:
    return (len(tld) == 2 and label in _SECOND_LEVEL_WORDS) or f"{label}.{tld}" in _SECOND_LEVEL


def site_of(host: str) -> str:
    """Approximate registrable domain: the part a person had to register or claim."""
    labels = host.split(".")
    free = _suffix(host, FREE_HOSTING)
    if free is not None:
        n = free.count(".") + 2
        return ".".join(labels[-n:]) if len(labels) >= n else host
    if len(labels) >= 3 and _is_second_level(labels[-2], labels[-1]):
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def _name_tokens(host: str, site: str) -> list[str]:
    """Labels and hyphen parts of the host, without its public suffix."""
    labels = host.split(".")
    free = _suffix(host, FREE_HOSTING)
    if free is not None:
        keep = labels[: len(labels) - (free.count(".") + 1)]
    else:
        keep = labels[: len(labels) - (site.count("."))]
    return [t for label in keep for t in re.split(r"-+", label) if t and t != "www"]


@cache
def _brand_skeletons(brand_id: str) -> tuple[tuple[str, str], ...]:
    """(token, skeleton) pairs of a brand, worked out once."""
    return tuple((t, _skeleton(t)) for b in BRANDS if b.id == brand_id for t in b.tokens)


def _skeleton(s: str) -> str:
    return s.translate(_SKELETON).replace("rn", "m").replace("vv", "w")


def _edit_distance_le1(a: str, b: str) -> bool:
    """True if a and b differ by at most one insertion, deletion, substitution or swap."""
    if len(a) > len(b):
        a, b = b, a
    if len(b) - len(a) > 1:
        return False
    i = next((i for i, c in enumerate(a) if c != b[i]), len(a))  # first difference
    if len(a) < len(b):
        return a[i:] == b[i + 1 :]
    if a[i + 1 :] == b[i + 1 :]:
        return True
    return a[i : i + 2] == b[i : i + 2][::-1] and a[i + 2 :] == b[i + 2 :]


@dataclass(frozen=True, slots=True)
class HostInfo:
    host: str  # lowercase ASCII (punycode)
    unicode_host: str
    site: str
    official: str | None = None  # brand id when the host is a confirmed official domain
    lookalike: str | None = None  # brand id when the host looks like one
    reason: str | None = None  # why `lookalike` fired
    shortener: bool = False
    free_hosting: bool = False
    ip_address: bool = False

    @property
    def punycode(self) -> bool:
        return "xn--" in self.host

    def attrs(self) -> dict[str, str]:
        out = {"host": self.host, "site": self.site}
        if self.unicode_host != self.host:
            out["unicode_host"] = self.unicode_host
        if self.punycode:
            out["punycode"] = "true"
        if self.official:
            out["official_brand"] = self.official
        if self.lookalike:
            out["lookalike_brand"] = self.lookalike
            out["lookalike_reason"] = self.reason or ""
        if self.shortener:
            out["shortener"] = "true"
        if self.free_hosting:
            out["free_hosting"] = "true"
        if self.ip_address:
            out["ip_address"] = "true"
        return out


_OFFICIAL = {d: b.id for b in reversed(BRANDS) for d in b.official}
_OFFICIAL_DOMAINS = frozenset(_OFFICIAL)


def _official_brand(host: str) -> str | None:
    found = _suffix(host, _OFFICIAL_DOMAINS)
    return _OFFICIAL[found] if found else None


@dataclass(frozen=True, slots=True)
class _NameParts:
    """What every brand check needs from a host, worked out once per host."""

    tokens: list[str]
    folded_tokens: list[str]
    joined: str
    joined_folded: str
    skeleton: str
    typo_tokens: list[str]  # long enough for a typo check
    has_context: bool


def _name_parts(host: str, unicode_host: str, site: str) -> _NameParts:
    tokens = _name_tokens(host, site)
    # Homoglyphs: compare the Unicode form with Cyrillic/Greek folded to Latin as well.
    folded = fold(unicode_host)
    folded_tokens = _name_tokens(folded, site_of(folded))
    joined_folded = "".join(folded_tokens)
    return _NameParts(
        tokens=tokens,
        folded_tokens=folded_tokens,
        joined="".join(tokens),
        joined_folded=joined_folded,
        skeleton=_skeleton(joined_folded),
        typo_tokens=[t for t in folded_tokens if len(t) >= 5],
        has_context=any(t in CONTEXT_TOKENS for t in tokens),
    )


def _lookalike(host: str, name: _NameParts, b: Brand) -> str | None:
    if not b.official:
        return None
    for d in b.official:  # "ipn.eg.verify-account.top": the real domain worn as a costume
        if d in host and re.search(rf"(?:^|[.-]){re.escape(d)}(?:[.-]|$)", host):
            return "official_domain_in_name"
    if b.generic and not name.has_context:
        return None
    for t, skeleton in _brand_skeletons(b.id):
        if t in name.joined:
            return "contains_brand"
        if t in name.joined_folded or skeleton in name.skeleton:
            return "homoglyph"
        if len(t) >= 6:
            for x in name.typo_tokens:
                if abs(len(x) - len(t)) <= 1 and _edit_distance_le1(x, t):
                    return "typo"
    for st in b.short_tokens:
        if st in name.tokens or st in name.folded_tokens:
            return "brand_label"
    return None


def _ip_address(host: str) -> str | None:
    """The address a browser opens for a host written as a number, in any form it accepts:
    192.0.2.7, 3221225991, 0xC0000207, 0300.0.2.7 or [2001:db8::7]. None if it accepts none."""
    if host.startswith("["):
        try:
            return str(ipaddress.IPv6Address(host[1:].removesuffix("]")))
        except ValueError:
            return None
    parts = host.split(".")
    if len(parts) > 4:
        return None
    numbers: list[int] = []
    for p in parts:
        if not _NUMBER.fullmatch(p):
            return None
        base = 16 if p.startswith("0x") else 8 if len(p) > 1 and p[0] == "0" else 10
        try:
            numbers.append(int(p[2:] or "0", 16) if base == 16 else int(p, base))
        except ValueError:  # an 8 or 9 in an octal number, or thousands of digits
            return None
    *high, last = numbers
    if any(n > 255 for n in high) or last >= 256 ** (4 - len(high)):
        return None
    return str(ipaddress.IPv4Address(last + sum(n << (24 - 8 * i) for i, n in enumerate(high))))


def analyze_host(host: str) -> HostInfo | None:
    """None when no browser would open the host: characters or labels that can't be in one, no
    valid TLD, or an impossible IP address."""
    ascii_host = to_ascii(host)
    if not ascii_host:
        return None
    if ascii_host[0] == "[" or _NUMBER.fullmatch(ascii_host.rsplit(".", 1)[-1]):
        ip = _ip_address(ascii_host)
        return HostInfo(ip, ip, ip, ip_address=True) if ip else None
    if "." not in ascii_host or len(ascii_host) > 253:
        return None
    if not all(_LABEL.fullmatch(x) for x in ascii_host.split(".")) or not has_valid_tld(ascii_host):
        return None
    bare = ascii_host[4:] if ascii_host.startswith("www.") else ascii_host
    unicode_host = to_unicode(ascii_host)
    site = site_of(bare)
    official = _official_brand(bare)
    lookalike = reason = None
    if official is None:
        name = _name_parts(bare, to_unicode(bare), site)
        for b in BRANDS:
            reason = _lookalike(bare, name, b)
            if reason:
                lookalike = b.id
                break
    return HostInfo(
        host=ascii_host,
        unicode_host=unicode_host,
        site=site,
        official=official,
        lookalike=lookalike,
        reason=reason,
        shortener=site in SHORTENERS or bare in SHORTENERS,
        free_hosting=_suffix(bare, FREE_HOSTING) is not None,
    )
