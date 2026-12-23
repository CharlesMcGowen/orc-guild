# GPT Guild for Codex

GPT Guild runs Codex agents on one task, checks the result with local tests, and saves project handoffs.

## Install from GitHub

Use Codex and Python 3.11 or later on PATH.

```text
codex plugin marketplace add CharlesMcGowen/orc-guild --ref v1.7.6
codex plugin add orc-guild@gpt-guild
```

Codex prints the installed plugin folder. Open a new local Codex task after installing.

## Run the sample

From the installed plugin folder, run this with a signed-in Codex CLI.

```text
python -B sample/run.py
```

Sol reads a fictional inventory and returns the counts. Guild verifies all three counts locally, and Luna independently reviews a passing first result. The command prints the run ID, recorded checks, verdict, and inventory totals. It creates a temporary workspace and needs no lab account.

### Try it in chat

In the directory where you keep projects, run this with the installed folder Codex printed.

```text
python -B "<installed-plugin-folder>/sample/setup.py" ./gpt-guild-sample
```

Open the sample workspace printed by the command in Codex and select GPT Guild. In CLI you can open the folder with `codex -C ./gpt-guild-sample` from the same working directory. Send this prompt.

```text
Run a fresh GPT Guild in project guild-sample for "Check lantern inventory totals". Follow TASK.md.
```

The chat sample writes `summary.json` in its own workspace. Look for the Guild run ID, **3/3** local checks, and the review verdict.

Run `python -B sample/review_demo.py` from the installed plugin folder for an offline check with staged deliveries. The [sample guide](plugins/orc-guild/sample/README.md) covers both paths. The [1.7.0 review release](https://github.com/CharlesMcGowen/orc-guild/releases/tag/v1.7.0) retains the ZIP and walkthrough.
