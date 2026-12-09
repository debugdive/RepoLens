import asyncio
import json
import os
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from agent import (
    analyze_with_agent,
    audit_github_repo,
    audit_local_folder,
    format_audit_markdown,
    investigate_local_error,
)
from github_oauth import (
    get_authenticated_user,
    list_user_repos,
    poll_device_token,
    request_device_code,
)
from llm import MODEL as DEFAULT_MODEL, check_ollama_status


MAX_REQUEST_BYTES = 1_048_576

HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>RepoLens — Read-Only AI Code &amp; Security Advisor</title>
  <style>
    :root {
      --bg: #0b1020;
      --panel: #131a2e;
      --panel-2: #19223c;
      --border: #283558;
      --text: #e6ecff;
      --muted: #9aa7cc;
      --accent: #5b8cff;
      --accent-hover: #4778f5;
      --ok: #2ecc71;
      --warn: #f39c12;
      --err: #ff5c6c;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }
    .layout {
      display: grid;
      grid-template-columns: 310px 1fr;
      min-height: 100vh;
    }
    aside {
      background: var(--panel);
      border-right: 1px solid var(--border);
      padding: 20px;
      display: flex;
      flex-direction: column;
      gap: 18px;
    }
    main {
      padding: 26px 32px;
      max-width: 1120px;
      width: 100%;
    }
    h1 { margin: 0 0 4px; font-size: 1.7rem; }
    h2 { margin: 0 0 12px; font-size: 1.15rem; }
    h3 { margin: 0 0 10px; font-size: 1rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }
    p.subtitle { margin: 0 0 18px; color: var(--muted); font-size: 0.95rem; }
    .card {
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 16px;
      margin-bottom: 16px;
    }
    label { display: block; font-size: 0.85rem; color: var(--muted); margin-bottom: 6px; }
    input, textarea, select {
      width: 100%;
      background: var(--panel-2);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 9px 11px;
      font-size: 0.92rem;
      margin-bottom: 12px;
      font-family: inherit;
    }
    textarea { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; resize: vertical; }
    button {
      background: var(--accent);
      color: #fff;
      border: 0;
      border-radius: 8px;
      padding: 10px 15px;
      font-size: 0.92rem;
      font-weight: 600;
      cursor: pointer;
    }
    button:hover { background: var(--accent-hover); }
    button.secondary { background: var(--panel-2); border: 1px solid var(--border); }
    button.secondary:hover { background: #222e4f; }
    button:disabled { opacity: 0.6; cursor: wait; }
    .tabs { display: flex; gap: 10px; margin-bottom: 18px; flex-wrap: wrap; }
    .tab-btn {
      background: var(--panel);
      border: 1px solid var(--border);
      color: var(--muted);
      padding: 9px 16px;
      border-radius: 9px;
      cursor: pointer;
      font-weight: 600;
    }
    .tab-btn.active { background: var(--accent); border-color: var(--accent); color: #fff; }
    .tab-pane { display: none; }
    .tab-pane.active { display: block; }
    .badge {
      display: inline-block;
      padding: 3px 9px;
      border-radius: 999px;
      font-size: 0.78rem;
      font-weight: 600;
    }
    .badge.ok { background: rgba(46, 204, 113, 0.16); color: var(--ok); }
    .badge.warn { background: rgba(243, 156, 18, 0.16); color: var(--warn); }
    .badge.High { background: rgba(255, 92, 108, 0.18); color: var(--err); }
    .badge.Medium { background: rgba(243, 156, 18, 0.18); color: var(--warn); }
    .badge.Low { background: rgba(91, 140, 255, 0.18); color: #92b4ff; }
    .metrics {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(130px, 1fr));
      gap: 10px;
      margin-bottom: 14px;
    }
    .metric {
      background: var(--panel-2);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 12px;
    }
    .metric .num { font-size: 1.45rem; font-weight: 700; }
    .metric .lbl { font-size: 0.8rem; color: var(--muted); }
    pre {
      background: #090d19;
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 12px;
      overflow-x: auto;
      font-size: 0.84rem;
      white-space: pre-wrap;
    }
    .finding {
      background: var(--panel-2);
      border: 1px solid var(--border);
      border-radius: 9px;
      padding: 12px;
      margin-bottom: 10px;
    }
    .finding-head { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin-bottom: 6px; }
    .row { display: flex; gap: 10px; flex-wrap: wrap; }
    .row > * { flex: 1; min-width: 180px; }
    .muted { color: var(--muted); font-size: 0.86rem; }
    @media (max-width: 860px) {
      .layout { grid-template-columns: 1fr; }
      aside { border-right: 0; border-bottom: 1px solid var(--border); }
    }
  </style>
</head>
<body>
<div class="layout">
  <aside>
    <div>
      <h3>Local AI (Ollama)</h3>
      <div id="ollama-badge" class="badge warn">Checking Ollama...</div>
      <label for="model-select" style="margin-top:10px;">Ollama Model</label>
      <select id="model-select"></select>
      <label for="custom-model">Or custom model tag</label>
      <input id="custom-model" placeholder="e.g. qwen2.5-coder:3b" />
      <button class="secondary" style="width:100%;" onclick="refreshStatus()">Refresh Status</button>
    </div>

    <hr style="border-color:var(--border);width:100%;" />

    <div>
      <h3>GitHub OAuth</h3>
      <div id="gh-status" class="muted" style="margin-bottom:10px;">Not connected (public repos only)</div>
      <div id="gh-connect-box">
        <label for="oauth-client-id">OAuth App Client ID</label>
        <input id="oauth-client-id" placeholder="Ov23li..." />
        <button style="width:100%;margin-bottom:8px;" onclick="startOAuth()">Connect GitHub OAuth</button>
        <div id="oauth-flow-box" style="display:none;margin:10px 0;" class="card">
          <div id="oauth-code-info" class="muted"></div>
          <button style="width:100%;margin-top:8px;" onclick="pollOAuth()">Verify OAuth Login</button>
        </div>
        <label for="pat-input" style="margin-top:8px;">Or Read-Only PAT</label>
        <input id="pat-input" type="password" placeholder="ghp_... / github_pat_..." />
        <button class="secondary" style="width:100%;" onclick="usePat()">Use Token</button>
      </div>
      <div id="gh-connected-box" style="display:none;">
        <button class="secondary" style="width:100%;margin-bottom:8px;" onclick="loadRepos()">Refresh My Repos</button>
        <button class="secondary" style="width:100%;" onclick="disconnectGitHub()">Disconnect</button>
      </div>
    </div>
  </aside>

  <main>
    <h1>🔎 RepoLens</h1>
    <p class="subtitle">Read-only Local Error Advisor, Code &amp; Security Auditor, and GitHub Investigator (Local Ollama only — never modifies your files).</p>

    <div class="tabs">
      <button class="tab-btn active" onclick="switchTab('local', this)">💻 Local Error Helper</button>
      <button class="tab-btn" onclick="switchTab('audit', this)">🛡️ Code &amp; Security Audit</button>
      <button class="tab-btn" onclick="switchTab('activity', this)">📊 GitHub Activity (MCP)</button>
    </div>

    <!-- TAB 1: LOCAL ERROR HELPER -->
    <section id="tab-local" class="tab-pane active">
      <div class="card">
        <h2>Ask About an Error in Your Project Folder</h2>
        <label for="local-folder">Local Project Folder Path</label>
        <input id="local-folder" />
        <label for="error-text">Paste Error Message or Traceback</label>
        <textarea id="error-text" rows="5" placeholder="e.g. KeyError: 'user' in server.py line 97"></textarea>
        <label for="error-question">Question (optional)</label>
        <input id="error-question" placeholder="How can I solve this safely?" />
        <button id="btn-local" onclick="runLocalError()">🔍 Suggest Checks (Read-Only)</button>
      </div>
      <div id="local-output"></div>
    </section>

    <!-- TAB 2: CODE & SECURITY AUDIT -->
    <section id="tab-audit" class="tab-pane">
      <div class="card">
        <h2>Full Codebase Scan (Errors · Missing Values · Ambiguity · Security)</h2>
        <div class="row">
          <div>
            <label for="audit-source">Source</label>
            <select id="audit-source" onchange="toggleAuditSource()">
              <option value="local">Local Folder</option>
              <option value="github">GitHub Repository (OAuth / Public)</option>
            </select>
          </div>
          <div id="audit-local-wrap">
            <label for="audit-folder">Local Folder Path</label>
            <input id="audit-folder" />
          </div>
          <div id="audit-gh-wrap" style="display:none;">
            <label for="audit-repo">GitHub Repository (owner/repo)</label>
            <input id="audit-repo" placeholder="microsoft/vscode" />
            <select id="audit-repo-picker" style="display:none;" onchange="pickRepo('audit-repo-picker','audit-repo')"></select>
          </div>
        </div>
        <label for="audit-focus">Focus Area (optional)</label>
        <input id="audit-focus" placeholder="Prioritize security and missing environment variable checks" />
        <button id="btn-audit" onclick="runAudit()">🛡️ Run Full Read-Only Audit</button>
      </div>
      <div id="audit-output"></div>
    </section>

    <!-- TAB 3: GITHUB ACTIVITY (MCP) -->
    <section id="tab-activity" class="tab-pane">
      <div class="card">
        <h2>GitHub Activity &amp; Maintenance Investigation (MCP)</h2>
        <select id="mcp-repo-picker" style="display:none;" onchange="pickRepo('mcp-repo-picker','mcp-repo')"></select>
        <label for="mcp-repo">GitHub Repository (owner/repo)</label>
        <input id="mcp-repo" placeholder="microsoft/vscode" />
        <label for="mcp-example">Example Questions</label>
        <div class="row" style="align-items:flex-start;">
          <select id="mcp-example">
            <option>Which areas of this repository should be investigated first?</option>
            <option>How many stale issues are currently present?</option>
            <option>How active is recent development?</option>
            <option>Is contributor activity concentrated?</option>
            <option>What potential engineering concerns should be investigated?</option>
          </select>
          <button class="secondary" style="flex:0 0 auto;" onclick="useExample()">Use Example</button>
        </div>
        <label for="mcp-question">Investigation Question</label>
        <textarea id="mcp-question" rows="3">Which areas of this repository should be investigated first?</textarea>
        <button id="btn-mcp" onclick="runActivity()">🔍 Investigate Activity</button>
      </div>
      <div id="activity-output"></div>
    </section>
  </main>
</div>

<script>
let state = {
  githubToken: "",
  deviceCode: "",
  clientId: "",
  lastAudit: null,
  lastAuditMarkdown: ""
};

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function getActiveModel() {
  const custom = document.getElementById("custom-model").value.trim();
  const selected = document.getElementById("model-select").value;
  return custom || selected || "qwen3:1.7b";
}

function switchTab(name, btn) {
  document.querySelectorAll(".tab-pane").forEach(el => el.classList.remove("active"));
  document.querySelectorAll(".tab-btn").forEach(el => el.classList.remove("active"));
  document.getElementById("tab-" + name).classList.add("active");
  btn.classList.add("active");
}

function toggleAuditSource() {
  const src = document.getElementById("audit-source").value;
  document.getElementById("audit-local-wrap").style.display = src === "local" ? "block" : "none";
  document.getElementById("audit-gh-wrap").style.display = src === "github" ? "block" : "none";
}

function useExample() {
  document.getElementById("mcp-question").value = document.getElementById("mcp-example").value;
}

function pickRepo(pickerId, inputId) {
  const val = document.getElementById(pickerId).value;
  if (val) document.getElementById(inputId).value = val;
}

async function apiPost(url, payload) {
  const resp = await fetch(url, {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(payload)
  });
  const data = await resp.json();
  if (!resp.ok) throw new Error(data.error || "Request failed");
  return data;
}

async function refreshStatus() {
  try {
    const resp = await fetch("/api/status");
    const data = await resp.json();
    const badge = document.getElementById("ollama-badge");
    if (data.ollama.running) {
      badge.className = "badge ok";
      badge.textContent = "Ollama running locally";
    } else {
      badge.className = "badge warn";
      badge.textContent = "Ollama offline (fallback checks active)";
    }
    const sel = document.getElementById("model-select");
    const models = data.ollama.models.length ? data.ollama.models : [data.default_model];
    if (!models.includes(data.default_model)) models.unshift(data.default_model);
    sel.innerHTML = models.map(m => `<option value="${esc(m)}">${esc(m)}</option>`).join("");

    if (!document.getElementById("local-folder").value) {
      document.getElementById("local-folder").value = data.default_folder;
    }
    if (!document.getElementById("audit-folder").value) {
      document.getElementById("audit-folder").value = data.default_folder;
    }
    if (data.oauth_client_id && !document.getElementById("oauth-client-id").value) {
      document.getElementById("oauth-client-id").value = data.oauth_client_id;
    }
  } catch (err) {
    console.error(err);
  }
}

async function startOAuth() {
  const cid = document.getElementById("oauth-client-id").value.trim();
  if (!cid) return alert("Enter your GitHub OAuth App Client ID first.");
  try {
    const flow = await apiPost("/api/oauth/start", {client_id: cid});
    state.deviceCode = flow.device_code;
    state.clientId = cid;
    document.getElementById("oauth-flow-box").style.display = "block";
    document.getElementById("oauth-code-info").innerHTML =
      `1. Open <a href="${esc(flow.verification_uri)}" target="_blank" style="color:#92b4ff;">${esc(flow.verification_uri)}</a><br>2. Enter code: <strong>${esc(flow.user_code)}</strong>`;
  } catch (err) {
    alert(err.message);
  }
}

async function pollOAuth() {
  try {
    const res = await apiPost("/api/oauth/poll", {client_id: state.clientId, device_code: state.deviceCode});
    if (res.status === "authorized") {
      state.githubToken = res.access_token;
      document.getElementById("oauth-flow-box").style.display = "none";
      await onGitHubConnected();
    } else {
      alert(res.message || "Waiting for GitHub authorization.");
    }
  } catch (err) {
    alert(err.message);
  }
}

async function usePat() {
  const pat = document.getElementById("pat-input").value.trim();
  if (!pat) return alert("Paste a token first.");
  state.githubToken = pat;
  await onGitHubConnected();
}

async function onGitHubConnected() {
  document.getElementById("gh-connect-box").style.display = "none";
  document.getElementById("gh-connected-box").style.display = "block";
  document.getElementById("gh-status").textContent = "GitHub connected";
  await loadRepos();
}

async function loadRepos() {
  try {
    const data = await apiPost("/api/oauth/user", {token: state.githubToken});
    if (data.user && data.user.login) {
      document.getElementById("gh-status").innerHTML = `<span class="badge ok">Connected: @${esc(data.user.login)}</span>`;
    }
    const repos = data.repos || [];
    const options = `<option value="">Pick a connected repository...</option>` +
      repos.map(r => `<option value="${esc(r.full_name)}">${esc(r.full_name)}${r.private ? " (private)" : ""}</option>`).join("");
    ["audit-repo-picker", "mcp-repo-picker"].forEach(id => {
      const el = document.getElementById(id);
      el.innerHTML = options;
      el.style.display = repos.length ? "block" : "none";
    });
  } catch (err) {
    document.getElementById("gh-status").textContent = "Token active (profile unavailable: " + err.message + ")";
  }
}

function disconnectGitHub() {
  state.githubToken = "";
  document.getElementById("gh-connect-box").style.display = "block";
  document.getElementById("gh-connected-box").style.display = "none";
  document.getElementById("gh-status").textContent = "Not connected (public repos only)";
  ["audit-repo-picker", "mcp-repo-picker"].forEach(id => document.getElementById(id).style.display = "none");
}

async function runLocalError() {
  const btn = document.getElementById("btn-local");
  const out = document.getElementById("local-output");
  btn.disabled = true;
  out.innerHTML = `<div class="card">Inspecting local project files (read-only)...</div>`;
  try {
    const res = await apiPost("/api/local-error", {
      folder_path: document.getElementById("local-folder").value.trim(),
      error_text: document.getElementById("error-text").value,
      question: document.getElementById("error-question").value,
      model: getActiveModel()
    });
    let html = `<div class="card"><h2>Suggested Checks</h2><pre>${esc(res.advice)}</pre></div>`;
    if (res.snippets && res.snippets.length) {
      html += `<div class="card"><h2>Relevant Code Snippets</h2>` +
        res.snippets.map(s => `<p><strong>${esc(s.file)}${s.line ? ":" + esc(s.line) : ""}</strong></p><pre>${esc(s.code)}</pre>`).join("") +
        `</div>`;
    }
    if (res.static_findings && res.static_findings.length) {
      html += `<div class="card"><h2>Related Static Checks</h2>` +
        res.static_findings.map(renderFinding).join("") + `</div>`;
    }
    out.innerHTML = html;
  } catch (err) {
    out.innerHTML = `<div class="card"><span class="badge High">Error</span> ${esc(err.message)}</div>`;
  } finally {
    btn.disabled = false;
  }
}

function renderFinding(f) {
  return `<div class="finding">
    <div class="finding-head">
      <span class="badge ${esc(f.severity)}">${esc(f.severity)}</span>
      <span class="badge Low">${esc(f.category)}</span>
      <strong>${esc(f.file)}:${esc(f.line)}</strong>
      <span>${esc(f.title)}</span>
    </div>
    <div class="muted">${esc(f.detail)}</div>
    <div style="margin-top:6px;"><strong>Check:</strong> ${esc(f.suggested_check)}</div>
  </div>`;
}

function renderFilteredFindings() {
  if (!state.lastAudit) return;
  const cat = document.getElementById("filter-cat").value;
  const sev = document.getElementById("filter-sev").value;
  const items = state.lastAudit.scan.findings.filter(f =>
    (cat === "ALL" || f.category === cat) && (sev === "ALL" || f.severity === sev)
  );
  document.getElementById("findings-list").innerHTML = items.length
    ? items.map(renderFinding).join("")
    : `<div class="muted">No findings match the current filter.</div>`;
}

function downloadMarkdown() {
  if (!state.lastAuditMarkdown) return;
  const blob = new Blob([state.lastAuditMarkdown], {type: "text/markdown"});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "repolens_audit_checklist.md";
  a.click();
}

async function runAudit() {
  const btn = document.getElementById("btn-audit");
  const out = document.getElementById("audit-output");
  btn.disabled = true;
  out.innerHTML = `<div class="card">Running read-only code &amp; security audit...</div>`;
  try {
    const res = await apiPost("/api/audit", {
      source: document.getElementById("audit-source").value,
      folder_path: document.getElementById("audit-folder").value.trim(),
      repo_slug: document.getElementById("audit-repo").value.trim(),
      focus_question: document.getElementById("audit-focus").value,
      token: state.githubToken,
      model: getActiveModel()
    });
    state.lastAudit = res.audit;
    state.lastAuditMarkdown = res.markdown;
    const scan = res.audit.scan;
    const cat = scan.summary.by_category;

    out.innerHTML = `
      <div class="metrics">
        <div class="metric"><div class="num">${esc(scan.files_scanned)}</div><div class="lbl">Files Scanned</div></div>
        <div class="metric"><div class="num">${esc(cat.Error || 0)}</div><div class="lbl">Errors</div></div>
        <div class="metric"><div class="num">${esc(cat["Missing Value"] || 0)}</div><div class="lbl">Missing Values</div></div>
        <div class="metric"><div class="num">${esc(cat.Ambiguity || 0)}</div><div class="lbl">Ambiguity</div></div>
        <div class="metric"><div class="num">${esc(cat.Security || 0)}</div><div class="lbl">Security</div></div>
      </div>
      <div class="card">
        <div class="row" style="align-items:center;">
          <h2 style="margin:0;">Local AI Priority Summary</h2>
          <button class="secondary" style="flex:0 0 auto;" onclick="downloadMarkdown()">⬇️ Download Markdown Checklist</button>
        </div>
        <pre style="margin-top:12px;">${esc(res.audit.ai_summary)}</pre>
      </div>
      <div class="card">
        <h2>Suggested Checks (${esc(scan.findings.length)})</h2>
        <div class="row">
          <select id="filter-cat" onchange="renderFilteredFindings()">
            <option value="ALL">All Categories</option>
            <option value="Error">Error</option>
            <option value="Missing Value">Missing Value</option>
            <option value="Ambiguity">Ambiguity</option>
            <option value="Security">Security</option>
          </select>
          <select id="filter-sev" onchange="renderFilteredFindings()">
            <option value="ALL">All Severities</option>
            <option value="High">High</option>
            <option value="Medium">Medium</option>
            <option value="Low">Low</option>
          </select>
        </div>
        <div id="findings-list"></div>
      </div>`;
    renderFilteredFindings();
  } catch (err) {
    out.innerHTML = `<div class="card"><span class="badge High">Error</span> ${esc(err.message)}</div>`;
  } finally {
    btn.disabled = false;
  }
}

async function runActivity() {
  const btn = document.getElementById("btn-mcp");
  const out = document.getElementById("activity-output");
  btn.disabled = true;
  out.innerHTML = `<div class="card">Investigating GitHub repository activity...</div>`;
  try {
    const res = await apiPost("/api/activity", {
      repo_slug: document.getElementById("mcp-repo").value.trim(),
      question: document.getElementById("mcp-question").value.trim(),
      token: state.githubToken,
      model: getActiveModel()
    });
    const a = res.analysis;
    const m = a.metrics || {};
    const s = a.signals || {};
    out.innerHTML = `
      <div class="card">
        <h2>${esc(a.repository)} (${esc(a.language)})</h2>
        <div class="muted">Selected tools: ${esc((res.selected_tools || []).join(", "))} · Stars: ${esc(a.stars)} · Forks: ${esc(a.forks)}</div>
      </div>
      <div class="metrics">
        <div class="metric"><div class="num">${esc(m.open_issues_retrieved ?? 0)}</div><div class="lbl">Issues Retrieved</div></div>
        <div class="metric"><div class="num">${esc(m.open_pull_requests_retrieved ?? 0)}</div><div class="lbl">PRs Retrieved</div></div>
        <div class="metric"><div class="num">${esc(m.recent_commits_retrieved ?? 0)}</div><div class="lbl">Recent Commits</div></div>
        <div class="metric"><div class="num">${esc(m.stale_issues ?? 0)}</div><div class="lbl">Stale Issues</div></div>
      </div>
      <div class="card">
        <h2>Engineering Signals</h2>
        <div class="muted">
          Development Activity: <strong>${esc(s.development_activity)}</strong> ·
          Issue Backlog: <strong>${esc(s.issue_backlog)}</strong> ·
          PR Activity: <strong>${esc(s.pull_request_activity)}</strong> ·
          Contributor Concentration: <strong>${esc(s.contributor_concentration)}</strong> ·
          Stale Issue Level: <strong>${esc(s.stale_issue_level)}</strong>
        </div>
      </div>
      <div class="card">
        <h2>RepoLens Investigation</h2>
        <pre>${esc(res.answer)}</pre>
      </div>`;
  } catch (err) {
    out.innerHTML = `<div class="card"><span class="badge High">Error</span> ${esc(err.message)}</div>`;
  } finally {
    btn.disabled = false;
  }
}

refreshStatus();
</script>
</body>
</html>
"""


def _parse_repo_slug(slug: str) -> tuple[str, str]:
    parts = [p for p in slug.strip("/ ").split("/") if p]
    if len(parts) != 2:
        raise ValueError("Repository must use owner/repository format.")
    return parts[0], parts[1]


class RepoLensHandler(BaseHTTPRequestHandler):
    """HTTP request handler serving the RepoLens Web UI and JSON API."""

    def log_message(self, format: str, *args) -> None:
        return

    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0 or length > MAX_REQUEST_BYTES:
            raise ValueError("Invalid or oversized request body.")
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:
        if self.path == "/" or self.path.startswith("/?"):
            body = HTML_PAGE.encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if self.path == "/api/status":
            self._send_json(
                HTTPStatus.OK,
                {
                    "ollama": check_ollama_status(),
                    "default_model": DEFAULT_MODEL,
                    "default_folder": os.getenv("REPOLENS_DEFAULT_FOLDER", os.getcwd()),
                    "oauth_client_id": os.getenv("GITHUB_OAUTH_CLIENT_ID", ""),
                },
            )
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

    def do_POST(self) -> None:
        try:
            payload = self._read_json()

            if self.path == "/api/oauth/start":
                flow = request_device_code(payload.get("client_id", ""))
                self._send_json(HTTPStatus.OK, flow)
                return

            if self.path == "/api/oauth/poll":
                res = poll_device_token(
                    payload.get("client_id", ""),
                    payload.get("device_code", ""),
                )
                self._send_json(HTTPStatus.OK, res)
                return

            if self.path == "/api/oauth/user":
                token = payload.get("token", "")
                user = get_authenticated_user(token)
                repos = list_user_repos(token)
                self._send_json(HTTPStatus.OK, {"user": user, "repos": repos})
                return

            if self.path == "/api/local-error":
                res = investigate_local_error(
                    folder_path=payload.get("folder_path", ""),
                    error_text=payload.get("error_text", ""),
                    question=payload.get("question", ""),
                    model=payload.get("model"),
                )
                self._send_json(HTTPStatus.OK, res)
                return

            if self.path == "/api/audit":
                source = payload.get("source", "local")
                focus = payload.get("focus_question", "")
                model = payload.get("model")
                if source == "github":
                    owner, repo = _parse_repo_slug(payload.get("repo_slug", ""))
                    audit = audit_github_repo(
                        owner=owner,
                        repo=repo,
                        token=payload.get("token", ""),
                        focus_question=focus,
                        model=model,
                    )
                else:
                    audit = audit_local_folder(
                        folder_path=payload.get("folder_path", ""),
                        focus_question=focus,
                        model=model,
                    )
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "audit": audit,
                        "markdown": format_audit_markdown(audit),
                    },
                )
                return

            if self.path == "/api/activity":
                owner, repo = _parse_repo_slug(payload.get("repo_slug", ""))
                question = payload.get("question", "").strip() or (
                    "Identify potential engineering concerns in this repository."
                )
                res = asyncio.run(
                    analyze_with_agent(
                        owner=owner,
                        repo=repo,
                        question=question,
                        token=payload.get("token", ""),
                        model=payload.get("model"),
                    )
                )
                self._send_json(HTTPStatus.OK, res)
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

        except Exception as err:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(err)})


def run_server() -> None:
    host = os.getenv("REPOLENS_HOST", "127.0.0.1")
    port = int(os.getenv("REPOLENS_PORT", "8080"))
    server = ThreadingHTTPServer((host, port), RepoLensHandler)
    print(f"RepoLens Web UI running at http://{host}:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    run_server()
