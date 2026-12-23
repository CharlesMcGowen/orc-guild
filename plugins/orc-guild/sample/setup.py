"""Prepare an isolated sample for a real Codex Guild run."""
import argparse
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from research import home
from sample_project import INVENTORY_TASK, PROJECT
from setup_gpt import agent_definitions
from verification import register


def seed(path, content, *, editable=False):
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError(f"Expected a regular file: {path.name}")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as output:
            output.write(content)
    elif not editable and path.read_bytes() != content:
        raise ValueError(f"A different {path.name} already exists. Choose a new sample folder.")


def prepare(root):
    root = root.resolve()
    if root.is_relative_to(ROOT.parent):
        raise ValueError("Put the sample workspace outside the installed plugin folder.")
    root.mkdir(parents=True, exist_ok=True)
    task = root / "TASK.md"
    if any(root.iterdir()) and not task.is_file():
        raise ValueError("Choose a new or empty sample folder.")
    for directory in (root / "checks", root / ".codex", root / ".codex" / "agents"):
        if directory.is_symlink():
            raise ValueError(f"Sample paths must be local directories: {directory.name}")
    seed(task, (ROOT / "TASK.md").read_bytes())
    seed(root / "lantern-inventory.md", (ROOT / "lantern-inventory.md").read_bytes())
    for name in ("inventory.json", "check_inventory.py"):
        seed(root / "checks" / name, (ROOT / name).read_bytes())
    seed(root / "summary.json", b"{}\n", editable=True)
    for path, content in agent_definitions(root / ".codex").items():
        seed(path, content.encode("utf-8"))
    folder = home() / "sample"
    folder.mkdir(parents=True, exist_ok=True)
    register(folder, "bundled-sample:" + PROJECT, INVENTORY_TASK, root,
             "checks/check_inventory.py", ["checks/inventory.json"], ["summary.json"],
             "partial", 3)
    return root


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path, help="A new sample directory")
    args = parser.parse_args()
    try:
        workspace = prepare(args.workspace)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Sample setup failed: {exc}\n")
    print(f"Open this folder in a new Codex task: {workspace}")
    print(f"Run a fresh GPT Guild in project {PROJECT} for '{INVENTORY_TASK}'. Follow TASK.md.")
