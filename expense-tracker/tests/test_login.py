import pytest

import database.db as db

EMAIL = "asha@example.com"
PASSWORD = "secret-pass"


@pytest.fixture
def user(app):
    """A registered user in the test DB."""
    user_id = db.create_user("Asha Verma", EMAIL, PASSWORD)
    return {"id": user_id, "name": "Asha Verma"}


def login(client, email=EMAIL, password=PASSWORD):
    return client.post("/login", data={"email": email, "password": password})


def test_get_login_renders_form(client):
    resp = client.get("/login")
    assert resp.status_code == 200
    assert b'action="/login"' in resp.data
    assert b'name="password"' in resp.data


def test_valid_login_sets_session_and_redirects(client, user):
    resp = login(client)
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/profile")

    with client.session_transaction() as sess:
        assert dict(sess) == {"user_id": user["id"], "user_name": "Asha Verma"}


def test_navbar_shows_user_and_sign_out_when_logged_in(client, user):
    login(client)
    page = client.get("/terms")
    assert b"Asha Verma" in page.data
    assert b"Sign out" in page.data
    assert b"Get started" not in page.data


def test_login_ignores_email_case_and_whitespace(client, user):
    resp = login(client, email="  Asha@Example.COM ")
    assert resp.status_code == 302


def test_wrong_password_shows_generic_error(client, user):
    resp = login(client, password="wrong")
    assert resp.status_code == 200
    assert b"Invalid email or password." in resp.data
    assert f'value="{EMAIL}"'.encode() in resp.data
    with client.session_transaction() as sess:
        assert "user_id" not in sess


def test_unknown_email_shows_same_generic_error(client, user):
    resp = login(client, email="nobody@example.com")
    assert resp.status_code == 200
    assert b"Invalid email or password." in resp.data


@pytest.mark.parametrize("email,password", [("", PASSWORD), (EMAIL, ""), ("", "")])
def test_empty_fields_show_validation_error(client, user, email, password):
    resp = login(client, email=email, password=password)
    assert resp.status_code == 200
    assert b"Email and password are required." in resp.data
    with client.session_transaction() as sess:
        assert "user_id" not in sess


def test_login_page_redirects_when_already_logged_in(client, user):
    login(client)
    resp = client.get("/login")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/profile")


def test_logout_clears_session_and_shows_message(client, user):
    login(client)
    resp = client.get("/logout")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/")

    with client.session_transaction() as sess:
        assert "user_id" not in sess

    landing = client.get("/")
    assert b"You have been signed out." in landing.data
    assert b"Sign in" in landing.data
    assert b"Sign out" not in landing.data


def test_logout_when_logged_out_does_not_error(client):
    resp = client.get("/logout")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/")


def test_registration_success_message_shown_once_on_login(client):
    client.post(
        "/register",
        data={
            "name": "Asha Verma",
            "email": EMAIL,
            "password": PASSWORD,
            "confirm_password": PASSWORD,
        },
    )
    page = client.get("/login")
    assert page.data.count(b"Account created! Please sign in.") == 1
