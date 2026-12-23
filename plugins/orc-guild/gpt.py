"""Fixed GPT role configurations. A plan is consumed by the Codex guild skill."""
from research import LabError

SOL = "gpt-6.2-sol"
LUNA = "gpt-6-luna"
ASTRA = "gpt-6.3-astra"
DEFAULT_GUILD = "Lantern Guild"
DEFAULT_MEMBERS = ["Juniper", "Bram", "Lumi"]
ROLES = {
    "coordinator": "Resolve the reported issue or failed checks against the candidate. Make one bounded correction if needed, verify it and report remaining failures. Do not delegate.",
    "fallback": "Make one final correction to Sol's failed repair using the registered check failure. Preserve the contract and acceptance tests. Report the correction and any remaining failures.",
    "scout": "Read only. Check the shared references and handoff. Identify relevant files and one evidence gap. Do not repeat the lookup.",
    "builder": "Own the smallest authorized implementation. Run focused checks and report the changes, result and remaining uncertainty.",
    "reviewer": "Read only. Independently test the acceptance criteria, edge cases and regressions. Cite a concrete failing example for any objection.",
    "lead": "Use prior evidence and solve the objective directly. Check the result before reporting."
}
REVIEW_FOCUS = (
    "Make one focused review pass over the contract and candidate. Follow the strongest concrete "
    "counterexample through the code before reporting a problem. Stop after the verdict. "
    "A general proof or replacement implementation is unnecessary."
)
AGENTS = {
    "orc_guild_coordinator": ("coordinator", SOL, "low"),
    "orc_guild_fallback": ("fallback", LUNA, "high"),
    "orc_guild_scout": ("scout", LUNA, "high"),
    "orc_guild_builder": ("builder", SOL, "medium"),
    "orc_guild_reviewer": ("reviewer", LUNA, "high"),
    "orc_guild_reviewer_medium": ("reviewer", LUNA, "medium"),
    "orc_guild_reviewer_focused": ("reviewer", LUNA, "high"),
    "orc_guild_builder_high": ("builder", SOL, "high"),
    "orc_guild_reviewer_sol": ("reviewer", SOL, "medium"),
    "orc_guild_lead": ("lead", SOL, "medium"),
}
MODES = ["auto", "economy", "balanced", "solo"]
REVIEWS = ["accept", "problem"]
CHECKS = ["passed", "failed", "not_applicable"]
COVERAGE = ["exhaustive", "reference", "partial", "unknown"]


def decision(review, tests):
    """Never infer a verdict or a test pass from free text or missing data."""
    if review not in REVIEWS or tests not in CHECKS:
        raise LabError("Report Luna's verdict and actual checks. Block the review if required evidence is unavailable.")
    return "coordinate" if review == "problem" or tests == "failed" else "direct"


def route(role, preset, review_profile=None):
    name = "orc_guild_" + role
    if preset == "balanced":
        name += {"builder": "_high", "reviewer": "_sol"}.get(role, "")
    elif role == "reviewer" and review_profile in ("focused", "medium"):
        name += "_" + review_profile
    _, model, effort = AGENTS[name]
    return {"agent": name, "model": model, "effort": effort}


# Standard Codex credits per million tokens. API-key and speed-tier pricing differ.
RATES = {ASTRA: (200, 10, 1000), SOL: (50, 2.5, 250), LUNA: (2.5, .25, 12.5)}
RATE_SOURCE = "https://learn.chatgpt.com/docs/pricing#token-rates"


def compare(usage, baseline, quality="unknown"):
    """Compare observed or hypothetical aggregate token counts. No access to billing."""
    def credits(row):
        if not isinstance(row, dict) or set(row) != {"model", "uncached", "cached", "output"}:
            raise LabError("Specify model, uncached input, cached input and output.")
        counts = [row[k] for k in ("uncached", "cached", "output")]
        if any(type(n) is not int or not 0 <= n <= 1_000_000_000 for n in counts) or row["model"] not in RATES:
            raise LabError("Use supported models and non-negative token counts.")
        return sum(n * rate for n, rate in zip(counts, RATES[row["model"]])) / 1_000_000
    if not isinstance(usage, list) or not 1 <= len(usage) <= 24:
        raise LabError("Include the Solo call or every call in the reviewed plan.")
    if quality not in ("both_passed", "guild_failed", "baseline_failed", "unknown"):
        raise LabError("Identify the result of applying the same checks to both attempts.")
    total = sum(credits(row) for row in usage)
    if len(usage) == 1 and usage[0]["model"] != SOL:
        raise LabError("A single usage row must be the Solo Sol call.")
    reference = credits(baseline)
    if baseline["model"] != ASTRA or not reference or not all(credits(row) for row in usage):
        raise LabError("Include nonzero usage for each actual call and the Astra baseline.")
    return dict(guild_credits=round(total, 8), astra_credits=round(reference, 8),
                percent_less=round(100 * (1 - total / reference), 2), quality=quality,
                lower_cost_with_same_checks=total < reference and quality == "both_passed",
                basis="Estimate from supplied counts at Standard speed. No subscription or API billing measured.",
                source=RATE_SOURCE)
