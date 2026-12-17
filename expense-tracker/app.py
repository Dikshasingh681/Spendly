import calendar
import math
import sqlite3
from datetime import date, datetime

from flask import (
    Flask,
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash

from database.db import (
    CATEGORIES,
    create_expense,
    create_user,
    get_db,
    get_user_by_email,
    init_db,
    seed_db,
)
from database.queries import delete_expense as delete_expense_row
from database.queries import (
    get_category_breakdown,
    get_expense_by_id,
    get_recent_transactions,
    get_summary_stats,
    get_user_by_id,
    update_expense,
)

app = Flask(__name__)
app.secret_key = "dev-spendly-secret-change-me"  # dev only; needed for flash()


@app.template_filter("inr")
def format_inr(amount):
    """Format a number as rupees, e.g. 5437 -> '₹5,437.00'."""
    return f"₹{amount or 0:,.2f}"


@app.template_filter("display_date")
def format_display_date(iso_date):
    """Turn '2026-12-05' into '05 Dec 2026'; leave anything unparseable as-is."""
    try:
        return datetime.strptime(iso_date, "%Y-%m-%d").strftime("%d %b %Y")
    except (TypeError, ValueError):
        return iso_date

with app.app_context():
    init_db()
    seed_db()


# ------------------------------------------------------------------ #
# Routes                                                              #
# ------------------------------------------------------------------ #

@app.route("/")
def landing():
    if session.get("user_id"):
        return redirect(url_for("profile"))
    return render_template("landing.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if session.get("user_id"):
        return redirect(url_for("profile"))

    if request.method == "GET":
        return render_template("register.html")

    if request.method != "POST":
        abort(405)

    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    confirm_password = request.form.get("confirm_password", "")

    error = None
    if not name or not email or not password or not confirm_password:
        error = "All fields are required."
    elif password != confirm_password:
        error = "Passwords do not match."
    else:
        try:
            create_user(name, email, password)
        except sqlite3.IntegrityError:
            error = "Email already registered."

    if error:
        flash(error, "error")
        return render_template("register.html", name=name, email=email)

    flash("Account created! Please sign in.", "success")
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("profile"))

    if request.method == "GET":
        return render_template("login.html")

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    if not email or not password:
        return render_template(
            "login.html", error="Email and password are required.", email=email
        )

    user = get_user_by_email(email)
    if user is None or not check_password_hash(user["password_hash"], password):
        # Same message for both cases so the form doesn't reveal registered emails.
        return render_template(
            "login.html", error="Invalid email or password.", email=email
        )

    session.clear()
    session["user_id"] = user["id"]
    session["user_name"] = user["name"]
    return redirect(url_for("profile"))


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been signed out.", "success")
    return redirect(url_for("landing"))


@app.route("/terms")
def terms():
    return render_template("terms.html")


@app.route("/privacy")
def privacy():
    return render_template("privacy.html")


@app.route("/profile")
def profile():
    if not session.get("user_id"):
        return redirect(url_for("login"))

    user_id = session["user_id"]
    user = get_user_by_id(user_id)
    if user is None:
        # Stale session (e.g. the DB was reset): force a fresh login.
        session.clear()
        return redirect(url_for("login"))

    date_from, date_to, error = parse_date_range(request.args)
    if error:
        flash(error, "error")

    stats = get_summary_stats(user_id, date_from=date_from, date_to=date_to)
    transactions = get_recent_transactions(
        user_id, date_from=date_from, date_to=date_to
    )
    categories = get_category_breakdown(user_id, date_from=date_from, date_to=date_to)

    today = current_date()
    presets = build_presets(today, date_from, date_to)
    custom_active = bool(date_from) and not any(p["active"] for p in presets)

    return render_template(
        "profile.html",
        user=user,
        stats=stats,
        transactions=transactions,
        categories=categories,
        presets=presets,
        date_from=date_from or "",
        date_to=date_to or "",
        custom_active=custom_active,
        today=today.isoformat(),
    )


# ------------------------------------------------------------------ #
# Profile date filter helpers                                         #
# ------------------------------------------------------------------ #

def current_date():
    """Today's date; a function so tests can pin it."""
    return date.today()


def months_ago(d, n):
    """Same day n calendar months before d, clamped to the month's last day."""
    year, month = divmod(d.year * 12 + (d.month - 1) - n, 12)
    month += 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def parse_date_range(args):
    """Read date_from/date_to from query args.

    Returns (date_from, date_to, error) as ISO strings. The filter is only
    applied when both are well-formed dates; a malformed or missing value
    silently means "all time". A reversed range also means "all time", but
    with an error message for the user.
    """
    try:
        d_from = datetime.strptime(args.get("date_from", ""), "%Y-%m-%d").date()
        d_to = datetime.strptime(args.get("date_to", ""), "%Y-%m-%d").date()
    except ValueError:
        return None, None, None

    if d_from > d_to:
        return None, None, "Start date must be before end date."
    return d_from.isoformat(), d_to.isoformat(), None


def build_presets(today, date_from, date_to):
    """Quick-select ranges for the filter bar, with the active one marked."""
    ranges = [
        ("This Month", today.replace(day=1), today),
        ("Last 3 Months", months_ago(today, 3), today),
        ("Last 6 Months", months_ago(today, 6), today),
    ]
    presets = []
    for label, start, end in ranges:
        start, end = start.isoformat(), end.isoformat()
        presets.append({
            "label": label,
            "url": url_for("profile", date_from=start, date_to=end),
            "active": (date_from, date_to) == (start, end),
        })
    presets.append({
        "label": "All Time",
        "url": url_for("profile"),
        "active": date_from is None,
    })
    return presets


# ------------------------------------------------------------------ #
# Expense routes                                                      #
# ------------------------------------------------------------------ #


# ------------------------------------------------------------------ #
# Expense form helpers (shared by add and edit)                       #
# ------------------------------------------------------------------ #

def read_expense_form(form_data):
    """Pull the four expense fields out of request.form, stripped."""
    return {
        "amount": form_data.get("amount", "").strip(),
        "category": form_data.get("category", ""),
        "date": form_data.get("date", "").strip(),
        "description": form_data.get("description", "").strip(),
    }


def validate_expense_form(form):
    """Validate a read_expense_form() dict.

    Returns (cleaned, error). On success error is None and cleaned holds
    amount (float, 2 dp), category, date (ISO string) and description
    (str or None). On failure cleaned is None and error is a user message.
    """
    amount = None
    try:
        amount = round(float(form["amount"]), 2)
    except ValueError:
        pass

    expense_date = None
    try:
        expense_date = datetime.strptime(form["date"], "%Y-%m-%d").date()
    except ValueError:
        pass

    if amount is None or not math.isfinite(amount) or amount <= 0:
        return None, "Amount must be a number greater than 0."
    if form["category"] not in CATEGORIES:
        return None, "Please choose a valid category."
    if expense_date is None:
        return None, "Please enter a valid date."
    if expense_date > date.today():
        return None, "Date cannot be in the future."
    if len(form["description"]) > 200:
        return None, "Description must be 200 characters or fewer."

    return {
        "amount": amount,
        "category": form["category"],
        "date": expense_date.isoformat(),
        "description": form["description"] or None,
    }, None


@app.route("/expenses/add", methods=["GET", "POST"])
def add_expense():
    if not session.get("user_id"):
        return redirect(url_for("login"))

    today = date.today().isoformat()

    if request.method == "GET":
        return render_template(
            "add_expense.html", categories=CATEGORIES, form={"date": today}, today=today
        )

    form = read_expense_form(request.form)
    cleaned, error = validate_expense_form(form)
    if error:
        flash(error, "error")
        return render_template(
            "add_expense.html", categories=CATEGORIES, form=form, today=today
        )

    create_expense(
        session["user_id"],
        cleaned["amount"],
        cleaned["category"],
        cleaned["date"],
        cleaned["description"],
    )
    flash("Expense added.", "success")
    return redirect(url_for("profile"))


@app.route("/expenses/<int:id>/edit", methods=["GET", "POST"])
def edit_expense(id):
    if not session.get("user_id"):
        return redirect(url_for("login"))

    user_id = session["user_id"]
    expense = get_expense_by_id(id, user_id)
    if expense is None:
        abort(404)

    today = date.today().isoformat()

    if request.method == "GET":
        form = {
            "amount": f"{expense['amount']:.2f}",
            "category": expense["category"],
            "date": expense["date"],
            "description": expense["description"] or "",
        }
        return render_template(
            "edit_expense.html",
            expense=expense,
            categories=CATEGORIES,
            form=form,
            today=today,
        )

    form = read_expense_form(request.form)
    cleaned, error = validate_expense_form(form)
    if error:
        flash(error, "error")
        return render_template(
            "edit_expense.html",
            expense=expense,
            categories=CATEGORIES,
            form=form,
            today=today,
        )

    update_expense(
        id,
        user_id,
        cleaned["amount"],
        cleaned["category"],
        cleaned["date"],
        cleaned["description"],
    )
    flash("Expense updated.", "success")
    return redirect(url_for("profile"))


@app.route("/expenses/<int:id>/delete", methods=["POST"])
def delete_expense(id):
    if not session.get("user_id"):
        return redirect(url_for("login"))

    user_id = session["user_id"]
    if get_expense_by_id(id, user_id) is None:
        abort(404)

    delete_expense_row(id, user_id)
    flash("Expense deleted.", "success")
    return redirect(url_for("profile"))


if __name__ == "__main__":
    app.run(debug=True, port=5001)
