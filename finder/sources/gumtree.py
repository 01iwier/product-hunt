"""Gumtree London search results (collection only, so each one goes through the Tube check)."""
import json
import logging
import re

import requests
from bs4 import BeautifulSoup

from ..listing import USED, Listing
from ..pricing import parse_money
from . import UA, condition_from_text

log = logging.getLogger(__name__)
BASE = "https://www.gumtree.com"


class Gumtree:
    name = "gumtree"

    def __init__(self, cfg: dict, session: requests.Session):
        self.queries = cfg["sources"]["gumtree"]["queries"]
        self.s = session

    def fetch(self) -> list[Listing]:
        out: dict[str, Listing] = {}
        for q in self.queries:
            try:
                r = self.s.get(f"{BASE}/search", headers={"User-Agent": UA}, timeout=30, params={
                    "search_category": "all", "q": q, "search_location": "london", "sort": "date"})
                r.raise_for_status()
            except requests.RequestException as e:
                log.error("Gumtree %r failed: %s", q, e)
                continue
            soup = BeautifulSoup(r.content, "html.parser")
            tiles = soup.select('[data-q="search-result"]')
            if not tiles:
                log.warning("Gumtree %r: no result tiles found (layout change or blocked?)", q)
            for tile in tiles:
                a = tile.select_one('[data-q="search-result-anchor"]')
                title_el = tile.select_one('[data-q="tile-title"]')
                price_el = tile.select_one('[data-q="tile-price"]')
                if not (a and title_el and price_el):
                    continue
                money = parse_money(price_el.get_text(" ", strip=True), "GBP")
                if not money:
                    continue
                href = a.get("href", "")
                m = re.search(r"/(\d+)/?$", href)
                lid = m.group(1) if m else href
                loc_el = tile.select_one('[data-q="tile-location"]')
                desc_el = tile.select_one('[data-q="tile-description"]')
                title = title_el.get_text(" ", strip=True)
                desc = desc_el.get_text(" ", strip=True) if desc_el else ""
                out.setdefault(lid, Listing(
                    source="Gumtree London", id=lid, title=title, url=BASE + href if href.startswith("/") else href,
                    price=money[0], currency="GBP", origin="GB",
                    condition=condition_from_text(f"{title} {desc}", USED), description=desc,
                    location=loc_el.get_text(" ", strip=True) if loc_el else "", pickup_only=True,
                ))
        return list(out.values())

    def enrich(self, listing: Listing) -> None:
        """Fetch the ad page for the full description."""
        try:
            r = self.s.get(listing.url, headers={"User-Agent": UA}, timeout=30)
            r.raise_for_status()
        except requests.RequestException as e:
            log.warning("Gumtree enrich failed for %s: %s", listing.id, e)
            return
        soup = BeautifulSoup(r.content, "html.parser")
        texts = [listing.description]
        for s in soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(s.string or "")
            except json.JSONDecodeError:
                continue
            for d in data if isinstance(data, list) else [data]:
                if isinstance(d, dict) and d.get("description"):
                    texts.append(d["description"])
        desc = soup.select_one('[itemprop="description"], [data-q="ad-description"]')
        if desc:
            texts.append(desc.get_text(" ", strip=True))
        meta = soup.find("meta", attrs={"name": "description"})
        if meta and meta.get("content"):
            texts.append(meta["content"])
        listing.description = " ".join(dict.fromkeys(t for t in texts if t))
