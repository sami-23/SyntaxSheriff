"""Rule engine for SyntaxSheriff — pure Python lint rules."""
import re
from dataclasses import dataclass, field
from typing import List


@dataclass
class Finding:
    rule_id: str
    rule_name: str
    severity: str
    line_number: int
    column: int
    offending_code: str
    message: str
    suggestion: str


@dataclass
class AnalysisReport:
    report_id: str
    language: str
    filename: str
    raw_code: str
    findings: List[Finding]
    severity_summary: dict
    overall_grade: str
    line_count: int
    timestamp: str
    poster_html: str


class RuleEngine:
    """Registered rules with metadata. Each rule is a method returning list[Finding]."""

    RULE_META = [
        {"id": "PY001", "name": "Bare Except Clause", "severity": "HIGH",
         "description": "Swallowing all exceptions hides real bugs.",
         "languages": ["python"]},
        {"id": "PY002", "name": "Use of eval()", "severity": "CRITICAL",
         "description": "eval() executes arbitrary code — a security disaster.",
         "languages": ["python"]},
        {"id": "PY003", "name": "Mutable Default Argument", "severity": "HIGH",
         "description": "Default lists/dicts persist between calls.",
         "languages": ["python"]},
        {"id": "PY004", "name": "type() Comparison", "severity": "MEDIUM",
         "description": "Use isinstance() instead of type() ==.",
         "languages": ["python"]},
        {"id": "PY005", "name": "Wildcard Import", "severity": "MEDIUM",
         "description": "from X import * pollutes the namespace.",
         "languages": ["python"]},
        {"id": "PY006", "name": "Global Abuse", "severity": "MEDIUM",
         "description": "Excessive globals cause state chaos.",
         "languages": ["python"]},
        {"id": "PY007", "name": "== True/False/None", "severity": "LOW",
         "description": "Use `is` for None; drop == True/False entirely.",
         "languages": ["python"]},
        {"id": "PY008", "name": "print() Debug Left Behind", "severity": "LOW",
         "description": "Stray print debug leftover in production code.",
         "languages": ["python", "javascript"]},
        {"id": "GEN001", "name": "Hardcoded Secret", "severity": "CRITICAL",
         "description": "API keys/passwords committed in source.",
         "languages": ["python", "javascript", "java", "c", "generic"]},
        {"id": "GEN002", "name": "TODO/FIXME Marker", "severity": "LOW",
         "description": "Unresolved TODO/FIXME/XXX comments.",
         "languages": ["python", "javascript", "java", "c", "generic"]},
        {"id": "GEN003", "name": "Line Too Long", "severity": "LOW",
         "description": "Lines longer than 120 chars are unreadable.",
         "languages": ["python", "javascript", "java", "c", "generic"]},
        {"id": "GEN004", "name": "Trailing Whitespace", "severity": "LOW",
         "description": "Trailing whitespace clutters diffs.",
         "languages": ["python", "javascript", "java", "c", "generic"]},
        {"id": "GEN005", "name": "Tab/Space Mixing", "severity": "MEDIUM",
         "description": "Mixed indentation causes parse errors.",
         "languages": ["python", "javascript", "java", "c", "generic"]},
        {"id": "JS001", "name": "var Declaration", "severity": "MEDIUM",
         "description": "Use let/const instead of var.",
         "languages": ["javascript"]},
        {"id": "JS002", "name": "Loose Equality ==", "severity": "MEDIUM",
         "description": "Use === for strict comparison.",
         "languages": ["javascript"]},
        {"id": "JS003", "name": "document.write", "severity": "HIGH",
         "description": "document.write is a dinosaur — deprecated.",
         "languages": ["javascript"]},
    ]

    SNARK = {
        "PY001": "Trying to hide from the law, are we? Bare except swallows everything — even the good stuff.",
        "PY002": "eval() is a getaway car for code injection. Book 'em!",
        "PY003": "This mutable default has been carrying secrets between function calls. Sneaky.",
        "PY004": "type() vs isinstance()? Rookie mistake. This ain't 1998.",
        "PY005": "Wildcard imports? What are you smuggling in there, partner?",
        "PY006": "Globals everywhere! It's a state-management jailbreak.",
        "PY007": "== True? You know booleans are already booleans, right?",
        "PY008": "print() left at the scene of the crime. Suspicious.",
        "GEN001": "A hardcoded secret in plaintext?! Sound the alarms!",
        "GEN002": "TODO detected. Someone promised to come back. They never did.",
        "GEN003": "Line longer than a Wells Fargo wagon. Break it up!",
        "GEN004": "Trailing whitespace — the fingerprints of a careless bandit.",
        "GEN005": "Tabs AND spaces? Choose a side in the great war.",
        "JS001": "var? What year is this? 2009?",
        "JS002": "== the loose sheriff of comparisons. Use === for justice.",
        "JS003": "document.write is a fossil. Modernize or face extinction.",
    }

    SUGGESTIONS = {
        "PY001": "Catch specific exceptions: `except ValueError as e:`",
        "PY002": "Use ast.literal_eval() or a proper parser.",
        "PY003": "Use `None` as default and create inside: `def f(x=None): x = x or []`",
        "PY004": "Use `isinstance(x, list)` instead of `type(x) == list`.",
        "PY005": "Import only what you need explicitly.",
        "PY006": "Refactor into a class or pass state as parameters.",
        "PY007": "Use `if x:` or `if x is None:`.",
        "PY008": "Remove debug prints or use logging module.",
        "GEN001": "Move secrets to environment variables or a secrets manager.",
        "GEN002": "Resolve the TODO or ticket it.",
        "GEN003": "Wrap or refactor long lines to <= 120 chars.",
        "GEN004": "Strip trailing whitespace.",
        "GEN005": "Pick spaces (PEP 8) and stick with it.",
        "JS001": "Use `let` for mutable, `const` for constants.",
        "JS002": "Use `===` and `!==`.",
        "JS003": "Use DOM APIs like `element.textContent` or `appendChild`.",
    }

    def catalogue(self):
        return self.RULE_META

    def analyze(self, code: str, language: str) -> List[Finding]:
        lines = code.splitlines()
        findings = []
        lang = language.lower()

        # Common/generic rules
        findings += self._check_hardcoded_secret(lines)
        findings += self._check_todo(lines)
        findings += self._check_long_lines(lines)
        findings += self._check_trailing_ws(lines)
        findings += self._check_tab_space(lines)

        if lang == "python":
            findings += self._check_bare_except(lines)
            findings += self._check_eval(lines)
            findings += self._check_mutable_default(lines)
            findings += self._check_type_compare(lines)
            findings += self._check_wildcard_import(lines)
            findings += self._check_globals(lines)
            findings += self._check_eq_bool(lines)
            findings += self._check_print(lines)
        elif lang == "javascript":
            findings += self._check_var(lines)
            findings += self._check_loose_eq(lines)
            findings += self._check_document_write(lines)
            findings += self._check_eval_js(lines)
            findings += self._check_print(lines)  # console.log

        findings.sort(key=lambda f: (f.line_number, f.rule_id))
        return findings

    # ---- helpers ----
    def _mk(self, rule_id, name, severity, ln, col, code):
        return Finding(
            rule_id=rule_id, rule_name=name, severity=severity,
            line_number=ln, column=col, offending_code=code,
            message=self.SNARK.get(rule_id, "Code crime detected."),
            suggestion=self.SUGGESTIONS.get(rule_id, "Refactor.")
        )

    # Python rules
    def _check_bare_except(self, lines):
        out = []
        for i, l in enumerate(lines, 1):
            if re.match(r"^\s*except\s*:\s*$", l):
                out.append(self._mk("PY001", "Bare Except Clause", "HIGH", i, l.find("except") + 1, l))
        return out

    def _check_eval(self, lines):
        out = []
        for i, l in enumerate(lines, 1):
            if re.search(r"\beval\s*\(", l):
                out.append(self._mk("PY002", "Use of eval()", "CRITICAL", i, l.find("eval") + 1, l))
        return out

    def _check_mutable_default(self, lines):
        out = []
        for i, l in enumerate(lines, 1):
            if re.search(r"def\s+\w+\s*\([^)]*=\s*(\[\s*\]|\{\s*\})", l):
                out.append(self._mk("PY003", "Mutable Default Argument", "HIGH", i, 1, l))
        return out

    def _check_type_compare(self, lines):
        out = []
        for i, l in enumerate(lines, 1):
            if re.search(r"type\s*\([^)]+\)\s*==", l):
                out.append(self._mk("PY004", "type() Comparison", "MEDIUM", i, 1, l))
        return out

    def _check_wildcard_import(self, lines):
        out = []
        for i, l in enumerate(lines, 1):
            if re.match(r"^\s*from\s+\S+\s+import\s+\*", l):
                out.append(self._mk("PY005", "Wildcard Import", "MEDIUM", i, 1, l))
        return out

    def _check_globals(self, lines):
        out = []
        count = 0
        for i, l in enumerate(lines, 1):
            if re.match(r"^\s*global\s+\w+", l):
                count += 1
                if count >= 2:
                    out.append(self._mk("PY006", "Global Abuse", "MEDIUM", i, 1, l))
        return out

    def _check_eq_bool(self, lines):
        out = []
        for i, l in enumerate(lines, 1):
            if re.search(r"==\s*(True|False|None)\b", l) or re.search(r"\b(True|False|None)\s*==", l):
                out.append(self._mk("PY007", "== True/False/None", "LOW", i, 1, l))
        return out

    def _check_print(self, lines):
        out = []
        for i, l in enumerate(lines, 1):
            if re.match(r"^\s*print\s*\(", l) or re.search(r"console\.log\s*\(", l):
                out.append(self._mk("PY008", "print() Debug Left Behind", "LOW", i, 1, l))
        return out

    # JS
    def _check_var(self, lines):
        out = []
        for i, l in enumerate(lines, 1):
            if re.match(r"^\s*var\s+\w+", l):
                out.append(self._mk("JS001", "var Declaration", "MEDIUM", i, 1, l))
        return out

    def _check_loose_eq(self, lines):
        out = []
        for i, l in enumerate(lines, 1):
            # Avoid matching === by requiring the char after == is not =
            if re.search(r"[^=!<>]==[^=]", l):
                out.append(self._mk("JS002", "Loose Equality ==", "MEDIUM", i, 1, l))
        return out

    def _check_document_write(self, lines):
        out = []
        for i, l in enumerate(lines, 1):
            if "document.write" in l:
                out.append(self._mk("JS003", "document.write", "HIGH", i, 1, l))
        return out

    def _check_eval_js(self, lines):
        out = []
        for i, l in enumerate(lines, 1):
            if re.search(r"\beval\s*\(", l):
                # Use GEN001-style rule but tag it as PY002 (eval) for JS too
                out.append(self._mk("PY002", "Use of eval()", "CRITICAL", i, 1, l))
        return out

    # Generic
    def _check_hardcoded_secret(self, lines):
        out = []
        pat = re.compile(r"(?i)(password|passwd|api[_-]?key|secret|token)\s*[=:]\s*['\"][^'\"]{4,}['\"]")
        for i, l in enumerate(lines, 1):
            if pat.search(l):
                out.append(self._mk("GEN001", "Hardcoded Secret", "CRITICAL", i, 1, l))
        return out

    def _check_todo(self, lines):
        out = []
        for i, l in enumerate(lines, 1):
            if re.search(r"(TODO|FIXME|XXX|HACK)\b", l):
                out.append(self._mk("GEN002", "TODO/FIXME Marker", "LOW", i, 1, l))
        return out

    def _check_long_lines(self, lines):
        out = []
        for i, l in enumerate(lines, 1):
            if len(l) > 120:
                out.append(self._mk("GEN003", "Line Too Long", "LOW", i, 121, l[:80] + "..."))
        return out

    def _check_trailing_ws(self, lines):
        out = []
        for i, l in enumerate(lines, 1):
            if l and l != l.rstrip():
                out.append(self._mk("GEN004", "Trailing Whitespace", "LOW", i, len(l.rstrip()) + 1, l))
        return out

    def _check_tab_space(self, lines):
        out = []
        for i, l in enumerate(lines, 1):
            # Only check the leading whitespace portion
            stripped = l[:len(l) - len(l.lstrip())]
            if "\t" in stripped and " " in stripped:
                out.append(self._mk("GEN005", "Tab/Space Mixing", "MEDIUM", i, 1, l))
        return out