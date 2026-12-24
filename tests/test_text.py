from decimal import Decimal

import pytest

from pme.text import keywords, language, numbers


@pytest.mark.parametrize("text, expected", [
    ("8 000 000 DA", {8_000_000}),
    ("8\u202f000\u202f000 DA", {8_000_000}),
    ("8.000.000 DA", {8_000_000}),
    ("8 millions de dinars", {8_000_000}),
    ("1,2 million", {1_200_000}),
    ("0,5 %", {Decimal("0.5")}),
    ("trois ans", {3}),
    ("٢٤ ٠٠٠ دج", {24_000}),
    ("20 000 DA par mois et 15 %", {20_000, 15}),
])
def test_numbers(text, expected):
    assert numbers(text) == {Decimal(n) for n in expected}


@pytest.mark.parametrize("text, expected", [
    ("Dois-je payer la TVA ?", "fr"),
    ("How long is a startup exempt from corporate tax?", "en"),
    ("ما هي نسبة الضريبة؟", "ar"),
    ("NESDA", "fr"),
])
def test_language(text, expected):
    assert language(text) == expected


def test_old_names_lead_to_new_ones():
    assert "nesda" in keywords("ansej", expand=True)
    assert "aapi" in keywords("ANDI", expand=True)
