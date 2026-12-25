import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.db import engine


def test_database_errors_hide_personal_data():
    # Errors end up in the server log.
    with pytest.raises(IntegrityError) as error, engine.begin() as conn:
        conn.execute(text("INSERT INTO users (id, email) VALUES ('1', :email)"), {"email": "private@example.com"})
    assert "private@example.com" not in str(error.value)
