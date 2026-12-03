import os

import pytest
import yaml

from finder.listing import Listing, OPEN_BOX, USED
from finder.match import fault_reason, load_catalogue, match_model
from finder.pricing import all_in_gbp, parse_money
from finder.sources import condition_from_text

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = yaml.safe_load(open(os.path.join(ROOT, "config.yaml"), encoding="utf-8"))
CAT = load_catalogue(os.path.join(ROOT, "models.yaml"))


def m(title, desc=""):
    return match_model(title, CAT, CFG["brands"], CFG["min_refresh_hz"], desc)


@pytest.mark.parametrize("title,name", [
    ("ASUS ROG Swift PG32UCDM 32\" 4K QD-OLED 240Hz", "ROG Swift PG32UCDM"),
    ("LG UltraGear 27GR95QE-B 27 inch OLED", "UltraGear 27GR95QE"),
    ("MSI MPG 321URX QD-OLED Gaming Monitor", "MPG 321URX QD-OLED"),
    ("Samsung Odyssey OLED G8 LS32DG802SUXXU", "Odyssey OLED G8 (G80SD)"),
    ("Alienware AW2725DF 27\" QD-OLED", "Alienware AW2725DF"),
    ("Lenovo Legion Pro 27Q-10 OLED", "Legion Pro 27Q-10"),
])
def test_catalogue_match(title, name):
    assert m(title).name == name


@pytest.mark.parametrize("title", [
    "Dell Alienware AW2725DM 27\" IPS 180Hz",           # non-OLED sibling of AW2725D
    "LG 34GS95QE 34\" UltraWide OLED 240Hz",            # ultrawide
    "Alienware AW3423DWF 34 QD-OLED",                   # ultrawide
    "Samsung 55\" S90D OLED TV",                          # TV
    "KTC 27\" 1440p OLED 240Hz",                           # unapproved brand
    "Gigabyte 27\" OLED 1440p 144Hz",                      # too slow
    "ASUS ZenScreen OLED MQ13AH 13.3 portable monitor",    # portable
    "Stand for ASUS PG32UCDM replacement",                 # accessory
])
def test_rejects(title):
    assert m(title) is None


def test_generic_unknown_model():
    model = m("ASUS ROG Strix XG27UCDNEW 27\" 4K QD-OLED 240Hz gaming monitor")
    assert model and not model.verified and model.size == 27 and model.res == "4K"
    model = m("MSI 31.5\" 4K QD-OLED 240Hz monitor MAG 999")
    assert model and model.size == 32


def test_multi_size_model():
    assert m('EPP: 32" Samsung Odyssey G80SH 4K 240Hz OLED').size == 32
    assert m('Samsung Odyssey G80SH 27" 4K OLED').size == 27
    assert m("Samsung Odyssey OLED G80SH").size == 27


def test_catalogue_match_from_description():
    assert m("OLED gaming monitor, barely used", "It's the LG 27GS95QE, collection only").name == "UltraGear 27GS95QE"


@pytest.mark.parametrize("text", [
    "Slight burn-in visible on taskbar", "screen cracked in corner", "Faulty - spares or repairs",
    "has a dead pixel", "vertical lines appear", "Einbrennen sichtbar", "écran cassé",
])
def test_fault_detected(text):
    assert fault_reason(text)


@pytest.mark.parametrize("text", [
    "No burn-in, no dead pixels", "Zero burn in, perfect condition", "3 year burn-in warranty included",
    "flicker-free display", "box slightly damaged, monitor perfect", "default settings", "used for 6 months",
    "pixel cleaning run regularly, no issues", "Kein Einbrennen",
])
def test_fault_not_detected(text):
    assert fault_reason(text) is None


@pytest.mark.parametrize("s,expected", [
    ("£169.99", (169.99, "GBP")), ("1.299€", (1299.0, "EUR")), ("1.299,00€", (1299.0, "EUR")),
    ("$599.99 + Free Shipping", (599.99, "USD")), ("599 EUR", (599.0, "EUR")), ("£1,049", (1049.0, "GBP")),
])
def test_parse_money(s, expected):
    assert parse_money(s) == expected


def test_conditions():
    assert condition_from_text("Amazon Warehouse - Used Like New", "new") == USED
    assert condition_from_text("Open box, never used", "new") == OPEN_BOX
    assert condition_from_text("Brand new sealed", "used") == "new"


class FakeFX:
    def to_gbp(self, a, c):
        return a / {"GBP": 1, "EUR": 1.2, "USD": 1.25}[c]


def test_pricing_rules():
    gb = Listing("x", "1", "t", "u", 300, "GBP", "GB")
    p = all_in_gbp(gb, CFG, FakeFX())
    assert p.shipping == 8 and p.shipping_estimated and p.total == 308

    free = Listing("x", "2", "t", "u", 300, "GBP", "GB", description="Free delivery")
    assert all_in_gbp(free, CFG, FakeFX()).total == 300

    us = Listing("x", "3", "t", "u", 250, "USD", "US", shipping=50)   # £200 + £40 ship
    p = all_in_gbp(us, CFG, FakeFX())
    assert p.total == pytest.approx(200 + 40 + 240 * 0.2 + 12)

    de_shop = Listing("x", "4", "t", "u", 357, "EUR", "DE", retail_price_includes_vat=True)  # £297.50 incl 19%
    p = all_in_gbp(de_shop, CFG, FakeFX())
    assert p.total == pytest.approx(297.5 / 1.19 * 1.2 + 25)

    pickup = Listing("x", "5", "t", "u", 200, "GBP", "GB", pickup_only=True)
    assert all_in_gbp(pickup, CFG, FakeFX()).total == 200
