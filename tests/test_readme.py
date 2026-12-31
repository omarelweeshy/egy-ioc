"""The README is run, so its examples can't go stale."""

import json
import re
from pathlib import Path

from egy_ioc import analyze_host, extract
from egy_ioc.brands import BRANDS
from egy_ioc.model import INDICATOR_TYPES

README = (Path(__file__).parents[1] / "README.md").read_text(encoding="utf-8")


def _section(title: str) -> str:
    return README.split(f"{title}\n", 1)[1].split("\n#", 1)[0]


def test_the_json_example_is_real_output() -> None:
    message = re.search(r'^msg = "(.+)"$', README, re.M)
    block = re.search(r"```json\n(.+?)```", README, re.S)
    assert message is not None
    assert block is not None
    shown = json.loads(block[1])
    real = extract(message[1], ["amount", "phone", "wallet", "url", "signal"])
    assert shown == [i.to_dict() for i in real]


def test_every_type_is_documented() -> None:
    table = _section("## Indicator types")
    assert [t for t in INDICATOR_TYPES if f"`{t}`" not in table] == []


def test_lookalike_reasons_match_their_examples() -> None:
    rows = re.findall(r"^\| `(\w+)` \| (.+) \|$", _section("### Host analysis"), re.M)
    assert len(rows) == 5
    for reason, examples in rows:
        for host in re.findall(r"`([^`]+\.[^`]+)`", examples):
            info = analyze_host(host)
            assert info is not None, host
            assert info.reason == reason, host


def test_official_domains_match_the_code() -> None:
    rows = re.findall(
        r"^\| [^|]+ \| ([^|]+) \|", _section("## Official domains (confirmed 2026-10-25)"), re.M
    )
    shown = {d.strip() for row in rows for d in row.split(",") if "." in d}
    assert shown == {d for b in BRANDS for d in b.official}
