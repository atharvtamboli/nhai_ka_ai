"""Hold extracted candidate rows until a reviewer assembles them into an audit."""

from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from uuid import uuid4


def _connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(db_path)
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS package_drafts (
            id TEXT PRIMARY KEY,
            created_at TEXT NOT NULL,
            payload TEXT NOT NULL,
            run_id TEXT
        )
        """
    )
    return db


def save(db_path: Path, payload: dict) -> str:
    draft_id = uuid4().hex
    created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with closing(_connect(db_path)) as db, db:
        db.execute("INSERT INTO package_drafts (id, created_at, payload) VALUES (?, ?, ?)",
                   (draft_id, created_at, json.dumps(payload)))
    return draft_id


def load(db_path: Path, draft_id: str) -> dict | None:
    with closing(_connect(db_path)) as db:
        row = db.execute("SELECT created_at, payload, run_id FROM package_drafts WHERE id = ?",
                         (draft_id,)).fetchone()
    if row is None:
        return None
    return {"id": draft_id, "created_at": row[0], "run_id": row[2], **json.loads(row[1])}


def set_run(db_path: Path, draft_id: str, run_id: str, included: list[str]) -> None:
    """Record the audit a draft produced and which of its tables went into it."""
    with closing(_connect(db_path)) as db, db:
        row = db.execute("SELECT payload FROM package_drafts WHERE id = ? AND run_id IS NULL",
                         (draft_id,)).fetchone()
        if row:
            payload = json.dumps({**json.loads(row[0]), "included": included})
            db.execute("UPDATE package_drafts SET run_id = ?, payload = ? WHERE id = ?",
                       (run_id, payload, draft_id))
