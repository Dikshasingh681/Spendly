Spec: Add Expense
Overview
Step 7 makes the "+ Add expense" button on the profile page work. The /expenses/add route is currently a placeholder string. This step turns it into a form where a logged-in user enters an amount, category, date and optional description. The form posts to the same route, which validates the input on the server, inserts a row into the expenses table for session["user_id"], and redirects back to /profile with a success message. This is the first step where users create their own data. Steps 8 (edit) and 9 (delete) build on it.

Depends on
Step 1: Database setup (expenses table, get_db(), CATEGORIES list)
Step 2: Registration (users exist)
Step 3: Login / Logout (session["user_id"] is set)
Step 4: Profile page UI (the "+ Add expense" button already links to url_for('add_expense'))
Step 5: Profile backend connection (recommended, so a new expense appears on /profile; the insert itself works without it)

Routes
GET /expenses/add — render the add-expense form — logged-in (already exists as a stub, upgrade it)
POST /expenses/add — validate the form, insert the expense, redirect to /profile — logged-in
Keep the route function name add_expense, because profile.html links to it with url_for('add_expense').

Database changes
No new tables or columns. The existing expenses table (id, user_id, amount, category, date, description, created_at) covers everything.

Add a new DB helper to database/db.py:
create_expense(user_id, amount, category, date, description) inserts a row into expenses and returns the new id. It uses a parameterised query and closes the connection in a finally block, like create_user().

Templates
Create: templates/add_expense.html
- Extends base.html and uses static/css/expense.css through {% block head %}
- Form posts to url_for('add_expense') and has these fields:
  - amount: number input, step="0.01", min="0.01", required, with a ₹ prefix label
  - category: a select built from the CATEGORIES list passed in by the view, required
  - date: date input, required, defaults to today, max is today
  - description: text input, optional, maxlength 200
- On a validation error, show the flashed error inside the card (the same pattern as register.html, which overrides {% block flashes %}) and re-fill the fields with what the user entered
- Has a "Cancel" link back to url_for('profile')

Modify: none. The profile.html button already points at add_expense.

Files to change
app.py:
- Upgrade add_expense() to methods=["GET", "POST"]
- Add a login guard that redirects to url_for('login') when there is no session["user_id"]
- Add the validation and insert logic
- On success, flash "Expense added." and redirect to url_for('profile')
database/db.py: add create_expense()

Files to create
templates/add_expense.html
static/css/expense.css: form layout for the expense pages. Steps 8 and 9 reuse it.
tests/test_add_expense.py

New dependencies
No new dependencies.

Rules for implementation
- No SQLAlchemy or ORMs. Use raw sqlite3 through get_db() only.
- Use parameterised queries only. Never format values into SQL with f-strings.
- Passwords are hashed with werkzeug. This step doesn't touch passwords, so don't change the auth code.
- Use CSS variables from style.css. Never hardcode hex values, and use no inline styles.
- All templates extend base.html.
- Use url_for() for every internal link.
- The expense's user_id always comes from session["user_id"], never from form data.
- Server-side validation must check all of these:
  - amount is present, parses as a float, and is > 0. Round it to 2 decimals before storing.
  - category is one of database.db.CATEGORIES.
  - date is present, parses as YYYY-MM-DD, and is not in the future.
  - description is optional. Strip whitespace, store NULL when empty, and allow at most 200 characters.
- On a validation failure, re-render the form with a flashed error and the entered values. Don't redirect, and don't insert anything.
- Currency is always shown as ₹.

Tests to write
File: tests/test_add_expense.py
- GET /expenses/add without logging in → 302 to /login
- POST /expenses/add without logging in → 302 to /login, and no row is inserted
- GET /expenses/add while logged in → 200, and every category is in the select
- POST with valid data → 302 to /profile, and the row exists with the correct user_id, amount, category, date and description
- POST with amount 0, a negative amount, or a non-numeric amount → 200 with an error, and no row is inserted
- POST with a category not in CATEGORIES → 200 with an error, and no row is inserted
- POST with a missing date, a malformed date, or a future date → 200 with an error, and no row is inserted
- POST with an empty description → the row is inserted with description NULL

Definition of done
[ ] Clicking "+ Add expense" on /profile opens the form instead of placeholder text
[ ] Visiting /expenses/add while logged out redirects to /login
[ ] The category dropdown lists all 7 categories (Food, Transport, Bills, Health, Entertainment, Shopping, Other)
[ ] The date field defaults to today
[ ] Submitting valid data redirects to /profile and shows "Expense added."
[ ] The new row is in spendly.db with the logged-in user's id
[ ] Submitting an amount of 0 or a negative amount re-renders the form with an error, keeps the entered values, and inserts nothing
[ ] Submitting a future date re-renders the form with an error
[ ] Submitting a category edited outside the list (for example, through dev tools) is rejected
[ ] "Cancel" returns to /profile without inserting anything
[ ] The page uses the site's fonts and colours, with no hardcoded hex values
[ ] pytest passes
