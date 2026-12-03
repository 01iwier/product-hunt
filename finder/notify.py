"""Push alerts through ntfy (https://ntfy.sh): no account, just a secret topic name."""
import logging
import os

import requests

log = logging.getLogger(__name__)


class Notifier:
    def __init__(self, session: requests.Session, dry_run: bool = False):
        self.s = session
        self.topic = os.environ.get("NTFY_TOPIC", "").strip()
        self.server = os.environ.get("NTFY_SERVER", "https://ntfy.sh").rstrip("/")
        self.dry_run = dry_run or not self.topic
        if not self.topic and not dry_run:
            log.warning("NTFY_TOPIC not set: alerts will only be printed")

    def send(self, title: str, message: str, url: str | None = None, priority: int = 4, tags: list[str] | None = None) -> bool:
        print(f"\n=== ALERT: {title}\n{message}\n{url or ''}\n", flush=True)
        if self.dry_run:
            return True
        payload = {"topic": self.topic, "title": title, "message": message,
                   "priority": priority, "tags": tags or ["desktop_computer"]}
        if url:
            payload["click"] = url
            payload["actions"] = [{"action": "view", "label": "Open listing", "url": url}]
        try:
            r = self.s.post(self.server, json=payload, timeout=15)
            r.raise_for_status()
            return True
        except requests.RequestException as e:
            log.error("ntfy send failed: %s", e)
            return False
