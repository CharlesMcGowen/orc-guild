"""Per-project memory and coordination for ORC Guild. No model or shell execution."""
from contextlib import closing, ExitStack
from itertools import permutations
import json
from math import lcm
import re
import secrets
import sqlite3
import time
import verification

from research import LabError, digest, home, local_excerpt, open_source, pairing, verify
from gpt import CHECKS, COVERAGE, DEFAULT_GUILD, DEFAULT_MEMBERS, MODES, ROLES, decision, route
from sample_project import (INVENTORY_CONTRACT, INVENTORY_TASK, PROJECT as SAMPLE_PROJECT, SampleSource,
                            inventory_candidate, inventory_folder, prepare_inventory, stage_inventory)


TTL = 300

# A label can reserve review. It cannot establish that a solution passed.
REQUIRE_REVIEW = re.compile(
    r"\b(?:review\w*|audit\w*|independent\w*|second opinion|luna|research|security|auth\w*|"
    r"permissions?|credential\w*|prod(?:uction)?|deploy\w*|migrat\w*|delet\w*|payments?|"
    r"trad(?:e|es|ing)|orders?|billing|safety|irreversible)\b", re.IGNORECASE)
ROUTINE = re.compile(
    r"(?:please )?(?:"
    r"run (?:the )?(?:(?:unit|smoke|regression) )?tests(?: only)?|"
    r"(?:fix|correct) (?:a |the )?typos? in (?:the )?(?:readme(?:\.md)?|documentation|docs)|"
    r"format (?:the )?readme(?:\.md)?"
    r")[.!]?", re.IGNORECASE)


def assign_roles(members, roles, stats):
    """Maximize the team's smoothed success scores, breaking ties by preference then roster order."""
    preferred = {"scout": "Juniper", "builder": "Bram", "lead": "Bram", "reviewer": "Lumi"}
    unit = lcm(2, *(n + 2 for _, n in stats.values()))
    scores = {}
    for role in roles:
        for member in members:
            wins, n = stats.get((member, role), (0, 0))
            scores[role, member] = (wins + 1) * (unit // (n + 2))

    # There are at most 20 * 19 * 18 assignments. max preserves the first exact tie.
    def rank(team):
        return (sum(scores[role, member] for role, member in zip(roles, team)),
                sum(preferred[role] == member for role, member in zip(roles, team)))

    return list(zip(roles, max(permutations(members, len(roles)), key=rank)))


SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY, label TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS lookups (
    id TEXT PRIMARY KEY, project TEXT, stamp INTEGER, query_key TEXT, terms TEXT,
    status TEXT, sources TEXT, reads INTEGER, reuse INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS lookup_scope ON lookups(project,query_key,stamp DESC);
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY, project TEXT, stamp INTEGER, task TEXT, task_key TEXT,
    lookup_id TEXT, decision TEXT, collects INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS run_scope ON runs(project,task_key,stamp DESC);
CREATE TABLE IF NOT EXISTS assignments (
    run TEXT, role TEXT, member TEXT, state TEXT DEFAULT 'ready',
    claimed INTEGER, reported INTEGER, note TEXT, tokens INTEGER,
    PRIMARY KEY(run,role));
CREATE TABLE IF NOT EXISTS checkpoints (
    id INTEGER PRIMARY KEY, project TEXT, stamp INTEGER, summary TEXT, next_step TEXT, lookup_id TEXT);
CREATE TABLE IF NOT EXISTS guilds (
    project TEXT, guild_key TEXT, label TEXT, roster TEXT, mode TEXT, selected INTEGER,
    PRIMARY KEY(project,guild_key));
CREATE TABLE IF NOT EXISTS run_guilds (
    run TEXT PRIMARY KEY, guild_key TEXT, label TEXT, roster TEXT, preset TEXT);
CREATE TABLE IF NOT EXISTS economy_checks (
    run TEXT PRIMARY KEY, review TEXT, tests TEXT, action TEXT DEFAULT 'pending', recheck TEXT);
CREATE TABLE IF NOT EXISTS local_checks (
    run TEXT PRIMARY KEY, profile TEXT, delivery TEXT, review TEXT, repair TEXT, example TEXT);
CREATE TABLE IF NOT EXISTS repair_snapshots (
    run TEXT, name TEXT, content BLOB, PRIMARY KEY(run,name));
CREATE TABLE IF NOT EXISTS inventory_runs (run TEXT PRIMARY KEY);
"""


def identifier():
    return secrets.token_hex(8)


def clean(text, limit=180):
    if not isinstance(text, str) or not (0 < len(text.strip()) <= limit) or re.search(
        r"(?i)://|(?:^|[\s])(?:/home/|[a-z]:[\\/])|(?:password|authorization|api[_ -]?key|bearer)\b"
        r"|[\x00-\x08\x0b-\x1f]|(?:sk-|ghp_|github_pat_|hf_)[\w-]{8,}|[\w+/=]{48,}", text):
        raise LabError("Use a short non-sensitive label or summary without keys, URLs or local paths.")
    return " ".join(text.split())


def project_key(label):
    if not isinstance(label, str) or not re.fullmatch("[a-z0-9][a-z0-9_-]{0,39}", label):
        raise LabError("Project IDs use up to 40 lowercase letters, numbers, dashes or underscores.")
    return label


def visible(source):
    # Never emit wiki text, local slugs or checkout paths to an MCP client.
    return {key: source[key] for key in (
        "ref", "index_match", "verified", "revision", "lines", "matched", "terms", "amendments", "source_ids"
    ) if key in source}


def lookup_result(row, reused, private=False):
    sources = json.loads(row["sources"])
    result = dict(lookup=row["id"], status=row["status"], at=row["stamp"], cached=reused,
                  reads=0 if reused else row["reads"], sources=[visible(r) for r in sources])
    if private:
        result["topic"] = " ".join(json.loads(row["terms"]))
        for display, item in zip(result["sources"], sources):
            display["title"] = item["page"].removesuffix(".-").replace("-", " ")
    return result


class Lab:
    def __init__(self, config=None, source=None, folder=None, clock=time.time, private=False):
        self.config = config or pairing()
        self._source = source
        self.folder = folder or home()
        self.clock = clock
        self.private = private

    @classmethod
    def for_project(cls, project, *, private=False):
        if project == SAMPLE_PROJECT:
            folder = home() / "sample"
            folder.mkdir(parents=True, exist_ok=True)
            config = {"binding": "bundled-sample", "project": SAMPLE_PROJECT, "sample": True}
            return cls(config, SampleSource(), folder, private=private)
        return cls(private=private)

    def source(self):
        if self._source is None:
            self._source = open_source(self.config)
        return self._source

    def execute(self, operation, **args):
        if not self.config:
            if operation == "dashboard":
                return {"connected": False, "projects": []}
            raise LabError("Link a trusted ORC checkout from the local launcher first.")
        label = project_key(args.pop("project", None) or self.config["project"])
        self.project = label
        self.scope = self.config["binding"] + ":" + label
        with closing(sqlite3.connect(self.folder / "guild.sqlite3", timeout=15)) as db:
            db.row_factory = sqlite3.Row
            db.executescript(SCHEMA)
            self.db = db
            submitted = args.pop("sample_candidate", None)
            inventory = operation == "report" and self.is_inventory(args["run"])
            if submitted is not None and not inventory:
                raise LabError("Inventory candidates can only be submitted to the bundled chat sample.")
            # Slow local checks must not lock unrelated guilds. The claim and hashes
            # are checked again inside the transaction before using the evidence.
            self.measured = self.prepare_check(**args) if operation == "report" and not inventory else None
            # Serialize the cache check with its fill, even across independent Codex processes.
            with ExitStack() as replacements, db:
                self.replacements = replacements
                db.execute("BEGIN IMMEDIATE")
                self.now = int(self.clock())
                if operation == "add_project" or label == self.config["project"]:
                    db.execute("INSERT OR IGNORE INTO projects VALUES(?,?)", (self.scope, label))
                if not self.one("SELECT id FROM projects WHERE id=?", self.scope):
                    raise LabError("Unknown project. Create it or choose an existing one.")
                methods = {"dashboard": self.dashboard, "add_project": self.dashboard,
                           "research": self.research, "save_guild": self.save_guild,
                           "plan": self.plan, "claim": self.claim,
                           "sample_inventory": self.sample_inventory,
                           "report": self.report, "checkpoint": self.checkpoint, "run": self.run}
                if self.private:
                    methods["local_excerpt"] = self.excerpt
                if operation not in methods:
                    raise LabError("Unknown operation.")
                if inventory:
                    self.prepare_inventory_report(submitted, **args)
                return methods[operation](**args)

    def is_inventory(self, run):
        return self.scope == "bundled-sample:" + SAMPLE_PROJECT and self.one(
            "SELECT 1 FROM inventory_runs WHERE run=?", run) is not None

    def check_profile(self, run, task):
        root = inventory_folder(self.folder, run) if self.is_inventory(run) else self.folder
        return verification.lookup(root, self.scope, task)

    def sample_inventory(self):
        if self.scope != "bundled-sample:" + SAMPLE_PROJECT:
            raise LabError("Use the bundled sample project for the lantern inventory.")
        state = self.plan(INVENTORY_TASK, mode="auto", fresh=True, inventory=True)
        state["inventory"]["contract"] = INVENTORY_CONTRACT
        state["inventory"]["notes"] = SampleSource.page("lantern-inventory")["content"]
        return state

    def prepare_inventory_report(self, submitted, run, role, outcome, **args):
        writing = role in ("builder", "coordinator", "fallback") and outcome == "done"
        if writing != (submitted is not None):
            raise LabError("Supply a sample candidate only for a completed builder or repair delivery.")
        if writing:
            claim = self.one("SELECT 1 FROM assignments WHERE run=? AND role=? AND state='claimed'", run, role)
            if not claim:
                raise LabError("Claim the sample assignment before submitting a candidate.")
            self.replacements.enter_context(stage_inventory(inventory_folder(self.folder, run), submitted))
        self.measured = self.prepare_check(run=run, role=role, outcome=outcome, **args)

    def one(self, sql, *args):
        return self.db.execute(sql, args).fetchone()

    def lookup(self, lookup):
        row = self.one("SELECT * FROM lookups WHERE project=? AND id=?", self.scope, lookup)
        if row is None:
            raise LabError("No research with this ID in the current project.")
        return row

    def recall(self, row, cached):
        result = lookup_result(row, cached, self.private)
        item = self.one("""SELECT c.summary, c.next_step, c.stamp AS at, l.sources, l.id
            FROM checkpoints c JOIN lookups l ON l.id=c.lookup_id AND l.project=c.project
            WHERE c.project=? AND l.query_key=? ORDER BY c.id DESC LIMIT 1""",
            self.scope, row["query_key"])
        if item:
            def revisions(sources):
                return {(s["ref"], s.get("revision")) for s in sources if s["verified"]}
            if row["status"] == "verified" and revisions(json.loads(item["sources"])) == revisions(result["sources"]):
                result["approved_handoff"] = dict(summary=item["summary"], next_step=item["next_step"],
                                                   at=item["at"], lookup=item["id"])
            else:
                result["review_prior_handoff"] = True
        return result

    def research(self, topic, refresh=False):
        topic = clean(topic, 200)
        source = self.source()
        terms = source.terms(topic)
        key = digest(topic.casefold())
        row = self.one("SELECT * FROM lookups WHERE project=? AND query_key=? ORDER BY rowid DESC LIMIT 1",
                       self.scope, key)
        if not refresh and row and row["status"] == "verified" and 0 <= self.now - row["stamp"] < TTL:
            self.db.execute("UPDATE lookups SET reuse=reuse+1 WHERE id=?", (row["id"],))
            return self.recall(row, True)
        result = source.search(topic)
        status = result.get("status")
        if status == "skipped":
            return dict(status="skipped", sources=[], reads=0, cached=False)
        if status not in ("matched", "no_match", "index_only"):
            status = "wiki_index_unavailable"
        rows = []
        if status == "matched":
            unique = {}
            for match in result["matches"]:
                unique.setdefault(match["page"], match)
            for match in list(unique.values())[:3]:
                rows.append(verify(source, match, self.scope, terms))
            good = sum(m["verified"] for m in rows)
            status = ("unreachable" if not good else "partial" if good < len(rows) else "verified")
        lookup = identifier()
        self.db.execute("INSERT INTO lookups VALUES(?,?,?,?,?,?,?,?,0)",
                        (lookup, self.scope, self.now, key, json.dumps(terms), status, json.dumps(rows), len(rows)))
        return self.recall(self.lookup(lookup), False)

    def excerpt(self, lookup, ref):
        row = self.lookup(lookup)
        for item in json.loads(row["sources"]):
            if item["ref"] == ref and item["verified"]:
                return local_excerpt(self.source(), item, json.loads(row["terms"]))
        raise LabError("No verified source with this reference in the selected lookup.")

    def checkpoint(self, summary, next_step, lookup=None):
        if lookup and self.lookup(lookup)["status"] != "verified":
            raise LabError("Only attach a search whose pages were all readable.")
        self.db.execute("INSERT INTO checkpoints(project,stamp,summary,next_step,lookup_id) VALUES(?,?,?,?,?)",
                        (self.scope, self.now, clean(summary, 360), clean(next_step, 260), lookup))
        return self.latest()

    def latest(self):
        row = self.one("SELECT stamp AS at,summary,next_step,lookup_id AS lookup FROM checkpoints "
                       "WHERE project=? ORDER BY id DESC LIMIT 1", self.scope)
        return dict(row) if row else {}

    def history(self, guild_key):
        return self.db.execute("""SELECT member, role, count(*) AS n, sum(state='done') AS wins FROM (
                SELECT a.member, a.role, a.state FROM assignments a JOIN runs r ON a.run=r.id
                LEFT JOIN run_guilds g ON g.run=r.id
                WHERE r.project=? AND coalesce(g.guild_key,?)=? AND a.role NOT IN ('coordinator','fallback')
                  AND (a.state!='blocked' OR a.claimed IS NOT NULL)
                  AND a.state IN ('done','failed','blocked')
                ORDER BY a.reported DESC, a.rowid DESC LIMIT 24)
                GROUP BY member,role""", (self.scope, DEFAULT_GUILD.casefold(), guild_key)).fetchall()

    def choose(self, guild_key, members, mode, research, task=""):
        if len(members) == 1:
            return [("lead", members[0])], "One companion selected.", "solo"
        stats = {(h["member"], h["role"]): (h["wins"], h["n"]) for h in self.history(guild_key)}
        if mode == "solo" or (mode == "auto" and not research and ROUTINE.fullmatch(task)):
            reason = "Solo selected." if mode == "solo" else "Routine task. Sol handles it and checks the result."
            return assign_roles(members, ["lead"], stats), reason, "solo"

        preset = "economy" if mode == "auto" else mode
        roles = ["builder", "reviewer"]
        why = "Sol builds. Luna checks." if preset == "economy" else "Sol builds and a separate Sol checks."
        if len(members) >= 3 and research:
            weak = research["status"] != "verified" or self.now - research["at"] >= TTL or not any(
                s["verified"] and s["index_match"] == "all" and s["terms"] and s["matched"] == s["terms"]
                for s in research["sources"])
            roles.insert(0, "scout")
            why += " Luna checks evidence gaps." if weak else " Luna maps the shared references."
        if stats:
            why += " Assignments use this guild’s reported outcomes."
        return assign_roles(members, roles, stats), why, preset

    def save_guild(self, guild, members, mode="auto", personalities=None):
        label = clean(guild, 48)
        if mode not in MODES:
            raise LabError("Choose auto, economy, balanced or solo.")
        if not isinstance(members, list) or not 1 <= len(members) <= 20:
            raise LabError("Select between one and twenty companions.")
        members = [clean(m, 36) for m in members]
        if len(set(m.casefold() for m in members)) != len(members):
            raise LabError("Use unique companion names.")
        if personalities is not None and (not isinstance(personalities, list) or len(personalities) != len(members)):
            raise LabError("Supply one personality per guild member.")
        roster = {name: clean(personalities[i], 600) if personalities else "" for i, name in enumerate(members)}
        self.db.execute("UPDATE guilds SET selected=0 WHERE project=?", (self.scope,))
        self.db.execute("INSERT OR REPLACE INTO guilds VALUES(?,?,?,?,?,1)",
                        (self.scope, label.casefold(), label, json.dumps(roster), mode))
        return dict(guild=label, members=members, mode=mode, project=self.project)

    def roster(self, guild=None):
        if guild:
            row = self.one("SELECT * FROM guilds WHERE project=? AND guild_key=?", self.scope, clean(guild, 48).casefold())
        else:
            row = self.one("SELECT * FROM guilds WHERE project=? AND selected=1", self.scope)
        if row:
            return row["label"], json.loads(row["roster"]), row["mode"]
        if guild and guild.casefold() != DEFAULT_GUILD.casefold():
            raise LabError("No such guild in this project. Save its roster first.")
        return DEFAULT_GUILD, dict.fromkeys(DEFAULT_MEMBERS, ""), "auto"

    def plan(self, task, mode=None, guild=None, members=None, lookup=None, fresh=False, personalities=None,
             inventory=False):
        task = clean(task)
        if members is not None:
            self.save_guild(guild or DEFAULT_GUILD, members, mode or "auto", personalities)
        elif personalities is not None:
            raise LabError("Supply a roster with personalities.")
        label, roster, saved = ((DEFAULT_GUILD, dict.fromkeys(DEFAULT_MEMBERS, ""), "auto")
                                if inventory else self.roster(guild))
        mode = mode or saved
        if mode not in MODES:
            raise LabError("Unknown GPT preset.")
        guild_key = label.casefold()
        research = lookup_result(self.lookup(lookup), False) if lookup else None
        prefix = "" if guild_key == DEFAULT_GUILD.casefold() else guild_key + "\n"
        if inventory:
            prefix = "inventory sample\n"
        key = digest(prefix + task.casefold())
        prior = self.one("SELECT id FROM runs WHERE project=? AND task_key=? ORDER BY rowid DESC LIMIT 1",
                         self.scope, key)
        if prior:
            prev = self.run(prior["id"])
            if prev["status"] == "open" or not fresh:
                self.db.execute("UPDATE runs SET collects=collects+1 WHERE id=?", (prior["id"],))
                return dict(prev, reused=True)
        choices, reason, preset = self.choose(guild_key, list(roster), mode, research, task)
        run = identifier()
        self.db.execute("INSERT INTO runs VALUES(?,?,?,?,?,?,?,0)",
                        (run, self.scope, self.now, task, key, lookup, reason))
        self.db.execute("INSERT INTO run_guilds VALUES(?,?,?,?,?)",
                        (run, guild_key, label, json.dumps(roster), preset))
        self.db.executemany("INSERT INTO assignments(run,role,member,state) VALUES(?,?,?,?)",
                            [(run, role, member, "waiting" if role == "reviewer" else "ready")
                             for role, member in choices])
        verify = mode == "auto" and len(roster) > 1 and not research and not REQUIRE_REVIEW.search(task)
        if verify:
            self.db.execute("UPDATE runs SET decision=? WHERE id=?",
                            ("Sol starts. Check the candidate before deciding on Luna.", run))
        if preset == "economy" or verify:
            self.db.execute("INSERT INTO economy_checks(run,action) VALUES(?,?)",
                            (run, "verify" if verify else "pending"))
            if inventory:
                profile = prepare_inventory(self.folder, self.scope, run)
                self.db.execute("INSERT INTO inventory_runs VALUES(?)", (run,))
            else:
                profile = self.check_profile(run, task) if mode == "auto" else None
            if profile:
                self.db.execute("INSERT INTO local_checks(run,profile) VALUES(?,?)",
                                (run, verification.fingerprint(profile)))
        return dict(self.run(run), reused=False)

    def run(self, run):
        row = self.one("SELECT * FROM runs WHERE project=? AND id=?", self.scope, run)
        if not row:
            raise LabError("Run not found in this project.")
        workers = [dict(item) for item in self.db.execute(
            "SELECT role,member,state,note,tokens FROM assignments WHERE run=? ORDER BY rowid", (run,))]
        states = {w["state"] for w in workers}
        status = "open" if states & {"waiting", "ready", "claimed"} else "done" if states == {"done"} else "incomplete"
        config = self.one("SELECT * FROM run_guilds WHERE run=?", run)
        preset = config["preset"] if config else "legacy"
        checks = self.one("SELECT review,tests,action,recheck FROM economy_checks WHERE run=?", run)
        if checks:
            checks = dict(checks)
            local = self.one("SELECT * FROM local_checks WHERE run=?", run)
            if local:
                evidence = {k: json.loads(local[k]) for k in ("delivery", "review", "repair") if local[k]}
                if "fallback" in evidence.get("repair", {}):
                    evidence["fallback"] = evidence["repair"].pop("fallback")
                checks["local"] = evidence
                fallback = evidence.get("fallback")
                retained = fallback and fallback.get("retained_repair")
                if fallback:
                    checks["selected"] = "repair" if retained else "fallback"
                if status == "done" or retained:
                    final = ((evidence["repair"] if retained else fallback)
                             or evidence.get("repair") or evidence.get("delivery", {}))
                    profile = self.check_profile(run, row["task"])
                    if not verification.current(profile, local["profile"], final.get("candidate")):
                        checks["stale"] = True
        roster = json.loads(config["roster"]) if config else {}
        delivery = (checks or {}).get("local", {}).get("delivery", {})
        review_profile = delivery.get("review_profile")
        if delivery.get("review_effort") == "medium":
            review_profile = "medium"
        for w in workers:
            w["brief"] = ROLES[w["role"]]
            if config:
                w.update(route(w["role"], preset, review_profile))
            if w["role"] not in ("coordinator", "fallback") and roster.get(w["member"]):
                w["personality"] = roster[w["member"]]
        refs = self.recall(self.lookup(row["lookup_id"]), False) if row["lookup_id"] else None
        if refs:
            refs["snapshot"] = True
            refs["stale"] = self.now - refs["at"] >= TTL
        result = dict(run=run, project=self.project, task=row["task"], at=row["stamp"], status=status,
                      guild=config["label"] if config else DEFAULT_GUILD, preset=preset,
                      reason=row["decision"], workers=workers, evidence=refs, handoff=self.latest(),
                      coordination=checks)
        if self.is_inventory(run):
            result["inventory"] = {"candidate": inventory_candidate(inventory_folder(self.folder, run))}
        return result

    def claim(self, run, role):
        self.run(run)
        changed = self.db.execute("UPDATE assignments SET state='claimed',claimed=? "
                                  "WHERE run=? AND role=? AND state='ready'", (self.now, run, role)).rowcount
        if not changed:
            raise LabError("Assignment is missing, already claimed or closed. Check the run before continuing.")
        return dict(claimed=True, run=run, role=role, brief=ROLES[role])

    def after_candidate(self, run, checks, tests, measured):
        coverage = measured.get("coverage") if measured else None
        if tests is not None and tests not in CHECKS or coverage is not None and coverage not in COVERAGE:
            raise LabError("Report the actual test result and verification coverage.")
        automatic = checks["action"] == "verify"
        if automatic and tests == "passed" and coverage in ("exhaustive", "reference"):
            # Only an unclaimed reservation can be retired. A skipped review has no history or token cost.
            self.db.execute("DELETE FROM assignments WHERE run=? AND role='reviewer' AND state='waiting'", (run,))
            self.db.execute("UPDATE run_guilds SET preset='solo' WHERE run=?", (run,))
            self.db.execute("UPDATE economy_checks SET action='verified',tests='passed' WHERE run=?", (run,))
            reason = "Exhaustive checks passed." if coverage == "exhaustive" else "Independent reference checks passed."
            self.db.execute("UPDATE runs SET decision=? WHERE id=?", (reason + " Sol finished alone.", run))
            return
        if automatic and measured and measured["status"] == "failed":
            self.db.execute("DELETE FROM assignments WHERE run=? AND role='reviewer' AND state='waiting'", (run,))
            self.db.execute("UPDATE economy_checks SET action='coordinate',tests='failed' WHERE run=?", (run,))
            self.db.execute("UPDATE runs SET decision=? WHERE id=?",
                            ("A local check failed. Sol gets one repair attempt.", run))
            self.db.execute("INSERT INTO assignments(run,role,member) VALUES(?, 'coordinator', 'Sol')", (run,))
            return
        if automatic:
            if not self.one("SELECT 1 FROM assignments WHERE run=? AND role='reviewer'", run):
                # A routine lead can need help. Use the original roster even if the default changed.
                config = self.one("SELECT * FROM run_guilds WHERE run=?", run)
                lead = self.one("SELECT member FROM assignments WHERE run=? AND role='lead'", run)["member"]
                members = [m for m in json.loads(config["roster"]) if m != lead]
                stats = {(h["member"], h["role"]): (h["wins"], h["n"]) for h in self.history(config["guild_key"])}
                reviewer = assign_roles(members, ["reviewer"], stats)[0][1]
                self.db.execute("INSERT INTO assignments(run,role,member,state) VALUES(?,'reviewer',?,'waiting')",
                                (run, reviewer))
            self.db.execute("UPDATE run_guilds SET preset='economy' WHERE run=?", (run,))
            why = "Checks failed." if tests == "failed" else "Checks did not establish full coverage."
            self.db.execute("UPDATE runs SET decision=? WHERE id=?", (why + " Luna reviews the candidate.", run))
        self.db.execute("UPDATE economy_checks SET action='pending',tests=? WHERE run=?", (tests, run))

    def prepare_check(self, run, role, outcome, review=None, objection=None, **kwargs):
        if outcome != "done" or role not in ("builder", "lead", "reviewer", "coordinator", "fallback"):
            return None
        row = self.one("""SELECT c.*,r.task FROM local_checks c JOIN runs r ON r.id=c.run
                        JOIN assignments a ON a.run=c.run WHERE c.run=? AND r.project=?
                        AND a.role=? AND a.state='claimed'""", run, self.scope, role)
        if not row:
            return None
        profile = self.check_profile(run, row["task"])
        args = verification.example(objection)
        problem = role == "reviewer" and review == "problem"
        if role == "coordinator" and row["example"]:
            args, problem = json.loads(row["example"]), True
        result = verification.measure(profile, row["profile"], role,
                                      json.loads(row["delivery"] or "{}"), args, problem)
        return row["profile"], args, result

    def record_check(self, state, role, tests):
        expected, args, result = self.measured
        profile = self.check_profile(state["run"], state["task"])
        if "candidate" in result and not verification.current(profile, expected, result["candidate"]):
            result = {"status": "stale"}
        if role not in ("coordinator", "fallback") and tests == "failed" and result["status"] != "failed":
            result["extra_failure"] = True
        if (role in ("builder", "lead") and state["coordination"]["action"] == "verify"
                and tests != "failed" and result["status"] == "passed" and result.get("coverage") == "partial"):
            result["review_profile"] = "focused"
        run = state["run"]
        if role == "reviewer":
            replay = json.dumps(args) if result.get("probe") == "reproduced" else None
            self.db.execute("UPDATE local_checks SET review=?,example=? WHERE run=?", (json.dumps(result), replay, run))
        elif role == "coordinator":
            self.db.execute("UPDATE local_checks SET repair=? WHERE run=?", (json.dumps(result), run))
        elif role == "fallback":
            repair = state["coordination"]["local"]["repair"]
            if result.get("total") == repair.get("total") and result.get("passed", 0) < repair.get("passed", 0):
                saved = dict(self.db.execute("SELECT name,content FROM repair_snapshots WHERE run=?", (run,)))
                if saved:
                    try:
                        self.replacements.enter_context(verification.restore_candidate(
                            profile, expected, result["candidate"], repair["candidate"], saved))
                    except (OSError, ValueError, TypeError, KeyError):
                        raise LabError("Could not safely restore Sol’s checked files. Check the workspace before retrying.") from None
                    result["retained_repair"] = True
            repair = {**repair, "fallback": result}
            self.db.execute("UPDATE local_checks SET repair=? WHERE run=?", (json.dumps(repair), run))
        else:
            self.db.execute("UPDATE local_checks SET delivery=? WHERE run=?", (json.dumps(result), run))
        return result

    def report(self, run, role, outcome, note, tokens=None, review=None, tests=None, coverage=None, objection=None):
        state = self.run(run)
        checks = state["coordination"]
        if outcome not in ("done", "failed", "blocked"):
            raise LabError("Report done, failed or blocked.")
        if objection is not None and not (checks and role == "reviewer" and outcome == "done" and review == "problem"):
            raise LabError("Only a completed review problem can include an example.")
        if tokens is not None and (type(tokens) is not int or not 0 <= tokens <= 100000000):
            raise LabError("Token usage must be an observed non-negative integer.")
        if not any(worker["role"] == role and worker["state"] == "claimed" for worker in state["workers"]):
            raise LabError("Only a claimed assignment can be closed, once.")
        measured = None
        request_fallback = False
        if checks and "local" in checks and role != "scout" and outcome == "done":
            if not self.measured:
                raise LabError("Check the claim before reporting.")
            measured = self.record_check(state, role, tests)
            observed = measured["status"]
            if role in ("coordinator", "fallback"):
                if tests is None and any(v.get("extra_failure") for v in checks["local"].values()):
                    raise LabError("Recheck the additional reported failure and include its result.")
                request_fallback = (role == "coordinator" and observed == "failed"
                                    and checks["action"] == "coordinate" and checks["review"] is None)
                if request_fallback:
                    tests = "failed"
                elif observed != "passed" or tests == "failed" or measured.get("probe") in ("unresolved", "reproduced"):
                    outcome, tests = "failed", "failed"
                else:
                    tests = "passed"
            elif role == "reviewer":
                if review not in ("accept", "problem"):
                    raise LabError("A reviewer verdict is required.")
                if checks["tests"] == "failed" or tests == "failed" or observed == "failed":
                    tests = "failed"
                elif observed == "passed":
                    tests = "passed"
                elif review == "accept":
                    outcome = "blocked"
                else:
                    tests = None
            else:
                if tests != "failed":
                    tests = observed if observed in CHECKS else None
        changed = self.db.execute("UPDATE assignments SET state=?,reported=?,note=?,tokens=? "
                                  "WHERE run=? AND role=? AND state='claimed'",
                                  (outcome, self.now, clean(note, 360), tokens, run, role)).rowcount
        if not changed:
            raise LabError("Only a claimed assignment can be closed, once.")
        # Commit the report, decision and optional new assignment atomically in execute().
        candidate = role in ("builder", "lead")
        if coverage is not None and not (candidate and checks and outcome == "done"):
            raise LabError("Only report coverage on a delivered candidate awaiting checks.")
        if checks and candidate and outcome == "done":
            if review is not None:
                raise LabError("Only the reviewer can supply a verdict.")
            # No self-reported coverage, even on old runs, can retire the reviewer.
            self.after_candidate(run, checks, tests, measured)
        elif checks and role == "reviewer" and outcome == "done":
            if checks["tests"] == "failed" and tests != "failed":
                raise LabError("Keep the failed check until a coordinator rechecks the repair.")
            if checks["tests"] == "passed" and tests == "not_applicable":
                raise LabError("Report the actual candidate checks.")
            if measured and review == "problem":
                rebutted = measured.get("probe") == "refuted" and tests == "passed"
                action = "direct" if rebutted else "coordinate"
                reason = ("The independent check refuted Luna's example. Sol's answer stands." if rebutted
                          else "A failure or unresolved objection needs one coordinator check.")
                self.db.execute("UPDATE runs SET decision=? WHERE id=?", (reason, run))
            else:
                action = decision(review, tests)
            self.db.execute("UPDATE economy_checks SET review=?,tests=?,action=? WHERE run=?",
                            (review, tests, action, run))
            if action == "coordinate":
                self.db.execute("INSERT INTO assignments(run,role,member) VALUES(?, 'coordinator', 'Sol')", (run,))
        elif measured and role == "reviewer" and outcome == "blocked":
            self.db.execute("UPDATE economy_checks SET review=? WHERE run=?", (review, run))
            self.db.execute("UPDATE runs SET decision=? WHERE id=?",
                            ("Check inputs changed or were unavailable. Verification is incomplete.", run))
        elif checks and role in ("coordinator", "fallback"):
            if review is not None or (tests is not None and tests not in CHECKS):
                raise LabError("Report only the actual recheck for the repair.")
            if request_fallback:
                expected = self.measured[0]
                profile = self.check_profile(run, state["task"])
                try:
                    saved = verification.candidate_snapshot(profile, expected, measured["candidate"])
                except (OSError, ValueError, TypeError, KeyError):
                    raise LabError("Sol’s checked files changed. Restore that delivery before retrying the report.") from None
                self.db.executemany("INSERT INTO repair_snapshots VALUES(?,?,?)",
                                    ((run, name, content) for name, content in saved.items()))
                self.db.execute("INSERT INTO assignments(run,role,member) VALUES(?, 'fallback', 'Luna')", (run,))
                self.db.execute("UPDATE economy_checks SET action='fallback' WHERE run=?", (run,))
                self.db.execute("UPDATE runs SET decision=? WHERE id=?",
                                ("Sol's repair failed a local check. Luna gets one repair attempt.", run))
            elif outcome == "done" and not (tests == "passed" or tests == checks["tests"] == "not_applicable"):
                raise LabError("Required checks must pass before closing a repair as done.")
            if role == "fallback":
                self.db.execute("DELETE FROM repair_snapshots WHERE run=?", (run,))
                if measured and measured.get("retained_repair"):
                    old = checks["local"]["repair"]["passed"]
                    self.db.execute("UPDATE runs SET decision=? WHERE id=?",
                                    (f"Kept Sol’s repair at {old}/{measured['total']} after Luna scored "
                                     f"{measured['passed']}/{measured['total']}.", run))
            self.db.execute("UPDATE economy_checks SET recheck=? WHERE run=?", (tests, run))
        elif review is not None or tests is not None:
            raise LabError("Unexpected review or test result for this assignment.")
        if checks and (candidate or role == "reviewer") and outcome != "done":
            self.db.execute("UPDATE economy_checks SET action='blocked' WHERE run=?", (run,))
        if candidate:
            if outcome == "done":
                self.db.execute("UPDATE assignments SET state='ready' WHERE run=? AND role='reviewer' "
                                "AND state='waiting'", (run,))
            else:
                self.db.execute("UPDATE assignments SET state='blocked',reported=?,note='No candidate' "
                                "WHERE run=? AND role='reviewer' AND state='waiting'", (self.now, run))
        return self.run(run)

    def dashboard(self, probe=False, compact=False):
        metrics = dict(self.one("""SELECT count(*) AS lookups, coalesce(sum(reads),0) AS reads,
            coalesce(sum(reuse),0) AS cache_hits, coalesce(sum(reads*reuse),0) AS reads_reused,
            count(CASE WHEN status IN ('partial','unreachable','wiki_index_unavailable') THEN 1 END) AS issues
            FROM lookups WHERE project=?""", self.scope))
        metrics.update(self.one("""SELECT count(*) AS plans, coalesce(sum(collects),0) AS plan_reuses
            FROM runs WHERE project=?""", self.scope))
        metrics.update(self.one("""SELECT count(*) AS assignments,
            count(CASE WHEN a.claimed IS NOT NULL THEN a.reported END) AS reports,
            coalesce(sum(a.state='done'),0) AS done, sum(a.tokens) AS tokens, count(a.tokens) AS metered
            FROM assignments a JOIN runs r ON r.id=a.run WHERE r.project=?""", self.scope))
        metrics.update(self.one("""SELECT count(*) AS closed, coalesce(sum(complete),0) AS completed
            FROM (SELECT a.run, min(a.state='done') AS complete FROM assignments a JOIN runs r ON a.run=r.id
                  WHERE r.project=? GROUP BY a.run HAVING count(a.reported)=count(*))""", self.scope))
        recent = self.db.execute("SELECT * FROM lookups WHERE project=? ORDER BY rowid DESC LIMIT 5",
                                 (self.scope,)).fetchall()
        runs = self.db.execute("SELECT id FROM runs WHERE project=? ORDER BY rowid DESC LIMIT 8",
                               (self.scope,)).fetchall()
        projects = [r["label"] for r in self.db.execute("SELECT label FROM projects WHERE id GLOB ? ORDER BY label",
                                                       (self.config["binding"] + ":*",))]
        label, roster, mode = self.roster()
        saved = [row["label"] for row in self.db.execute("SELECT label FROM guilds WHERE project=? ORDER BY label",
                                                          (self.scope,))]
        result = dict(connected=True, project=self.project, projects=projects, metrics=metrics, handoff=self.latest(),
                      guild=label, guilds=saved or [DEFAULT_GUILD], members=list(roster), mode=mode)
        if self.config.get("sample"):
            result["sample"] = True
        labels = verification.tasks(self.folder, self.scope)
        if labels:
            result["verification_tasks"] = [clean(t) for t in labels]
        if probe:
            result["check"] = self.source().check()
        if compact:
            result["latest_run"] = runs[0]["id"] if runs else None
            return result
        cards = []
        for r in runs:
            card = self.run(r["id"])
            card.pop("handoff")
            if card["evidence"]:
                card["evidence"].pop("approved_handoff", None)
            cards.append(card)
        return dict(result, recent=[self.recall(r, False) for r in recent], runs=cards,
                    outcomes=[dict(r) for r in self.history(label.casefold())])
