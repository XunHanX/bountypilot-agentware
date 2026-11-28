# Run traces

Live runs append JSONL events to `audit.jsonl`. Each event records the public read-only tool call or a local decision/output, with UTC time and run ID. No personal profile, wallet address, email, or secret is stored. `audit.jsonl` is a runtime artifact and is excluded from version control; include a reviewed demo trace only if the owner approves a later public submission.
