import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.db import engine


def test_database_errors_hide_personal_data():
    # Errors end up in the server log.
    with pytest.raises(IntegrityError) as error, engine.begin() as conn:
        conn.execute(text("INSERT INTO users (id, email) VALUES ('1', :email)"), {"email": "private@example.com"})
    assert "private@example.com" not in str(error.value)


def test_a_busy_database_is_worth_waiting_for():
    # With 20 busy runs, some waited longer than the usual 5 seconds for their turn to write. They ended with a 500.
    with engine.connect() as conn:
        assert conn.execute(text("PRAGMA busy_timeout")).scalar() == 30_000
