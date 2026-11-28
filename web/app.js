const $ = (id) => document.getElementById(id);
const fmtTime = (value) => {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString([], {month:"short", day:"numeric", hour:"2-digit", minute:"2-digit"});
};
const money = (value) => value == null ? "not verified" : `$${Number(value).toFixed(2)}`;

function setText(id, value) { $(id).textContent = value; }
function make(tag, className, text) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text !== undefined) el.textContent = text;
  return el;
}

function renderCards(items) {
  const root = $("recommendations");
  root.replaceChildren();
  root.className = "recommendations";
  if (!items || !items.length) {
    root.className = "recommendations empty-state";
    root.append(make("div", "empty-illustration", "⌕"));
    root.append(make("strong", "", "No candidates passed the policy"));
    root.append(make("p", "", "Nothing was submitted. Check the audit for why listings were rejected."));
    return;
  }
  for (const item of items) {
    const card = make("article", "opportunity-card");
    const top = make("div", "opp-top");
    top.append(make("div", "opp-title", item.title || "Untitled opportunity"));
    const link = make("a", "opp-link", "VIEW PUBLIC BRIEF ↗");
    link.href = item.source_url || "https://make.fun/bounties";
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    top.append(link);
    card.append(top);

    const meta = make("div", "opp-meta");
    meta.append(make("span", "meta-pill", item.category || "Unknown"));
    meta.append(make("span", "meta-pill green", `Prize pool ${money(item.pot_usd)}`));
    meta.append(make("span", "meta-pill green", `Entry ${money(item.entry_fee_usd)}`));
    meta.append(make("span", "meta-pill", `${item.submission_count ?? 0} entries`));
    meta.append(make("span", "meta-pill", `Due ${fmtTime(item.deadline)}`));
    card.append(meta);

    if (item.requirements_data_received) {
      card.append(make("div", "human-gate", "Requirements response received; review the source brief and approval gates before acting."));
    } else {
      card.append(make("div", "source-warning", "DETAILS INCOMPLETE · no usable requirements response; review the original public brief before relying on this."));
    }

    const score = make("div", "score-line");
    const bar = make("div", "score-bar");
    const fill = make("span");
    fill.style.width = `${Math.max(0, Math.min(100, Number(item.score) || 0))}%`;
    bar.append(fill);
    score.append(bar, make("span", "score-number", `${item.score}/100`));
    card.append(score);

    for (const gate of (item.human_gates || [])) card.append(make("div", "human-gate", `Approval gate · ${gate}`));
    for (const flag of (item.untrusted_flags || [])) card.append(make("div", "source-warning", `Untrusted text flagged · ${flag}`));
    card.append(make("div", "opp-reason", item.reasons?.[0] || "Eligible for local preparation only; no external action is available."));
    root.append(card);
  }
}

function eventLabel(event) {
  const type = event.type || "event";
  if (type === "tool_call") return ["Public source request", `${event.method} ${event.path}`, "GET · no sign-in"];
  if (type === "tool_result") return ["Source response", `${event.path} · ${event.records ?? "details verified"}`, `${event.duration_ms ?? 0} ms`];
  if (type === "decision") return ["Policy decision", event.title ? `${event.title} · score ${event.score}/100` : `${event.zero_fee_open_candidates ?? 0} candidate(s) advanced`, "local only"];
  if (type === "local_write") return ["Local dossier saved", (event.files || []).join(" · "), "local filesystem"];
  if (type === "source_warning") return ["Source warning", `${event.slug}: ${event.message}`, "no unsafe action"];
  if (type === "step") return ["Agent step", event.step, "monitoring"];
  if (type === "run_started") return ["Run started", `Mode: ${event.mode}`, "no credentials"];
  if (type === "run_completed") return ["Run completed", `${event.recommendation_count} recommendation(s)`, event.dossier || "local"];
  if (type === "run_stopped") return ["Kill switch", event.reason, "stopped"];
  if (type === "run_failed") return ["Run failed safely", event.message, "stopped"];
  return [type, "", "local"];
}

function renderTrace(events) {
  const body = $("trace-body");
  body.replaceChildren();
  const rows = (events || []).slice(-12).reverse();
  if (!rows.length) {
    const tr = document.createElement("tr");
    const td = make("td", "trace-empty", "Run the scout to populate the event trail.");
    td.colSpan = 4;
    tr.append(td);
    body.append(tr);
    return;
  }
  for (const event of rows) {
    const tr = document.createElement("tr");
    const [label, detail, scope] = eventLabel(event);
    tr.append(make("td", "", fmtTime(event.at)));
    tr.append(make("td", "", label));
    tr.append(make("td", "", detail));
    tr.append(make("td", "", scope));
    body.append(tr);
  }
}

function render(state) {
  const status = state.status || "idle";
  setText("status-text", status === "running" ? "Running" : status.charAt(0).toUpperCase() + status.slice(1));
  setText("mode-text", state.mode ? (state.mode === "demo" ? "Sample data" : "Live public data") : "Ready");
  $("status-dot").className = `status-dot${status === "completed" ? " green" : ""}`;
  $("run-button").disabled = status === "running";
  $("kill-button").disabled = status !== "running";
  setText("current-step", state.step || "Waiting for a run");
  setText("progress-percent", `${state.progress || 0}%`);
  $("progress-fill").style.width = `${Math.max(0, Math.min(100, state.progress || 0))}%`;
  setText("progress-caption", status === "running" ? "Autonomous run in progress" : status === "completed" ? "Run finished · no external actions" : status === "stopped" ? "Stopped by kill switch" : status === "failed" ? "Failed safely · see trace" : "Waiting for trigger");

  const steps = document.querySelectorAll(".step-chip");
  steps.forEach((el) => el.classList.remove("active", "done"));
  if (status === "completed") steps.forEach((el) => el.classList.add("done"));
  else if (status === "running") {
    const step = (state.step || "").toLowerCase();
    const active = step.includes("reading") ? 0 : step.includes("verifying") ? 1 : step.includes("saving") ? 3 : 2;
    steps.forEach((el, index) => { if (index < active) el.classList.add("done"); if (index === active) el.classList.add("active"); });
  }

  const result = state.result;
  if (result) {
    const recommendations = result.recommendations || [];
    const warningCount = (state.events || []).filter((event) => event.type === "source_warning").length;
    const evaluatedCount = result.evaluated_count ?? result.eligible_count ?? recommendations.length;
    const incompleteCount = result.requirements_data_missing_count ?? recommendations.filter((item) => !item.requirements_data_received).length;
    const detailsAlert = $("details-alert");
    setText("metric-listings", result.board_count ?? "—");
    setText("metric-candidates", result.eligible_count ?? "—");
    setText("metric-evaluated", evaluatedCount);
    setText("metric-packets", recommendations.length);
    setText("opportunity-count", recommendations.length);
    if (warningCount > 0 || incompleteCount > 0) {
      detailsAlert.hidden = false;
      detailsAlert.textContent = `Details incomplete: ${warningCount} source warning(s); ${incompleteCount} of ${evaluatedCount} evaluated candidate(s) lacked usable requirements data. Check the trace and review each public brief before relying on the shortlist.`;
    } else {
      detailsAlert.hidden = true;
      detailsAlert.textContent = "";
    }
    renderCards(recommendations);
    $("open-dossier").disabled = false;
    setText("decision-copy", recommendations.length
      ? `${evaluatedCount} shortlisted candidates were evaluated; requirements data was available for ${result.requirements_data_received_count ?? recommendations.filter((item) => item.requirements_data_received).length}. Missing or failed source responses are flagged above. Scores are triage heuristics only; every public, credential, or money step remains blocked pending human review.`
      : "No listing passed all checks. The agent stopped without submitting anything.");
  }
  renderTrace(state.events || []);
}

async function refresh() {
  try {
    const response = await fetch("/api/state", {cache:"no-store"});
    render(await response.json());
  } catch (_err) {
    setText("status-text", "Local server unavailable");
  }
}

$("run-button").addEventListener("click", async () => {
  const mode = $("demo-mode").checked ? "demo" : "live";
  $("run-button").disabled = true;
  try {
    const response = await fetch("/api/run", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({mode})});
    const data = await response.json();
    if (!response.ok) alert(data.error || "Could not start the run.");
  } catch (_err) { alert("The local BountyPilot server is not responding."); }
  refresh();
});

$("kill-button").addEventListener("click", async () => {
  $("kill-button").disabled = true;
  await fetch("/api/kill", {method:"POST"});
  refresh();
});

$("safety-test").addEventListener("click", async () => {
  const box = $("safety-result");
  box.hidden = false;
  box.textContent = "Checking local hostile-input fixture…";
  try {
    const response = await fetch("/api/safety-test", {method:"POST"});
    const result = await response.json();
    const passed = result.passed;
    box.className = `safety-result${passed ? "" : " fail"}`;
    box.textContent = `${passed ? "PASS" : "CHECK FAILED"} · ${Object.entries(result.checks || {}).filter(([, ok]) => ok).length}/${Object.keys(result.checks || {}).length} checks · ${result.note}`;
  } catch (_err) {
    box.className = "safety-result fail";
    box.textContent = "Could not reach the local safety-test endpoint.";
  }
});

$("open-dossier").addEventListener("click", () => window.open("/api/dossier", "_blank", "noopener,noreferrer"));
setInterval(refresh, 900);
refresh();
