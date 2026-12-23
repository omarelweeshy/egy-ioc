"""Numbers spelled the way Egyptians say them must come back as the same number."""

from egy_ioc import extract

_UNITS = ["", "واحد", "اتنين", "تلاتة", "أربعة", "خمسة", "ستة", "سبعة", "تمانية", "تسعة"]
_TEENS = [
    "عشرة",
    "حداشر",
    "اتناشر",
    "تلتاشر",
    "أربعتاشر",
    "خمستاشر",
    "ستاشر",
    "سبعتاشر",
    "تمنتاشر",
    "تسعتاشر",
]
_TENS = ["", "", "عشرين", "تلاتين", "أربعين", "خمسين", "ستين", "سبعين", "تمانين", "تسعين"]
_HUNDREDS = [
    "",
    "مية",
    "ميتين",
    "تلتمية",
    "ربعمية",
    "خمسمية",
    "ستمية",
    "سبعمية",
    "تمنمية",
    "تسعمية",
]


def _below_thousand(n: int) -> list[str]:
    hundreds, rest = divmod(n, 100)
    parts = [_HUNDREDS[hundreds]] if hundreds else []
    if 10 <= rest < 20:
        parts.append(_TEENS[rest - 10])
    else:
        parts += [w for w in (_UNITS[rest % 10], _TENS[rest // 10]) if w]
    return parts


def _spell(n: int) -> str:
    thousands, rest = divmod(n, 1000)
    parts: list[str] = []
    if thousands == 1:
        parts.append("ألف")
    elif thousands == 2:
        parts.append("ألفين")
    elif thousands:
        parts.append(
            " و".join(_below_thousand(thousands)) + (" آلاف" if thousands <= 10 else " ألف")
        )
    return " و".join(parts + _below_thousand(rest))


def test_spelled_numbers_round_trip() -> None:
    for n in [*range(1, 1200), *range(1200, 1_000_000, 487)]:
        text = f"ادفع {_spell(n)} جنيه"
        assert [i.value for i in extract(text, {"amount"})] == [str(n)], text
