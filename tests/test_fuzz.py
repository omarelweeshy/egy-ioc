"""Random mixed-script input: extraction must never crash, and evidence must stay exact."""

import random
import time

import pytest

from egy_ioc import extract, redact

_PIECES = (
    "٠١٠٠",
    "٠٠٠",
    "0100",
    "+20",
    "011",
    " ",
    "-",
    ".",
    "\n",
    "ـ",
    "\u200f",
    "\u200b",
    "َ",
    "فودافون كاش",
    "إنستاباي",
    "البنك الأهلي",
    "جنيه",
    "آلاف",
    "ابعتلي",
    "الكود",
    "ألف",
    " و",
    "خمسمية",
    "نص",
    "مليون",
    "اتصل",
    "19555",
    "https://",
    "hxxps://",
    "[.]",
    "www.",
    "bit.ly/",
    "wa.me/2010",
    "@instapay",
    "@",
    "cib",
    "eg",
    "test",
    "xn--",
    "ﻻ",
    "ﺍﻧﺴﺘﺎﺑﺎﻱ",
    "а",
    "Ｆ",
    "İ",
    "/",
    "?",
    "=",
    "%2B",
    "(",
    ")",
    "،",
    "؟",
    "مصر",
    "\\",
    "%2e",
    "–",
    "’",
    "EG38",
    "t.me/+",
    "👇",
    "4111 1111 1111 1111",
    "29001011234567",
    "apk",
    "EGP",
    "5",
    "7",
    "9",
    "00",
    "a",
    "z",
)


def test_a_long_export_is_read_in_a_few_seconds() -> None:
    line = "حول {0} جنيه على فودافون كاش 0100{0:07d} https://a{0}.test/x اتصل 19555 ابعتلي الكود"
    text = "\n".join(line.format(i) for i in range(3000))
    start = time.perf_counter()
    assert len(extract(text)) == 3000 * 7
    assert time.perf_counter() - start < 8  # about 1 s on a laptop, 25 s before it was linear


@pytest.mark.parametrize(
    "piece",
    [
        "a.",
        "a[.]",
        "a-",
        "www.",
        "http://",
        "http://x.test/)",
        "1",
        "0 1 ",
        "+",
        "a@",
        "ميه و",
        "ا",
        "ابعتلي ",
        "ابعتلي الكود ",
        "اتصل 19555 ",
        "4111 ",
        "EG38 ",
    ],
)
def test_no_input_makes_a_pattern_run_away(piece: str) -> None:
    text = piece * (40_000 // len(piece))
    start = time.perf_counter()
    redact(text)
    assert time.perf_counter() - start < 3


def test_random_messages() -> None:
    rng = random.Random(20261025)  # noqa: S311 - seeded test data, not security
    for _ in range(3000):
        text = "".join(rng.choice(_PIECES) for _ in range(rng.randint(0, 25)))
        for i in extract(text):
            assert text[i.start : i.end] == i.raw, (text, i)
        redact(text)
