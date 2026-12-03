"""All-in UK price: item + shipping (stated or estimated) + import VAT/fees (estimated)."""
import re
from dataclasses import dataclass

from .fx import FX
from .listing import Listing

EU = {"AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU", "IE", "IT", "LV",
      "LT", "LU", "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE"}

_FREE_SHIPPING = re.compile(
    r"FREE\s+(?:STANDARD\s+|NEXT[\s-]DAY\s+|UK\s+)?(?:DELIVERY|SHIPPING|P\s*&\s*P|POSTAGE)|"
    r"VERSANDKOSTENFREI|KOSTENLOSER\s+VERSAND|GRATIS\s+VERSAND|LIVRAISON\s+(?:GRATUITE|OFFERTE)|FDP\s+(?:INCLUS|OFFERTS)",
)


@dataclass
class Price:
    item: float
    shipping: float
    shipping_estimated: bool
    import_costs: float
    total: float

    def breakdown(self) -> str:
        parts = [f"item £{self.item:,.0f}"]
        if self.shipping:
            parts.append(f"shipping £{self.shipping:,.0f}{' (est.)' if self.shipping_estimated else ''}")
        elif self.shipping_estimated:
            parts.append("shipping £0 (est.)")
        else:
            parts.append("shipping £0")
        if self.import_costs:
            parts.append(f"import VAT/fees £{self.import_costs:,.0f} (est.)")
        return " + ".join(parts)


def region(country: str) -> str:
    country = (country or "").upper()
    if country == "GB":
        return "GB"
    if country in EU:
        return "EU"
    if country == "US":
        return "US"
    return "other"


def all_in_gbp(listing: Listing, cfg: dict, fx: FX) -> Price:
    item = fx.to_gbp(listing.price, listing.currency)
    reg = region(listing.origin)

    # --- shipping ---
    if listing.pickup_only:
        shipping, estimated = 0.0, False
    elif listing.shipping is not None:
        shipping, estimated = fx.to_gbp(listing.shipping, listing.currency), False
    elif _FREE_SHIPPING.search(f"{listing.title} {listing.description}".upper()):
        shipping, estimated = 0.0, False
    else:
        shipping, estimated = float(cfg["shipping_estimates_gbp"][reg]), True

    # --- import VAT / fees for anything not shipped from GB ---
    imp = cfg["import"]
    import_costs = 0.0
    if reg != "GB" and not listing.pickup_only:
        if listing.retail_price_includes_vat and reg == "EU":
            # EU shops selling to the UK drop local VAT and charge UK VAT at checkout
            local_vat = cfg["eu_vat"].get(listing.origin.upper(), cfg["eu_vat"]["default"])
            ex_vat = item / (1 + local_vat)
            import_costs = ex_vat * (1 + imp["uk_vat"]) - item
        else:
            import_costs = (item + shipping) * imp["uk_vat"]
            if item > imp["low_value_threshold_gbp"]:
                import_costs += imp["courier_handling_gbp"]

    total = item + shipping + import_costs
    return Price(item=item, shipping=shipping, shipping_estimated=estimated,
                 import_costs=round(import_costs, 2), total=round(total, 2))


_MONEY = re.compile(r"(?P<pre>[£$€])?\s*(?P<num>\d{1,3}(?:[.,\s]\d{3})*(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)\s*(?P<post>€|EUR|GBP|USD)?")
_SYMBOL = {"£": "GBP", "$": "USD", "€": "EUR", "EUR": "EUR", "GBP": "GBP", "USD": "USD"}


def parse_money(text: str, default_currency: str | None = None) -> tuple[float, str] | None:
    """Parse the first amount like '£169.99', '1.299,00€', '$599', '599 EUR'. Requires a currency
    marker unless default_currency is given."""
    if not text:
        return None
    for m in _MONEY.finditer(text):
        cur = _SYMBOL.get(m.group("pre") or "") or _SYMBOL.get((m.group("post") or "").upper())
        if not cur:
            if default_currency is None:
                continue
            cur = default_currency
        num = m.group("num").replace(" ", "")
        # decide which separator is the decimal one
        if re.search(r"[.,]\d{1,2}$", num):
            dec = num[-3] if num[-3] in ".," else num[-2]
            whole, frac = num[: num.rfind(dec)], num[num.rfind(dec) + 1:]
            whole = re.sub(r"[.,]", "", whole)
            value = float(f"{whole}.{frac}")
        else:
            value = float(re.sub(r"[.,]", "", num))
        if value > 0:
            return value, cur
    return None
