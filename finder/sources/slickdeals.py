"""Slickdeals (US) search RSS. Many US shops don't ship to the UK, so these alerts are flagged."""
import logging
import re
import xml.etree.ElementTree as ET

import requests

from ..listing import NEW, Listing
from ..pricing import parse_money
from . import UA, condition_from_text, html_to_text

log = logging.getLogger(__name__)
URL = "https://slickdeals.net/newsearch.php"


class Slickdeals:
    name = "slickdeals"

    def __init__(self, cfg: dict, session: requests.Session):
        self.queries = cfg["sources"]["slickdeals"]["queries"]
        self.s = session

    def fetch(self) -> list[Listing]:
        out = {}
        for q in self.queries:
            try:
                r = self.s.get(URL, headers={"User-Agent": UA}, timeout=30, params={
                    "mode": "frontpage", "searcharea": "deals", "searchin": "first", "rss": 1, "q": q})
                r.raise_for_status()
                root = ET.fromstring(r.content)
            except (requests.RequestException, ET.ParseError) as e:
                log.error("Slickdeals %r failed: %s", q, e)
                continue
            for item in root.iter("item"):
                title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                desc = html_to_text(item.findtext("{http://purl.org/rss/1.0/modules/content/}encoded")
                                    or item.findtext("description") or "")
                money = parse_money(title)
                if not money or money[1] != "USD":
                    continue
                m = re.search(r"/f/(\d+)", link)
                key = m.group(1) if m else link
                out[key] = Listing(
                    source="Slickdeals (US)", id=key, title=title, url=link, price=money[0], currency="USD",
                    origin="US", condition=condition_from_text(title, NEW), description=desc,
                    flags=["US shop: check it ships to the UK (or use a parcel forwarder)"],
                )
        return list(out.values())
