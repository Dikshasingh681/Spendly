from datetime import date, timedelta

import pytest

import database.db as db
from database.queries import get_expense_by_id, update_expense

OWNER_EMAIL = "owner@example.com"
OTHER_EMAIL = "other@example.com"
PASSWORD = "secret-pass"

VALID = {
    "amount": "99.00",
    "category": "Bills",
    "date": "2026-11-20",
    "description": "Phone bill",
}


@pytest.fixture
def owner_id(app):
    return db.create_user("Owner", OWNER_EMAIL, PASSWORD)


@pytest.fixture
def other_id(app):
    return db.create_user("Other", OTHER_EMAIL, PASSWORD)


@pytest.fixture
def expense_id(owner_id):
    return db.create_expense(owner_id, 450.0, "Food", "2026-11-01", "Groceries")


@pytest.fixture
def others_expense_id(other_id):
    return db.create_expense(other_id, 75.0, "Transport", "2026-11-02", "Bus pass")


def login(client, email=OWNER_EMAIL):
    client.post("/login", data={"email": email, "password": PASSWORD})


def get_row(expense_id):
    conn = db.get_db()
    try:
        return conn.execute("SELECT * FROM expenses WHERE id = ?", (expense_id,)).fetchone()
    finally:
        conn.close()


def count_rows():
    conn = db.get_db()
    try:
        return conn.execute("SELECT COUNT(*) FROM expenses").fetchone()[0]
    finally:
        conn.close()


# ------------------------------------------------------------------ #
# Unit tests: database/queries.py                                     #
# ------------------------------------------------------------------ #

def test_get_expense_by_id_owner(owner_id, expense_id):
    row = get_expense_by_id(expense_id, owner_id)
    assert row["id"] == expense_id
    assert row["amount"] == 450.0
    assert row["category"] == "Food"
    assert row["date"] == "2026-11-01"
    assert row["description"] == "Groceries"


def test_get_expense_by_id_wrong_user(other_id, expense_id):
    assert get_expense_by_id(expense_id, other_id) is None


def test_get_expense_by_id_missing(owner_id):
    assert get_expense_by_id(9999, owner_id) is None


def test_update_expense_owner(owner_id, expense_id):
    changed = update_expense(expense_id, owner_id, 99.0, "Bills", "2026-11-20", "Phone")
    assert changed == 1
    row = get_row(expense_id)
    assert (row["amount"], row["category"], row["date"], row["description"]) == (
        99.0, "Bills", "2026-11-20", "Phone",
    )


def test_update_expense_wrong_user_changes_nothing(other_id, expense_id):
    assert update_expense(expense_id, other_id, 1.0, "Other", "2026-01-01", None) == 0
    assert get_row(expense_id)["amount"] == 450.0


# ------------------------------------------------------------------ #
# Route tests                                                         #
# ------------------------------------------------------------------ #

def test_get_requires_login(client, expense_id):
    resp = client.get(f"/expenses/{expense_id}/edit")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")


def test_post_requires_login(client, expense_id):
    resp = client.post(f"/expenses/{expense_id}/edit", data=VALID)
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")
    assert get_row(expense_id)["amount"] == 450.0


def test_get_own_expense_prefilled(client, expense_id):
    login(client)
    resp = client.get(f"/expenses/{expense_id}/edit")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert f'action="/expenses/{expense_id}/edit"' in html
    assert 'value="450.00"' in html
    assert 'value="2026-11-01"' in html
    assert 'value="Groceries"' in html
    assert '<option value="Food" selected>' in html
    assert '<option value="Bills" >' in html
    assert "Save Changes" in html


def test_get_other_users_expense_404(client, owner_id, others_expense_id):
    login(client)
    assert client.get(f"/expenses/{others_expense_id}/edit").status_code == 404


def test_get_missing_expense_404(client, owner_id):
    login(client)
    assert client.get("/expenses/9999/edit").status_code == 404


def test_post_valid_updates_and_redirects(client, owner_id, expense_id):
    login(client)
    resp = client.post(f"/expenses/{expense_id}/edit", data=VALID)
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/profile")

    row = get_row(expense_id)
    assert row["user_id"] == owner_id
    assert (row["amount"], row["category"], row["date"], row["description"]) == (
        99.0, "Bills", "2026-11-20", "Phone bill",
    )
    assert count_rows() == 1

    profile = client.get("/profile").get_data(as_text=True)
    assert "Expense updated." in profile
    assert "Phone bill" in profile and "₹99.00" in profile


def test_post_other_users_expense_404(client, owner_id, others_expense_id):
    login(client)
    resp = client.post(f"/expenses/{others_expense_id}/edit", data=VALID)
    assert resp.status_code == 404
    assert get_row(others_expense_id)["amount"] == 75.0


@pytest.mark.parametrize(
    "field, value, message",
    [
        ("amount", "", "Amount must be a number greater than 0."),
        ("amount", "0", "Amount must be a number greater than 0."),
        ("amount", "abc", "Amount must be a number greater than 0."),
        ("category", "Crypto", "Please choose a valid category."),
        ("date", "20-11-2026", "Please enter a valid date."),
        ("date", (date.today() + timedelta(days=1)).isoformat(), "Date cannot be in the future."),
    ],
)
def test_post_invalid_rerenders_with_submitted_values(client, expense_id, field, value, message):
    login(client)
    resp = client.post(f"/expenses/{expense_id}/edit", data={**VALID, field: value})
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert message in html
    # Submitted (not original) values are shown again.
    assert 'value="Phone bill"' in html
    assert 'value="Groceries"' not in html
    assert get_row(expense_id)["amount"] == 450.0


def test_post_without_description_stores_null(client, expense_id):
    login(client)
    resp = client.post(f"/expenses/{expense_id}/edit", data={**VALID, "description": "  "})
    assert resp.status_code == 302
    assert get_row(expense_id)["description"] is None


def test_post_ignores_user_id_in_form(client, owner_id, other_id, expense_id):
    login(client)
    client.post(f"/expenses/{expense_id}/edit", data={**VALID, "user_id": str(other_id)})
    assert get_row(expense_id)["user_id"] == owner_id


def test_profile_rows_have_edit_links(client, owner_id, expense_id):
    db.create_expense(owner_id, 20.0, "Other", "2026-11-03", "Stamps")
    login(client)
    html = client.get("/profile").get_data(as_text=True)
    assert "<th class=\"txn-actions\">Actions</th>" in html
    assert f'href="/expenses/{expense_id}/edit"' in html
    assert html.count('class="txn-action"') == 2
