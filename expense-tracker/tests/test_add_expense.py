from datetime import date, timedelta

import pytest

import database.db as db

EMAIL = "asha@example.com"
PASSWORD = "secret-pass"
TODAY = date.today().isoformat()

VALID = {
    "amount": "249.50",
    "category": "Food",
    "date": TODAY,
    "description": "Lunch",
}


@pytest.fixture
def user_id(app):
    return db.create_user("Asha Verma", EMAIL, PASSWORD)


@pytest.fixture
def logged_in(client, user_id):
    client.post("/login", data={"email": EMAIL, "password": PASSWORD})
    return user_id


def get_expenses():
    conn = db.get_db()
    try:
        return conn.execute("SELECT * FROM expenses").fetchall()
    finally:
        conn.close()


def test_get_requires_login(client):
    resp = client.get("/expenses/add")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")


def test_post_requires_login(client):
    resp = client.post("/expenses/add", data=VALID)
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")
    assert get_expenses() == []


def test_get_renders_form_with_all_categories(client, logged_in):
    resp = client.get("/expenses/add")
    assert resp.status_code == 200
    assert b'action="/expenses/add"' in resp.data
    for c in db.CATEGORIES:
        assert f'<option value="{c}"'.encode() in resp.data
    assert f'value="{TODAY}"'.encode() in resp.data


def test_valid_post_inserts_and_redirects(client, logged_in):
    resp = client.post("/expenses/add", data=VALID)
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/profile")

    rows = get_expenses()
    assert len(rows) == 1
    row = rows[0]
    assert row["user_id"] == logged_in
    assert row["amount"] == 249.5
    assert row["category"] == "Food"
    assert row["date"] == TODAY
    assert row["description"] == "Lunch"

    assert "Expense added." in client.get("/profile").get_data(as_text=True)


def test_amount_is_rounded_to_two_decimals(client, logged_in):
    client.post("/expenses/add", data={**VALID, "amount": "10.456"})
    assert get_expenses()[0]["amount"] == 10.46


@pytest.mark.parametrize("amount", ["0", "-5", "abc", "", "nan", "inf"])
def test_invalid_amount_rejected(client, logged_in, amount):
    resp = client.post("/expenses/add", data={**VALID, "amount": amount})
    assert resp.status_code == 200
    assert b"Amount must be a number greater than 0." in resp.data
    assert b'value="Lunch"' in resp.data
    assert get_expenses() == []


def test_unknown_category_rejected(client, logged_in):
    resp = client.post("/expenses/add", data={**VALID, "category": "Crypto"})
    assert resp.status_code == 200
    assert b"Please choose a valid category." in resp.data
    assert get_expenses() == []


@pytest.mark.parametrize("bad_date", ["", "17-12-2026", "2026-13-40"])
def test_invalid_date_rejected(client, logged_in, bad_date):
    resp = client.post("/expenses/add", data={**VALID, "date": bad_date})
    assert resp.status_code == 200
    assert b"Please enter a valid date." in resp.data
    assert get_expenses() == []


def test_future_date_rejected(client, logged_in):
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    resp = client.post("/expenses/add", data={**VALID, "date": tomorrow})
    assert resp.status_code == 200
    assert b"Date cannot be in the future." in resp.data
    assert get_expenses() == []


def test_long_description_rejected(client, logged_in):
    resp = client.post("/expenses/add", data={**VALID, "description": "x" * 201})
    assert resp.status_code == 200
    assert b"Description must be 200 characters or fewer." in resp.data
    assert get_expenses() == []


def test_empty_description_stored_as_null(client, logged_in):
    client.post("/expenses/add", data={**VALID, "description": "   "})
    assert get_expenses()[0]["description"] is None


def test_user_id_comes_from_session_not_form(client, logged_in):
    client.post("/expenses/add", data={**VALID, "user_id": "999"})
    assert get_expenses()[0]["user_id"] == logged_in
