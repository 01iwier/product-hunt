"""Pepper deal sites (HotUKDeals, MyDealz, Dealabs): RSS feed of every new deal, filtered locally."""
import logging
import re
import xml.etree.ElementTree as ET

import requests

from ..listing import NEW, Listing
from ..pricing import parse_money
from . import UA, condition_from_text, html_to_text

log = logging.getLogger(__name__)
NS = {"pepper": "http://www.pepper.com/rss"}
_CUR = {"GB": "GBP", "US": "USD"}


class Pepper:
    name = "pepper"

    def __init__(self, cfg: dict, session: requests.Session):
        self.feeds = cfg["sources"]["pepper"]["feeds"]
        self.s = session

    def fetch(self) -> list[Listing]:
        out = []
        for feed in self.feeds:
            try:
                r = self.s.get(feed["url"], headers={"User-Agent": UA}, timeout=30)
                r.raise_for_status()
                root = ET.fromstring(r.content)
            except (requests.RequestException, ET.ParseError) as e:
                log.error("%s feed failed: %s", feed["label"], e)
                continue
            default_cur = _CUR.get(feed["origin"], "EUR")
            for item in root.iter("item"):
                title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                desc = html_to_text(item.findtext("description") or "")
                merchant = item.find("pepper:merchant", NS)
                money = parse_money(merchant.get("price", "") if merchant is not None else "", default_cur) \
                    or parse_money(title)
                if not money:
                    continue
                m = re.search(r"-(\d+)$", link)
                out.append(Listing(
                    source=feed["label"] + (f" / {merchant.get('name')}" if merchant is not None and merchant.get("name") else ""),
                    id=f"{feed['label']}:{m.group(1) if m else link}", title=title, url=link,
                    price=money[0], currency=money[1], origin=feed["origin"],
                    condition=condition_from_text(f"{title} {desc}", NEW), description=desc,
                    retail_price_includes_vat=True,
                ))
        return out
