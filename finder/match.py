"""Decide whether a listing title is a qualifying monitor, and whether its text reports a fault."""
import re
from dataclasses import dataclass, field

import yaml


@dataclass
class Model:
    brand: str
    name: str
    size: int          # 27 or 32 (31.5" counts as 32)
    res: str           # "4K" or "1440p"
    hz: int
    panel: str = "OLED"
    curved: bool = False
    dp21: bool = False
    notes: str = ""
    verified: bool = True
    patterns: list = field(default_factory=list)

    def describe(self) -> str:
        bits = [f'{self.size}"', self.res, f"{self.hz}Hz", self.panel]
        if self.curved:
            bits.append("curved")
        if self.dp21:
            bits.append("DP2.1")
        return " ".join(bits)


def _compile(pattern: str) -> re.Pattern:
    body = pattern.replace(" ", r"[\s\-_]*")
    return re.compile(rf"(?<![A-Z0-9]){body}(?![A-Z0-9])")


def load_catalogue(path: str) -> list[Model]:
    with open(path, encoding="utf-8") as f:
        raw = yaml.safe_load(f)["models"]
    models = []
    for m in raw:
        model = Model(**m)
        model.patterns = [_compile(str(p)) for p in m["patterns"]]
        models.append(model)
    return models


# ---- things that are never what we want ----
_EXCLUDE = re.compile(
    r"ULTRA\s*-?WIDE|UWQHD|21\s*:\s*9|32\s*:\s*9|3440|5120|\b(34|38|39|42|45|48|49|55|65|77|83)\s*(\"|''|”|IN\b|INCH|ZOLL|POUCES)"
    r"|\bTV\b|TELEVISION|FERNSEHER|LAPTOP|NOTEBOOK|PORTABLE|TABLET|PHONE|STEAM DECK|NINTENDO"
    r"|SCREEN PROTECTOR|PRIVACY FILTER|\bCABLE\b|POWER SUPPLY|\bPSU\b|REMOTE CONTROL|\bBOX ONLY\b|STAND ONLY|ARM ONLY"
    r"|REPLACEMENT|\bWANTED\b|\bWTB\b|LOOKING FOR|\bSWAP\b"
)

_REQUIRES_CONTEXT = re.compile(r"OLED|MONITOR|DISPLAY|BILDSCHIRM|[EÉ]CRAN")

_SIZE = re.compile(r"(?<![\d.])(27|31[.,]5|32)\s*(?:\"|''|”|“|″|-?\s*IN(?:CH)?\b|ZOLL|POUCES|CM\b)?")
_SIZE_STRICT = re.compile(r"(?<![\d.])(27|31[.,]5|32)\s*(?:\"|''|”|“|″|-?\s*IN(?:CH)?\b|ZOLL|POUCES)")
_RES_4K = re.compile(r"\b4K\b|\bUHD\b|2160P?|3840")
_RES_1440 = re.compile(r"1440P?|\bW?QHD\b|2560")
_HZ = re.compile(r"(\d{3})\s*HZ")


def _brand_of(title: str, brands: dict) -> str | None:
    for brand, aliases in brands.items():
        for a in aliases:
            if re.search(rf"(?<![A-Z0-9]){re.escape(a.upper())}(?![A-Z0-9])", title):
                return brand
    return None


def is_excluded(title: str) -> bool:
    return bool(_EXCLUDE.search(title.upper()))


def match_model(title: str, catalogue: list[Model], brands: dict, min_hz: int, description: str = "") -> Model | None:
    """Catalogue match on the title (then the description); otherwise a strict check of the title's specs."""
    t = title.upper()
    if is_excluded(t):
        return None
    if not (_REQUIRES_CONTEXT.search(t) or _brand_of(t, brands)):
        return None
    # title first; the description only when the title alone doesn't qualify (vague titles like
    # "OLED monitor, barely used"), since descriptions sometimes mention other models
    found = _catalogue(t, t, catalogue, min_hz) or _generic(t, brands, min_hz)
    if found is None and description:
        found = _catalogue(description.upper(), t, catalogue, min_hz)
    return found


def _catalogue(text: str, title: str, catalogue: list[Model], min_hz: int) -> Model | None:
    for model in catalogue:
        if any(p.search(text) for p in model.patterns):
            if model.hz < min_hz:
                return None
            return _resolve_size(model, title) if isinstance(model.size, list) else model
    return None


_SIZE_CODE = re.compile(r"(?<![A-Z0-9])L?S(27|32)[A-Z]")


def _resolve_size(model: Model, t: str) -> Model:
    """For a model sold in several sizes, read the size from the title; if it isn't stated,
    use the smallest (strictest price limit)."""
    m = _SIZE_STRICT.search(t) or _SIZE_CODE.search(t)
    size = (27 if m.group(1) == "27" else 32) if m else min(model.size)
    resolved = Model(**{**model.__dict__, "size": size})
    if not m:
        resolved.notes = (model.notes + "; " if model.notes else "") + "size not stated, used 27\" limits"
    return resolved


def _generic(t: str, brands: dict, min_hz: int) -> Model | None:
    """Unknown model: title must say OLED, an approved brand, size, resolution and >= min Hz."""
    if "OLED" not in t:
        return None
    brand = _brand_of(t, brands)
    if not brand:
        return None
    size_m = _SIZE_STRICT.search(t)
    if not size_m:
        return None
    size = 27 if size_m.group(1) == "27" else 32
    if _RES_4K.search(t):
        res = "4K"
    elif _RES_1440.search(t):
        res = "1440p"
    else:
        return None
    hz_values = [int(h) for h in _HZ.findall(t)]
    if not hz_values or max(hz_values) < min_hz:
        return None
    panel = "QD-OLED" if re.search(r"QD[\s-]?OLED", t) else ("WOLED" if "WOLED" in t else "OLED")
    return Model(brand=brand, name=f"{brand} (model not in list)", size=size, res=res,
                 hz=max(hz_values), panel=panel, verified=False)


# ---- faults ----
_FAULT = re.compile(
    r"(?<![A-Z])(?:"
    r"BURN[\s\-]?IN|BURNT|BURNED|BURN\b|IMAGE\s+RETENTION|RETENTION|CRACK|FAULT|BROKEN|SPARES|REPAIR|"
    r"NOT\s+WORKING|DOESN'?T\s+(?:WORK|TURN)|DOES\s+NOT\s+(?:WORK|TURN)|NO\s+POWER|WON'?T\s+TURN|"
    r"DEAD\s+PIXEL|STUCK\s+PIXEL|(?:VERTICAL|HORIZONTAL)\s+LINES?|LINES?\s+ON\s+(?:THE\s+)?SCREEN|"
    r"DAMAGE|SMASH|SHATTER|FOR\s+PARTS|AS[\s\-]IS\b|FLICKER|DEFEKT|BESCHÄDIGT|EINBRENN|"
    r"D[ÉE]FECTUEUX|CASS[ÉE]\b|PANNE\b|HS\b|WITH\s+DEFECTS|PANEL\s+ISSUE|"
    r"SCRATCH(?:ES|ED)?\s+(?:ON\s+)?(?:THE\s+)?(?:SCREEN|PANEL)"
    r")"
)
_NEGATION = re.compile(r"\b(NO|ZERO|WITHOUT|FREE\s+(?:OF|FROM)|NOT|NEVER|NONE|NIL|0|ANY|KEIN\w*|OHNE|SANS|AUCUN\w*|PAS\s+DE)\b[\w\s,/&\-']{0,25}$")
_POSITIVE_AFTER = re.compile(r"^[\s\-]*(FREE|FREI)\b|^[\w\s\-]{0,6}(WARRANTY|PROTECTION|GUARANTEE|PREVENTION|COVER|GARANTIE|CARE)")
_PACKAGING = re.compile(r"BOX|PACKAGING|PACKAGE|PACKAGED|CARTON|VERPACKUNG|EMBALLAGE")


def fault_reason(text: str) -> str | None:
    """Return the fault phrase if the text reports a fault, ignoring negated mentions like "no burn-in"
    and harmless ones like "flicker-free", "burn-in warranty" or "damaged box"."""
    t = " ".join(text.upper().split())
    for m in _FAULT.finditer(t):
        before = t[max(0, m.start() - 40):m.start()]
        after = t[m.end():m.end() + 30]
        if _NEGATION.search(before) or _POSITIVE_AFTER.search(after):
            continue
        if m.group(0).startswith(("DAMAGE", "CRACK", "SMASH")) and (
            _PACKAGING.search(t[max(0, m.start() - 15):m.start()]) or _PACKAGING.search(after[:15])
        ):
            continue
        return m.group(0)
    return None
