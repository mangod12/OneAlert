"""Older databases get the session/lockout columns added without data loss."""
import sqlalchemy as sa

from backend.database.ensure_columns import ensure_user_security_columns


def test_adds_missing_columns_once_and_keeps_rows():
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(sa.text("CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR)"))
        conn.execute(sa.text("INSERT INTO users (email) VALUES ('a@example.com')"))
        added = ensure_user_security_columns(conn)
        assert set(added) == {"session_version", "failed_login_count", "locked_until"}
        assert ensure_user_security_columns(conn) == []
        row = conn.execute(sa.text("SELECT email, session_version, failed_login_count, locked_until FROM users")).one()
        assert tuple(row) == ("a@example.com", 0, 0, None)


def test_no_users_table_is_a_noop():
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        assert ensure_user_security_columns(conn) == []
