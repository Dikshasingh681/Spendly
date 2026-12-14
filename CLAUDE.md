# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project overview

Spendly is a Flask expense tracker built as a step-by-step student project. The git root contains a `venv/` (Windows layout) and the actual app in the nested `expense-tracker/` directory; run all app commands from there.

Much of the app is still scaffolding. Routes in `app.py` under the "Placeholder routes" banner return strings like `"... coming in Step N"`, and `database/db.py` and `static/js/main.js` are stubs. When implementing one of these, follow the numbered step the placeholder names and keep the existing route names, since templates link to them with `url_for(...)`.

## Commands

Run from `expense-tracker/` (the inner directory):

```bash
# activate the venv (it lives at the repo root)
source ../venv/Scripts/activate        # Git Bash
..\venv\Scripts\Activate.ps1           # PowerShell

pip install -r requirements.txt
python app.py                          # dev server, debug on, http://localhost:5001

pytest                                 # run all tests (pytest + pytest-flask)
pytest path/to/test_file.py::test_name # run a single test
```

No tests exist yet, and there is no linter or build step.

## Architecture

- **`app.py`**: a single module that holds every route. There are no blueprints or app factory: `app = Flask(__name__)` lives at module level. Today the routes only render templates. Auth, profile, and expense CRUD routes (`/logout`, `/profile`, `/expenses/add`, `/expenses/<id>/edit`, `/expenses/<id>/delete`) are placeholders.
- **`database/db.py`**: planned to expose `get_db()` (SQLite connection with `row_factory` and foreign keys enabled), `init_db()` (`CREATE TABLE IF NOT EXISTS`), and `seed_db()`. The DB file `expense_tracker.db` is gitignored.
- **Templates**: every page extends `templates/base.html`. Base provides the navbar, the footer (with the legal links), and the blocks `title`, `head`, `content`, and `scripts`. Page-specific CSS goes in `{% block head %}`: `landing.html` links `static/css/landing.css`, while `terms.html` and `privacy.html` use inline `<style>` blocks. Page JS goes in `{% block scripts %}` (for example, the landing page's video modal).
- **Styling**: `static/css/style.css` defines the design tokens as CSS variables in `:root`: colors (`--ink*`, `--paper*`, `--accent`, `--accent-2`, `--danger`), fonts (`--font-display` DM Serif Display and `--font-body` DM Sans), radii, and widths. Reuse these variables rather than hard-coding values. Currency in the copy is rupees (₹).
