from decimal import Decimal

import pytest

from pme.text import amounts, keywords, language, numbers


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


@pytest.mark.parametrize("message, expected", [
    ("je gagne 20 millions de centimes par mois", ["« 20 millions de centimes » = 200 000 DA par mois, soit 2 400 000 DA par an"]),
    ("je gagne 150 000 da par mois", ["« 150 000 » = 150 000 DA par mois, soit 1 800 000 DA par an"]),
    ("j'ai 100 millions de centimes", ["« 100 millions de centimes » = 1 000 000 DA"]),
    ("أربح 20 مليون سنتيم في الشهر", ["« 20 مليون سنتيم » = 200 000 DA par mois, soit 2 400 000 DA par an"]),
    ("je gagne 2 millions", ["« 2 millions » = 2 000 000 DA ; si la personne compte en centimes : 20 000 DA"]),
    ("je vends pour 3 millions de dinars par an", []),
    ("j'ai 3 associés, on se voit chaque mois", []),
])
def test_exact_conversions(message, expected):
    assert amounts(message) == expected
