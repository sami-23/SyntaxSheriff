"""SyntaxSheriff - Retro BBS-style code lint web app."""
import os
import re
import uuid
import html
from collections import OrderedDict
from datetime import datetime
from flask import Flask, request, jsonify, render_template_string, Response
from pygments import highlight
from pygments.lexers import get_lexer_by_name, guess_lexer
from pygments.formatters import HtmlFormatter
from rules import RuleEngine, AnalysisReport, Finding

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__,
            template_folder=os.path.join(BASE_DIR, 'templates'),
            static_folder=os.path.join(BASE_DIR, 'static'))

engine = RuleEngine()
REPORTS = OrderedDict()  # LRU
MAX_REPORTS = 50

SAMPLE_SNIPPETS = {
    "spaghetti_login": {
        "language": "python",
        "filename": "login.py",
        "code": """def login(u, p):
    import hashlib, os, sys
    try:
        db = open('users.txt')
        for l in db:
            if l.split(':')[0]==u and l.split(':')[1].strip()==p:
                return True
    except:
        pass
    return False
x = login(input(), input())
if x == True:
    print("ok")
"""
    },
    "eval_bandit": {
        "language": "python",
        "filename": "calculator.py",
        "code": """def calculate(expression):
    result = eval(expression)
    return result

user_input = input("Enter formula: ")
print(calculate(user_input))
"""
    },
    "global_soup": {
        "language": "python",
        "filename": "config_manager.py",
        "code": """global counter
global user_data
counter = 0

def update():
    global counter
    global user_data
    counter += 1
    user_data = []
    return counter
"""
    },
    "type_chaos": {
        "language": "python",
        "filename": "processor.py",
        "code": """def process(data):
    if type(data) == list:
        return data[0]
    elif type(data) == dict:
        return data.keys()
    elif type(data) == str:
        return data.upper()
"""
    },
    "mutable_default": {
        "language": "python",
        "filename": "registry.py",
        "code": """def register_user(name, roles=[]):
    roles.append('viewer')
    return roles

def get_config(key, cache={}):
    if key not in cache:
        cache[key] = key
    return cache[key]
"""
    },
    "import_chaos": {
        "language": "python",
        "filename": "main.py",
        "code": """from os import *
from sys import *
from math import *
import json, csv, re, time, random, hashlib, base64
password = "hunter2"
API_KEY = "sk-1234567890abcdef"
"""
    },
    "js_horror": {
        "language": "javascript",
        "filename": "app.js",
        "code": """var x = 10;
function badStuff() {
    if (x == "10") {
        eval("console.log('yay')");
    }
    var password = "admin123";
    document.write("hello");
}
"""
    },
    "clean_code": {
        "language": "python",
        "filename": "hello.py",
        "code": """def greet(name: str) -> str:
    \"\"\"Return a friendly greeting.\"\"\"
    return f"Hello, {name}!"


if __name__ == "__main__":
    print(greet("World"))
"""
    },
}

WANTED_ASCII = r"""
 __        __    _    _   _ _____ _____ ____  
 \ \      / /_ _| \  | | |_   _| ____|  _ \ 
  \ \ /\ / / _` |  \ | |   | | |  _| | | | |
   \ V  V / (_| | |\ \| |   | | | |___| |_| |
    \_/\_/ \__,_|_| \__|   |_| |_____|____/ 
"""

BIG_LETTERS = {
    'A': [" █████ ", "██   ██", "███████", "██   ██", "██   ██"],
    'B': ["██████ ", "██   ██", "██████ ", "██   ██", "██████ "],
    'C': [" ██████", "██     ", "██     ", "██     ", " ██████"],
    'D': ["██████ ", "██   ██", "██   ██", "██   ██", "██████ "],
    'F': ["███████", "██     ", "█████  ", "██     ", "██     "],
}


def evict_lru():
    while len(REPORTS) > MAX_REPORTS:
        REPORTS.popitem(last=False)


def compute_grade(summary, line_count):
    score = summary["CRITICAL"] * 10 + summary["HIGH"] * 5 + summary["MEDIUM"] * 2 + summary["LOW"] * 1
    ratio = score / max(line_count, 1)
    if ratio == 0:
        return "A"
    if ratio < 0.15:
        return "B"
    if ratio < 0.4:
        return "C"
    if ratio < 0.8:
        return "D"
    return "F"


def render_big_letter(letter):
    lines = BIG_LETTERS.get(letter, BIG_LETTERS['F'])
    return "\n".join(lines)


def highlight_code(code, language):
    try:
        lexer = get_lexer_by_name(language)
    except Exception:
        try:
            lexer = guess_lexer(code)
        except Exception:
            lexer = get_lexer_by_name("text")
    fmt = HtmlFormatter(nowrap=True, noclasses=True, style="monokai")
    return highlight(code, lexer, fmt)


SNARK = [
    "This code has been apprehended by the Syntax Sheriff!",
    "Turn yourself in — the compiler has your description.",
    "Book 'em, Danno.",
    "Another suspect in custody.",
]


def build_poster_html(report: AnalysisReport):
    parts = []
    parts.append(f'<pre class="wanted-ascii">{html.escape(WANTED_ASCII)}</pre>')
    parts.append(f'<div class="poster-meta">')
    parts.append(f'  <span class="badge-id">REPORT #{report.report_id[:8].upper()}</span>')
    parts.append(f'  <span class="badge-time">{html.escape(report.timestamp)}</span>')
    parts.append(f'  <span class="badge-file">{html.escape(report.filename or "unknown")}</span>')
    parts.append(f'  <span class="badge-lang">LANG: {html.escape(report.language.upper())}</span>')
    parts.append(f'</div>')

    s = report.severity_summary
    rap = (
        "\n"
        "╔══════════════════ RAP SHEET ══════════════════╗\n"
        f"║  CRITICAL: {s['CRITICAL']:>3}    HIGH: {s['HIGH']:>3}                ║\n"
        f"║  MEDIUM:   {s['MEDIUM']:>3}    LOW:  {s['LOW']:>3}                ║\n"
        f"║  LINES SCANNED: {report.line_count:>4}                          ║\n"
        "╚══════════════════════════════════════════════╝\n"
    )
    parts.append(f'<pre class="rap-sheet">{html.escape(rap)}</pre>')

    parts.append('<div class="grade-box">')
    parts.append(f'<div class="grade-label">OVERALL GRADE</div>')
    parts.append(f'<pre class="big-letter grade-{report.overall_grade}">{html.escape(render_big_letter(report.overall_grade))}</pre>')
    parts.append('</div>')

    if not report.findings:
        parts.append('<div class="no-crimes">')
        parts.append('<pre>')
        parts.append(html.escape("""
   ★ ★ ★ NO CRIMES DETECTED ★ ★ ★
   The Syntax Sheriff tips his hat.
   This code is clean, partner.
"""))
        parts.append('</pre>')
        parts.append('</div>')
    else:
        parts.append('<div class="findings-list">')
        for i, f in enumerate(report.findings, 1):
            stars = "★" * {"CRITICAL": 5, "HIGH": 4, "MEDIUM": 3, "LOW": 2}.get(f.severity, 1)
            hl = highlight_code(f.offending_code, report.language)
            parts.append(f'<div class="finding severity-{f.severity.lower()}">')
            parts.append(f'<div class="finding-header">')
            parts.append(f'  <span class="wanted-num">═══ WANTED #{i:02d} ═══</span>')
            parts.append(f'  <span class="rule-id">[{html.escape(f.rule_id)}]</span>')
            parts.append(f'  <span class="sev-badge sev-{f.severity.lower()}">{html.escape(f.severity)} {stars}</span>')
            parts.append(f'</div>')
            parts.append(f'<div class="rule-name">◆ {html.escape(f.rule_name)}</div>')
            parts.append(f'<div class="location">LINE {f.line_number}, COL {f.column}</div>')
            parts.append(f'<div class="code-excerpt"><pre>{hl}</pre></div>')
            parts.append(f'<div class="snark">💬 "{html.escape(f.message)}"</div>')
            parts.append(f'<div class="suggestion">→ FIX: {html.escape(f.suggestion)}</div>')
            parts.append(f'</div>')
        parts.append('</div>')

    parts.append('<pre class="poster-footer">═══════════ END OF BULLETIN ═══════════</pre>')
    return "\n".join(parts)


def poster_plaintext(report: AnalysisReport):
    lines = [WANTED_ASCII, "", f"REPORT: {report.report_id}",
             f"FILE: {report.filename}  LANG: {report.language}",
             f"TIME: {report.timestamp}", ""]
    s = report.severity_summary
    lines.append(f"CRITICAL:{s['CRITICAL']} HIGH:{s['HIGH']} MEDIUM:{s['MEDIUM']} LOW:{s['LOW']}")
    lines.append(f"GRADE: {report.overall_grade}")
    lines.append(f"LINES: {report.line_count}")
    lines.append("=" * 50)
    for i, f in enumerate(report.findings, 1):
        lines.append(f"\n[{i}] {f.rule_id} {f.rule_name} ({f.severity})")
        lines.append(f"  Line {f.line_number}: {f.offending_code.strip()}")
        lines.append(f"  {f.message}")
        lines.append(f"  FIX: {f.suggestion}")
    return "\n".join(lines)


@app.route("/")
def index():
    return render_template_string(INDEX_HTML)


@app.route("/api/analyze", methods=["POST"])
def api_analyze():
    data = request.get_json(force=True)
    code = data.get("code", "")
    language = data.get("language", "python").lower()
    filename = data.get("filename", "")
    findings = engine.analyze(code, language)
    summary = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}
    for f in findings:
        summary[f.severity] = summary.get(f.severity, 0) + 1
    line_count = len(code.splitlines())
    grade = compute_grade(summary, line_count)
    report = AnalysisReport(
        report_id=str(uuid.uuid4()),
        language=language,
        filename=filename,
        raw_code=code,
        findings=findings,
        severity_summary=summary,
        overall_grade=grade,
        line_count=line_count,
        timestamp=datetime.utcnow().isoformat(timespec="seconds") + "Z",
        poster_html="",
    )
    report.poster_html = build_poster_html(report)
    REPORTS[report.report_id] = report
    REPORTS.move_to_end(report.report_id)
    evict_lru()
    return jsonify(report_to_dict(report))


def report_to_dict(report, cached=False):
    return {
        "report_id": report.report_id,
        "language": report.language,
        "filename": report.filename,
        "findings": [f.__dict__ for f in report.findings],
        "poster_html": report.poster_html,
        "severity_summary": report.severity_summary,
        "overall_grade": report.overall_grade,
        "line_count": report.line_count,
        "timestamp": report.timestamp,
        "cached": cached,
    }


@app.route("/api/report/<report_id>")
def api_report(report_id):
    rpt = REPORTS.get(report_id)
    if not rpt:
        return jsonify({"error": "not found"}), 404
    if "text/plain" in request.headers.get("Accept", ""):
        return Response(poster_plaintext(rpt), mimetype="text/plain")
    return jsonify(report_to_dict(rpt, cached=True))


@app.route("/api/history")
def api_history():
    items = list(REPORTS.values())[-20:][::-1]
    return jsonify({
        "sessions": [{
            "report_id": r.report_id,
            "language": r.language,
            "filename": r.filename,
            "overall_grade": r.overall_grade,
            "timestamp": r.timestamp,
            "snippet_preview": (r.raw_code.strip().splitlines()[0][:40] if r.raw_code.strip() else "")
        } for r in items]
    })


@app.route("/api/languages")
def api_languages():
    return jsonify({"languages": ["python", "javascript", "java", "c", "generic"]})


@app.route("/api/rules")
def api_rules():
    return jsonify({"rules": engine.catalogue()})


@app.route("/api/history/<report_id>", methods=["DELETE"])
def api_delete(report_id):
    if report_id in REPORTS:
        del REPORTS[report_id]
        return jsonify({"deleted": True, "report_id": report_id})
    return jsonify({"deleted": False}), 404


@app.route("/api/sample/<name>")
def api_sample(name):
    s = SAMPLE_SNIPPETS.get(name)
    if not s:
        return jsonify({"error": "not found"}), 404
    return jsonify(s)


@app.route("/api/samples")
def api_samples():
    return jsonify({"samples": list(SAMPLE_SNIPPETS.keys())})


# Serve CSS inline so no static folder is required
@app.route("/static/sheriff.css")
def sheriff_css():
    return Response(SHERIFF_CSS, mimetype="text/css")


INDEX_HTML = r"""<!DOCTYPE html>
<html lang="en" data-bs-theme="dark">
<head>
<meta charset="UTF-8">
<title>SyntaxSheriff — Fighting Code Crimes Since 1984</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=VT323&family=Share+Tech+Mono&family=Inter:wght@400;600;700&display=swap" rel="stylesheet">
<link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css" rel="stylesheet">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.0/font/bootstrap-icons.css">
<link rel="stylesheet" href="/static/sheriff.css">
</head>
<body>
<div class="crt-overlay"></div>

<header class="sticky-top sheriff-header">
  <div class="container-fluid d-flex align-items-center justify-content-between px-4 py-2">
    <pre class="logo mb-0">[ SYNTAX SHERIFF v1.0 ]</pre>
    <nav class="d-flex gap-3">
      <a href="#analyze-section" class="nav-link-sheriff"><i class="bi bi-search"></i> ANALYZE</a>
      <a href="#history-section" class="nav-link-sheriff"><i class="bi bi-clock-history"></i> HISTORY</a>
      <a href="#rules-section" class="nav-link-sheriff" id="rules-toggle"><i class="bi bi-book"></i> RULES CODEX</a>
    </nav>
    <div class="status-indicator"><span class="blink-dot">●</span> ONLINE</div>
  </div>
</header>

<main class="container-fluid p-4">
  <div class="row g-4">
    <div class="col-lg-8">
      <section id="analyze-section" class="terminal-panel">
        <div class="panel-header">╔═ SUBMIT EVIDENCE ═══════════════════════════╗</div>
        <div class="panel-body">
          <div class="d-flex gap-2 mb-2 flex-wrap">
            <select id="lang-select" class="form-select form-select-sm sheriff-input" style="max-width:180px"></select>
            <input id="filename-input" class="form-control form-control-sm sheriff-input" placeholder="filename.ext" style="max-width:220px">
            <div class="dropdown">
              <button class="btn btn-sheriff btn-sm dropdown-toggle" data-bs-toggle="dropdown">
                <i class="bi bi-file-earmark-code"></i> LOAD SAMPLE
              </button>
              <ul class="dropdown-menu sheriff-dropdown" id="sample-menu"></ul>
            </div>
            <button id="analyze-btn" class="btn btn-sheriff btn-sm ms-auto">
              <i class="bi bi-play-fill"></i> ANALYZE ▶
            </button>
          </div>
          <textarea id="code-input" class="sheriff-textarea" rows="20" spellcheck="false" placeholder="// Paste code here for interrogation..."></textarea>
          <div class="d-flex justify-content-between mt-1">
            <span id="char-counter" class="text-muted small">0/∞ chars</span>
            <span id="scan-status" class="small"></span>
          </div>
        </div>
        <div class="panel-footer">╚══════════════════════════════════════════════╝</div>
      </section>

      <section id="poster-section" class="terminal-panel mt-4" style="display:none">
        <div class="panel-header">╔═ WANTED POSTER ═════════════════════════════╗</div>
        <div class="panel-body">
          <div class="d-flex gap-2 mb-3">
            <button id="copy-btn" class="btn btn-sheriff btn-sm"><i class="bi bi-clipboard"></i> COPY POSTER</button>
            <button id="clear-btn" class="btn btn-sheriff btn-sm"><i class="bi bi-x-circle"></i> CLEAR</button>
          </div>
          <div id="poster-frame"></div>
        </div>
        <div class="panel-footer">╚══════════════════════════════════════════════╝</div>
      </section>
    </div>

    <div class="col-lg-4">
      <section id="history-section" class="terminal-panel">
        <div class="panel-header">╔═ CASE FILES ═══════════════════════════════╗</div>
        <div class="panel-body">
          <ul id="history-list" class="history-list"></ul>
        </div>
        <div class="panel-footer">╚══════════════════════════════════════════════╝</div>
      </section>

      <section id="rules-section" class="terminal-panel mt-4">
        <div class="panel-header">╔═ RULES CODEX ══════════════════════════════╗</div>
        <div class="panel-body rules-collapse" id="rules-body">
          <div id="rules-table"></div>
        </div>
        <div class="panel-footer">╚══════════════════════════════════════════════╝</div>
      </section>
    </div>
  </div>
</main>

<footer class="text-center py-4">
  <pre class="footer-divider">════════════════════════════════════════════════════════════════</pre>
  <div class="tagline">FIGHTING CODE CRIMES SINCE 1984</div>
  <div class="small text-muted">SyntaxSheriff v1.0 — © BBS Justice Dept.</div>
</footer>

<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js"></script>
<script>
const $ = (s) => document.querySelector(s);
const codeInput = $("#code-input");
const langSelect = $("#lang-select");
const fileInput = $("#filename-input");
const analyzeBtn = $("#analyze-btn");
const posterSection = $("#poster-section");
const posterFrame = $("#poster-frame");
const historyList = $("#history-list");
const charCounter = $("#char-counter");
const scanStatus = $("#scan-status");

let currentReportId = null;

async function loadLanguages() {
  const r = await fetch("/api/languages");
  const d = await r.json();
  langSelect.innerHTML = d.languages.map(l => `<option value="${l}">${l.toUpperCase()}</option>`).join("");
}

async function loadSamples() {
  const r = await fetch("/api/samples");
  const d = await r.json();
  $("#sample-menu").innerHTML = d.samples.map(n =>
    `<li><a class="dropdown-item" data-sample="${n}" href="#">${n}</a></li>`).join("");
  document.querySelectorAll("#sample-menu a").forEach(a =>
    a.addEventListener("click", async (e) => {
      e.preventDefault();
      const name = a.dataset.sample;
      const rr = await fetch(`/api/sample/${name}`);
      const s = await rr.json();
      codeInput.value = s.code;
      langSelect.value = s.language;
      fileInput.value = s.filename;
      updateCounter();
    }));
}

async function loadHistory() {
  const r = await fetch("/api/history");
  const d = await r.json();
  renderHistory(d.sessions);
}

function renderHistory(sessions) {
  if (!sessions.length) {
    historyList.innerHTML = '<li class="text-muted">No cases yet, deputy.</li>';
    return;
  }
  historyList.innerHTML = sessions.map(s => `
    <li data-id="${s.report_id}" class="history-item">
      <span class="grade-tag grade-${s.overall_grade}">[${s.overall_grade}]</span>
      <span class="lang-tag">${s.language.toUpperCase()}</span>
      <span class="file-tag">${escapeHtml(s.filename || 'unknown')}</span>
      <div class="prev">${escapeHtml(s.snippet_preview)}</div>
      <div class="time">${s.timestamp}</div>
      <button class="del-btn" data-id="${s.report_id}">[X]</button>
    </li>`).join("");
  historyList.querySelectorAll(".history-item").forEach(li => {
    li.addEventListener("click", async (e) => {
      if (e.target.classList.contains("del-btn")) return;
      const rr = await fetch(`/api/report/${li.dataset.id}`);
      const d = await rr.json();
      showPoster(d);
    });
  });
  historyList.querySelectorAll(".del-btn").forEach(b => {
    b.addEventListener("click", async (e) => {
      e.stopPropagation();
      await fetch(`/api/history/${b.dataset.id}`, { method: "DELETE" });
      b.closest("li").remove();
    });
  });
}

function escapeHtml(s) {
  return String(s || "").replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

function showPoster(report) {
  currentReportId = report.report_id;
  posterFrame.innerHTML = report.poster_html;
  posterSection.style.display = "block";
  posterSection.scrollIntoView({ behavior: "smooth" });
}

analyzeBtn.addEventListener("click", async () => {
  const code = codeInput.value;
  if (!code.trim()) { alert("PARTNER, YOU FORGOT THE CODE."); return; }
  analyzeBtn.disabled = true;
  scanStatus.textContent = "[SCANNING...]";
  scanStatus.classList.add("blink");
  try {
    const r = await fetch("/api/analyze", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({ code, language: langSelect.value, filename: fileInput.value })
    });
    const d = await r.json();
    showPoster(d);
    loadHistory();
  } finally {
    analyzeBtn.disabled = false;
    scanStatus.textContent = "";
    scanStatus.classList.remove("blink");
  }
});

$("#copy-btn").addEventListener("click", async () => {
  if (!currentReportId) return;
  const r = await fetch(`/api/report/${currentReportId}`, { headers: { "Accept": "text/plain" } });
  const t = await r.text();
  await navigator.clipboard.writeText(t);
  $("#copy-btn").innerHTML = '<i class="bi bi-check"></i> COPIED!';
  setTimeout(() => { $("#copy-btn").innerHTML = '<i class="bi bi-clipboard"></i> COPY POSTER'; }, 1500);
});

$("#clear-btn").addEventListener("click", () => {
  posterSection.style.display = "none";
  codeInput.value = "";
  updateCounter();
});

function updateCounter() {
  charCounter.textContent = `${codeInput.value.length}/\u221e chars`;
}
codeInput.addEventListener("input", updateCounter);

async function loadRules() {
  const r = await fetch("/api/rules");
  const d = await r.json();
  const rows = d.rules.map(rl => `
    <tr>
      <td>${rl.id}</td>
      <td>${escapeHtml(rl.name)}</td>
      <td><span class="sev-badge sev-${rl.severity.toLowerCase()}">${rl.severity}</span></td>
      <td>${rl.languages.join(", ")}</td>
      <td>${escapeHtml(rl.description)}</td>
    </tr>`).join("");
  $("#rules-table").innerHTML = `
    <table class="table table-sm rules-table">
      <thead><tr><th>ID</th><th>NAME</th><th>SEVERITY</th><th>LANGS</th><th>DESCRIPTION</th></tr></thead>
      <tbody>${rows}</tbody>
    </table>`;
}

// Smooth scroll for anchor links (skip rules-toggle which has special behaviour)
document.querySelectorAll('a[href^="#"]').forEach(a => {
  if (a.id === "rules-toggle") return;
  a.addEventListener("click", (e) => {
    e.preventDefault();
    const t = document.querySelector(a.getAttribute("href"));
    if (t) t.scrollIntoView({behavior:"smooth"});
  });
});

$("#rules-toggle").addEventListener("click", (e) => {
  e.preventDefault();
  $("#rules-body").classList.toggle("expanded");
  const target = document.querySelector("#rules-section");
  if (target) target.scrollIntoView({behavior: "smooth"});
});

loadLanguages();
loadSamples();
loadHistory();
loadRules();
</script>
</body>
</html>
"""


SHERIFF_CSS = r"""
:root {
  --bg: #0a0f0a;
  --surface: #0f1a10;
  --accent: #39ff14;
  --accent-dim: #1a7a10;
  --amber: #ffb000;
  --red: #ff3b3b;
  --yellow: #ffe600;
  --text: #b8ffb8;
  --muted: #4a7a4a;
}
* { box-sizing: border-box; }
html, body {
  background: radial-gradient(ellipse at center, #0d1a0d 0%, #050805 100%);
  color: var(--text);
  font-family: 'Share Tech Mono', 'VT323', monospace;
  min-height: 100vh;
  margin: 0;
}
body { position: relative; overflow-x: hidden; }

.crt-overlay {
  pointer-events: none;
  position: fixed;
  inset: 0;
  z-index: 9999;
  background: repeating-linear-gradient(0deg, rgba(0,0,0,0.15) 0, rgba(0,0,0,0.15) 1px, transparent 1px, transparent 3px);
  mix-blend-mode: multiply;
}
.crt-overlay::after {
  content: "";
  position: absolute; inset: 0;
  background: radial-gradient(ellipse at center, transparent 60%, rgba(0,0,0,0.5) 100%);
}

.sheriff-header {
  background: linear-gradient(180deg, #0a1a0a 0%, #050f05 100%);
  border-bottom: 2px solid var(--accent);
  box-shadow: 0 2px 20px rgba(57,255,20,0.3);
}
.logo {
  color: var(--accent);
  font-size: 1.4rem;
  font-weight: 700;
  text-shadow: 0 0 8px var(--accent);
  margin: 0;
  letter-spacing: 2px;
}
.nav-link-sheriff {
  color: var(--text);
  text-decoration: none;
  padding: 0.3rem 0.8rem;
  border: 1px solid var(--accent-dim);
  border-radius: 4px;
  transition: all 0.2s ease;
  font-size: 0.95rem;
}
.nav-link-sheriff:hover {
  color: var(--bg);
  background: var(--accent);
  box-shadow: 0 0 12px var(--accent);
  transform: translateY(-2px);
}
.status-indicator {
  color: var(--accent);
  font-weight: 700;
  letter-spacing: 1px;
}
.blink-dot { animation: blink 1s step-end infinite; color: var(--accent); }
@keyframes blink { 50% { opacity: 0; } }
.blink { animation: blink 0.6s step-end infinite; }

.terminal-panel {
  background: var(--surface);
  border: 1px solid var(--accent-dim);
  border-radius: 8px;
  box-shadow: 0 0 20px rgba(57,255,20,0.1), inset 0 0 40px rgba(0,0,0,0.4);
  overflow: hidden;
  transition: all 0.2s ease;
}
.terminal-panel:hover { box-shadow: 0 0 30px rgba(57,255,20,0.2); }
.panel-header, .panel-footer {
  background: #0a1a0a;
  color: var(--accent);
  padding: 0.4rem 1rem;
  font-weight: 700;
  overflow-x: auto;
  white-space: nowrap;
  text-shadow: 0 0 4px var(--accent);
}
.panel-body { padding: 1rem; }

.sheriff-input, .sheriff-textarea {
  background: #050a05 !important;
  color: var(--accent) !important;
  border: 1px solid var(--accent-dim) !important;
  font-family: 'Share Tech Mono', monospace !important;
  border-radius: 4px;
}
.sheriff-input:focus, .sheriff-textarea:focus {
  outline: none;
  border-color: var(--accent) !important;
  box-shadow: 0 0 8px var(--accent) !important;
}
.sheriff-textarea {
  width: 100%;
  padding: 0.75rem;
  font-size: 0.9rem;
  line-height: 1.4;
  resize: vertical;
}

.btn-sheriff {
  background: linear-gradient(180deg, #1a3a1a 0%, #0a2a0a 100%);
  color: var(--accent);
  border: 1px solid var(--accent);
  font-family: 'Share Tech Mono', monospace;
  font-weight: 700;
  letter-spacing: 1px;
  transition: all 0.2s ease;
  border-radius: 4px;
}
.btn-sheriff:hover {
  background: var(--accent);
  color: var(--bg);
  transform: translateY(-2px);
  box-shadow: 0 4px 12px rgba(57,255,20,0.4);
}
.btn-sheriff:disabled {
  opacity: 0.5;
  cursor: not-allowed;
  transform: none;
}

.sheriff-dropdown {
  background: var(--surface);
  border: 1px solid var(--accent);
}
.sheriff-dropdown .dropdown-item {
  color: var(--text);
  font-family: monospace;
}
.sheriff-dropdown .dropdown-item:hover {
  background: var(--accent-dim);
  color: var(--accent);
}

.wanted-ascii {
  color: var(--amber);
  text-shadow: 0 0 8px var(--amber);
  font-size: 0.85rem;
  line-height: 1.1;
  text-align: center;
  margin: 0;
}
.poster-meta {
  display: flex;
  gap: 0.5rem;
  flex-wrap: wrap;
  justify-content: center;
  margin: 1rem 0;
}
.poster-meta span {
  padding: 0.25rem 0.6rem;
  border: 1px solid var(--accent-dim);
  border-radius: 3px;
  font-size: 0.85rem;
  background: #050a05;
}
.badge-id { color: var(--amber); }
.rap-sheet {
  color: var(--yellow);
  text-align: center;
  font-size: 0.95rem;
  text-shadow: 0 0 4px var(--yellow);
}
.grade-box {
  text-align: center;
  margin: 1rem 0;
  padding: 1rem;
  border: 2px dashed var(--accent-dim);
  border-radius: 6px;
}
.grade-label { color: var(--muted); font-size: 0.85rem; letter-spacing: 3px; }
.big-letter {
  display: inline-block;
  font-size: 1.1rem;
  line-height: 1.05;
  margin: 0.5rem 0 0;
}
.grade-A { color: var(--accent); text-shadow: 0 0 12px var(--accent); }
.grade-B { color: #7fff7f; }
.grade-C { color: var(--yellow); }
.grade-D { color: var(--amber); text-shadow: 0 0 8px var(--amber); }
.grade-F { color: var(--red); text-shadow: 0 0 12px var(--red); animation: blink 1.5s step-end infinite; }

.no-crimes {
  text-align: center;
  color: var(--accent);
  padding: 1rem;
  border: 1px solid var(--accent-dim);
  border-radius: 6px;
}

.finding {
  border: 1px solid var(--accent-dim);
  border-left-width: 4px;
  border-radius: 4px;
  padding: 0.75rem;
  margin: 0.75rem 0;
  background: rgba(10,26,10,0.5);
  transition: all 0.2s ease;
}
.finding:hover { transform: translateY(-2px); box-shadow: 0 4px 12px rgba(0,0,0,0.4); }
.finding.severity-critical { border-left-color: var(--red); }
.finding.severity-high { border-left-color: var(--amber); }
.finding.severity-medium { border-left-color: var(--yellow); }
.finding.severity-low { border-left-color: var(--accent); }

.finding-header {
  display: flex;
  gap: 0.5rem;
  align-items: center;
  flex-wrap: wrap;
  margin-bottom: 0.5rem;
}
.wanted-num { color: var(--amber); font-weight: 700; }
.rule-id { color: var(--muted); font-size: 0.85rem; }
.sev-badge {
  padding: 0.15rem 0.5rem;
  border-radius: 3px;
  font-size: 0.75rem;
  font-weight: 700;
  letter-spacing: 1px;
}
.sev-critical { background: var(--red); color: #fff; }
.sev-high { background: var(--amber); color: #000; }
.sev-medium { background: var(--yellow); color: #000; }
.sev-low { background: var(--accent); color: #000; }

.rule-name { color: var(--text); font-weight: 700; margin-bottom: 0.25rem; }
.location { color: var(--muted); font-size: 0.85rem; margin-bottom: 0.25rem; }
.code-excerpt pre {
  background: #000 !important;
  padding: 0.5rem;
  border-radius: 3px;
  overflow-x: auto;
  font-size: 0.85rem;
  margin: 0.25rem 0;
  border: 1px solid var(--accent-dim);
}
.snark { color: var(--amber); font-style: italic; margin: 0.4rem 0; }
.suggestion { color: var(--accent); font-size: 0.9rem; }

.poster-footer {
  text-align: center;
  color: var(--accent);
  margin: 1rem 0 0;
}

.history-list {
  list-style: none;
  padding: 0;
  margin: 0;
  max-height: 400px;
  overflow-y: auto;
}
.history-item {
  position: relative;
  padding: 0.6rem 0.75rem;
  border: 1px solid var(--accent-dim);
  border-radius: 4px;
  margin-bottom: 0.5rem;
  cursor: pointer;
  transition: all 0.2s ease;
  background: rgba(10,26,10,0.4);
}
.history-item:hover {
  background: rgba(57,255,20,0.1);
  transform: translateX(4px);
}
.grade-tag { font-weight: 700; margin-right: 0.4rem; }
.lang-tag { color: var(--amber); font-size: 0.8rem; margin-right: 0.4rem; }
.file-tag { color: var(--text); font-size: 0.85rem; }
.prev { color: var(--muted); font-size: 0.8rem; margin-top: 0.25rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.time { color: var(--muted); font-size: 0.7rem; }
.del-btn {
  position: absolute;
  right: 0.4rem;
  top: 0.4rem;
  background: none;
  border: none;
  color: var(--red);
  cursor: pointer;
  font-family: monospace;
}
.del-btn:hover { text-shadow: 0 0 6px var(--red); }

.rules-collapse {
  max-height: 300px;
  overflow: auto;
  transition: max-height 0.5s ease;
}
.rules-collapse.expanded { max-height: 800px; }
.rules-table {
  color: var(--text);
  font-size: 0.85rem;
}
.rules-table th { color: var(--accent); border-color: var(--accent-dim); }
.rules-table td { border-color: var(--accent-dim); vertical-align: middle; }

.footer-divider { color: var(--accent-dim); font-size: 0.7rem; }
.tagline {
  color: var(--amber);
  font-size: 1.1rem;
  font-weight: 700;
  letter-spacing: 4px;
  text-shadow: 0 0 8px var(--amber);
  animation: blink 2s step-end infinite;
}

::-webkit-scrollbar { width: 8px; height: 8px; }
::-webkit-scrollbar-track { background: #0a1a0a; }
::-webkit-scrollbar-thumb { background: var(--accent-dim); border-radius: 4px; }
::-webkit-scrollbar-thumb:hover { background: var(--accent); }
"""


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)