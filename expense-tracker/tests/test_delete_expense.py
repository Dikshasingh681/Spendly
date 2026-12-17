import pytest

import app as app_module
import database.db as db
from database.queries import delete_expense

OWNER_EMAIL = "owner@example.com"
OTHER_EMAIL = "other@example.com"
PASSWORD = "secret-pass"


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


def row_exists(expense_id):
    conn = db.get_db()
    try:
        return conn.execute(
            "SELECT 1 FROM expenses WHERE id = ?", (expense_id,)
        ).fetchone() is not None
    finally:
        conn.close()


# ------------------------------------------------------------------ #
# Unit tests: database/queries.py                                     #
# ------------------------------------------------------------------ #

def test_delete_expense_owner_removes_row(owner_id, expense_id):
    assert delete_expense(expense_id, owner_id) == 1
    assert not row_exists(expense_id)


def test_delete_expense_wrong_user_keeps_row(other_id, expense_id):
    assert delete_expense(expense_id, other_id) == 0
    assert row_exists(expense_id)


def test_delete_expense_missing_is_noop(owner_id, expense_id):
    assert delete_expense(9999, owner_id) == 0
    assert row_exists(expense_id)


def test_route_name_not_shadowed_by_helper():
    # The query helper shares its name with the view; app.py must import it
    # under an alias so the Flask view keeps working.
    assert app_module.app.view_functions["delete_expense"] is app_module.delete_expense
    assert app_module.delete_expense is not delete_expense


# ------------------------------------------------------------------ #
# Route tests                                                         #
# ------------------------------------------------------------------ #

def test_post_requires_login(client, expense_id):
    resp = client.post(f"/expenses/{expense_id}/delete")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")
    assert row_exists(expense_id)


def test_post_own_expense_deletes_and_redirects(client, owner_id, expense_id):
    keep_id = db.create_expense(owner_id, 20.0, "Other", "2026-11-03", "Stamps")
    login(client)
    resp = client.post(f"/expenses/{expense_id}/delete")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/profile")
    assert not row_exists(expense_id)
    assert row_exists(keep_id)

    html = client.get("/profile").get_data(as_text=True)
    assert "Expense deleted." in html
    assert "Groceries" not in html
    assert "₹20.00" in html


def test_post_other_users_expense_404(client, owner_id, others_expense_id):
    login(client)
    assert client.post(f"/expenses/{others_expense_id}/delete").status_code == 404
    assert row_exists(others_expense_id)


def test_post_missing_expense_404(client, owner_id):
    login(client)
    assert client.post("/expenses/9999/delete").status_code == 404


def test_post_twice_second_is_404(client, expense_id):
    login(client)
    assert client.post(f"/expenses/{expense_id}/delete").status_code == 302
    assert client.post(f"/expenses/{expense_id}/delete").status_code == 404


@pytest.mark.parametrize("logged_in", [False, True])
def test_get_is_405(client, expense_id, logged_in):
    if logged_in:
        login(client)
    assert client.get(f"/expenses/{expense_id}/delete").status_code == 405
    assert row_exists(expense_id)


def test_profile_rows_have_edit_and_delete(client, owner_id, expense_id):
    login(client)
    html = client.get("/profile").get_data(as_text=True)
    assert f'href="/expenses/{expense_id}/edit"' in html
    assert f'action="/expenses/{expense_id}/delete"' in html
    assert 'data-confirm="Delete this expense?"' in html
    assert 'class="btn-delete"' in html
