"""Is a collection location in London and close to a Tube station?
Geocodes with postcodes.io and finds stations with the TfL API (both free, no key)."""
import logging
import re
from dataclasses import dataclass

import requests

log = logging.getLogger(__name__)

_OUTCODE = re.compile(r"\b([A-Z]{1,2}\d[A-Z\d]?)(?:\s*\d[A-Z]{2})?\b")


@dataclass
class Access:
    ok: bool
    reason: str


class TubeChecker:
    def __init__(self, session: requests.Session, cache: dict, max_walk_m: int, modes: list[str]):
        self.s = session
        self.cache = cache          # persisted between runs: key -> [lat, lon, in_london] or None
        self.max_walk_m = max_walk_m
        self.modes = modes

    def _geocode(self, location: str, postcode: str) -> tuple[float, float, bool] | None:
        key = f"pc:{postcode.upper()}" if postcode else f"place:{location.lower()}"
        if key in self.cache:
            return self.cache[key]
        result = None
        try:
            if postcode:
                m = _OUTCODE.search(postcode.upper())
                if m:
                    r = self.s.get(f"https://api.postcodes.io/outcodes/{m.group(1)}", timeout=15)
                    if r.ok:
                        d = r.json()["result"]
                        london = any(x in LONDON_BOROUGHS for x in d.get("admin_district") or []) \
                            or _is_london_outcode(m.group(1))
                        result = (d["latitude"], d["longitude"], london)
            if result is None and location:
                place = location.split(",")[0].strip()
                r = self.s.get("https://api.postcodes.io/places", params={"q": place, "limit": 20}, timeout=15)
                if r.ok:
                    for p in r.json().get("result") or []:
                        if p.get("region") == "London":
                            result = (p["latitude"], p["longitude"], True)
                            break
        except requests.RequestException as e:
            log.warning("geocode failed for %r/%r: %s", location, postcode, e)
            return None  # don't cache transient failures
        self.cache[key] = result
        return result

    def check(self, location: str, postcode: str = "") -> Access:
        geo = self._geocode(location, postcode)
        if not geo:
            return Access(False, f"couldn't place '{location or postcode}' in London")
        lat, lon, in_london = geo
        if not in_london:
            return Access(False, f"'{location or postcode}' is outside London")
        try:
            r = self.s.get("https://api.tfl.gov.uk/StopPoint", timeout=15, params={
                "lat": lat, "lon": lon, "radius": self.max_walk_m,
                "stopTypes": "NaptanMetroStation,NaptanRailStation", "modes": ",".join(self.modes)})
            r.raise_for_status()
            stops = sorted(r.json().get("stopPoints", []), key=lambda s: s.get("distance", 1e9))
        except requests.RequestException as e:
            return Access(False, f"TfL lookup failed: {e}")
        if not stops:
            return Access(False, f"no {'/'.join(self.modes)} station within {self.max_walk_m} m of {location or postcode}")
        s = stops[0]
        name = re.sub(r"\s+(Underground|DLR|Rail)?\s*Station$", "", s["commonName"])
        return Access(True, f"{name} station ~{round(s['distance'], -1):.0f} m from {location or postcode} (area centre)")


LONDON_BOROUGHS = {
    "City of London", "Westminster", "Camden", "Islington", "Hackney", "Tower Hamlets", "Southwark", "Lambeth",
    "Wandsworth", "Hammersmith and Fulham", "Kensington and Chelsea", "Greenwich", "Lewisham", "Newham",
    "Barking and Dagenham", "Barnet", "Bexley", "Brent", "Bromley", "Croydon", "Ealing", "Enfield", "Haringey",
    "Harrow", "Havering", "Hillingdon", "Hounslow", "Kingston upon Thames", "Merton", "Redbridge",
    "Richmond upon Thames", "Sutton", "Waltham Forest",
}
_LONDON_OUTCODE = re.compile(r"^(E|EC|N|NW|SE|SW|W|WC)\d")


def _is_london_outcode(outcode: str) -> bool:
    return bool(_LONDON_OUTCODE.match(outcode))
