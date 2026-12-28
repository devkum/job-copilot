"""
db/database.py: opens the database file and hands out "sessions".

A session is one short conversation with the database. Always use it like this:

    with session_scope() as session:
        session.add(...)

If everything inside works, the changes are saved together. If anything fails,
none of them are, so the database can't end up half changed.
"""

import io
import sqlite3
import tempfile
import zipfile
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import Session, sessionmaker

import config
from db.models import Base

_engine = None
_make_session = None


def connect(path: Path | None = None) -> None:
    """Open the database, creating the file and anything missing from it. Tests pass a temporary path."""
    global _engine, _make_session
    if _engine is not None:
        _engine.dispose()
    path = Path(path or config.DATABASE_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    _engine = create_engine(f"sqlite:///{path}")

    @event.listens_for(_engine, "connect")
    def turn_on_link_checks(connection, _record):
        # SQLite ignores broken links between tables unless you ask it not to.
        connection.execute("PRAGMA foreign_keys=ON")

    _add_missing_columns(path)
    Base.metadata.create_all(_engine)
    for table in Base.metadata.sorted_tables:
        for index in table.indexes:                # an index makes looking rows up by that column fast
            index.create(_engine, checkfirst=True)
    # expire_on_commit=False: rows stay readable after the session closes, so pages can show them.
    _make_session = sessionmaker(_engine, expire_on_commit=False)


def _add_missing_columns(path: Path) -> None:
    """
    Bring a database from an earlier version of the app up to date. Nothing in it is changed or removed:
    new columns are added next to the old ones, after a copy of the file is put in data/backups.
    """
    there = inspect(_engine)
    missing = []
    for table in Base.metadata.sorted_tables:
        if there.has_table(table.name):
            existing = {column["name"] for column in there.get_columns(table.name)}
            missing += [(table, column) for column in table.columns if column.name not in existing]
    if not missing:
        return

    folder = path.parent / "backups"
    folder.mkdir(exist_ok=True)
    _copy_database(path, folder / f"before-update-{datetime.now():%Y-%m-%d-%H%M%S}.db")
    with _engine.begin() as connection:
        for table, column in missing:
            line = f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" {column.type.compile(_engine.dialect)}'
            if not column.nullable:
                # Rows that are already there need a value, so they get the column's normal starting value.
                start = column.default.arg
                line += " NOT NULL DEFAULT " + (f"'{start}'" if isinstance(start, str) else str(start))
            connection.execute(text(line))


def _copy_database(source_path, copy_path: Path) -> None:
    """SQLite's own backup command gives a complete copy even if the app is mid-save."""
    source, copy = sqlite3.connect(source_path), sqlite3.connect(copy_path)
    source.backup(copy)
    source.close()
    copy.close()


@contextmanager
def session_scope():
    if _make_session is None:
        connect()
    session: Session = _make_session()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def backup_zip() -> bytes:
    """A zip holding a safe copy of the database and every uploaded file."""
    if _engine is None:
        connect()
    buffer = io.BytesIO()
    with tempfile.TemporaryDirectory() as folder, zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        copy_path = Path(folder) / "job_copilot.db"
        _copy_database(_engine.url.database, copy_path)
        archive.write(copy_path, "job_copilot.db")
        if config.UPLOADS_DIR.exists():
            for file in sorted(config.UPLOADS_DIR.iterdir()):
                archive.write(file, f"uploads/{file.name}")
    return buffer.getvalue()
