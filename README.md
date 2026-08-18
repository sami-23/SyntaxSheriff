# 🤠 SyntaxSheriff

> *Your code is wanted — dead or alive.*

---

## Overview

SyntaxSheriff is a retro BBS-style terminal web app that transforms your code snippets into dramatic, old-school **WANTED POSTER** bug reports. Paste any code, and the sheriff rides in — complete with ASCII art badges, severity ratings, and snarky vintage-computer commentary straight out of 1987. Under the hood, a custom rule engine hunts down common anti-patterns and style crimes, then renders the verdict as a glorious throwback bulletin board post with blinking alerts and chunky ASCII borders.

---

## ✨ Features

- 🖥️ **Retro BBS aesthetic** — chunky ASCII borders, blinking alerts, and that unmistakable terminal vibe
- 🔍 **Smart rule engine** — detects real anti-patterns like bare `except` clauses, `eval()` usage, mutable default arguments, wildcard imports, and more
- 🎨 **Syntax highlighting** — powered by Pygments with automatic language detection
- 📋 **WANTED POSTER reports** — every analysis is rendered as a dramatic vintage bulletin board post
- ⚖️ **Severity ratings** — findings graded from `MEDIUM` to `CRITICAL` with an overall code grade
- 💾 **Sample snippets** — built-in code crimes to try out instantly (spaghetti login, eval bandit, and more)
- 🗂️ **Report history** — last 50 reports cached in-memory for quick reference
- 🌐 **Web-based** — no CLI setup, no IDE plugin; just open a browser and paste your code

---

## 🚀 Installation & Running

**Prerequisites:** Python 3.9+

```bash
# 1. Clone the repository
git clone https://github.com/sami-23/SyntaxSheriff.git
cd SyntaxSheriff

# 2. Create and activate a virtual environment
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Start the server
python server.py
```

Then open your browser and navigate to **http://localhost:5000** — the sheriff is waiting.

---

## 🛠️ Tech Stack

| Layer | Technology | Purpose |
|---|---|---|
| **Backend** | [Flask](https://flask.palletsprojects.com/) `>=3.0.0` | Web server & routing |
| **Syntax Highlighting** | [Pygments](https://pygments.org/) `>=2.17.0` | Language detection & code coloring |
| **Rule Engine** | Custom Python (`rules.py`) | Anti-pattern detection & grading |
| **Frontend** | HTML / CSS / Jinja2 | Retro BBS terminal rendering |
| **Language** | Python 3.9+ | Core application runtime |

---

## 📸 Screenshot

![Screenshot](screenshot.png)

---

## 🙌 Credits

Built by **Sami Malik** using **Claude** (Anthropic) + **GPT-4o** (OpenAI) via [Project Factory](https://github.com/sami-23)