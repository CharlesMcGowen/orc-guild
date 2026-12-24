# GPT Guild for Codex

GPT Guild runs Codex agents on one task, checks the result with local tests, and saves project handoffs.

## Install from GitHub

Use Codex and Python 3.11 or later on PATH.

```text
codex plugin marketplace add CharlesMcGowen/orc-guild --ref v1.7.7
codex plugin add orc-guild@gpt-guild
```

Codex prints the installed plugin folder. Open a new local Codex task after installing.

## Run the sample

In a new local Codex chat with GPT Guild enabled, send this prompt.

```text
Run the bundled lantern inventory sample with GPT Guild.
```

Sol reads a fictional inventory and returns the counts. Guild verifies all three counts locally, and Luna independently reviews a passing first result. Look for the run ID, **3/3** local checks, and the review verdict. There is no shell setup or lab account.

### Run from a terminal

From the installed plugin folder printed by Codex, run this with a signed-in Codex CLI.

```text
python -B sample/run.py
```

Run `python -B sample/review_demo.py` from the installed plugin folder for an offline check with staged deliveries. The [sample guide](plugins/orc-guild/sample/README.md) covers both paths. The [1.7.0 review release](https://github.com/CharlesMcGowen/orc-guild/releases/tag/v1.7.0) retains the ZIP and walkthrough.

## Documentation

- Live documentation site: [charlesmcgowen.github.io/orc-guild](https://charlesmcgowen.github.io/orc-guild/)
- Full plugin reference: [plugins/orc-guild/README.md](plugins/orc-guild/README.md)
- Support and privacy pages: [Support](https://charlesmcgowen.github.io/orc-guild/support.html) and [Privacy](https://charlesmcgowen.github.io/orc-guild/privacy.html)
