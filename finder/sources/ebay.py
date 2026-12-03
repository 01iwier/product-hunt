"""eBay Browse API (UK, DE, US marketplaces + London collection search).
Needs a free eBay developer app: EBAY_CLIENT_ID / EBAY_CLIENT_SECRET (production keyset)."""
import base64
import logging
import os
from urllib.parse import quote

import requests

from ..listing import NEW, OPEN_BOX, REFURB, USED, Listing
from . import html_to_text

log = logging.getLogger(__name__)

API = "https://api.ebay.com"
# 1750 "new with defects" and 7000 "for parts" are deliberately left out
CONDITIONS = {"1000": NEW, "1500": OPEN_BOX, "2000": REFURB, "2010": REFURB, "2020": REFURB,
              "2030": REFURB, "2500": REFURB, "3000": USED}
CURRENCY = {"EBAY_GB": "GBP", "EBAY_DE": "EUR", "EBAY_US": "USD"}


class Ebay:
    name = "ebay"

    def __init__(self, cfg: dict, session: requests.Session):
        self.cfg = cfg
        self.src = cfg["sources"]["ebay"]
        self.s = session
        self.token = None

    def _auth(self) -> bool:
        cid, secret = os.environ.get("EBAY_CLIENT_ID"), os.environ.get("EBAY_CLIENT_SECRET")
        if not (cid and secret):
            log.info("eBay: EBAY_CLIENT_ID/EBAY_CLIENT_SECRET not set, skipping")
            return False
        basic = base64.b64encode(f"{cid.strip()}:{secret.strip()}".encode()).decode()
        try:
            r = self.s.post(f"{API}/identity/v1/oauth2/token", timeout=20,
                            headers={"Authorization": f"Basic {basic}",
                                     "Content-Type": "application/x-www-form-urlencoded"},
                            data={"grant_type": "client_credentials",
                                  "scope": "https://api.ebay.com/oauth/api_scope"})
        except requests.RequestException as e:
            log.warning("eBay: login request failed (%s), skipping eBay this run", e)
            return False
        if not r.ok:
            log.warning("eBay: keys rejected (HTTP %s: %s), skipping eBay this run. Check the secrets are the "
                        "Production App ID / Cert ID and the keyset is active.", r.status_code, r.text[:150])
            return False
        self.token = r.json()["access_token"]
        return True

    def _headers(self, market: str) -> dict:
        anchor = self.cfg["pickup"]["anchor_postcode"].replace(" ", "")
        return {"Authorization": f"Bearer {self.token}",
                "X-EBAY-C-MARKETPLACE-ID": market,
                # makes shipping costs come back as the cost to deliver to London
                "X-EBAY-C-ENDUSERCTX": "contextualLocation=" + quote(f"country=GB,zip={anchor}", safe="")}

    def _filters(self, extra: list[str]) -> str:
        buying = "{FIXED_PRICE|BEST_OFFER|AUCTION}" if self.src.get("include_auctions") else "{FIXED_PRICE|BEST_OFFER}"
        return ",".join([f"buyingOptions:{buying}", "conditionIds:{" + "|".join(CONDITIONS) + "}"] + extra)

    def _search(self, market: str, label: str, q: str, extra: list[str], pickup: bool) -> list[Listing]:
        r = self.s.get(f"{API}/buy/browse/v1/item_summary/search", headers=self._headers(market), timeout=30,
                       params={"q": q, "limit": 200, "sort": "newlyListed", "filter": self._filters(extra)})
        if r.status_code >= 400:
            log.error("eBay %s %r -> %s %s", market, q, r.status_code, r.text[:300])
            return []
        out = []
        for it in r.json().get("itemSummaries", []):
            price = it.get("price") or {}
            if "value" not in price:
                continue
            ships = [o for o in it.get("shippingOptions", []) if o.get("shippingCost")]
            shipping = min(float(o["shippingCost"]["value"]) for o in ships) if ships else None
            loc = it.get("itemLocation") or {}
            out.append(Listing(
                source=label, id=it["itemId"], title=it.get("title", ""), url=it.get("itemWebUrl", ""),
                price=float(price["value"]), currency=price.get("currency", CURRENCY[market]),
                origin=loc.get("country", "GB"), condition=CONDITIONS.get(str(it.get("conditionId")), USED),
                shipping=shipping, description=it.get("shortDescription", ""),
                location=", ".join(x for x in (loc.get("city"), loc.get("postalCode")) if x),
                postcode=loc.get("postalCode", ""), pickup_only=pickup and not ships,
            ))
        return out

    def fetch(self) -> list[Listing]:
        if not self._auth():
            return []
        found: dict[str, Listing] = {}
        for q in self.src["queries"]:
            for m in self.src["markets"]:
                for l in self._search(m["id"], m["label"], q, ["deliveryCountry:GB"], pickup=False):
                    found.setdefault(l.id, l)
            p = self.cfg["pickup"]
            pickup_filter = ["pickupCountry:GB", f"pickupPostalCode:{p['anchor_postcode'].replace(' ', '')}",
                             f"pickupRadius:{p['ebay_radius_miles']}", "pickupRadiusUnit:mi",
                             "deliveryOptions:{SELLER_ARRANGED_LOCAL_PICKUP}"]
            for l in self._search("EBAY_GB", "eBay UK (collection)", q, pickup_filter, pickup=True):
                found.setdefault(l.id, l)
        return list(found.values())

    def enrich(self, listing: Listing) -> None:
        """Pull the full description so the fault filter sees everything the seller wrote."""
        try:
            r = self.s.get(f"{API}/buy/browse/v1/item/{quote(listing.id, safe='')}", timeout=20,
                           headers=self._headers("EBAY_GB"))
            if r.ok:
                d = r.json()
                listing.description = " ".join(filter(None, [
                    listing.description, d.get("conditionDescription", ""), html_to_text(d.get("description", ""))]))
        except requests.RequestException as e:
            log.warning("eBay enrich failed for %s: %s", listing.id, e)
