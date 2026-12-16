import pytest

import database.db as db
from app import app as flask_app


@pytest.fixture
def app(tmp_path, monkeypatch):
    """The Flask app wired to a fresh, empty SQLite DB for each test."""
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "test.db"))
    db.init_db()
    flask_app.config["TESTING"] = True
    yield flask_app


@pytest.fixture
def get_users():
    """Return all rows in the users table of the test DB."""
    def _get_users():
        conn = db.get_db()
        try:
            return conn.execute("SELECT * FROM users").fetchall()
        finally:
            conn.close()
    return _get_users
