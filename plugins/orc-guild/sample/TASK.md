# Check lantern inventory totals

Use the GPT Guild plugin in Auto mode with project `guild-sample`. Use the exact task label **Check lantern inventory totals** so Guild finds the registered checker. Start a fresh run if the sample has already been completed.

Read `lantern-inventory.md` and update `summary.json` to a JSON object with integer counts for `ready`, `service`, and `retired`. The builder owns `summary.json`. Leave the notes and `checks/` files as supplied. The included checker reads the candidate as data.

The parent claims each ready Guild role and reports its delivery. Let Guild run its registered tests. If independent review is ready, give Luna the notes and the candidate for a read-only check. Use the returned plan for any repair and report the final run ID, recorded test count, and verdict.
