"""Properties that must hold for every message, checked on the invented samples."""

import pytest

from egy_ioc import extract

from .samples import SAMPLES


@pytest.mark.parametrize("text", SAMPLES)
def test_raw_is_exact_evidence(text: str) -> None:
    for i in extract(text):
        assert text[i.start : i.end] == i.raw, i
        assert i.raw.strip() == i.raw, i  # no leading or trailing whitespace


@pytest.mark.parametrize("text", SAMPLES)
def test_results_are_sorted_and_deterministic(text: str) -> None:
    first = extract(text)
    assert first == extract(text)
    assert [i.start for i in first] == sorted(i.start for i in first)


@pytest.mark.parametrize("text", ["", "   ", "\n\n", "ـــ", "\u200b"])
def test_empty_input(text: str) -> None:
    assert extract(text) == []


def test_samples_cover_every_indicator_type() -> None:
    seen = {i.type for text in SAMPLES for i in extract(text)}
    expected = {
        "url",
        "domain",
        "email",
        "messaging_link",
        "instapay_handle",
        "phone",
        "hotline",
        "wallet",
        "amount",
        "file",
        "brand",
        "signal",
    }
    assert expected <= seen, expected - seen


def test_bank_otp_message_raises_no_request_signal() -> None:
    legit = SAMPLES[6]
    assert [i for i in extract(legit) if i.value == "otp_request"] == []


@pytest.mark.parametrize(
    "text",
    [
        "I̶n̶s̶t̶a̶P̶a̶y̶",  # strike-through marks
        "insta\u034fpay",
        "insta\ufe0fpay",
        "In\u200bsta\u00adPay",
        "𝐈𝐧𝐬𝐭𝐚𝐏𝐚𝐲",
        "ＩｎｓｔａＰａｙ",
    ],
)
def test_dressed_up_brand_names_are_still_found(text: str) -> None:
    (b,) = [i for i in extract(text) if i.type == "brand"]
    assert b.value == "instapay"


def test_brand_in_cyrillic_capitals() -> None:
    found = [i for i in extract("حسابك في СІВ موقوف") if i.type == "brand"]
    assert [i.value for i in found] == ["cib"]
