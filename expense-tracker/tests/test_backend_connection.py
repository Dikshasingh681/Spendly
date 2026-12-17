from datetime import date

import pytest

import app as app_module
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


# ------------------------------------------------------------------ #
# Step 6: date-range filter                                           #
# ------------------------------------------------------------------ #

FILTER_EMAIL = "filter@example.com"
FILTER_PASSWORD = "pw-123456"


@pytest.fixture
def dated_user_id(app):
    """A user with expenses on fixed dates spanning three months."""
    uid = db.create_user("Filter User", FILTER_EMAIL, FILTER_PASSWORD)
    add_expense(uid, 100, "Food", on="2026-10-15", description="October lunch")
    add_expense(uid, 200, "Bills", on="2026-11-01", description="November rent")
    add_expense(uid, 300, "Food", on="2026-11-30", description="November dinner")
    add_expense(uid, 400, "Health", on="2026-12-10", description="December meds")
    return uid


@pytest.fixture
def fixed_today(monkeypatch):
    monkeypatch.setattr(app_module, "current_date", lambda: date(2026, 12, 17))
    return date(2026, 12, 17)


def test_filter_bounds_are_inclusive(dated_user_id):
    stats = get_summary_stats(dated_user_id, date_from="2026-11-01", date_to="2026-11-30")
    assert stats == {"total_spent": 500.0, "transaction_count": 2, "top_category": "Food"}
    txns = get_recent_transactions(dated_user_id, date_from="2026-11-01", date_to="2026-11-30")
    assert [t["description"] for t in txns] == ["November dinner", "November rent"]


def test_filter_needs_both_bounds(dated_user_id):
    # A single bound is ignored: same as unfiltered (Step 5 behaviour).
    assert get_summary_stats(dated_user_id, date_from="2026-12-01")["transaction_count"] == 4
    assert get_summary_stats(dated_user_id, date_to="2026-10-31")["transaction_count"] == 4


def test_filter_breakdown_pct_sums_to_100(dated_user_id):
    breakdown = get_category_breakdown(dated_user_id, date_from="2026-11-01", date_to="2026-12-31")
    assert [c["name"] for c in breakdown] == ["Health", "Food", "Bills"]
    assert sum(c["pct"] for c in breakdown) == 100


def test_filter_empty_range(dated_user_id):
    args = {"date_from": "2025-01-01", "date_to": "2025-01-31"}
    assert get_summary_stats(dated_user_id, **args) == {
        "total_spent": 0, "transaction_count": 0, "top_category": "—",
    }
    assert get_recent_transactions(dated_user_id, **args) == []
    assert get_category_breakdown(dated_user_id, **args) == []


def test_filter_never_includes_other_users(dated_user_id, empty_user_id):
    add_expense(empty_user_id, 999, "Food", on="2026-11-15")
    stats = get_summary_stats(dated_user_id, date_from="2026-11-01", date_to="2026-11-30")
    assert stats["total_spent"] == 500.0


def test_months_ago_handles_year_and_month_end():
    assert app_module.months_ago(date(2026, 12, 17), 3) == date(2026, 9, 17)
    assert app_module.months_ago(date(2026, 2, 10), 6) == date(2025, 8, 10)
    assert app_module.months_ago(date(2026, 5, 31), 3) == date(2026, 2, 28)


def test_profile_filter_requires_login(client):
    resp = client.get("/profile?date_from=2026-11-01&date_to=2026-11-30")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")


def test_profile_custom_range(client, dated_user_id, fixed_today):
    login(client, FILTER_EMAIL, FILTER_PASSWORD)
    html = client.get("/profile?date_from=2026-11-01&date_to=2026-11-30").get_data(as_text=True)
    assert "₹500.00" in html
    assert '<span class="stat-value">2</span>' in html
    assert "November rent" in html and "November dinner" in html
    assert "October lunch" not in html and "December meds" not in html
    # Inputs reflect the active range; custom form highlighted, no preset active.
    assert 'value="2026-11-01"' in html and 'value="2026-11-30"' in html
    assert 'class="filter-custom is-active"' in html
    assert "filter-preset is-active" not in html


def test_profile_malformed_date_falls_back_silently(client, dated_user_id, fixed_today):
    login(client, FILTER_EMAIL, FILTER_PASSWORD)
    resp = client.get("/profile?date_from=not-a-date&date_to=2026-11-30")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "₹1,000.00" in html
    assert "Start date must be before end date." not in html


def test_profile_reversed_range_flashes_and_falls_back(client, dated_user_id, fixed_today):
    login(client, FILTER_EMAIL, FILTER_PASSWORD)
    resp = client.get("/profile?date_from=2026-12-10&date_to=2026-11-01")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Start date must be before end date." in html
    assert "₹1,000.00" in html


def test_profile_empty_range_shows_zeros(client, dated_user_id, fixed_today):
    login(client, FILTER_EMAIL, FILTER_PASSWORD)
    html = client.get("/profile?date_from=2025-01-01&date_to=2025-01-31").get_data(as_text=True)
    assert "₹0.00" in html
    assert '<span class="stat-value">0</span>' in html
    assert 'class="cat-row"' not in html


def test_profile_presets(client, dated_user_id, fixed_today):
    login(client, FILTER_EMAIL, FILTER_PASSWORD)
    html = client.get("/profile").get_data(as_text=True)
    assert 'href="/profile?date_from=2026-12-01&amp;date_to=2026-12-17"' in html
    assert 'href="/profile?date_from=2026-09-17&amp;date_to=2026-12-17"' in html
    assert 'href="/profile?date_from=2026-06-17&amp;date_to=2026-12-17"' in html
    # No params: All Time is the active preset and everything is shown.
    assert 'aria-current="true">All Time' in html
    assert "₹1,000.00" in html

    html = client.get("/profile?date_from=2026-12-01&date_to=2026-12-17").get_data(as_text=True)
    assert 'aria-current="true">This Month' in html
    assert "₹400.00" in html
    assert 'class="filter-custom is-active"' not in html
