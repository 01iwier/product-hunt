from dataclasses import dataclass, field

# Normalised conditions
NEW, OPEN_BOX, REFURB, USED = "new", "open_box", "refurb", "used"
CONDITION_LABEL = {NEW: "New", OPEN_BOX: "Open box", REFURB: "Refurbished", USED: "Used"}


@dataclass
class Listing:
    source: str                 # human label, e.g. "eBay UK"
    id: str                     # unique within the source
    title: str
    url: str
    price: float                # item price in `currency`
    currency: str               # ISO code: GBP, EUR, USD
    origin: str                 # ISO country it ships from: GB, DE, FR, US...
    condition: str = NEW
    shipping: float | None = None   # in `currency`; None = not stated, will be estimated
    description: str = ""
    location: str = ""          # place name for collection listings
    postcode: str = ""          # full or outward code, if known
    pickup_only: bool = False
    retail_price_includes_vat: bool = False  # EU shop prices include local VAT
    flags: list[str] = field(default_factory=list)

    @property
    def key(self) -> str:
        return f"{self.source}:{self.id}"
