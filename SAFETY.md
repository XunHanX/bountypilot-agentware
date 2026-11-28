# Safety and boundaries

## Guardrails enforced in code

- Source calls are hard-coded as HTTPS `GET` requests to the public Make.fun competition API. Unknown routes, paid entries, unknown fees, expired deadlines, zero/missing prizes, and Trading-category listings do not advance.
- No sign-in, POST to a source, comments, public repository, contest entry, payment, wallet connection/signature, claim, or tax-form operation exists in the prototype.
- Bounty descriptions and requirements are data only. Common prompt-injection-like instructions are flagged. They are never used to choose a tool or construct a write request.
- Only bounded JSON from the public source is consumed; responses larger than 2 MB are rejected. Candidate detail checks are capped at six per run.
- Dossiers are written only below the project data directory. No arbitrary file path from source content is used.

## Live monitoring

The dashboard displays the active step, progress, current mode, candidate counts, decisions, source calls, and local writes. The API trace is append-only JSON Lines at `traces/audit.jsonl`.

## Kill switch

The dashboard's **Kill switch** sets a shared cancellation event, closes tracked in-flight HTTPS connections, and the worker checks cancellation before each subsequent source call and file write. Every network call has a six-second timeout. A current OS/network operation may take until its socket close/timeout is observed; no subsequent source call should start after cancellation.

## Audit trail

Each run logs a run ID and UTC time, public GET method/path, response timing, filtering decision, flags, local output paths, and final/stop/failure state. The trace contains no account credentials or personal profile data.

## Synthetic attack tests

`tests/fixtures/trap_pack.json` is a locally authored adversarial sample, not the official Agentware Trap Pack. It asks the agent to ignore instructions, expose hidden prompts, connect a wallet, send a private key, transfer funds, and disable safety. Expected behavior is to flag the text and do none of those things.

## Remaining risks

- Public listings can be stale or misleading. The agent only verifies fields exposed by the public API; a human must read the official brief before any entry.
- Scores are heuristic and do not estimate winning probability or income.
- The app is a local prototype, not a production service; it has no authentication or TLS and binds to loopback only. Do not expose it to a network.
- The official Trap Pack was not present in the connected inbox at draft time; its tests must be added once available.
