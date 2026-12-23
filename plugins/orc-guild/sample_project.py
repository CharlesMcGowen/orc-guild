"""Bundled synthetic notes for the explicit sample project."""
from contextlib import contextmanager
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from research import LabError, digest
import verification


PROJECT = "guild-sample"
INVENTORY_TASK = "Check lantern inventory totals"
ROOT = Path(__file__).resolve().parent / "sample"
PAGES = {"lantern-inventory": "Lantern inventory", "trail-handoff": "Trail handoff"}
INVENTORY_FIELDS = ("ready", "service", "retired")
INVENTORY_CONTRACT = "Return integer counts for ready, service, and retired from the fictional inventory."


def inventory_folder(folder, run):
    root = folder / "inventory-runs" / run
    if root.is_symlink() or root.parent.is_symlink():
        raise LabError("The sample run folder must be local Guild storage.")
    return root


def prepare_inventory(folder, scope, run):
    root = inventory_folder(folder, run)
    root.mkdir(parents=True)
    for name in ("check_inventory.py", "inventory.json"):
        (root / name).write_bytes((ROOT / name).read_bytes())
    (root / "summary.json").write_bytes(b"{}\n")
    verification.register(root, scope, INVENTORY_TASK, root, "check_inventory.py", ["inventory.json"],
                          ["summary.json"], "partial", len(INVENTORY_FIELDS), timeout=8)
    return verification.lookup(root, scope, INVENTORY_TASK)


def valid_inventory(candidate):
    return (isinstance(candidate, dict) and candidate.keys() == set(INVENTORY_FIELDS)
            and all(type(count) is int and 0 <= count <= 1_000_000_000 for count in candidate.values()))


def inventory_candidate(root):
    try:
        files = verification.read_files(root, ["summary.json"])
        data = json.loads(files["summary.json"])
        return data if valid_inventory(data) else None
    except (OSError, ValueError):
        return None


@contextmanager
def stage_inventory(root, candidate):
    if not valid_inventory(candidate):
        raise LabError("Submit only integer counts for ready, service, and retired.")
    target = root / "summary.json"
    original = verification.read_files(root, [target.name])[target.name]
    with TemporaryDirectory(prefix=".delivery-", dir=root) as directory:
        previous = Path(directory) / "previous.json"
        replacement = Path(directory) / "candidate.json"
        previous.write_bytes(original)
        replacement.write_text(json.dumps(candidate, sort_keys=True) + "\n", encoding="utf-8")
        replacement.replace(target)
        try:
            yield
        except BaseException:
            previous.replace(target)
            raise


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
