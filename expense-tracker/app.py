import math
import sqlite3
from datetime import date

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

app = Flask(__name__)
app.secret_key = "dev-spendly-secret-change-me"  # dev only; needed for flash()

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

    # Placeholder data — replaced by real queries in Step 5.
    # Mirrors the demo expenses in database/db.py seed_db().
    user = {
        "name": "Demo User",
        "email": "demo@spendly.com",
        "initials": "DU",
        "member_since": "January 2026",
    }
    stats = {
        "total_spent": "₹5,437.00",
        "transactions": 8,
        "top_category": "Bills",
    }
    transactions = [
        {"date": "15 Dec 2026", "description": "Dinner out", "category": "Food", "amount": "₹320.00"},
        {"date": "13 Dec 2026", "description": "Gift wrap", "category": "Other", "amount": "₹200.00"},
        {"date": "11 Dec 2026", "description": "New shoes", "category": "Shopping", "amount": "₹1,299.00"},
        {"date": "09 Dec 2026", "description": "Movie tickets", "category": "Entertainment", "amount": "₹499.00"},
        {"date": "07 Dec 2026", "description": "Pharmacy", "category": "Health", "amount": "₹650.00"},
        {"date": "05 Dec 2026", "description": "Electricity bill", "category": "Bills", "amount": "₹1,899.00"},
        {"date": "03 Dec 2026", "description": "Metro card recharge", "category": "Transport", "amount": "₹120.00"},
        {"date": "01 Dec 2026", "description": "Groceries", "category": "Food", "amount": "₹450.00"},
    ]
    # pct = share of total spent, used for the progress bars.
    categories = [
        {"name": "Bills", "total": "₹1,899.00", "pct": 35},
        {"name": "Shopping", "total": "₹1,299.00", "pct": 24},
        {"name": "Food", "total": "₹770.00", "pct": 14},
        {"name": "Health", "total": "₹650.00", "pct": 12},
        {"name": "Entertainment", "total": "₹499.00", "pct": 9},
        {"name": "Other", "total": "₹200.00", "pct": 4},
        {"name": "Transport", "total": "₹120.00", "pct": 2},
    ]

    return render_template(
        "profile.html",
        user=user,
        stats=stats,
        transactions=transactions,
        categories=categories,
    )


# ------------------------------------------------------------------ #
# Placeholder routes — students will implement these                  #
# ------------------------------------------------------------------ #


@app.route("/expenses/add", methods=["GET", "POST"])
def add_expense():
    if not session.get("user_id"):
        return redirect(url_for("login"))

    today = date.today().isoformat()

    if request.method == "GET":
        return render_template(
            "add_expense.html", categories=CATEGORIES, form={"date": today}, today=today
        )

    form = {
        "amount": request.form.get("amount", "").strip(),
        "category": request.form.get("category", ""),
        "date": request.form.get("date", "").strip(),
        "description": request.form.get("description", "").strip(),
    }

    error = None
    amount = None
    try:
        amount = round(float(form["amount"]), 2)
    except ValueError:
        pass

    expense_date = None
    try:
        expense_date = date.fromisoformat(form["date"])
    except ValueError:
        pass

    if amount is None or not math.isfinite(amount) or amount <= 0:
        error = "Amount must be a number greater than 0."
    elif form["category"] not in CATEGORIES:
        error = "Please choose a valid category."
    elif expense_date is None:
        error = "Please enter a valid date."
    elif expense_date > date.today():
        error = "Date cannot be in the future."
    elif len(form["description"]) > 200:
        error = "Description must be 200 characters or fewer."

    if error:
        flash(error, "error")
        return render_template(
            "add_expense.html", categories=CATEGORIES, form=form, today=today
        )

    create_expense(
        session["user_id"],
        amount,
        form["category"],
        expense_date.isoformat(),
        form["description"] or None,
    )
    flash("Expense added.", "success")
    return redirect(url_for("profile"))


@app.route("/expenses/<int:id>/edit")
def edit_expense(id):
    return "Edit expense — coming in Step 8"


@app.route("/expenses/<int:id>/delete")
def delete_expense(id):
    return "Delete expense — coming in Step 9"


if __name__ == "__main__":
    app.run(debug=True, port=5001)
