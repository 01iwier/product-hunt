import html
import re

from ..listing import NEW, OPEN_BOX, REFURB, USED

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")

_REFURB = re.compile(r"REFURB|RECONDITION|GENERALÜBERHOLT|RECONDITIONN|RENEWED", re.I)
_USED = re.compile(r"\bUSED\b|PRE[\s-]?OWNED|SECOND[\s-]?HAND|WAREHOUSE|LIKE\s+NEW|GEBRAUCHT|B[\s-]?WARE|"
                   r"\bOCCASION\b|SECONDE\s+MAIN|EX[\s-]?DISPLAY|EX[\s-]?DEMO", re.I)
_OPEN_BOX = re.compile(r"OPEN[\s-]?BOX|OPENED\s+BUT|UNUSED|NEVER\s+USED", re.I)
_SEALED = re.compile(r"BRAND\s+NEW|\bSEALED\b|UNOPENED|\bBNIB\b|\bBNWT\b|NEW\s+IN\s+BOX", re.I)


def condition_from_text(text: str, default: str) -> str:
    if _REFURB.search(text):
        return REFURB
    if _SEALED.search(text):
        return NEW
    if _OPEN_BOX.search(text):
        return OPEN_BOX
    if _USED.search(text):
        return USED
    return default


def html_to_text(s: str) -> str:
    s = re.sub(r"<(br|/p|/li|/div)[^>]*>", "\n", s or "", flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"[ \t]+", " ", html.unescape(s)).strip()
