import pytest

from egy_ioc import extract


def _values(text: str, kind: str) -> list[str]:
    return [i.value for i in extract(text) if i.type == kind]


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("ادفع ٦ جنيه", "6"),
        ("ادفع 6 جنية", "6"),
        ("رسوم 350ج فقط", "350"),
        ("رسوم 350 ج.م", "350"),
        ("10,000 جنيه عربون", "10000"),
        ("5 آلاف جنيه", "5000"),
        ("2 مليون جنيها", "2000000"),
        ("EGP 1,500", "1500"),
        ("pay 99.50 EGP", "99.50"),
        ("1500 LE", "1500"),
        ("١٬٥٠٠ جنيهات", "1500"),
        ("ab3at 500 geneh", "500"),
        ("5 alaf gneh", "5000"),
        ("خمسين جنيه", "50"),
        ("بخمسين جنيه بس", "50"),
        ("الخمسين جنيه", "50"),
        ("خمسة وعشرين جنيه", "25"),
        ("خمستاشر جنيه", "15"),
        ("ميت جنيه", "100"),
        ("مئة جنيه", "100"),
        ("ميتين وخمسين جنيها", "250"),
        ("خمسمية جنيه", "500"),
        ("خمسمائة جنيه", "500"),
        ("خمس مية جنيه", "500"),
        ("ألف جنيه", "1000"),
        ("ألف وخمسمية جنيه", "1500"),
        ("ألف و خمسمية جنيه", "1500"),
        ("ألف ونص جنيه", "1500"),
        ("ألفين ومية وخمسة وسبعين جنيه", "2175"),
        ("تلات تلاف جنيه", "3000"),
        ("عشرتلاف جنيه", "10000"),
        ("خمسين ألف جنيه", "50000"),
        ("مية وخمسين ألف جنيه", "150000"),
        ("نص مليون جنيه", "500000"),
        ("مليون ونص جنيه", "1500000"),
        ("مليون ومية ألف وخمسين جنيه", "1100050"),
        ("5 آلاف وخمسمية جنيه", "5500"),
        ("3 مليون و200 ألف جنيه", "3200000"),
        ("1.5 مليون جنيه", "1500000"),
        ("خمسة ونص جنيه", "5.50"),
        ("نص جنيه", "0.50"),
        ("شقة 3 خمسين ألف جنيه", "50000"),
    ],
)
def test_amounts(text: str, value: str) -> None:
    assert _values(text, "amount") == [value]


@pytest.mark.parametrize(
    "text",
    [
        "عندي 3 جوابات",
        "الطلب رقم 500",
        "سنة 2026",
        "خمسة وعشرين يوم",  # no currency
        "آلاف الجنيهات",  # not a number
        "آلاف جنيه",
        "مليون إلا ربع جنيه",  # not worked out, so not guessed
        "مية ونص جنيه",  # 150 or 100.5
        "تلتمية خمسة وعشرين جنيه",  # unclear, and 25 would be wrong
        "سألف جنيه",  # inside another word
        "خمسين\nجنيه",
    ],
)
def test_not_amounts(text: str) -> None:
    assert _values(text, "amount") == []


@pytest.mark.parametrize(
    "text",
    [
        "ابعتلي الكود اللي جالك",
        "ممكن تبعت ... لا خلاص، ابعتلي رمز التحقق بسرعة",
        "قوليلي الكود اللي وصلك على الموبايل",
        "اديني الكود يا باشا",
        "can you send me the code please",
        "share your OTP to unlock",
        "لا تقلق ابعتلي الكود",  # "don't worry, send me the code"
        "No problem send me the code",
        "never mind send me the code",
    ],
)
def test_otp_requests(text: str) -> None:
    assert _values(text, "signal") == ["otp_request"]


@pytest.mark.parametrize(
    "text",
    [
        "رمز التحقق الخاص بك هو 482913. لا تشارك هذا الرمز مع أي شخص.",
        "سيتم ارسال رمز التحقق إلى هاتفك",
        "Do not share this code with anyone.",
        "We will send you a verification code.",
        "Don’t share the code with anyone",  # the apostrophe phones type
        "Please don't ever share your code",
        "never, ever share your password",
        "We will never ask you to send us your password",
        "Our staff do not ask customers to share their code or send us the OTP",
        "محدش من البنك هيقولك ابعتلي الكود",
        "هنبعتلك الكود في رسالة",
        "لا ابعت الكود لأي حد",
        "ابعتلي العنوان\nوالكود هيوصلك",  # verb and code word on different lines
    ],
)
def test_not_otp_requests(text: str) -> None:
    assert _values(text, "signal") == []


def test_mixed_script_word() -> None:
    found = [i for i in extract("حسابك على Instаpay موقوف") if i.type == "signal"]
    assert [(i.value, i.raw) for i in found] == [("mixed_script", "Instаpay")]
