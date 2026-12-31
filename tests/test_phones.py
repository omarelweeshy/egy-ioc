import pytest

from egy_ioc import extract
from egy_ioc.phones import egyptian_e164, find_phones


@pytest.mark.parametrize(
    ("text", "e164"),
    [
        ("01000000001", "+201000000001"),
        ("0100 000 0001", "+201000000001"),
        ("0100-000-0001", "+201000000001"),
        ("0100.000.0001", "+201000000001"),
        ("+201000000001", "+201000000001"),
        ("+20 100 000 0001", "+201000000001"),
        ("+20 (0)100 000 0001", "+201000000001"),
        ("+2001000000001", "+201000000001"),
        ("00201000000001", "+201000000001"),
        ("201000000001", "+201000000001"),
        ("٠١٠٠٠٠٠٠٠٠١", "+201000000001"),
        ("٠١٠٠ ٠٠٠ ٠٠٠١", "+201000000001"),
        ("(010) 0000 0001", "+201000000001"),
        ("(010)00000001", "+201000000001"),
        ("010 - 0000 0001", "+201000000001"),
        ("0100  000  0001", "+201000000001"),
        ("0100–000–0001", "+201000000001"),  # en dash
        ("0100\u2011000\u20110001", "+201000000001"),  # non-breaking hyphen
        ("010/00000001", "+201000000001"),
        ("010_0000_0001", "+201000000001"),
        ("+20 (10) 0000 0001", "+201000000001"),
        ("+20 (010) 0000 0001", "+201000000001"),
        ("+20-10-0000-0001", "+201000000001"),
        ("0 1 0 0 0 0 0 0 0 0 1", "+201000000001"),  # every digit apart, to slip past a filter
    ],
)
def test_egyptian_mobile_formats(text: str, e164: str) -> None:
    phones = [i for i in extract(f"كلمني على {text} شكرا") if i.type == "phone"]
    assert [p.value for p in phones] == [e164]
    assert phones[0].raw == text


@pytest.mark.parametrize(
    ("number", "operator"),
    [
        ("01000000001", "vodafone"),
        ("01100000001", "etisalat"),
        ("01200000001", "orange"),
        ("01500000001", "we"),
    ],
)
def test_operator_from_prefix(number: str, operator: str) -> None:
    (p,) = [i for i in extract(number) if i.type == "phone"]
    assert p.attrs["operator"] == operator


@pytest.mark.parametrize(
    "text",
    [
        "01300000001",  # 013 isn't a mobile prefix
        "0100000000",  # 10 digits
        "010000000012",  # 12 digits
        "رقم الطلب 1234567",
        "ID01000000001",  # digits glued to Latin letters (an order or account ID)
        "01/10/2026 123",  # a date and a number
        "01-10-2026 123",
        "0 1 2 3 4 5 6 7 8 9 1 0",
        "من 01 الى 10 يوم 2026123",
        "0100\n0000001",  # two lines
    ],
)
def test_not_phone_numbers(text: str) -> None:
    assert [i for i in extract(text) if i.type == "phone"] == []


def test_number_touching_arabic_letters() -> None:
    (p,) = [i for i in extract("على رقم01000000005 بسرعة") if i.type == "phone"]
    assert p.value == "+201000000005"
    assert p.raw == "01000000005"


def test_two_numbers_separated_by_a_space_stay_two() -> None:
    values = [i.value for i in extract("01000000001 01100000002") if i.type == "phone"]
    assert values == ["+201000000001", "+201100000002"]


def test_international_number() -> None:
    (p,) = [i for i in extract("كلم المالك +44 7700 900123") if i.type == "phone"]
    assert p.value == "+447700900123"
    assert p.attrs == {"country": "intl"}


@pytest.mark.parametrize(
    ("text", "e164"),
    [
        ("+44 (0)7700 900123", "+447700900123"),
        ("+1 (202) 555-0123", "+12025550123"),
        ("+971 50 - 000 0001", "+971500000001"),
        ("00966500000001", "+966500000001"),
    ],
)
def test_international_formats(text: str, e164: str) -> None:
    (p,) = [i for i in extract(f"كلم {text} شكرا") if i.type == "phone"]
    assert (p.value, p.raw) == (e164, text)


def test_landline_with_the_country_code() -> None:
    (p,) = [i for i in extract("فودافون كاش +20 2 2795 0000") if i.type in {"phone", "wallet"}]
    assert (p.type, p.value, p.attrs) == ("phone", "+20227950000", {"country": "EG"})
    assert [i for i in extract("+20 10 0000 000") if i.type == "phone"] == []  # a digit short


def test_number_in_brackets_keeps_the_brackets_out() -> None:
    (p,) = [i for i in extract("كلمني (01000000001) شكرا") if i.type == "phone"]
    assert p.raw == "01000000001"


def test_find_phones_does_not_double_count_egyptian_as_international() -> None:
    assert len(find_phones("+201000000001")) == 1


@pytest.mark.parametrize(
    "text",
    [
        "الخط الساخن 19555",
        "اتصل بينا على ١٩٥٥٥ دلوقتي",
        "للاستفسار اتصل بـ 19555.",
        "كلم خدمة العملاء 19555",
        "19555 الخط الساخن للبنك",
        "Call our hotline: 19555",
    ],
)
def test_hotlines(text: str) -> None:
    (h,) = [i for i in extract(text) if i.type == "hotline"]
    assert h.value == "19555"


@pytest.mark.parametrize(
    "text",
    [
        "رقم الطلب 19555",  # no word about calling
        "اتصل واكسب 15000 جنيه",  # money
        "اتصل على 01000019555",  # part of a mobile number
        "اتصل بينا\nكود 19555",  # another line
        "اتصل على 13555",  # not a hotline range
        "call 19555.50",
    ],
)
def test_not_hotlines(text: str) -> None:
    assert [i for i in extract(text) if i.type == "hotline"] == []


def test_egyptian_e164() -> None:
    assert egyptian_e164("01000000001") == "+201000000001"
    assert egyptian_e164("201500000001") == "+201500000001"
    assert egyptian_e164("01400000001") is None
