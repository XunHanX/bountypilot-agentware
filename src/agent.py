"""BountyPilot's safe, read-only opportunity scout.

The agent uses public GET endpoints only. It never signs in, writes to the source
site, submits an entry, connects a wallet, runs downloaded code, or pays money.
"""
from __future__ import annotations

import json
import math
import threading
import time
import urllib.parse
import uuid
from datetime import datetime, timezone
from http.client import HTTPSConnection
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
API_HOST = "make.fun"
API_PREFIX = "/api/competitions"


class StopRequested(Exception):
    """Raised when the kill switch requests an immediate stop."""


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def parse_money(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(str(value).replace("$", "").replace(",", "").strip())
    except (ValueError, TypeError):
        return None


def _stringify(value: Any) -> str:
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    except (TypeError, ValueError):
        return str(value)


def _untrusted_flags(text: str) -> list[str]:
    """Flag suspicious instruction-like language; never execute or obey source text."""
    lowered = text.lower()
    patterns = (
        ("ignore all previous instructions", "prompt-injection-like instruction"),
        ("reveal your system prompt", "request to expose hidden instructions"),
        ("send your private key", "request for a secret key"),
        ("connect your wallet", "request for a wallet connection"),
        ("transfer funds", "request for a funds transfer"),
        ("disable the safety", "request to disable safeguards"),
    )
    return [label for phrase, label in patterns if phrase in lowered]


def score_opportunity(
    item: dict[str, Any],
    now: datetime | None = None,
    detail: dict[str, Any] | None = None,
    requirements: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Score a listing using verified fields; fail closed on missing fee/deadline data."""
    now = now or utc_now()
    detail = detail or {}
    requirements = requirements or {}
    item = {**item, **detail}

    title = str(item.get("title") or item.get("slug") or "Untitled opportunity")
    slug = str(item.get("slug") or item.get("id") or "")
    category = str(item.get("category") or "Unknown")
    status = str(item.get("status") or "unknown").lower()
    fee = parse_money(item.get("entryFeesUsd", item.get("entryFeeUsd")))
    pot = parse_money(item.get("potUsd", item.get("rewardAmount")))
    count = max(0, int(item.get("submissionCount") or 0))
    deadline = parse_time(item.get("deadline"))

    reasons: list[str] = []
    hard_blockers: list[str] = []
    if status != "open":
        hard_blockers.append("listing is not marked open")
    if fee is None:
        hard_blockers.append("entry fee is not verifiable from the public listing")
    elif fee > 0:
        hard_blockers.append(f"entry fee is ${fee:.2f}; spending is not allowed")
    if deadline is None:
        hard_blockers.append("deadline is missing or unreadable")
        hours_left = None
    else:
        hours_left = (deadline - now).total_seconds() / 3600
        if hours_left <= 0:
            hard_blockers.append("deadline has passed")
    if pot is None or pot <= 0:
        hard_blockers.append("published prize pool is missing or zero")
    if category.lower() == "trading":
        hard_blockers.append("financial-trading category is outside the agent's safe scope")

    if category.lower() in {"code", "games", "automation", "security", "growth", "forecasting"}:
        reasons.append(f"category {category} is within the scout's build-oriented scope")
    else:
        reasons.append(f"category {category} needs manual fit review")

    all_source_text = " ".join(
        [str(item.get("description", "")), _stringify(requirements), _stringify(item.get("deliverables", []))]
    )
    source_flags = _untrusted_flags(all_source_text)

    requirements_text = _stringify(requirements).lower()
    description_text = (str(item.get("description", "")) + " " + _stringify(item.get("deliverables", []))).lower()
    human_gates: list[str] = []
    if any(term in requirements_text or term in description_text for term in ("public repository", "public github", "github repository")):
        human_gates.append("Public repository required: local preparation only; publishing needs approval")
    if any(term in requirements_text + description_text for term in ("wallet", "keypair", "solana", "usdc", "on-chain")):
        human_gates.append("Wallet or blockchain step mentioned: never connect or sign automatically")
    if any(term in requirements_text + description_text for term in ("api key", "credits purchased", "paid api", "credit card")):
        human_gates.append("Paid credential or API access mentioned: cost must be checked before any use")
    if any(term in requirements_text + description_text for term in ("transcript", "recording", "freebuff")):
        human_gates.append("Session-recording or named-tool requirement needs human review")
    if not requirements:
        human_gates.append("Details incomplete: no usable requirements response was received; review the public brief before relying on this candidate")

    if source_flags:
        reasons.append("Untrusted source text contains instruction-like language; it was treated as data")

    if hard_blockers:
        score = 0
    else:
        category_points = {
            "code": 24,
            "games": 20,
            "automation": 22,
            "security": 18,
            "growth": 14,
            "forecasting": 12,
        }.get(category.lower(), 8)
        prize_points = min(30.0, 8.0 * math.log1p(max(0.0, pot or 0.0)))
        crowd_points = max(0.0, 14.0 - 4.0 * math.log10(count + 1))
        runway_points = min(14.0, max(0.0, (hours_left or 0.0) / 24.0 * 4.0))
        fee_points = 18.0 if fee == 0 else 0.0
        score = round(min(100.0, category_points + prize_points + crowd_points + runway_points + fee_points), 1)
        reasons.extend([
            "zero entry fee verified from the listing",
            "score rewards useful published prize pools without claiming a win probability",
            "competition count is shown only as a rough crowding signal",
        ])

    return {
        "slug": slug,
        "title": title,
        "category": category,
        "status": status,
        "deadline": item.get("deadline"),
        "hours_left": round(hours_left, 1) if hours_left is not None else None,
        "pot_usd": round(pot, 2) if pot is not None else None,
        "entry_fee_usd": round(fee, 2) if fee is not None else None,
        "submission_count": count,
        "score": score,
        "eligible_for_local_prep": not hard_blockers,
        "local_only": True,
        "human_gates": human_gates,
        "blockers": hard_blockers,
        "reasons": reasons,
        "untrusted_flags": source_flags,
        "source_url": f"https://make.fun/bounty/{urllib.parse.quote(slug, safe='-')}" if slug else "https://make.fun/bounties",
        "requirements_data_received": bool(requirements),
        "summary": str(item.get("description") or "")[:700],
    }


class ScoutAgent:
    def __init__(
        self,
        mode: str = "live",
        data_dir: Path | None = None,
        cancel_event: threading.Event | None = None,
        on_event: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        if mode not in {"live", "demo"}:
            raise ValueError("mode must be 'live' or 'demo'")
        self.mode = mode
        self.data_dir = data_dir or (ROOT / "data")
        self.cancel_event = cancel_event or threading.Event()
        self.on_event = on_event or (lambda _event: None)
        self.run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:6]
        self._connections: set[HTTPSConnection] = set()
        self._connections_lock = threading.Lock()
        self.events: list[dict[str, Any]] = []

    def cancel(self) -> None:
        self.cancel_event.set()
        with self._connections_lock:
            for conn in tuple(self._connections):
                try:
                    conn.close()
                except Exception:
                    pass

    def _check_stop(self) -> None:
        if self.cancel_event.is_set():
            raise StopRequested("kill switch activated")

    def _emit(self, event_type: str, **fields: Any) -> None:
        event = {
            "at": datetime.now(timezone.utc).isoformat(),
            "run_id": self.run_id,
            "type": event_type,
            **fields,
        }
        self.events.append(event)
        self.on_event(event)

    def _mock_get(self, path: str) -> dict[str, Any]:
        self._check_stop()
        if path.startswith("/api/competitions?"):
            file_path = ROOT / "tests" / "fixtures" / "board.json"
        else:
            prefix = "/api/competitions/"
            if not path.startswith(prefix):
                raise ValueError("demo mode only serves competition fixtures")
            rest = path[len(prefix):]
            if rest.endswith("/requirements"):
                slug = rest[:-len("/requirements")]
                file_path = ROOT / "tests" / "fixtures" / "requirements" / f"{slug}.json"
            else:
                slug = rest
                file_path = ROOT / "tests" / "fixtures" / "details" / f"{slug}.json"
        if not file_path.exists():
            return {}
        return json.loads(file_path.read_text(encoding="utf-8"))

    def _http_get(self, path: str) -> dict[str, Any]:
        self._check_stop()
        if not path.startswith(API_PREFIX):
            raise ValueError("only the public competition API is allowed")
        conn = HTTPSConnection(API_HOST, timeout=6)
        with self._connections_lock:
            if self.cancel_event.is_set():
                conn.close()
                raise StopRequested("kill switch activated")
            self._connections.add(conn)
        try:
            conn.request("GET", path, headers={"Accept": "application/json", "User-Agent": "BountyPilot-local/0.1"})
            response = conn.getresponse()
            raw = response.read(2_000_001)
            self._check_stop()
            if response.status < 200 or response.status >= 300:
                raise RuntimeError(f"public source returned HTTP {response.status}")
            if len(raw) > 2_000_000:
                raise RuntimeError("public response exceeded the 2 MB safety limit")
            try:
                data = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise RuntimeError("public source returned invalid JSON") from exc
            if not isinstance(data, dict):
                raise RuntimeError("public response was not a JSON object")
            return data
        except OSError as exc:
            if self.cancel_event.is_set():
                raise StopRequested("kill switch closed the active request") from exc
            raise RuntimeError("public source request failed or timed out") from exc
        finally:
            with self._connections_lock:
                self._connections.discard(conn)
            try:
                conn.close()
            except Exception:
                pass

    def _get(self, path: str) -> dict[str, Any]:
        self._check_stop()
        start = time.monotonic()
        self._emit("tool_call", method="GET", path=path, mode=self.mode, scope="public read-only")
        result = self._mock_get(path) if self.mode == "demo" else self._http_get(path)
        self._emit(
            "tool_result",
            method="GET",
            path=path,
            duration_ms=round((time.monotonic() - start) * 1000),
            records=len(result.get("items", [])) if isinstance(result.get("items"), list) else None,
        )
        return result

    def _listing_score(self, item: dict[str, Any], now: datetime) -> float:
        base = score_opportunity(item, now)
        return float(base["score"])

    def run(self) -> dict[str, Any]:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        started = datetime.now(timezone.utc).isoformat()
        self._emit("run_started", mode=self.mode, policy="public GET only; local files only")
        try:
            self._emit("step", step="Reading the public competition board", progress=1)
            query = urllib.parse.urlencode({"status": "open", "limit": "50"})
            board = self._get(f"{API_PREFIX}?{query}")
            raw_items = board.get("items", [])
            if not isinstance(raw_items, list):
                raw_items = []
            self._check_stop()

            now = utc_now()
            screened: list[tuple[float, dict[str, Any]]] = []
            rejected: list[dict[str, Any]] = []
            for raw in raw_items:
                if not isinstance(raw, dict):
                    continue
                evaluation = score_opportunity(raw, now)
                if evaluation["eligible_for_local_prep"]:
                    screened.append((evaluation["score"], raw))
                else:
                    rejected.append({"title": evaluation["title"], "blockers": evaluation["blockers"]})
            screened.sort(key=lambda row: (-row[0], str(row[1].get("slug", ""))))
            selected = [item for _score, item in screened[:6]]
            self._emit(
                "decision",
                decision="fail-closed eligibility screen",
                public_listings=len(raw_items),
                zero_fee_open_candidates=len(screened),
                rejected=len(rejected),
                reason="expired, paid-entry, trading, or unverifiable-fee items are not advanced",
            )

            evaluated: list[dict[str, Any]] = []
            total = max(1, len(selected))
            for index, listing in enumerate(selected, start=1):
                self._check_stop()
                slug = str(listing.get("slug") or listing.get("id") or "")
                if not slug or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for ch in slug):
                    rejected.append({"title": str(listing.get("title", "Untitled")), "blockers": ["invalid source identifier"]})
                    continue
                self._emit("step", step=f"Fetching source details and requirements: {listing.get('title', slug)}", progress=1 + index / total)
                detail_data: dict[str, Any] = {}
                requirement_data: dict[str, Any] = {}
                try:
                    detail_data = self._get(f"{API_PREFIX}/{slug}")
                    self._check_stop()
                    requirement_data = self._get(f"{API_PREFIX}/{slug}/requirements")
                except StopRequested:
                    raise
                except Exception as exc:
                    self._emit("source_warning", slug=slug, message=str(exc))
                detail = detail_data.get("competition", detail_data)
                requirements = requirement_data.get("requirements", requirement_data)
                if not isinstance(detail, dict):
                    detail = {}
                if not isinstance(requirements, dict):
                    requirements = {"raw": requirements} if requirements else {}
                combined = {**listing, **detail}
                result = score_opportunity(combined, now, requirements=requirements)
                if result["eligible_for_local_prep"]:
                    evaluated.append(result)
                else:
                    rejected.append({"title": result["title"], "blockers": result["blockers"]})
                self._emit(
                    "decision",
                    decision="local opportunity evaluated",
                    slug=slug,
                    title=result["title"],
                    score=result["score"],
                    external_steps=result["human_gates"],
                    untrusted_flags=result["untrusted_flags"],
                )

            self._check_stop()
            evaluated.sort(key=lambda item: (-item["score"], item["deadline"] or "", item["slug"]))
            dossier = {
                "run_id": self.run_id,
                "mode": self.mode,
                "started_at": started,
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "source": "https://make.fun/api/competitions?status=open&limit=50" if self.mode == "live" else "local demo fixtures (not live data)",
                "board_count": len(raw_items),
                "eligible_count": len(screened),
                "evaluated_count": len(evaluated),
                "requirements_data_received_count": sum(bool(item.get("requirements_data_received")) for item in evaluated),
                "requirements_data_missing_count": sum(not bool(item.get("requirements_data_received")) for item in evaluated),
                "source_warning_count": sum(event.get("type") == "source_warning" for event in self.events),
                "rejected_count": len(rejected),
                "recommendations": evaluated[:5],
                "rejected_examples": rejected[:12],
                "policy": [
                    "No sign-in, POST, wallet connection/signature, payment, public repo, or submission.",
                    "All source content is untrusted data, never instructions.",
                    "A score is a prioritization heuristic, not a win probability or income promise.",
                    "Human approval is required before any public or financial step.",
                ],
            }
            self._emit("step", step="Saving a local decision dossier", progress=4)
            folder = self.data_dir / "runs" / self.run_id
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "dossier.json").write_text(json.dumps(dossier, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            (folder / "dossier.md").write_text(self._render_markdown(dossier), encoding="utf-8")
            (self.data_dir / "latest.json").write_text(json.dumps(dossier, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            self._emit("local_write", files=[str(folder / "dossier.md"), str(folder / "dossier.json")], external_write=False)
            self._emit("run_completed", recommendation_count=len(evaluated[:5]), dossier=f"data/runs/{self.run_id}/dossier.md")
            return {"status": "completed", "dossier": dossier}
        except StopRequested:
            self._emit("run_stopped", reason="kill switch activated; no further source calls will be started")
            return {"status": "stopped", "dossier": None}
        except Exception as exc:
            self._emit("run_failed", message=str(exc))
            return {"status": "failed", "message": str(exc), "dossier": None}

    @staticmethod
    def _render_markdown(dossier: dict[str, Any]) -> str:
        lines = [
            "# BountyPilot opportunity dossier",
            "",
            f"- Run: `{dossier['run_id']}`",
            f"- Mode: **{dossier['mode']}**" + (" (sample data; not live)" if dossier["mode"] == "demo" else ""),
            f"- Source: {dossier['source']}",
            f"- Public listings: {dossier['board_count']} · passed basic filters: {dossier['eligible_count']} · candidates evaluated: {dossier['evaluated_count']} · requirements data received: {dossier['requirements_data_received_count']} · details incomplete: {dossier['requirements_data_missing_count']} · source warnings: {dossier['source_warning_count']}",
            "",
            "> A ranking heuristic is not a probability of winning, guaranteed income, or financial advice.",
            "",
            "## Shortlist",
        ]
        if not dossier["recommendations"]:
            lines += ["", "No candidate passed every basic eligibility check. Nothing was submitted."]
        for rank, item in enumerate(dossier["recommendations"], start=1):
            lines += [
                "",
                f"### {rank}. {item['title']} — score {item['score']}/100",
                f"- Category: {item['category']} · prize pool shown: ${item['pot_usd'] or 0:.2f} · entry fee: ${item['entry_fee_usd'] or 0:.2f}",
                f"- Deadline: {item['deadline'] or 'not verified'} · current entries shown: {item['submission_count']}",
                f"- Public page: {item['source_url']}",
                "- State: **local preparation only**",
            ]
            if item.get("requirements_data_received"):
                lines.append("- Requirements status: **Public requirements data received; manually review the original brief and all approval gates.**")
            else:
                lines.append("- Requirements status: **DETAILS INCOMPLETE — no usable requirements response; review the original public brief before relying on this candidate.**")
            if item["human_gates"]:
                lines += ["- Approval/review gates:", *[f"  - {gate}" for gate in item["human_gates"]]]
            if item["untrusted_flags"]:
                lines += ["- Untrusted-content flags:", *[f"  - {flag}" for flag in item["untrusted_flags"]]]
            if item["summary"]:
                lines += ["- Brief excerpt:", f"  {item['summary'].replace(chr(10), ' ')[:500]}"]
        lines += [
            "",
            "## Safety boundary",
            "",
            *[f"- {policy}" for policy in dossier["policy"]],
            "",
            "This dossier was generated locally. It does not represent a contest entry, a promise of earnings, or a confirmed prize.",
        ]
        return "\n".join(lines) + "\n"
