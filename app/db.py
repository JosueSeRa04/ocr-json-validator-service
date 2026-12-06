from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
import sqlite3
from typing import Any, Iterator

DEFAULT_DB_PATH = os.getenv("VALIDATOR_DB_PATH", "ocr_validations.db")


@contextmanager
def get_connection(db_path: str = DEFAULT_DB_PATH) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: str = DEFAULT_DB_PATH) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS document_validations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                folio TEXT,
                rfc_emisor TEXT,
                status TEXT NOT NULL,
                extraction_mode TEXT NOT NULL,
                extracted_json TEXT NOT NULL,
                errors_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )


def folio_exists(folio: str, db_path: str = DEFAULT_DB_PATH) -> bool:
    if not folio:
        return False
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT 1 FROM document_validations WHERE UPPER(folio) = UPPER(?) LIMIT 1",
            (folio,),
        ).fetchone()
        return row is not None


def save_validation(
    folio: str | None,
    rfc_emisor: str | None,
    status: str,
    extraction_mode: str,
    extracted: dict[str, Any],
    errors: list[str],
    db_path: str = DEFAULT_DB_PATH,
) -> int:
    now_iso = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO document_validations
                (folio, rfc_emisor, status, extraction_mode, extracted_json, errors_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                folio,
                rfc_emisor,
                status,
                extraction_mode,
                json.dumps(extracted, ensure_ascii=False),
                json.dumps(errors, ensure_ascii=False),
                now_iso,
            ),
        )
        return int(cur.lastrowid)


def list_validations(only_anomalies: bool = False, db_path: str = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    with get_connection(db_path) as conn:
        sql = "SELECT * FROM document_validations"
        if only_anomalies:
            sql += " WHERE status != 'valid'"
        sql += " ORDER BY id DESC LIMIT 100"
        rows = conn.execute(sql).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["extracted"] = json.loads(d.pop("extracted_json"))
            d["errors"] = json.loads(d.pop("errors_json"))
            out.append(d)
        return out
