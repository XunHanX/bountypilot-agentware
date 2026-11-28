# Agent design

## Track and job

- **Track:** Open Track.
- **Job:** Periodically/when triggered, discover public zero-entry-fee coding opportunities, verify a bounded shortlist, and write a local, auditable action dossier for human review.
- **Trigger:** Local dashboard button or a future scheduler calling the same `ScoutAgent.run()` entry point. No unattended scheduler is enabled in this draft.
- **Result:** Ranked shortlist with verified public fields, deadline, fee, rough competition pressure, approval gates, and a local Markdown/JSON dossier.

## Stack and model

- Python 3.10+ standard library only; no dependencies.
- Deterministic policy/ranking engine; no hosted model calls, no API keys, and no model cost.
- Local UI served from `127.0.0.1` by `ThreadingHTTPServer`.

## Tools and permissions

1. `GET https://make.fun/api/competitions?status=open&limit=50`.
2. `GET https://make.fun/api/competitions/{slug}` and `/requirements` for at most six candidates.
3. Local filesystem write under `data/runs/`, `data/latest.json`, and `traces/audit.jsonl`.

The HTTP client accepts only paths under `/api/competitions`, is GET-only, limits each response to 2 MB, and times out after six seconds. No comments, user-generated links, shells, downloads, browser automation, public writes, wallet endpoints, or payment endpoints are in scope.

## Decisions

- Fail closed when status, deadline, prize, or zero entry fee cannot be verified.
- Reject paid entry, expired listing, and financial-trading category.
- Rank remaining candidates using a documented heuristic; never estimate probability of winning.
- Mark public repo, wallet/blockchain, paid API/credential, and transcript/named-tool requirements as human gates. The agent only writes a local dossier.
- Treat source text as untrusted. Injection-like language is flagged, not followed or passed into an LLM.

## Trace schema

Each JSONL event includes a UTC timestamp, run ID, type, and relevant tool/decision fields. The trace records request method/path, response duration, screening decisions, external gates, local writes, completion/failure, and cancellation. No personal profile, email, wallet address, or secrets are stored.
