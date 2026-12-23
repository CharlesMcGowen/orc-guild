"""Bundled synthetic notes for the explicit sample project."""
from pathlib import Path
import re

from research import LabError, digest


PROJECT = "guild-sample"
INVENTORY_TASK = "Check lantern inventory totals"
ROOT = Path(__file__).resolve().parent / "sample"
PAGES = {"lantern-inventory": "Lantern inventory", "trail-handoff": "Trail handoff"}


class SampleSource:
    @staticmethod
    def terms(topic):
        return list(dict.fromkeys(re.findall(r"[a-z0-9]+", topic.lower())))[:12]

    def search(self, topic):
        terms = set(self.terms(topic))
        matches = []
        for key, title in PAGES.items():
            words = set(re.findall(r"[a-z0-9]+", (title + " " + self.page(key)["content"]).lower()))
            hits = terms & words
            if hits:
                matches.append({"page": key, "match": "all" if hits == terms else "partial"})
        return {"status": "matched" if matches else "no_match", "matches": matches}

    @staticmethod
    def page(key):
        if key not in PAGES:
            raise LabError("Unknown sample note.")
        text = (ROOT / f"{key}.md").read_text(encoding="utf-8")
        return {"title": PAGES[key], "content": text, "revision": digest(text)}

    @staticmethod
    def check():
        return {"sample": all((ROOT / f"{key}.md").is_file() for key in PAGES)}
