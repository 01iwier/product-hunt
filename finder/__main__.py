"""OLED monitor deal finder. Run: python -m finder [--dry-run] [--test-notify] [--verbose]"""
import argparse
import logging
import os
import sys
import time

import requests
import yaml

from .fx import FX
from .listing import CONDITION_LABEL, OPEN_BOX, REFURB, USED, Listing
from .match import Model, fault_reason, load_catalogue, match_model
from .notify import Notifier
from .pricing import all_in_gbp
from .sources.ebay import Ebay
from .sources.gumtree import Gumtree
from .sources.pepper import Pepper
from .sources.slickdeals import Slickdeals
from .state import State
from .tube import TubeChecker

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
log = logging.getLogger("finder")
SOURCES = [Ebay, Pepper, Slickdeals, Gumtree]


def format_alert(l: Listing, model: Model, price, cap: float, access: str | None) -> tuple[str, str]:
    title = f"£{price.total:,.0f} all-in · {model.name} ({model.describe()})"
    lines = [
        f"{CONDITION_LABEL.get(l.condition, l.condition)} · {l.source}"
        + (f" · ships from {l.origin}" if l.origin != "GB" and not l.pickup_only else ""),
        price.breakdown() + f" (limit £{cap:,.0f})",
    ]
    if l.pickup_only:
        lines.append(f"Collection: {access}")
    if not model.verified:
        lines.append("Model not in the known list: check ports, refresh rate and VESA before buying")
    if model.notes:
        lines.append(model.notes)
    lines += l.flags
    lines.append(f"“{l.title}”")
    return title, "\n".join(lines)


def run(args) -> int:
    with open(os.path.join(ROOT, "config.yaml"), encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    catalogue = load_catalogue(os.path.join(ROOT, "models.yaml"))
    session = requests.Session()
    notifier = Notifier(session, dry_run=args.dry_run)

    if args.test_notify:
        ok = notifier.send("Deal finder test", "If you can read this on your phone, alerts work.",
                           "https://github.com", priority=3, tags=["white_check_mark"])
        return 0 if ok else 1

    state = State(args.state_dir or os.path.join(ROOT, "state"))
    fx = FX(session)
    tube = TubeChecker(session, state.geo, cfg["pickup"]["max_walk_to_station_m"], cfg["pickup"]["modes"])

    listings: list[tuple[Listing, object]] = []
    minute = int(time.time() // 60)
    for cls in SOURCES:
        scfg = cfg["sources"].get(cls.name, {})
        if args.only:
            if cls.name not in args.only:
                continue
        elif not scfg.get("enabled", False):
            continue
        elif scfg.get("every_minutes") and minute % scfg["every_minutes"] >= 5 and not args.dry_run:
            continue  # rate-limited source: only in the first 5 minutes of each window
        src = cls(cfg, session)
        try:
            got = src.fetch()
        except Exception as e:  # noqa: BLE001 - one broken source mustn't stop the rest
            log.exception("source %s failed: %s", cls.name, e)
            continue
        log.info("%-10s %4d listings", cls.name, len(got))
        listings += [(l, src) for l in got]

    alerts, seen_keys = [], set()
    stats = {"matched": 0, "fault": 0, "over_cap": 0, "no_tube": 0, "already_sent": 0}
    for l, src in listings:
        if l.key in seen_keys:
            continue
        seen_keys.add(l.key)
        model = match_model(l.title, catalogue, cfg["brands"], cfg["min_refresh_hz"], l.description)
        if not model:
            continue
        stats["matched"] += 1
        caps = cfg["caps"].get(model.size)
        if not caps:
            continue
        if fault_reason(f"{l.title} {l.description}"):
            stats["fault"] += 1
            continue
        cls_ = "used" if l.condition in (USED, REFURB) else "new"
        cap = caps[cls_]
        try:
            price = all_in_gbp(l, cfg, fx)
        except ValueError as e:
            log.warning("skip %s: %s", l.key, e)
            continue
        log.debug("match %-28s £%6.0f/%s  %s", model.name[:28], price.total, cls_, l.title[:70])
        if price.total > cap or price.total < cfg["min_sane_total_gbp"]:
            stats["over_cap"] += 1
            continue
        if not state.should_alert(l.key, price.total, cfg["alerts"]["realert_on_drop_pct"]):
            stats["already_sent"] += 1
            continue
        access = None
        if l.pickup_only:
            a = tube.check(l.location, l.postcode)
            if not a.ok:
                log.info("no tube: %s (%s)", l.title[:60], a.reason)
                stats["no_tube"] += 1
                continue
            access = a.reason
        if hasattr(src, "enrich"):
            src.enrich(l)
            reason = fault_reason(f"{l.title} {l.description}")
            if reason:
                log.info("fault in full description (%s): %s", reason, l.title[:60])
                stats["fault"] += 1
                state.mark(l.key, price.total, l.title)  # don't re-fetch it every run
                continue
        alerts.append((l, model, price, cap, access))

    alerts.sort(key=lambda a: a[2].total)
    limit = cfg["alerts"]["max_per_run"]
    for l, model, price, cap, access in alerts[:limit]:
        title, msg = format_alert(l, model, price, cap, access)
        if notifier.send(title, msg, l.url, priority=5 if model.verified else 4):
            state.mark(l.key, price.total, l.title)
    if len(alerts) > limit:
        rest = alerts[limit:]
        notifier.send(f"+{len(rest)} more OLED deals",
                      "\n".join(f"£{p.total:,.0f} {m.name} · {l.source}" for l, m, p, _, _ in rest), priority=3)
        for l, _, p, _, _ in rest:
            state.mark(l.key, p.total, l.title)

    log.info("matched %(matched)d · faulty %(fault)d · over limit %(over_cap)d · no tube %(no_tube)d · "
             "already sent %(already_sent)d", stats)
    log.info("alerts sent: %d", len(alerts))
    if not args.dry_run and state.save():
        log.info("state updated")
    return 0


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dry-run", action="store_true", help="print alerts, don't send or save state")
    p.add_argument("--test-notify", action="store_true", help="send one test notification and exit")
    p.add_argument("--only", nargs="+", metavar="SOURCE", choices=[c.name for c in SOURCES],
                   help="run just these sources (ignores enabled/every_minutes), e.g. --only gumtree")
    p.add_argument("--state-dir", help="where to keep seen/geo state (default: ./state)")
    p.add_argument("-v", "--verbose", action="store_true", help="log every matched listing")
    args = p.parse_args()
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    sys.exit(run(args))


if __name__ == "__main__":
    main()
