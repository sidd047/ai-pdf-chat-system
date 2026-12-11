import json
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
                uploaded_at TEXT NOT NULL,
                chunks_json TEXT,
                pdf_bytes BLOB
            )
            """
        )
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(documents)").fetchall()]
        if "chunks_json" not in cols:
            conn.execute("ALTER TABLE documents ADD COLUMN chunks_json TEXT")
        if "pdf_bytes" not in cols:
            conn.execute("ALTER TABLE documents ADD COLUMN pdf_bytes BLOB")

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


def save_document(
    filename: str,
    total_pages: int,
    total_chunks: int,
    chunks: Optional[List[Dict]] = None,
    pdf_bytes: Optional[bytes] = None,
    db_path: str = DB_PATH,
) -> int:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    chunks_str = json.dumps(chunks) if chunks is not None else None
    with get_connection(db_path) as conn:
        existing = conn.execute(
            "SELECT id FROM documents WHERE filename = ? ORDER BY id DESC LIMIT 1",
            (filename,),
        ).fetchone()
        if existing:
            conn.execute(
                """
                UPDATE documents
                SET total_pages = ?, total_chunks = ?, uploaded_at = ?, chunks_json = ?, pdf_bytes = ?
                WHERE id = ?
                """,
                (total_pages, total_chunks, now, chunks_str, pdf_bytes, existing["id"]),
            )
            conn.commit()
            return existing["id"]

        cur = conn.execute(
            """
            INSERT INTO documents (filename, total_pages, total_chunks, uploaded_at, chunks_json, pdf_bytes)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (filename, total_pages, total_chunks, now, chunks_str, pdf_bytes),
        )
        conn.commit()
        return cur.lastrowid


def get_document_chunks(doc_id: int, db_path: str = DB_PATH) -> List[Dict]:
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT chunks_json FROM documents WHERE id = ?",
            (doc_id,),
        ).fetchone()
        if row and row["chunks_json"]:
            return json.loads(row["chunks_json"])
        return []


def get_document_bytes(doc_id: int, db_path: str = DB_PATH) -> Optional[bytes]:
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT pdf_bytes FROM documents WHERE id = ?",
            (doc_id,),
        ).fetchone()
        if row and row["pdf_bytes"]:
            return bytes(row["pdf_bytes"])
        return None


def get_chunks_by_filenames(filenames_csv: str, db_path: str = DB_PATH) -> List[Dict]:
    names = [n.strip() for n in filenames_csv.split(",") if n.strip()]
    all_chunks: List[Dict] = []
    with get_connection(db_path) as conn:
        for name in names:
            row = conn.execute(
                "SELECT chunks_json FROM documents WHERE filename = ? ORDER BY id DESC LIMIT 1",
                (name,),
            ).fetchone()
            if row and row["chunks_json"]:
                all_chunks.extend(json.loads(row["chunks_json"]))
    return all_chunks


def get_pdfs_by_filenames(filenames_csv: str, db_path: str = DB_PATH) -> Dict[str, bytes]:
    names = [n.strip() for n in filenames_csv.split(",") if n.strip()]
    result: Dict[str, bytes] = {}
    with get_connection(db_path) as conn:
        for name in names:
            row = conn.execute(
                "SELECT pdf_bytes FROM documents WHERE filename = ? ORDER BY id DESC LIMIT 1",
                (name,),
            ).fetchone()
            if row and row["pdf_bytes"]:
                result[name] = bytes(row["pdf_bytes"])
    return result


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


def get_history_for_document(filename: str, limit: int = 30, db_path: str = DB_PATH) -> List[Dict]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT * FROM search_history
            WHERE document_name LIKE ?
            ORDER BY id ASC LIMIT ?
            """,
            (f"%{filename}%", limit),
        ).fetchall()
        return [dict(row) for row in rows]


def get_documents(limit: int = 20, db_path: str = DB_PATH) -> List[Dict]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT id, filename, total_pages, total_chunks, uploaded_at, (chunks_json IS NOT NULL) AS has_chunks FROM documents ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(row) for row in rows]


def clear_history(db_path: str = DB_PATH) -> None:
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM search_history")
        conn.commit()
