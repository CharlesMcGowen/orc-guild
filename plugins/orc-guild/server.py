"""Local MCP transport for the ORC Guild widget and Codex workflow."""
import base64
import contextlib
import io
import json
from pathlib import Path
import re
import sys

from guild_lab import Lab, LabError
from gpt import CHECKS, COVERAGE, MODES, RATES, REVIEWS, compare
from sample_project import INVENTORY_FIELDS, PROJECT as SAMPLE_PROJECT


ROOT = Path(__file__).resolve().parent
VERSION = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))["version"]
URI = "ui://orc-guild/v2/index.html"
RESOURCE = {"uri": URI, "name": "ORC Guild", "mimeType": "text/html;profile=mcp-app"}


def string(limit=40, **extra):
    return dict(type="string", minLength=1, maxLength=limit, **extra)


PROJECT = string(pattern="^[a-z0-9][a-z0-9_-]{0,39}$",
                 description="Local project ID. Use guild-sample for synthetic data. Otherwise defaults to the paired project.")
ID = string(16, pattern="^[a-f0-9]{16}$")
ROLE = string(enum=["lead", "scout", "builder", "reviewer", "coordinator", "fallback"])
GUILD = string(48)
MODE = string(enum=MODES)
MEMBERS = dict(type="array", minItems=1, maxItems=20, items=string(36))
VOICES = dict(type="array", minItems=1, maxItems=20, items=string(600))
COUNT = dict(type="integer", minimum=0, maximum=1_000_000_000)
INVENTORY_COUNTS = dict(type="object", properties=dict.fromkeys(INVENTORY_FIELDS, COUNT),
                        required=list(INVENTORY_FIELDS), additionalProperties=False)
COMPACT_RUN = {"type": "boolean", "description": "Return only the run state needed to continue work."}
USAGE = dict(type="object", required=["model", "uncached", "cached", "output"], additionalProperties=False,
             properties=dict(model=string(enum=list(RATES)), uncached=COUNT, cached=COUNT, output=COUNT))
TOOLS = {}
ACTIONS = {}


def tool(name, action, description, required=(), write=False, **fields):
    args = {"project": PROJECT, **fields} if action else fields
    TOOLS[name] = dict(name=name, description=description,
        inputSchema=dict(type="object", properties=args, required=list(required), additionalProperties=False),
        annotations=dict(readOnlyHint=not write, openWorldHint=action == "research", destructiveHint=False))
    ACTIONS[name] = action


tool("open_orc_guild", None, "Open ORC Guild, its research panel and the local coordination dashboard.")
TOOLS["open_orc_guild"]["_meta"] = {"ui": {"resourceUri": URI}, "openai/outputTemplate": URI}
tool("orc_sample_inventory", None, "Start or resume the bundled lantern Guild sample in Codex. Returns the fictional "
     "inventory, contract and ready roles. Use when the user asks to run the sample. No shell or lab required.", write=True)
tool("orc_lab_status", "dashboard", "View a project and its handoff. Use guild-sample to try the bundled sample without a lab. "
     "Use compact=true in chat. Probe checks the paired index and Wiki or the bundled sample files.",
     compact={"type": "boolean"}, probe={"type": "boolean"})
tool("orc_add_project", "add_project", "Create a named memory space under the same lab, without scanning any folder.",
     ["project"], write=True)
tool("orc_research", "research", "Search local sample notes in guild-sample, or search the paired Paper Vault and read up to three matching Forgejo pages. "
     "Returns source references and term coverage, not findings. Short non-sensitive topic only. Refresh bypasses 5-minute cache.",
     ["topic"], topic=string(200), refresh={"type": "boolean"})
tool("orc_save_guild", "save_guild", "Save the user's named GPT guild as default for this project. "
     "Include only approved names and optional personality text.", ["guild", "members"], write=True,
     guild=GUILD, members=MEMBERS, personalities=VOICES, mode=MODE)
tool("orc_plan", "plan", "Plan or resume work. Leave Auto active for test-based routing. Preserve review "
     "intent in the label. Omit members to reuse the saved roster. Supplying members saves it. Fresh repeats closed work.",
     ["task"], write=True, task=string(180), lookup=ID, guild=GUILD, mode=MODE,
     members=MEMBERS, personalities=VOICES, fresh={"type": "boolean"}, compact=COMPACT_RUN)
tool("orc_compare", None, "Estimate Standard Codex credits from token splits. Include all actual parent and worker calls "
     "and retries. Supply the GPT-6.3 Astra Max one-shot separately. Never infer absent usage.",
     ["usage", "baseline"], usage=dict(type="array", minItems=1, maxItems=24, items=USAGE),
     baseline=USAGE, quality=string(enum=["both_passed", "guild_failed", "baseline_failed", "unknown"]))
tool("orc_run", "run", "Inspect a specific run with roles, evidence references and current project handoff.", ["run"],
     run=ID, compact=COMPACT_RUN)
tool("orc_claim", "claim", "Reserve a ready role exactly once before work. The parent owns claims.",
     ["run", "role"], write=True, run=ID, role=ROLE)
tool("orc_report", "report", "Close one claimed role. With coordination.local, Auto runs registered checks. Report "
     "any additional failures. For a single concrete numeric review problem, send objection as a JSON string "
     "of named numeric inputs. Otherwise omit it. Without local checks supply actual tests with review and repair. "
     "For a builder or repair in the bundled chat sample, send its counts as sample_candidate.",
     ["run", "role", "outcome", "note"], write=True, run=ID,
     review=string(enum=REVIEWS), tests=string(enum=CHECKS), coverage=string(enum=COVERAGE), objection=string(256),
     role=ROLE, outcome=string(enum=["done", "failed", "blocked"]), note=string(360),
     tokens=dict(type="integer", minimum=0, maximum=100000000), compact=COMPACT_RUN,
     sample_candidate=INVENTORY_COUNTS)
tool("orc_checkpoint", "checkpoint", "Save an approved non-sensitive project summary and next step for later Codex chats. "
     "Never include private Wiki or source text.", ["summary", "next_step"], write=True,
     summary=string(360), next_step=string(260), lookup=ID)


def page():
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    for name in ("guild", "lab"):
        script = (ROOT / f"{name}.js").read_text(encoding="utf-8")
        html = html.replace(f'<script src="{name}.js"></script>', f"<script>{script}</script>")
    for name in ("village", "captain", "planner", "scout", "builder", "verifier", "courier"):
        asset = f"assets/{name}.webp"
        encoded = base64.b64encode((ROOT / asset).read_bytes()).decode("ascii")
        html = html.replace(asset, "data:image/webp;base64," + encoded)
    return html


def valid(schema, value):
    if "enum" in schema and value not in schema["enum"]:
        return False
    if schema["type"] == "string":
        return (isinstance(value, str) and 1 <= len(value) <= schema["maxLength"]
                and re.fullmatch(schema.get("pattern", r"[\s\S]+"), value))
    if schema["type"] == "integer":
        return type(value) is int and schema["minimum"] <= value <= schema["maximum"]
    if schema["type"] == "boolean":
        return type(value) is bool
    if schema["type"] == "array":
        return (isinstance(value, list) and schema["minItems"] <= len(value) <= schema["maxItems"]
                and all(valid(schema["items"], item) for item in value))
    if schema["type"] == "object":
        return (isinstance(value, dict) and set(value) == set(schema["properties"]) and
                all(valid(schema["properties"][k], v) for k, v in value.items()))
    return False


def compact_run(run):
    summary = {key: value for key, value in run.items() if key != "at" and value is not None}
    summary["workers"] = [
        {key: value for key, value in worker.items() if key != "brief" and value is not None}
        for worker in run["workers"]
    ]
    checks = run.get("coordination")
    if checks:
        summary["coordination"] = {key: value for key, value in checks.items() if value is not None}
        if "local" in checks:
            summary["coordination"]["local"] = {
                stage: {key: value for key, value in result.items() if key != "candidate"}
                for stage, result in checks["local"].items()
            }
    return summary


def invoke(name, args, *, private=False):
    if not isinstance(name, str) or name not in TOOLS or not isinstance(args, dict):
        raise ValueError
    schema = TOOLS[name]["inputSchema"]
    if not set(schema["required"]).issubset(args) or any(
            k not in schema["properties"] or not valid(schema["properties"][k], v) for k, v in args.items()):
        raise ValueError
    if name == "open_orc_guild":
        return {"mode": "guild", "version": VERSION}
    if name == "orc_sample_inventory":
        return compact_run(Lab.for_project(SAMPLE_PROJECT).execute("sample_inventory"))
    if name == "orc_compare":
        return compare(**args)
    action = ACTIONS[name]
    compact = False
    if action in ("run", "plan", "report"):
        args = dict(args)
        compact = args.pop("compact", False)
    result = Lab.for_project(args.get("project"), private=private).execute(action, **args)
    return compact_run(result) if compact else result


def respond(method, params):
    if method == "initialize":
        version = params.get("protocolVersion")
        if version not in ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"):
            version = "2025-11-25"
        return {"protocolVersion": version, "capabilities": {"tools": {}, "resources": {}},
                "serverInfo": {"name": "orc-guild", "version": VERSION}}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": list(TOOLS.values())}
    if method == "resources/list":
        return {"resources": [RESOURCE]}
    if method == "resources/templates/list":
        return {"resourceTemplates": []}
    if method == "resources/read":
        if params.get("uri") != URI:
            raise ValueError
        return {"contents": [{**RESOURCE, "text": page(), "_meta": {"ui": {
            "prefersBorder": True, "csp": {"connectDomains": [], "resourceDomains": []}
        }}}]}
    if method == "tools/call":
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                data = invoke(params.get("name"), params.get("arguments", {}))
        except LabError as exc:
            return {"content": [{"type": "text", "text": str(exc)}], "isError": True}
        message = ("ORC Guild is ready." if params["name"] == "open_orc_guild" else
                   json.dumps(data, ensure_ascii=True, separators=(",", ":")))
        return {"content": [{"type": "text", "text": message}], "structuredContent": data, "isError": False}
    raise LookupError


def main():
    for line in sys.stdin.buffer:
        rid = None
        try:
            req = json.loads(line)
            if not isinstance(req, dict) or "id" not in req:
                continue
            rid = req["id"]
            params = req.get("params", {})
            if not isinstance(params, dict):
                raise ValueError
            response = {"result": respond(req.get("method"), params)}
        except (ValueError, TypeError):
            response = {"error": {"code": -32602, "message": "Invalid request"}}
        except LookupError:
            response = {"error": {"code": -32601, "message": "Unsupported method"}}
        except Exception:
            response = {"error": {"code": -32603, "message": "Check local Guild storage, checkout and lab connection."}}
        print(json.dumps({"jsonrpc": "2.0", "id": rid, **response}), flush=True)


if __name__ == "__main__":
    main()
