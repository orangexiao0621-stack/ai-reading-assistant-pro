"""课程资料的 SQLite 本地存储。"""

from contextlib import contextmanager
from datetime import datetime
import json
import sqlite3

from src.import_pipeline import ImportedDocument
from src.models import Chunk, Course, Document, MaterialRole


class LibraryStore:
    def __init__(self, database_path: str) -> None:
        self.database_path = str(database_path)
        with self._connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS courses (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL, created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS documents (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    course_id TEXT NOT NULL REFERENCES courses(id), id TEXT NOT NULL,
                    filename TEXT NOT NULL, format TEXT NOT NULL, role TEXT NOT NULL,
                    page_count INTEGER, parse_status TEXT NOT NULL, fingerprint TEXT,
                    UNIQUE(course_id, id), UNIQUE(course_id, fingerprint)
                );
                CREATE TABLE IF NOT EXISTS chunks (
                    course_id TEXT NOT NULL, document_id TEXT NOT NULL, id TEXT NOT NULL,
                    text TEXT NOT NULL, location_type TEXT NOT NULL, location_value TEXT NOT NULL,
                    heading_path TEXT NOT NULL, topic_ids TEXT NOT NULL, embedding TEXT,
                    PRIMARY KEY(course_id, id),
                    FOREIGN KEY(course_id, document_id) REFERENCES documents(course_id, id)
                );
            """)

    @contextmanager
    def _connection(self):
        try:
            db = sqlite3.connect(self.database_path)
            try:
                db.row_factory = sqlite3.Row
                db.execute("PRAGMA foreign_keys = ON")
                with db:
                    yield db
            finally:
                db.close()
        except sqlite3.Error:
            raise ValueError("数据库操作失败，请检查数据库路径和资料信息") from None

    def save_course(self, course: Course) -> None:
        with self._connection() as db:
            db.execute("""INSERT INTO courses VALUES (?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET name=excluded.name, created_at=excluded.created_at""",
                (course.id, course.name, course.created_at.isoformat()))

    def list_courses(self) -> list[Course]:
        with self._connection() as db:
            rows = db.execute("SELECT * FROM courses ORDER BY created_at, id")
            return [Course(row["id"], row["name"], datetime.fromisoformat(row["created_at"]))
                    for row in rows]

    def save_imported(self, imported: ImportedDocument) -> bool:
        doc = imported.document
        with self._connection() as db:
            if doc.fingerprint is not None and db.execute(
                "SELECT 1 FROM documents WHERE course_id=? AND fingerprint=?",
                (doc.course_id, doc.fingerprint)).fetchone():
                return False
            db.execute("""INSERT INTO documents
                (course_id,id,filename,format,role,page_count,parse_status,fingerprint)
                VALUES (?,?,?,?,?,?,?,?)""", (doc.course_id, doc.id, doc.filename,
                doc.format.value, doc.role.value, doc.page_count, doc.parse_status.value, doc.fingerprint))
            for chunk in imported.chunks:
                if chunk.document_id != doc.id:
                    raise ValueError("Chunk 资料编号不匹配")
                db.execute("INSERT INTO chunks VALUES (?,?,?,?,?,?,?,?,?)", (
                    doc.course_id, doc.id, chunk.id, chunk.text, chunk.location_type.value,
                    json.dumps(chunk.location_value, ensure_ascii=False),
                    json.dumps(chunk.heading_path, ensure_ascii=False),
                    json.dumps(chunk.topic_ids, ensure_ascii=False),
                    json.dumps(chunk.embedding) if chunk.embedding is not None else None))
        return True

    def list_documents(self, course_id: str) -> list[Document]:
        with self._connection() as db:
            rows = db.execute("SELECT * FROM documents WHERE course_id=? ORDER BY sequence", (course_id,))
            return [Document(id=r["id"], course_id=r["course_id"], filename=r["filename"],
                format=r["format"], role=r["role"], page_count=r["page_count"],
                parse_status=r["parse_status"], fingerprint=r["fingerprint"]) for r in rows]

    def load_chunks(self, course_id: str) -> list[Chunk]:
        with self._connection() as db:
            rows = db.execute("SELECT * FROM chunks WHERE course_id=? ORDER BY rowid", (course_id,))
            return [Chunk(id=r["id"], document_id=r["document_id"], text=r["text"],
                location_type=r["location_type"], location_value=json.loads(r["location_value"]),
                heading_path=json.loads(r["heading_path"]), topic_ids=json.loads(r["topic_ids"]),
                embedding=json.loads(r["embedding"]) if r["embedding"] is not None else None) for r in rows]

    def document_roles(self, course_id: str) -> dict[str, MaterialRole]:
        return {doc.id: doc.role for doc in self.list_documents(course_id)}
