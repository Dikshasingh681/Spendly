"""Query helpers for the profile page and single-expense edits.

Pure data access: no Flask imports. Each helper opens its own connection
via get_db() and closes it before returning. Amounts are returned as
floats; formatting (₹, dates) is the view's job.
"""

from datetime import datetime

from database.db import get_db


def _date_filter(date_from, date_to):
    """Return (sql_fragment, params) restricting expenses.date to an inclusive range.

    The range applies only when both bounds are given; otherwise no filter.
    Bounds are always bound as parameters, never formatted into the SQL.
    """
    if date_from and date_to:
        return " AND date BETWEEN ? AND ?", (date_from, date_to)
    return "", ()


def get_user_by_id(user_id):
    """Return {id, name, email, initials, member_since} or None if no such user."""
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT id, name, email, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        return None

    created = datetime.strptime(row["created_at"][:10], "%Y-%m-%d")
    initials = "".join(part[0] for part in row["name"].split()[:2]).upper()
    return {
        "id": row["id"],
        "name": row["name"],
        "email": row["email"],
        "initials": initials or "?",
        "member_since": created.strftime("%B %Y"),
    }


def get_summary_stats(user_id, date_from=None, date_to=None):
    """Return {total_spent, transaction_count, top_category}; zeros and '—' if no expenses."""
    date_sql, date_params = _date_filter(date_from, date_to)
    conn = get_db()
    try:
        totals = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) AS total, COUNT(*) AS n "
            "FROM expenses WHERE user_id = ?" + date_sql,
            (user_id, *date_params),
        ).fetchone()
        top = conn.execute(
            "SELECT category FROM expenses WHERE user_id = ?" + date_sql + " "
            "GROUP BY category ORDER BY SUM(amount) DESC, category ASC LIMIT 1",
            (user_id, *date_params),
        ).fetchone()
    finally:
        conn.close()

    return {
        "total_spent": round(totals["total"], 2),
        "transaction_count": totals["n"],
        "top_category": top["category"] if top else "—",
    }


def get_recent_transactions(user_id, limit=10, date_from=None, date_to=None):
    """Return the user's latest expenses, newest date first, as a list of dicts."""
    date_sql, date_params = _date_filter(date_from, date_to)
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT id, date, description, category, amount FROM expenses "
            "WHERE user_id = ?" + date_sql + " ORDER BY date DESC, id DESC LIMIT ?",
            (user_id, *date_params, limit),
        ).fetchall()
    finally:
        conn.close()

    return [
        {
            "id": r["id"],
            "date": r["date"],
            "description": r["description"],
            "category": r["category"],
            "amount": r["amount"],
        }
        for r in rows
    ]


def get_category_breakdown(user_id, date_from=None, date_to=None):
    """Return [{name, amount, pct}] ordered by amount desc; pct are ints summing to 100."""
    date_sql, date_params = _date_filter(date_from, date_to)
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT category, SUM(amount) AS total FROM expenses WHERE user_id = ?"
            + date_sql + " GROUP BY category ORDER BY total DESC, category ASC",
            (user_id, *date_params),
        ).fetchall()
    finally:
        conn.close()

    grand_total = sum(r["total"] for r in rows)
    if not rows or grand_total <= 0:
        return []

    breakdown = [
        {
            "name": r["category"],
            "amount": round(r["total"], 2),
            "pct": round(r["total"] * 100 / grand_total),
        }
        for r in rows
    ]
    # Largest category (first row) absorbs any rounding remainder.
    breakdown[0]["pct"] += 100 - sum(c["pct"] for c in breakdown)
    return breakdown


# ------------------------------------------------------------------ #
# Single-expense helpers (Step 8: edit expense)                       #
# ------------------------------------------------------------------ #

def get_expense_by_id(expense_id, user_id):
    """Return the expense row if it exists and belongs to user_id, else None."""
    conn = get_db()
    try:
        return conn.execute(
            "SELECT id, user_id, amount, category, date, description "
            "FROM expenses WHERE id = ? AND user_id = ?",
            (expense_id, user_id),
        ).fetchone()
    finally:
        conn.close()


def update_expense(expense_id, user_id, amount, category, date, description):
    """Update an expense owned by user_id. Returns rows changed (0 if not owned)."""
    conn = get_db()
    try:
        cursor = conn.execute(
            "UPDATE expenses SET amount = ?, category = ?, date = ?, description = ? "
            "WHERE id = ? AND user_id = ?",
            (amount, category, date, description, expense_id, user_id),
        )
        conn.commit()
        return cursor.rowcount
    finally:
        conn.close()


def delete_expense(expense_id, user_id):
    """Delete an expense owned by user_id. Returns rows deleted (0 if not owned).

    Note: app.py has a Flask view with the same name, so it imports this
    helper under an alias (delete_expense_row) to avoid shadowing the route.
    """
    conn = get_db()
    try:
        cursor = conn.execute(
            "DELETE FROM expenses WHERE id = ? AND user_id = ?",
            (expense_id, user_id),
        )
        conn.commit()
        return cursor.rowcount
    finally:
        conn.close()
