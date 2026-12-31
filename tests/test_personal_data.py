"""Nothing that identifies a person may survive redact(). Every number here is invented."""

import pytest

from egy_ioc import extract, redact


@pytest.mark.parametrize(
    ("text", "hidden"),
    [
        ("https://t.me/+201000000001", "1000000001"),
        ("wa[.]me/201000000001", "1000000001"),
        ("https://x.test/u/01000000001", "01000000001"),
        ("https://x.test/?ref=01000000001&b=2", "01000000001"),
        ("https://x.test/?m=%2B201000000001", "201000000001"),
        ("https://x.test/?mail=a.b@mail.test", "a.b@mail.test"),
        ("https://x.test/?mail=a.b%40mail.test", "a.b%40mail.test"),
        ("https://api.whatsapp.com/send?phone=201000000001&text=01100000002", "01100000002"),
        ("رقمي القومي 29001011234567 شكرا", "29001011234567"),
        ("رقمي القومي ٢٩٠٠١٠١١٢٣٤٥٦٧ شكرا", "٢٩٠٠١٠١١٢٣٤٥٦٧"),
        ("الكارت 4111 1111 1111 1111 تاريخ 12/29", "1111"),
        ("حول على EG380019000500000000263180002", "263180002"),
        ("حول على EG38 0019 0005 0000 0000 2631 8000 2", "2631"),
    ],
)
def test_personal_data_is_hidden(text: str, hidden: str) -> None:
    out = redact(text)
    assert hidden not in out
    assert "[" in out


def test_the_same_number_gets_the_same_name_inside_and_outside_a_link() -> None:
    out = redact("كلم 01000000001 او https://x.test/?p=201000000001")
    assert out == "كلم [PHONE_1] او https://x.test/?p=[PHONE_1]"


def test_other_numbers_in_links_stay() -> None:
    text = "https://x.test/order/20261231/item-55012 و https://x.test/a?id=1234567890123456789"
    assert redact(text) == text


def test_iban_is_checked_and_reported() -> None:
    (i,) = [i for i in extract("IBAN: EG38 0019 0005 0000 0000 2631 8000 2") if i.type == "iban"]
    assert i.value == "EG380019000500000000263180002"
    assert i.attrs == {"country": "EG", "bank_code": "0019"}
    wrong = "EG390019000500000000263180002"  # the check digits do not fit
    assert [i for i in extract(wrong) if i.type == "iban"] == []


@pytest.mark.parametrize(
    "text",
    [
        "29013011234567",  # month 13
        "29002301234567",  # 30 February
        "29001019934567",  # no governorate 99
        "19001011234567",  # the first digit is 2 or 3
        "290010112345678",  # 15 digits
    ],
)
def test_not_a_national_id(text: str) -> None:
    assert [i for i in extract(text) if i.type == "national_id"] == []


@pytest.mark.parametrize("text", ["4111 1111 1111 1112", "1234 5678 9012 3456", "20261231123456"])
def test_not_a_card(text: str) -> None:
    assert [i for i in extract(text) if i.type == "card"] == []
