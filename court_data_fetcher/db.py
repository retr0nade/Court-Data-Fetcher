import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime


DB_PATH = os.path.join(os.path.dirname(__file__), "court_data.sqlite3")


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def db_session():
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with db_session() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS queries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                case_type TEXT NOT NULL,
                case_number TEXT NOT NULL,
                filing_year INTEGER NOT NULL,
                raw_html TEXT,
                created_at TEXT NOT NULL
            )
            """
        )


def log_query(case_type: str, case_number: str, filing_year: int, raw_html: str) -> None:
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO queries (case_type, case_number, filing_year, raw_html, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (case_type, case_number, filing_year, raw_html, datetime.utcnow().isoformat(timespec="seconds")),
        )


