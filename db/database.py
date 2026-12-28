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
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

import config
from db.models import Base

_engine = None
_make_session = None


def connect(path: Path | None = None) -> None:
    """Open the database, creating the file and any missing tables. Tests pass a temporary path."""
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

    Base.metadata.create_all(_engine)
    # expire_on_commit=False: rows stay readable after the session closes, so pages can show them.
    _make_session = sessionmaker(_engine, expire_on_commit=False)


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
        # SQLite's own backup command gives a complete copy even if the app is mid-save.
        copy_path = Path(folder) / "job_copilot.db"
        source, copy = sqlite3.connect(_engine.url.database), sqlite3.connect(copy_path)
        source.backup(copy)
        source.close()
        copy.close()
        archive.write(copy_path, "job_copilot.db")
        if config.UPLOADS_DIR.exists():
            for file in sorted(config.UPLOADS_DIR.iterdir()):
                archive.write(file, f"uploads/{file.name}")
    return buffer.getvalue()
