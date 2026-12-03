"""Remembers alerted listings (and geocodes) between runs. Saved only when something changed,
so the repo only gets a commit when there was a new alert."""
import json
import os
import time

_PRUNE_AFTER_DAYS = 90


class State:
    def __init__(self, directory: str):
        self.dir = directory
        self.seen = self._load("seen.json")
        self.geo = self._load("geo.json")
        self._geo_size = len(self.geo)
        self._dirty = False

    def _load(self, name: str) -> dict:
        path = os.path.join(self.dir, name)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        return {}

    def should_alert(self, key: str, total: float, drop_pct: float) -> bool:
        prev = self.seen.get(key)
        return prev is None or total <= prev["total"] * (1 - drop_pct / 100)

    def mark(self, key: str, total: float, title: str) -> None:
        self.seen[key] = {"total": total, "title": title[:120], "ts": int(time.time())}
        self._dirty = True

    def save(self) -> bool:
        if not self._dirty and len(self.geo) == self._geo_size:
            return False
        cutoff = time.time() - _PRUNE_AFTER_DAYS * 86400
        self.seen = {k: v for k, v in self.seen.items() if v["ts"] >= cutoff}
        os.makedirs(self.dir, exist_ok=True)
        for name, data in (("seen.json", self.seen), ("geo.json", self.geo)):
            with open(os.path.join(self.dir, name), "w", encoding="utf-8") as f:
                json.dump(data, f, indent=1, sort_keys=True, ensure_ascii=False)
        return True
