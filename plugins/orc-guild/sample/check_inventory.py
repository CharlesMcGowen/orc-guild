"""Check three counts in a fixture. Candidate JSON is read as data."""
import json
from pathlib import Path
import sys


request = json.load(sys.stdin)
if request != {"kind": "suite"}:
    raise SystemExit("Expected a suite request.")
expected = json.loads(Path(__file__).with_name("inventory.json").read_bytes())
try:
    candidate = json.loads(Path("summary.json").read_bytes())
except (OSError, ValueError):
    candidate = {}
if not isinstance(candidate, dict) or candidate.keys() - expected.keys():
    candidate = {}
passed = sum(type(candidate.get(k)) is int and candidate[k] == count for k, count in expected.items())
print(json.dumps({"passed": passed, "total": len(expected)}))
