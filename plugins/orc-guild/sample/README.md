# Reviewer sample

This package contains a fictional Lantern Trail project. It needs Python 3.11 or later on PATH to launch the local server. The sample uses bundled notes and a separate project database under the plugin's local data folder. It can run without lab credentials, a Forgejo installation or a private checkout.

## Run the sample in Codex

Install GPT Guild from the [GitHub marketplace](https://github.com/CharlesMcGowen/orc-guild/tree/v1.7.7#install-from-github). Open a new local Codex task with GPT Guild enabled and send this prompt.

```text
Run the bundled lantern inventory sample with GPT Guild.
```

Sol returns the counts from the fictional note. Guild verifies them locally and Luna independently reviews a passing first delivery. Look for the run ID, **3/3** checks, and the review verdict. The plugin keeps the candidate and verification evidence in its sample storage. The chat needs no terminal command, checkout, or lab pairing.

## Run the terminal sample

From the installed plugin folder printed by Codex, run this command.

```text
python -B sample/run.py
```

The sample invokes the assigned Codex models using your existing login. A temporary directory holds the fictional notes, run state, and checker. The script prints the finished run ID, the count of verified checks, and the JSON result. It also prints the independent verdict when a reviewer runs.

## Try the file-based workspace

In the directory where you keep projects, run this with the installed folder Codex printed.

```text
python -B "<installed-plugin-folder>/sample/setup.py" ./gpt-guild-sample
```

Open the printed sample folder as a **new** local Codex task and select GPT Guild. Use this prompt.

```text
Run a fresh GPT Guild in project guild-sample for "Check lantern inventory totals". Follow TASK.md.
```

Sol reads the fictional inventory and writes `summary.json`. Guild checks all three counts with the registered Python checker. On a passing first delivery, Luna independently reviews the result against the notes. The final reply should include the run ID, **3/3** local checks and the review verdict. If a check fails, open the run to see the recorded repair result. The setup registers the sample workspace for the task and writes project-scoped roles. It uses the same Codex login as any other live run.

## Try it in the desktop app

1. Open ORC Guild and select the lab button. Choose **Open sample project**. The current project becomes `guild-sample`.
2. Search for **lantern inventory**. Expect two source references. Then try **volcano seismograph** and expect no matches.
3. Under **Project handoff**, choose **Update** and save “Five lanterns are ready” with “Check the two service labels” as the next step.
4. Select **Guild**, enter “Prepare a lantern inventory handoff”, and choose **Create plan**. The plan shows assignments without starting an agent.
5. Reopen the lab settings and select **Switch to my lab** to return to the normal setup.

The sample can also be opened in the bundled loopback reader with `python -B desktop.py` from the extracted plugin folder.

## Run the review checks

```text
python -B sample/review_demo.py
```

The command starts this package's real MCP server with temporary storage. It checks the widget, reference search, empty results, handoff persistence, preview behavior, and refusal of unassigned work. It then stages three candidate JSON files at the Sol, repair, and Luna steps so the registered checker can run the actual Auto transitions. These are fixture deliveries. There are no model requests or live lab connections. Success prints **All nine checks passed**.
