# GPT Guild for Codex

Run a named GPT guild on one task, check earlier lab work, and preserve an approved handoff across chats. The current chat assigns work through Codex. The local MCP server handles research, role reservations, history and estimates. It has no model API client.

## Try the sample project

In the ChatGPT desktop app, open **ORC Guild**, select the lab button, and choose **Open sample project**. Search for **lantern inventory** to get two references from the bundled fictional notes. You can save a handoff and preview a guild plan in this project without pairing a lab.

In a new local Codex chat with GPT Guild enabled, send **Run the bundled lantern inventory sample with GPT Guild.** The sample uses the plugin's tools for 3 local checks and independent review. The [sample guide](sample/README.md) also includes terminal and offline examples.

[Reviewer walkthrough](sample/README.md)

## Start in Codex

Type `$guild` followed by the task. The current chat keeps its own model and consumes tokens. Auto chooses the worker roles without a separate routing call.

For tool clients, `compact=true` on `orc_plan`, `orc_run` and `orc_report` returns role state, verification results and the handoff with fewer fields. Use the returned report to pick the next ready role. Read the run again when resuming after an interruption or reconciling a failed claim.

```text
$guild Run the unit tests.
$guild Find the smallest fix for the failing test. Have another member check it independently.
$guild balanced Review the parser change and verify the edge cases.
$guild Check prior lab work on graph retrieval and identify evidence gaps.
$guild Show the current project handoff and open plans.
```

The reliable shortcut is the installed `$guild` skill. If the composer uses a skill picker, select **GPT Guild**. A literal `/guild` sent through as ordinary text can also match the skill. This plugin does not register a native slash command. A question or preview alone should never launch work. A plan tracks intended roles. Check actual agent activity and results in Codex.

### Use a guild in a Codex goal

Use `/plan` first if you need to work out the steps or decide how to verify the result. When you're ready to execute, start a [Codex goal](https://learn.chatgpt.com/docs/long-running-work) in the same chat and name the step you want the guild to handle.

```text
Update the inventory import and keep the current API. Use $guild to fix the rejected empty rows. Finish when the import tests and the full suite pass.
```

To use an existing plan, open **Runs** and click **Copy goal objective** on an open run. Open `/goal` in Codex and paste the text. It identifies the project and the exact run to resume. Codex manages the goal and uses Guild's reported test results and blockers to decide what work remains.

### How Auto assigns work

| Preset | Builder | Independent review |
| --- | --- | --- |
| Economy | GPT-6.2 Sol Medium | GPT-6 Luna High |
| Balanced | GPT-6.2 Sol High | GPT-6.2 Sol Medium |
| Solo | GPT-6.2 Sol Medium | Self-check |

**Auto** starts with Sol. A registered task runs its checks locally when a candidate is delivered. A complete pass can finish Solo for a finite contract checked exhaustively or an independent reference covering the full contract. The operator defines this scope once. A chat message claiming a pass or full coverage cannot skip Luna.

A failed registered check sends an ordinary Auto task straight to one Sol repair. If that repair still fails a registered check, Luna gets one final attempt. The parent passes a current reproducer when available and separates remaining correctness errors from timing regressions. Refresh this evidence after Sol's recheck because a candidate can fix a failure while introducing another at the same score. Guild temporarily saves Sol's checked candidate files locally. If Luna passes fewer tests in the same suite, Guild restores those files and records both scores. The run stays incomplete when the selected candidate still has failures. Partial passes and missing checks bring in Luna for review. Auto can test a concrete numeric objection against an independent reference before asking for a repair. The Runs panel shows the check results and flags stale evidence.

For an ordinary Auto task with a passing registered suite and partial coverage, Luna High gets a focused independent review brief. It receives the contract and candidate, traces its strongest concrete objection and returns a concise verdict. Explicit Economy and guarded reviews use the standard review brief. Luna's final repair still runs at High effort.

Attached research, required independent review and consequential work keep a reviewer. Balanced remains available as an explicit preset. A previous incomplete run has no effect on the reasoning effort for a new Auto task.

The planner picks the whole team together using up to 24 recent role reports in this guild and project. Each score starts with one win and one loss. Skipped reviews have no effect on the reviewer’s score. The builder owns edits. With three companions, a Luna scout can check attached research while independent work proceeds. The reviewer waits for a candidate and can inspect it while the parent runs tests.

### Economy handoff

Report a delivered candidate even if a test failed. With `coordination.local` present, omit test results for registered checks. Include any additional failures and their recheck. A completed Luna report includes `review` equal to `accept` or `problem`. For a single concrete numeric objection, pass a short JSON string such as `{"n":1,"x":0.1}` in `objection`. Omit it for multiple or nonnumeric issues. A passing suite by itself cannot disprove an objection.

Without a profile, supply actual `tests` with review and repair. Use `not_applicable` only when there is no relevant test. Unresolved objections or failed tests activate a single GPT-6.2 Sol Low coordinator. A failed recheck closes as incomplete. Resuming a run preserves the assignments.

### Register a local check

From the paired checkout, register a reviewed suite once per exact, non-sensitive task label. The example below verifies the current Guild routing suite. It treats running that suite as the entire task. For ordinary software changes, leave the default coverage at `partial`. The built-in `--unittest` adapter rejects skipped tests, missing tests and unexpected counts.

```powershell
python -B plugins/orc_guild/verification.py --task "Run the ORC Guild routing tests" `
  --root plugins/orc_guild --runner check_lab.py --unittest --cases 29 --coverage exhaustive `
  --input guild_lab.py --input gpt.py --input desktop.py --input setup_gpt.py `
  --input research.py --input server.py --input verification.py `
  --candidate plugin.json --candidate skills/guild/SKILL.md --candidate skills/guild/agents/openai.yaml `
  --candidate index.html --candidate guild.js --candidate lab.js `
  --candidate assets/village.webp --candidate assets/captain.webp --candidate assets/planner.webp `
  --candidate assets/scout.webp --candidate assets/builder.webp --candidate assets/verifier.webp --candidate assets/courier.webp
```

Use `$guild Run the ORC Guild routing tests` in Codex. The compact lab status lists up to twelve labels per project. The project, paired lab and label must match. Candidate files can change between runs. Pinned check files, fixtures and profile settings must remain unchanged. Review changes before registering again, then start a fresh run. Deleting the corresponding entry from the local `verification.json` disables that check.

For a custom checker omit `--unittest`. The runner receives one JSON request on stdin, `{"kind":"suite"}`, and returns exactly `{"passed":12,"total":12}` on stdout for a twelve-case pass. Count all failures and verify the full registered set. With `--probe`, support a second request such as `{"kind":"probe","args":{"n":1,"x":0.1}}`. Return the identical `args` and an explicit `verdict` of `refuted` or `reproduced` only after testing the specific claim against an independent reference. Return `{}` when inconclusive. Avoid logging data to stdout. The bundled [sample checker](sample/check_inventory.py) shows the basic suite format.

Trust only reviewed code. Registration is local and unavailable through MCP. The plugin copies declared files into a temporary directory, checks SHA-256 digests and launches Python with `-I -B`, a reduced environment and a per-call timeout. This offers no security sandbox. A runner that imports candidate code executes it with local user privileges. Use trusted sources or a separately isolated evaluator. Keep executables pinned and accept only data from untrusted sources. Task labels and check summaries can appear in chat. The registry and numeric probe inputs for confirmed failures stay local.

## Setup and controls

1. Install the plugin from the local marketplace and run the optional GPT installer below. The installer adds the named agent profiles and a personal shortcut. It leaves global model and permission settings unchanged and preserves local customizations.
2. To enable the lab, run **Pair ORC Lab.cmd**. Confirm the trusted ORC checkout and a project ID. The connector executes Python from that checkout. Pair only code you trust. Re-run pairing after changing the lab address, repository or checkout. The paired project is the default when none is named.
3. Ask Codex to **Open ORC Guild**. **Open ORC Guild.cmd** on Windows launches a loopback-only reader that closes after an hour of inactivity. On other systems use `python -B desktop.py`. Opening index.html on its own gives the offline designer.
4. Select portraits and edit personalities. Choose companions, select a GPT preset and click **Set as default** to publish that named roster to the selected project. Including personalities is optional. Other provider labels apply to preview briefs only. Renaming a guild starts a new history. Earlier runs retain the old roster. To remove a member from the saved default, save the updated roster again.
5. **Research** checks the top three unique Paper Vault matches against live Forgejo. **Read** in the desktop reader opens a fresh private passage and the end of the amendments section. The five-minute lookup cache holds references and revisions. Select the refresh checkbox to bypass it. Page readability and term coverage are independent of a claim’s validity.
6. **Use in guild** attaches the selected research to a plan. **Create plan** saves the roster and task label. Paste **Copy Codex request** into Codex to start the work. Creating a plan in the widget never spends tokens on its own.
7. **Update** in the handoff panel saves a short, shareable decision and next step. Optionally associate it with a verified lookup. Repeating that search recalls the note when the checked revisions still agree. Changed sources are flagged for review. The latest project handoff remains available separately.
8. Under **Runs**, inspect assignments, completed plans, reused reads and reported usage. A newly created plan is unexecuted until Codex claims and completes the work. Repeating the same task in the same guild resumes its run. A closed task can be repeated explicitly. A role left claimed after an interruption should be reconciled before reporting it blocked. Avoid repeating completed work.

## Local data

The reader stores the paired checkout path and connector binding, guild profiles, normalized search terms, private page identifiers, revisions, runs, notes and aggregate counters under `~/.orc-guild`. Projects separate planning history and handoffs and share the same lab index. A project name is a local label, independent of repository access controls. The plugin detects the ORC checkout only when setup runs. It does not scan machines, upload the repository or copy connector credentials. Use the configured local or private-IP Forgejo server. Keep credentials, raw private evidence and source code out of text fields. Tool calls and explicit handoffs can be visible in the Codex thread.

The desktop reader displays private text as inert text. MCP responses include opaque references, revisions, line ranges and match counts, plus user-approved summaries. No page bodies are stored in the guild database. The read-only connector reuses ORC’s configured Forgejo account. A missing index, no match, failed page read and successful verification have separate states. The standalone and embedded designer can use different storage. Use **Export setup** and **Import setup** to copy companions and guilds, including their personalities. Exports exclude task drafts, lab data and research. The desktop roster is saved locally.

## Cost and quality

**Runs → Compare with one Astra Max attempt** starts with the latest preset. Enter uncached input, cached input and output for each call that ran, including parent, scout, repairs and retries. A single Sol call is valid. The example uses hypothetical counts. Estimates use the [Standard credit rates](https://learn.chatgpt.com/docs/pricing#token-rates) recorded in `gpt.py`. They exclude API pricing, custom rates and speed multipliers. The estimator has no billing access.

For a fair evaluation, use identical initial files, a short task statement, acceptance tests and a time limit. In separate clean sessions record one GPT-6.3 Astra Max attempt and one guild attempt. Include coordinator overhead, failures, retests and review time. Check behavior independently. Compare cost per successful task across more than one task. Never turn a single estimate or cache hit into a quality or savings claim.

## Installation and checks

Use Python 3.11 or later on PATH and a signed-in Codex session for live runs. Install the pinned GitHub release from any terminal.

```text
codex plugin marketplace add CharlesMcGowen/orc-guild --ref v1.7.7
codex plugin add orc-guild@gpt-guild
```

Start a new Codex task after installation. The chat sample can use native agent model and effort settings when the named roles are absent. To install the named roles for other projects, run `python -B setup_gpt.py` from the installed plugin folder. The plugin ID remains `orc-guild`.

For local development from the ORC checkout, use its local marketplace instead.

```powershell
codex plugin marketplace add (Get-Location).Path
codex plugin add orc-guild@orc-local
python -B plugins/orc_guild/setup_gpt.py
```

The plugin uses Python on PATH. Live Forgejo pairing requires the existing connector dependencies in a trusted ORC checkout. For command-line pairing, use `python -B plugins/orc_guild/desktop.py --link --checkout . --project my-project` from that checkout.

Run `python -B plugins/orc_guild/check_lab.py` for offline coordination, costing, privacy and concurrency checks. Run `python -B plugins/orc_guild/check.py` for MCP transport and GUI checks. The latter uses Playwright and Microsoft Edge for browser tests. All illustrations come from the existing OpenRogueColony console.
