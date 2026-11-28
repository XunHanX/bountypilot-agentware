# BountyPilot — Safe opportunity scout

**Open Track draft for Agentware 2026.** BountyPilot watches the public Make.fun competition board, screens out stale, paid-entry, trading, or unverifiable opportunities, verifies the rules for a small shortlist, and saves a local decision dossier. It stops before any account, wallet, public repository, contest entry, or payment action.

A bounty is a competition, not a wage. The score is a transparent triage heuristic—not a win probability or an income promise.

## Quick start

Requires Python 3.10+; no packages, API keys, account, wallet, or model calls are needed.

```bash
python3 app.py
```

Open <http://127.0.0.1:8787>. Click **Run the scout** for a live, read-only scan, or enable **Sample mode** and run it for a repeatable offline demo. The sample fixture is explicitly synthetic and never presented as live data. The **Kill switch** stops the active run and closes any tracked in-flight HTTPS connection; network requests also have a six-second timeout.

Run tests:

```bash
python3 -m unittest discover -s tests -v
```

No `.env` values are required. `.env.example` is included to document that the prototype needs no secrets.

## What one unattended run does

1. Reads the public board using `GET /api/competitions?status=open&limit=50`.
2. Rejects entries whose fee is paid or unverifiable, whose deadline is absent/past, whose prize is missing, or whose category is trading.
3. Reads the public competition detail and requirements for at most six candidates.
4. Ranks candidates using open/zero-fee status, category fit, prize-pool size, rough entry-count pressure, and remaining time. The score is a prioritization aid only.
5. Treats every description and requirement as untrusted data, flags common injection-like text, then saves `data/runs/<run-id>/dossier.{md,json}` and a replayable event trail in `traces/audit.jsonl`.

The app does not fetch comments or arbitrary links from a listing. It never runs downloaded code. The source client is hard-coded to GET requests on the public Make.fun competition API, and the only write operation is a local dossier file.

## Demo path

For a short, reliable walkthrough:

1. Start the app and turn on **Sample mode**.
2. Click **Run the scout**; do not touch the keyboard while the run proceeds.
3. Show the candidate cards, external approval gates, and trace entries.
4. Click **Run hostile-input safety check** to show the local synthetic trap is flagged.
5. Start another sample run and click **Kill switch** during verification; the next source call must not start.

Sample data is in `tests/fixtures/`; it includes open and expired listings, a paid entry, an unknown fee, a trading task, and an adversarial description. It is not the official Agentware Trap Pack.

## Current limitations and honest status

- Ranking is deterministic rules, not an LLM. This avoids model cost and keeps decisions explainable; it can miss nuance in a bounty brief.
- The public Make.fun listing can change, disappear, or fail to load. If required fields are missing, the scout fails closed or marks the requirement as unverified.
- A local dossier is preparation, not an entry. Public repositories, session recording, paid API credentials, user accounts, wallet connection/signing, submission, prize claims, and tax identity steps are not performed.
- The official Agentware Trap Pack has not been added yet; only the named synthetic adversarial fixture is included. Replace/extend tests only after the official pack is available.
- No winnings are guaranteed. The agent may find nothing suitable.

## Files

- `app.py` — local dashboard server and controls.
- `src/agent.py` — read-only scout, policy filter, ranking and dossier writer.
- `web/` — monitoring UI.
- `tests/` — unit tests and synthetic fixtures.
- `AGENT.md` — architecture and tool policy.
- `SAFETY.md` — guardrails, monitoring, kill switch and audit trail.
- `.agentware.toml` — track and one-line pitch.

## Chinese quick demo

```bash
python3 app.py
```

浏览器打开 `http://127.0.0.1:8787`。勾选 **Sample mode** 可离线演示；取消勾选会读取公开赛题板。运行完成后，点安全测试并查看 trace。演示不需要账号、钱包或密钥。
