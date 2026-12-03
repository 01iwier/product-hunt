"""Currency conversion to GBP using ECB rates (frankfurter.app, no key needed)."""
import logging

import requests

log = logging.getLogger(__name__)

# Rough fallbacks (units per 1 GBP) if the rate service is down
_FALLBACK = {"GBP": 1.0, "EUR": 1.17, "USD": 1.30, "PLN": 5.0, "SEK": 13.5, "CHF": 1.10}


class FX:
    def __init__(self, session: requests.Session):
        self.rates = dict(_FALLBACK)
        try:
            r = session.get("https://api.frankfurter.app/latest", params={"from": "GBP"}, timeout=15)
            r.raise_for_status()
            self.rates.update(r.json()["rates"])
            self.rates["GBP"] = 1.0
        except Exception as e:  # noqa: BLE001
            log.warning("FX rates unavailable, using fallback rates: %s", e)

    def to_gbp(self, amount: float, currency: str) -> float:
        currency = (currency or "GBP").upper()
        if currency not in self.rates:
            raise ValueError(f"no rate for {currency}")
        return amount / self.rates[currency]
