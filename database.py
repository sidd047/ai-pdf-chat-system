import sqlite3
from datetime import datetime
from typing import List, Dict, Optional

DB_PATH = "pdf_chat_history.db"


def get_connection(db_path: str = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: str = DB_PATH) -> None:
    """Create tables for uploaded PDFs and Q&A search history if they don't exist."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                total_pages INTEGER NOT NULL,
                total_chunks INTEGER NOT NULL,
                uploaded_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS search_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_name TEXT NOT NULL,
                question TEXT NOT NULL,
                answer TEXT NOT NULL,
                matched_pages TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def save_document(filename: str, total_pages: int, total_chunks: int, db_path: str = DB_PATH) -> int:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with get_connection(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO documents (filename, total_pages, total_chunks, uploaded_at) VALUES (?, ?, ?, ?)",
            (filename, total_pages, total_chunks, now),
        )
        conn.commit()
        return cur.lastrowid


def save_search(
    document_name: str,
    question: str,
    answer: str,
    matched_pages: str = "",
    db_path: str = DB_PATH,
) -> int:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO search_history (document_name, question, answer, matched_pages, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (document_name, question, answer, matched_pages, now),
        )
        conn.commit()
        return cur.lastrowid


def get_history(search_query: Optional[str] = None, limit: int = 50, db_path: str = DB_PATH) -> List[Dict]:
    with get_connection(db_path) as conn:
        if search_query and search_query.strip():
            like = f"%{search_query.strip()}%"
            rows = conn.execute(
                """
                SELECT * FROM search_history
                WHERE question LIKE ? OR answer LIKE ? OR document_name LIKE ?
                ORDER BY id DESC LIMIT ?
                """,
                (like, like, like, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM search_history ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]


def get_documents(limit: int = 20, db_path: str = DB_PATH) -> List[Dict]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM documents ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(row) for row in rows]


def clear_history(db_path: str = DB_PATH) -> None:
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM search_history")
        conn.commit()
