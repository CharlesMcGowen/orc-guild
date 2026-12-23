"""Run the bundled review cases through the real local MCP server."""
import itertools
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sample_project import PROJECT
from verification import register


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def check_sample(folder):
    env = dict(os.environ, ORC_GUILD_HOME=str(folder))
    with subprocess.Popen([sys.executable, "-B", "-u", str(ROOT / "server.py")], cwd=folder, env=env,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8") as server:
        timer = threading.Timer(35, server.kill)
        timer.start()
        ids = itertools.count(1)

        def request(method, **params):
            ident = next(ids)
            server.stdin.write(json.dumps({"jsonrpc": "2.0", "id": ident, "method": method, "params": params}) + "\n")
            server.stdin.flush()
            line = server.stdout.readline()
            require(bool(line), "MCP did not reply.")
            reply = json.loads(line)
            require("result" in reply and reply["id"] == ident, f"{method} failed: {reply}")
            return reply["result"]

        def tool(name, *, error=False, **arguments):
            result = request("tools/call", name=name, arguments=arguments)
            require(result["isError"] == error, f"{name} had an unexpected result: {result}")
            return result.get("structuredContent")

        def run(name, **args):
            return tool("orc_" + name, project=PROJECT, **args)

        try:
            handshake = request("initialize", protocolVersion="2025-06-18")
            widget = tool("open_orc_guild")
            require(widget["version"] == handshake["serverInfo"]["version"], "Widget version differed.")
            status = run("lab_status", probe=True)
            require(status["sample"] and status["check"]["sample"], "Bundled notes were unavailable.")
            print("PASS  Open ORC Guild and load the sample project")

            lookup = run("research", topic="lantern inventory")
            require(lookup["status"] == "verified" and len(lookup["sources"]) == 2,
                    "Expected two readable sample references.")
            require(all("content" not in row and "page" not in row for row in lookup["sources"]),
                    "MCP returned raw note data.")
            print("PASS  Search lantern inventory and return two references")

            missing = run("research", topic="volcano seismograph")
            require(missing["status"] == "no_match" and not missing["sources"], "Unknown topic had results.")
            print("PASS  Report a topic with no matches")

            handoff = run("checkpoint", summary="Five lanterns are ready.",
                          next_step="Check the two service labels.", lookup=lookup["lookup"])
            require(handoff["summary"] == run("lab_status", compact=True)["handoff"]["summary"],
                    "Sample handoff could not be recalled.")
            print("PASS  Save and recall an approved handoff")

            plan = run("plan", task="Prepare a lantern inventory handoff", lookup=lookup["lookup"])
            require(plan["status"] == "open" and all(w["state"] in ("ready", "waiting") for w in plan["workers"]),
                    "Preview had an executed assignment.")
            print("PASS  Preview a plan without starting a model")

            run("claim", run=plan["run"], role="fallback", error=True)
            print("PASS  Refuse a fallback that has not been assigned")
            run("report", run=plan["run"], role="builder", outcome="done", note="Unclaimed", error=True)
            print("PASS  Refuse an unclaimed role report")
            tool("orc_research", project="other-workspace", topic="lantern inventory", error=True)
            require(not (folder / "lab.json").exists(), "Sample project paired a real lab.")
            print("PASS  Keep sample access separate from an unpaired workspace")

            # Use the same registered-check path as a real project with prewritten fixture deliveries.
            task = "Check lantern inventory totals"
            work = folder / "fixture"
            work.mkdir()
            for name in ("check_inventory.py", "inventory.json"):
                shutil.copyfile(ROOT / "sample" / name, work / name)
            correct = json.loads((work / "inventory.json").read_bytes())
            output = work / "summary.json"
            output.write_text(json.dumps({**correct, "ready": 4}), encoding="utf-8")
            register(folder / "sample", "bundled-sample:" + PROJECT, task, work, "check_inventory.py",
                     ["inventory.json"], ["summary.json"], "exhaustive", 3)
            plan = run("plan", task=task)
            job = plan["run"]
            run("claim", run=job, role="builder")
            delivered = run("report", run=job, role="builder", outcome="done", note="Fixture delivery")
            require(delivered["coordination"]["action"] == "coordinate", "The failed check did not start repair.")
            run("claim", run=job, role="coordinator")
            output.write_text(json.dumps({**correct, "service": 3}), encoding="utf-8")
            failed = run("report", run=job, role="coordinator", outcome="done", note="Fixture repair")
            require(failed["coordination"]["action"] == "fallback", "The failed repair did not unlock Luna.")
            run("claim", run=job, role="fallback")
            output.write_text(json.dumps(correct), encoding="utf-8")
            resolved = run("report", run=job, role="fallback", outcome="done", note="Fixture final correction")
            require(resolved["status"] == "done" and resolved["coordination"]["recheck"] == "passed",
                    "The passing correction did not close the run.")
            print("PASS  Registered check, Sol repair, Luna and verified correction (fixture deliveries)")
        finally:
            server.stdin.close()
            try:
                server.wait(timeout=3)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()
            timer.cancel()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="orc-guild-review-") as work:
        check_sample(Path(work))
    print("All nine checks passed. The walkthrough used bundled notes and staged responses.")
