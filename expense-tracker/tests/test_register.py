import pytest
from werkzeug.security import check_password_hash

VALID = {
    "name": "Asha Verma",
    "email": "asha@example.com",
    "password": "secret-pass",
    "confirm_password": "secret-pass",
}


def test_get_register_renders_form(client):
    resp = client.get("/register")
    assert resp.status_code == 200
    assert b'name="confirm_password"' in resp.data
    assert b'action="/register"' in resp.data


def test_valid_registration_creates_user_and_redirects(client, get_users):
    resp = client.post("/register", data=VALID)
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")

    users = get_users()
    assert len(users) == 1
    assert users[0]["name"] == "Asha Verma"
    assert users[0]["email"] == "asha@example.com"

    login_page = client.get("/login")
    assert b"Account created! Please sign in." in login_page.data


def test_mismatched_passwords_rerenders_with_error(client, get_users):
    resp = client.post("/register", data={**VALID, "confirm_password": "other"})
    assert resp.status_code == 200
    assert b"Passwords do not match." in resp.data
    assert b'value="asha@example.com"' in resp.data
    assert get_users() == []


@pytest.mark.parametrize("email", ["asha@example.com", "  ASHA@Example.com "])
def test_duplicate_email_rerenders_with_error(client, get_users, email):
    client.post("/register", data=VALID)
    resp = client.post("/register", data={**VALID, "email": email})
    assert resp.status_code == 200
    assert b"Email already registered." in resp.data
    assert len(get_users()) == 1


@pytest.mark.parametrize("field", ["name", "email", "password", "confirm_password"])
def test_empty_field_rerenders_with_error(client, get_users, field):
    resp = client.post("/register", data={**VALID, field: "   " if field in ("name", "email") else ""})
    assert resp.status_code == 200
    assert b"All fields are required." in resp.data
    assert get_users() == []


def test_password_is_stored_hashed(client, get_users):
    client.post("/register", data=VALID)
    stored = get_users()[0]["password_hash"]
    assert stored != VALID["password"]
    assert check_password_hash(stored, VALID["password"])


def test_repeated_submission_creates_one_user(client, get_users):
    client.post("/register", data=VALID)
    client.post("/register", data=VALID)
    assert len(get_users()) == 1


def test_unsupported_method_returns_405(client):
    assert client.put("/register").status_code == 405
