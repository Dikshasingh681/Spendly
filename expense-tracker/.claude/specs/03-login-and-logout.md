# Spec: Login and Logout

## Overview
Let registered users sign in and out of Spendly. This step upgrades the stub `GET /login` route into a working form that accepts a POST, looks the user up by email, checks the password against the stored werkzeug hash, and on success stores the user's id and name in Flask's `session`. It also replaces the `/logout` placeholder ("Logout — coming in Step 3") with a route that clears the session. The navbar changes with login state: visitors see "Sign in" / "Get started", and logged-in users see their name and a "Sign out" link. Every later step (profile, expense CRUD) relies on the `session["user_id"]` this step sets.

## Depends on
- Step 01 — Database setup (`users` table, `get_db()`)
- Step 02 — Registration (`create_user()`, `app.secret_key`, flash messages on `login.html`, `conftest.py` test fixtures)

> Note: Step 02 is committed on `feature/registration` but is **not yet merged into `main`**, so this branch does not contain it. Merge Step 02 into `main` (or into this branch) before implementing this step.

## Routes
- `GET /login` — render the sign-in form; if already logged in, redirect to `url_for('profile')` — public (already exists as stub, upgrade it)
- `POST /login` — validate credentials, set the session, redirect to `url_for('profile')` — public
- `GET /logout` — clear the session, flash "You have been signed out.", redirect to `url_for('landing')` — public (no-op if not logged in) (replaces the Step 3 placeholder)

## Database changes
No database changes. The existing `users` table (`id`, `name`, `email`, `password_hash`, `created_at`) covers everything.

Add one helper to `database/db.py`:
- `get_user_by_email(email)` — returns the matching `users` row (`sqlite3.Row`) or `None`. Uses a parameterised `SELECT ... WHERE email = ?` and closes the connection in a `finally` block, the same way `create_user()` does.

## Templates
- **Create:** none
- **Modify:**
  - `templates/login.html`
    - Change the form to `action="{{ url_for('login') }}"` (no hardcoded `/login`)
    - Keep the flashed-messages block from Step 02 (shows "Account created!" and "You have been signed out.")
    - Keep the `{% if error %}` block for invalid-credential errors
    - Repopulate the email input with `value="{{ email or '' }}"` after a failed attempt
  - `templates/base.html`
    - Navbar: if `session.user_id` is set, show the user's name (`session.user_name`) and a "Sign out" link to `url_for('logout')`; otherwise keep the existing "Sign in" and "Get started" links

## Files to change
- `app.py` — import `session` and `check_password_hash`; upgrade `login()` to handle GET and POST; replace the `logout()` placeholder
- `database/db.py` — add `get_user_by_email()`
- `templates/login.html` — form action via `url_for`, repopulate email
- `templates/base.html` — login-aware navbar
- `static/css/style.css` — styles for the navbar user name, only if needed, using existing CSS variables

## Files to create
- `tests/test_login.py` — pytest tests for login and logout, using the `app` fixture from `conftest.py`

## New dependencies
No new dependencies. Uses `werkzeug.security.check_password_hash` (already installed) and Flask's built-in `session`, `flash`, `redirect`, and `url_for`.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only. Never build SQL with f-strings or string concatenation
- Passwords hashed with werkzeug: verify with `check_password_hash`, never compare plaintext
- Use CSS variables. Never hardcode hex values
- All templates extend `base.html`
- Use `url_for()` for every internal link and form action
- Normalise the email the same way registration does (`.strip().lower()`) before the lookup
- Empty email or password: re-render `login.html` with an error, without a DB lookup
- Unknown email and wrong password must show the **same** generic error, "Invalid email or password.", so the form does not reveal which emails are registered
- On failure, re-render the form (status 200) with the error and the entered email. Do not redirect
- On success, call `session.clear()` first, then set `session["user_id"]` and `session["user_name"]`, then redirect to `url_for('profile')`
- Never store the password or password hash in the session
- `logout()` must call `session.clear()`. It must not error when no one is logged in
- Keep the existing route function names (`login`, `logout`), since templates call them with `url_for`

## Definition of done
- [ ] `GET /login` renders the sign-in form without errors
- [ ] Signing in with `demo@spendly.com` / `demo123` redirects to `/profile`, and the navbar shows "Demo User" and "Sign out"
- [ ] Signing in with a freshly registered account works, and email case is ignored (`Demo@Spendly.com` also works)
- [ ] Wrong password shows "Invalid email or password." and keeps the entered email in the field
- [ ] Unknown email shows the same "Invalid email or password." message
- [ ] Submitting with an empty field shows a validation error and does not log in
- [ ] Visiting `/login` while logged in redirects to `/profile`
- [ ] Clicking "Sign out" clears the session, redirects to the landing page, shows "You have been signed out.", and the navbar shows "Sign in" / "Get started" again
- [ ] Visiting `/logout` while logged out redirects to the landing page without an error
- [ ] The session cookie contains only `user_id` and `user_name`, no password data
- [ ] `pytest` passes, including the new `tests/test_login.py` and the existing Step 02 tests
