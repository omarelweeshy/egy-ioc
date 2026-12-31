"""Links built to fool a reader or a filter. A browser's own rules decide which host is real."""

import string

import pytest

from egy_ioc import Indicator, analyze_host, extract


def _link(text: str) -> Indicator:
    (found,) = [i for i in extract(text) if i.type in {"url", "domain", "messaging_link"}]
    return found


@pytest.mark.parametrize(
    "url",
    [
        r"https://evil.test\.instapay.eg/login",  # a browser reads "\" as "/"
        r"https://evil.test\@instapay.eg/login",
        r"https:\\evil.test\instapay.eg",
        "https://evil.test/@instapay.eg",
        "https://evil.test?.instapay.eg/",
        "https://evil.test#.instapay.eg/",
        "https://instapay.eg@evil.test/",
        "https://instapay.eg:443@evil.test/",
        "https://%65vil%2Etest/instapay.eg",  # a browser decodes the host
    ],
)
def test_real_host_is_the_one_a_browser_opens(url: str) -> None:
    link = _link(f"Update your account {url} now")
    assert link.attrs["host"] == "evil.test"
    assert "official_brand" not in link.attrs
    assert link.raw == url


def test_backslash_is_reported_and_the_value_is_unambiguous() -> None:
    link = _link(r"https://evil.test\.instapay.eg/login")
    assert link.value == "https://evil.test/.instapay.eg/login"
    assert link.attrs["backslash_in_url"] == "true"


@pytest.mark.parametrize(
    "host", ["evil.test%2f.instapay.eg", "a b.instapay.eg", r"x\.instapay.eg", "x..instapay.eg", ""]
)
def test_a_host_no_browser_accepts_is_never_official(host: str) -> None:
    assert analyze_host(host) is None


@pytest.mark.parametrize(
    ("url", "host"),
    [
        ("http://192.0.2.7/login", "192.0.2.7"),
        ("http://3221225991/login", "192.0.2.7"),  # one decimal number
        ("http://0xC0000207/login", "192.0.2.7"),  # hexadecimal
        ("http://0300.0.2.7/login", "192.0.2.7"),  # octal
        ("http://192.0.519/login", "192.0.2.7"),  # short form
        ("http://[2001:db8::7]/login", "2001:db8::7"),
        ("http://[2001:db8::7]:8080/login", "2001:db8::7"),
    ],
)
def test_ip_addresses_in_every_form_a_browser_accepts(url: str, host: str) -> None:
    link = _link(url)
    assert link.attrs["host"] == host
    assert link.attrs["ip_address"] == "true"


@pytest.mark.parametrize("url", ["http://999.999.1.1/a", "http://1.2.3.4.5/a", "http://[zz]/a"])
def test_impossible_ip_addresses_are_not_links(url: str) -> None:
    assert [i for i in extract(url) if i.type == "url"] == []


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("https://x.test/a_(b)", "https://x.test/a_(b)"),
        ("(https://x.test/a_(b))", "https://x.test/a_(b)"),
        ("(see https://x.test/a)", "https://x.test/a"),
        ("[https://x.test/a]", "https://x.test/a"),
    ],
)
def test_brackets_that_belong_to_the_link_stay(text: str, value: str) -> None:
    assert _link(text).value == value


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("https://x.test/abc👇👇", "https://x.test/abc"),
        ("اضغط https://x.test👇", "https://x.test"),
        ("👉https://x.test/a", "https://x.test/a"),
        ("bit.ly/abc👇", "bit.ly/abc"),
        ("https://x.test/a❤️", "https://x.test/a"),
        ("«https://x.test/a»", "https://x.test/a"),
        ("“https://x.test/a”", "https://x.test/a"),
        ("https://x.test/a – بسرعة", "https://x.test/a"),
        ("https://x.test/a•", "https://x.test/a"),
    ],
)
def test_emoji_and_typographic_marks_end_a_link(text: str, value: str) -> None:
    assert _link(text).value == value


def test_every_ordinary_link_character_is_kept() -> None:
    chars = string.ascii_letters + string.digits + "-._~/?#[]@!$&()*+,;=%:|^"
    url = f"https://x.test/a{chars}z"
    assert _link(url).value == url


@pytest.mark.parametrize(
    ("link", "phone"),
    [
        ("https://t.me/+201000000001", "+201000000001"),
        ("wa[.]me/201000000001", "+201000000001"),
        ("hxxps://wa[.]me/+201000000001?text=hi", "+201000000001"),
        ("https://wa.me/01000000001", "+201000000001"),
        ("https://api.whatsapp.com/send/?type=x&phone=%2B201000000001", "+201000000001"),
        ("https://t.me/+447700900123", "+447700900123"),
    ],
)
def test_number_inside_a_messaging_link(link: str, phone: str) -> None:
    (found,) = [i for i in extract(f"كلمنا {link}") if i.type == "phone"]
    assert found.value == phone
    assert found.attrs["in_link"] == "true"


@pytest.mark.parametrize("link", ["https://t.me/+AbCd12345678xYz", "https://t.me/user12345678"])
def test_telegram_invites_and_names_are_not_numbers(link: str) -> None:
    assert [i for i in extract(link) if i.type == "phone"] == []
