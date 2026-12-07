"""Add late columns to databases that were created before they existed.

create_all never alters an existing table, and SQLite installs do not run Alembic,
so a persistent SQLite file from an older release would miss these columns and
fail every login. This adds only what is missing and never rewrites data.
"""

import sqlalchemy as sa

_USER_COLUMNS = {
    "session_version": "INTEGER NOT NULL DEFAULT 0",
    "failed_login_count": "INTEGER NOT NULL DEFAULT 0",
    "locked_until": "TIMESTAMP",
}


def ensure_user_security_columns(sync_conn) -> list[str]:
    """Add missing session and lockout columns to users; returns the names added."""
    inspector = sa.inspect(sync_conn)
    if "users" not in inspector.get_table_names():
        return []
    existing = {column["name"] for column in inspector.get_columns("users")}
    added = []
    for name, ddl in _USER_COLUMNS.items():
        if name not in existing:
            sync_conn.execute(sa.text(f"ALTER TABLE users ADD COLUMN {name} {ddl}"))
            added.append(name)
    return added
