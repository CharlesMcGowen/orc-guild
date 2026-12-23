"""Run operator-registered local checks. No shell, command or path comes from chat."""
from contextlib import contextmanager, ExitStack
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
from shutil import copymode
import subprocess
import sys
from tempfile import TemporaryDirectory
import time


UNITTEST = """
import json, os, sys, unittest
sys.path.insert(0, os.getcwd())
suite = unittest.defaultTestLoader.loadTestsFromName(sys.argv[1])
result = unittest.TestResult()
suite.run(result)
if result.skipped or result.expectedFailures or result.unexpectedSuccesses:
    sys.exit(1)
bad = len(result.errors) + len(result.failures)
print(json.dumps(dict(passed=max(0, result.testsRun - bad), total=result.testsRun)))
"""


def fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def registry(folder):
    path = folder / "verification.json"
    return json.loads(path.read_bytes()) if path.is_file() else {}


def key(scope, task):
    return fingerprint([scope, " ".join(task.split()).casefold()])


def lookup(folder, scope, task):
    try:
        profile = registry(folder).get(key(scope, task))
        return profile if isinstance(profile, dict) else None
    except (OSError, ValueError, AttributeError):
        return None


def tasks(folder, scope):
    try:
        return [profile["task"] for identifier, profile in registry(folder).items()
                if key(scope, profile["task"]) == identifier][:12]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []


def read_files(root, names):
    files = {}
    remaining = 32 * 1024 * 1024
    root = Path(root).resolve(strict=True)
    for name in names:
        path = root / name
        if (Path(name).anchor or ".." in Path(name).parts or not path.is_file()
                or not path.resolve().is_relative_to(root) or path.stat().st_size > remaining):
            raise ValueError("Expected small local files under the profile root.")
        files[name] = path.read_bytes()
        remaining -= len(files[name])
    return files


def hashes(files):
    return {name: sha256(data).hexdigest() for name, data in files.items()}


def register(folder, scope, task, root, runner, inputs, candidates, coverage, cases,
             timeout=45, probe=False, unittest=False):
    """Local setup only. Review the runner, dependencies and contract before registering."""
    names = [runner, *inputs, *candidates]
    if (coverage not in ("partial", "reference", "exhaustive") or not 1 <= cases <= 10**8
            or not 1 <= timeout <= 120 or not candidates or not task.strip()
            or len(set(map(Path, names))) != len(names)
            or unittest and (probe or not re.fullmatch(r"[A-Za-z_]\w*\.py", runner))):
        raise ValueError("Invalid verification profile.")
    read_files(root, candidates)
    profile = dict(root=str(Path(root).resolve()), task=task, runner=runner, candidates=candidates,
                   pinned=hashes(read_files(root, [runner, *inputs])), coverage=coverage,
                   cases=cases, timeout=timeout, probe=probe, unittest=unittest)
    profiles = registry(folder)
    profiles[key(scope, task)] = profile
    path = folder / "verification.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(profiles, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def example(text):
    """Only a single bounded object of numeric arguments is eligible for automatic rebuttal."""
    def unique(pairs):
        if len(pairs) != len(dict(pairs)):
            raise ValueError
        return dict(pairs)

    if isinstance(text, str) and len(text) <= 256:
        try:
            args = json.loads(text, object_pairs_hook=unique)
            if (isinstance(args, dict) and 1 <= len(args) <= 12
                    and all(re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,31}", k)
                            and type(v) in (int, float) and math.isfinite(v) for k, v in args.items())):
                return args
        except (ValueError, OverflowError):
            pass
    return None


def snapshot(profile):
    pinned = read_files(profile["root"], profile["pinned"])
    if hashes(pinned) != profile["pinned"]:
        raise ValueError("Check inputs changed.")
    files = read_files(profile["root"], profile["candidates"])
    return {**pinned, **files}, fingerprint(hashes(files))


def current(profile, expected, candidate):
    try:
        return fingerprint(profile) == expected and snapshot(profile)[1] == candidate
    except (OSError, TypeError, ValueError, KeyError):
        return False


def candidate_snapshot(profile, expected, candidate):
    if fingerprint(profile) != expected:
        raise ValueError("Check profile changed.")
    files, identity = snapshot(profile)
    if identity != candidate:
        raise ValueError("Candidate changed.")
    return {name: files[name] for name in profile["candidates"]}


@contextmanager
def restore_candidate(profile, expected, candidate, saved_candidate, saved):
    original = candidate_snapshot(profile, expected, candidate)
    if original.keys() != saved.keys() or fingerprint(hashes(saved)) != saved_candidate:
        raise ValueError("Saved candidate did not match the checked files.")
    root = Path(profile["root"]).resolve(strict=True)
    with ExitStack() as temporary:
        staged = {}
        changed = []
        for name, content in saved.items():
            path = (root / name).resolve(strict=True)
            if not path.is_relative_to(root) or path in staged:
                raise ValueError("Expected distinct local candidate files.")
            directory = Path(temporary.enter_context(TemporaryDirectory(prefix=".orc-restore-", dir=path.parent)))
            previous, replacement = directory / "previous", directory / "replacement"
            previous.write_bytes(original[name])
            replacement.write_bytes(content)
            copymode(path, previous)
            copymode(path, replacement)
            staged[path] = (name, previous, replacement)
        if not current(profile, expected, candidate):
            raise ValueError("Candidate changed before restoration.")
        try:
            for path, (name, previous, replacement) in staged.items():
                if path.read_bytes() != original[name]:
                    raise ValueError("Candidate changed before restoration.")
                replacement.replace(path)
                changed.append((path, name, previous))
            if not current(profile, expected, saved_candidate):
                raise ValueError("Restored candidate did not match the checked files.")
            yield
        except BaseException:
            for path, name, previous in reversed(changed):
                if path.is_file() and path.read_bytes() == saved[name]:
                    previous.replace(path)
            raise


def invoke(profile, files, args):
    # Isolation keeps the project and chat out of the import path. This is not a sandbox.
    with TemporaryDirectory(prefix="orc-check-") as tmp:
        for name, content in files.items():
            out = Path(tmp) / name
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(content)
        env = {k: v for k, v in os.environ.items() if k.upper() in
               ("SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR", "LANG", "LC_ALL")}
        payload = {"kind": "suite"} if args is None else {"kind": "probe", "args": args}
        command = (["-c", UNITTEST, Path(profile["runner"]).stem] if profile["unittest"]
                   else [str(Path(tmp) / profile["runner"])])
        proc = subprocess.run([sys.executable, "-I", "-B", *command],
                              cwd=tmp, env=env, input=json.dumps(payload).encode(),
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              timeout=profile["timeout"], check=True)
        if len(proc.stdout) > 4096:
            raise ValueError
        return json.loads(proc.stdout)


def measure(profile, expected, role, original=None, args=None, problem=False):
    """Run before acquiring the Guild write lock. The caller checks freshness again at commit."""
    result = {"status": "unavailable"}
    start = time.monotonic()
    try:
        if fingerprint(profile) != expected:
            return result
        files, result["candidate"] = snapshot(profile)
        if role == "reviewer":
            if result["candidate"] != original.get("candidate"):
                result["status"] = "stale"
                return result
            result["status"] = original["status"]
        else:
            data = invoke(profile, files, None)
            passed, total = data["passed"], data["total"]
            if (type(passed) is not int or type(total) is not int or not 0 <= passed <= total
                    or total != profile["cases"] or set(data) != {"passed", "total"}):
                return result
            result.update(status="passed" if passed == total else "failed",
                          passed=passed, total=total, coverage=profile["coverage"])
        if problem:
            result["probe"] = "unresolved"
            if args and profile["probe"]:
                data = invoke(profile, files, args)
                # A general suite pass cannot rebut a concrete objection.
                if (set(data) == {"args", "verdict"} and fingerprint(data["args"]) == fingerprint(args)
                        and data["verdict"] in ("refuted", "reproduced")):
                    result["probe"] = data["verdict"]
    except (OSError, ValueError, TypeError, KeyError, RecursionError, subprocess.SubprocessError):
        pass
    finally:
        result["ms"] = round((time.monotonic() - start) * 1000)
    return result


if __name__ == "__main__":
    import argparse
    from research import home, pairing
    from guild_lab import clean, project_key

    parser = argparse.ArgumentParser(description="Register a reviewed local Guild checker for one task.")
    parser.add_argument("--project")
    parser.add_argument("--task", required=True)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--runner", required=True)
    parser.add_argument("--input", dest="inputs", action="append", default=[])
    parser.add_argument("--candidate", dest="candidates", action="append", required=True)
    parser.add_argument("--coverage", choices=["partial", "reference", "exhaustive"], default="partial")
    parser.add_argument("--cases", type=int, required=True)
    parser.add_argument("--timeout", type=int, default=45)
    parser.add_argument("--probe", action="store_true")
    parser.add_argument("--unittest", action="store_true", help="Run a trusted unittest module instead of a JSON checker.")
    options = vars(parser.parse_args())
    config = pairing()
    if not config:
        parser.error("Pair the lab first.")
    options["task"] = clean(options["task"])
    scope = config["binding"] + ":" + project_key(options.pop("project") or config["project"])
    register(home(), scope, **options)
    print("Local verification profile saved.")
