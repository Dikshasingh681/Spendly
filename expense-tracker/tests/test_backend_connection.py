from datetime import date

import pytest

import database.db as db
from database.queries import (
    get_category_breakdown,
    get_recent_transactions,
    get_summary_stats,
    get_user_by_id,
)

SEED_EMAIL = "demo@spendly.com"
SEED_PASSWORD = "demo123"
# Seed descriptions in insertion order (day 1, 3, 5, ... 15 of the month).
SEED_DESCRIPTIONS = [
    "Groceries", "Metro card recharge", "Electricity bill", "Pharmacy",
    "Movie tickets", "New shoes", "Gift wrap", "Dinner out",
]


@pytest.fixture
def seed_user_id(app):
    db.seed_db()
    return db.get_user_by_email(SEED_EMAIL)["id"]


@pytest.fixture
def empty_user_id(app):
    return db.create_user("New Person", "new@example.com", "pw-123456")


def add_expense(user_id, amount, category, on="2026-01-01", description="x"):
    conn = db.get_db()
    try:
        conn.execute(
            "INSERT INTO expenses (user_id, amount, category, date, description) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, amount, category, on, description),
        )
        conn.commit()
    finally:
        conn.close()


# ------------------------------------------------------------------ #
# Unit tests: database/queries.py                                     #
# ------------------------------------------------------------------ #

def test_get_user_by_id_returns_profile(seed_user_id):
    user = get_user_by_id(seed_user_id)
    assert user["name"] == "Demo User"
    assert user["email"] == SEED_EMAIL
    assert user["initials"] == "DU"
    # created_at defaults to now, so member_since is the current month.
    assert user["member_since"] == date.today().strftime("%B %Y")


def test_get_user_by_id_unknown_returns_none(app):
    assert get_user_by_id(9999) is None


def test_summary_stats_for_seed_user(seed_user_id):
    stats = get_summary_stats(seed_user_id)
    assert stats == {"total_spent": 5437.0, "transaction_count": 8, "top_category": "Bills"}


def test_summary_stats_with_no_expenses(empty_user_id):
    assert get_summary_stats(empty_user_id) == {
        "total_spent": 0, "transaction_count": 0, "top_category": "—",
    }


def test_recent_transactions_newest_first(seed_user_id):
    txns = get_recent_transactions(seed_user_id)
    assert [t["description"] for t in txns] == SEED_DESCRIPTIONS[::-1]
    dates = [t["date"] for t in txns]
    assert dates == sorted(dates, reverse=True)
    for t in txns:
        assert set(t) >= {"id", "date", "description", "category", "amount"}


def test_recent_transactions_respects_limit(seed_user_id):
    assert len(get_recent_transactions(seed_user_id, limit=3)) == 3


def test_recent_transactions_empty(empty_user_id):
    assert get_recent_transactions(empty_user_id) == []


def test_category_breakdown_for_seed_user(seed_user_id):
    breakdown = get_category_breakdown(seed_user_id)
    assert [c["name"] for c in breakdown] == [
        "Bills", "Shopping", "Food", "Health", "Entertainment", "Other", "Transport",
    ]
    amounts = [c["amount"] for c in breakdown]
    assert amounts == sorted(amounts, reverse=True)
    assert breakdown[2]["amount"] == 770.0  # Food = 450 + 320
    assert all(isinstance(c["pct"], int) for c in breakdown)
    assert sum(c["pct"] for c in breakdown) == 100


def test_category_breakdown_rounding_sums_to_100(empty_user_id):
    # Three equal thirds round to 33 each; the largest must absorb the +1.
    for cat in ("Food", "Bills", "Health"):
        add_expense(empty_user_id, 100, cat)
    breakdown = get_category_breakdown(empty_user_id)
    assert sum(c["pct"] for c in breakdown) == 100
    assert sorted(c["pct"] for c in breakdown) == [33, 33, 34]


def test_category_breakdown_empty(empty_user_id):
    assert get_category_breakdown(empty_user_id) == []


def test_queries_only_see_own_expenses(seed_user_id, empty_user_id):
    add_expense(empty_user_id, 50, "Food")
    assert get_summary_stats(empty_user_id)["transaction_count"] == 1
    assert get_summary_stats(seed_user_id)["transaction_count"] == 8


# ------------------------------------------------------------------ #
# Route tests: GET /profile                                           #
# ------------------------------------------------------------------ #

def login(client, email, password):
    return client.post("/login", data={"email": email, "password": password})


def test_profile_requires_login(client):
    resp = client.get("/profile")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")


def test_profile_shows_seed_user_data(client, seed_user_id):
    login(client, SEED_EMAIL, SEED_PASSWORD)
    resp = client.get("/profile")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert "Demo User" in html
    assert SEED_EMAIL in html
    assert "₹5,437.00" in html
    assert '<span class="stat-value">8</span>' in html
    assert '<span class="stat-value">Bills</span>' in html

    # Newest-first: each description appears before the one inserted before it.
    positions = [html.index(d) for d in SEED_DESCRIPTIONS[::-1]]
    assert positions == sorted(positions)

    for cat in db.CATEGORIES:
        assert f'<span class="cat-name">{cat}</span>' in html


def test_profile_for_new_user_shows_zeros(client, empty_user_id):
    login(client, "new@example.com", "pw-123456")
    resp = client.get("/profile")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert "New Person" in html
    assert "₹0.00" in html
    assert '<span class="stat-value">0</span>' in html
    assert "No expenses yet" in html
    assert 'class="cat-row"' not in html
    assert "Demo User" not in html


def test_profile_with_stale_session_logs_out(client, app):
    with client.session_transaction() as sess:
        sess["user_id"] = 9999
    resp = client.get("/profile")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")
