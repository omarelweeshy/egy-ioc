# egy-ioc

Finds scam indicators in messages written in **Egyptian Arabic, Franco-Arab and English**: phone numbers in any format, mobile wallets, InstaPay handles, fake bank and government domains, WhatsApp and Telegram links, amounts in digits or words, app downloads and requests for an OTP code. Every result shows exactly where it was found in the text.

> **Status: v0.1.0, alpha.** It is tested on invented messages only, so there are no accuracy numbers yet. Not on PyPI yet.

## Why

Most tools are built for English threat reports, so they miss this:

| In the message | What generic tools do | What egy-ioc does |
|---|---|---|
| `٠١٠٠ ٠٠٠ ٠٠٠١` (Arabic-Indic digits, spaced) | No match | `+201000000001`, operator `vodafone` |
| `رقم01000000005` (number glued to Arabic text) | No match | Phone number |
| `فودافون كاش ٠١٠٠...` | A phone number at best | A **wallet**, provider `vodafone_cash` |
| `fake.handle@instapay` | No match, or a broken domain | InstaPay handle |
| `https://cіbeg-secure.test` (Cyrillic `і`) | A URL | URL flagged `lookalike_brand: cib`, reason `homoglyph` |
| `منحـــة تَكافُل وكَرامة` (tatweel and diacritics to dodge filters) | No match | Brand `takaful_karama` |
| `ابعتلي الكود اللي جالك` | Nothing | Signal `otp_request` |
| `https://evil.test\.instapay.eg/login` (a browser reads `\` as `/`) | A link on `instapay.eg` | A link on `evil.test`, flagged `backslash_in_url` |
| `لا تشارك هذا الرمز` (a real bank's warning) | n/a | **No** signal |

## Install

With [uv](https://docs.astral.sh/uv/):

```bash
git clone https://github.com/omarelweeshy/egy-ioc && cd egy-ioc
uv sync
uv run egy-ioc --help
```

No runtime dependencies. Python 3.11+.

## Use

```python
from egy_ioc import extract, redact

msg = "ادفع ٦ جنيه على فودافون كاش ٠١٠٠ ٠٠٠ ٠٠٠١ او ادخل hxxps://instapay-verify[.]test/login وابعتلي الكود"
for i in extract(msg):
    print(i.type, i.value, i.attrs)
```

```bash
egy-ioc extract message.txt                    # JSON list
egy-ioc extract messages.txt --lines --unique  # one JSON line per message
egy-ioc extract message.txt --types wallet,url --defang
egy-ioc redact messages.txt --lines            # placeholders instead of personal data
egy-ioc normalize message.txt --folded         # see what the matchers see
```

Input is UTF-8 text, or the UTF-16 that Windows PowerShell writes. Leave the file out, or write `-`, to read from another command.

Output for the message above (`--types amount,phone,wallet,url,signal`, trimmed):

```json
[
  {"type": "amount", "value": "6", "raw": "٦ جنيه", "start": 5, "end": 11, "attrs": {"currency": "EGP"}},
  {"type": "phone", "value": "+201000000001", "raw": "٠١٠٠ ٠٠٠ ٠٠٠١", "start": 28, "end": 41,
   "attrs": {"country": "EG", "operator": "vodafone"}},
  {"type": "wallet", "value": "+201000000001", "raw": "٠١٠٠ ٠٠٠ ٠٠٠١", "start": 28, "end": 41,
   "attrs": {"provider": "vodafone_cash"}},
  {"type": "url", "value": "https://instapay-verify.test/login", "raw": "hxxps://instapay-verify[.]test/login",
   "start": 50, "end": 86, "attrs": {"host": "instapay-verify.test", "site": "instapay-verify.test",
   "lookalike_brand": "instapay", "lookalike_reason": "contains_brand", "defanged": "true"}},
  {"type": "signal", "value": "otp_request", "raw": "ابعتلي الكود", "start": 88, "end": 100,
   "attrs": {"detail": "ابعتلي / الكود"}}
]
```

`raw` is always exactly `text[start:end]`, so you can show it as evidence.

## Indicator types

| Type | Value | Notes |
|---|---|---|
| `phone` | E.164 | Egyptian mobiles (010, 011, 012, 015) in any common format, including `(010) 0000 0001`, `010 - 0000 0001` and every digit apart; other numbers written with `+` or `00` as `country: intl` |
| `hotline` | Five digits | 15xxx to 19xxx, only with a word like الخط الساخن, اتصل or hotline close to it |
| `wallet` | E.164 | A mobile number with a wallet keyword within 60 characters before or 40 after: Vodafone Cash, e& / Etisalat Cash, Orange Cash, WE Pay, InstaPay, or a generic "محفظة" (`unknown`) |
| `iban` | 29 characters | Egyptian IBANs with valid check digits, with the `bank_code` |
| `card` | Digits | Bank card numbers with a valid check digit |
| `national_id` | 14 digits | Egyptian national IDs with a real birth date and governorate |
| `instapay_handle` | `name@instapay` | Lowercased |
| `instapay_link` | URL | Links on `ipn.eg` |
| `url`, `domain` | Refanged, lowercase host | Host analysis in `attrs`, see below |
| `email` | Lowercase | Same host analysis for its domain |
| `messaging_link` | URL | `wa.me`, `api.whatsapp.com`, `chat.whatsapp.com`, `t.me`; a number in the link is also reported as a `phone` |
| `amount` | Decimal string, EGP | Digits with جنيه / ج / ج.م / EGP / LE, and الف / آلاف / مليون multipliers. Also in words: خمسمية جنيه, ألف ونص, نص مليون |
| `file` | File name | `.apk`, `.xapk`, `.exe`, `.msi`, `.jar`, ... outside links (links get `file_ext`) |
| `brand` | Brand id | Mentions of 20 Egyptian banks, wallets, telecoms and government bodies |
| `signal` | `otp_request` or `mixed_script` | Behaviour, not an indicator |

### Host analysis

Each `url`, `domain` and `email` carries: `host` (ASCII, punycode for IDNs), `site` (approximate registrable domain), and when they apply `unicode_host`, `punycode`, `official_brand`, `lookalike_brand` + `lookalike_reason`, `shortener`, `free_hosting` (dynamic DNS, Vercel, Netlify, GitHub Pages, ...), `ip_address`, `userinfo_in_url` (`https://instapay.eg@evil.test/` goes to `evil.test`), `backslash_in_url`, `defanged`, `file_ext`.

The host is always the one a browser would open. A backslash counts as a slash, `%2E` in a host is a dot, and an address hidden as one number (`http://3221225991/`) is shown as `192.0.2.7`.

Lookalike reasons:

| Reason | Example |
|---|---|
| `official_domain_in_name` | `ipn.eg.verify-account.test`, `cibeg.com-secure.test` |
| `contains_brand` | `instapay-verify.test`, `evil-fawry.vercel.app` |
| `homoglyph` | `1nstapay.test`, `cіbeg-secure.test` (Cyrillic) |
| `typo` | `instapey-eg.test`, `vodafome-cash.test` |
| `brand_label` | `nbe-online.test` (short names match whole labels only) |

A domain is marked `official_brand` only if it's on the confirmed list below. Generic words (Orange) need a context word such as `cash`, `eg` or `login` before they count.

## Hiding personal data

`redact()` replaces phone numbers, wallets, emails, InstaPay handles and links, IBANs, bank cards and national IDs with placeholders. Other links stay, because they are the evidence, but a number or an email written inside one is replaced too. Names and addresses are not found, so read a message before you publish it.

Without a key they're numbered per message (`[PHONE_1]`). With a key (`--key-env NAME` reads it from an environment variable) they become `[PHONE:<HMAC-SHA256 prefix>]`, stable across messages, so you can still see that two messages used the same wallet.

A plain hash is not safe here. Egypt has about 400 million possible mobile numbers, and a laptop can hash them all in minutes. An HMAC can't be reversed without the key. Keep the key out of the repository.

## Official domains (confirmed 2026-10-25)

| Brand | Domain(s) | Source |
|---|---|---|
| InstaPay | instapay.eg, ipn.eg | App Store listing; ipn.eg from the [instapay-eg](https://github.com/MohamedMostafa259/instapay-eg) SDK (secondary) |
| CIB | cibeg.com | Wikipedia, World Economic Forum |
| National Bank of Egypt | nbe.com.eg | Site fetched |
| Banque Misr | banquemisr.com | Site fetched |
| QNB Egypt | qnb.com.eg, qnb.com | Wikipedia, bank site |
| Banque du Caire | bdc.com.eg | Site fetched |
| Central Bank of Egypt | cbe.org.eg | Wikipedia, Amwal Al Ghad |
| Fawry | fawry.com | Site fetched |
| Vodafone, e&, Orange, Telecom Egypt | vodafone.com.eg, etisalat.eg, orange.eg, te.eg | NTRA licensee list |
| NTRA | tra.gov.eg | Hosts the licensee list |
| Digital Egypt | digital.gov.eg | Guides (secondary) |
| Public Prosecution | ppo.gov.eg | Site fetched |
| Egypt Post | egyptpost.gov.eg | Al-Dostor (secondary; some sources say egyptpost.org, not confirmed) |

Takaful and Karama, the Ministry of Social Solidarity, NOSI and the Ministry of Interior are matched by name only, because their real domains are not confirmed. Corrections with a source are welcome.

## Limits

- **Not measured on real messages yet.** Expect misses and false alarms.
- The operator is the one that issued the prefix. Egypt has number portability, so it may have changed.
- Landlines only with the country code (`+20 2 ...`).
- IBANs from other countries are not recognised.
- Amounts in words need جنيه after them. Unclear ones ("مية ونص جنيه") are skipped, not guessed.
- URLs stop at the first Arabic letter, so Arabic text in a path is cut off. `.مصر` is the only Arabic-script TLD handled.
- `otp_request` needs a command verb and a code word close together, so reworded requests are missed.
- Lookalike checks are rules of thumb, and `site` is approximate.
- Matching treats words that differ only by hamza or ta marbuta as the same.
- No STIX output in this package.

## Development

```bash
uv sync
uv run ruff format --check . && uv run ruff check . && uv run pyright && uv run pytest
```

The tests include 3,000 random mixed messages that check every position, long inputs that must not slow it down, and the examples in this README. CI runs on Python 3.11 and 3.13 on Linux, and 3.13 on Windows. Changes are in [CHANGELOG.md](CHANGELOG.md).

## Part of

This is the first part of a wider project on scams that target Egyptians. It never visits the links it finds.

## License

Apache-2.0. See [LICENSE](LICENSE).
