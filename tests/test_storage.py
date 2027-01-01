import unittest
from pathlib import Path
from uuid import uuid4

from src.import_pipeline import ImportedDocument
from src.models import Chunk, Course, Document, DocumentFormat, LocationType, MaterialRole
from src.storage import LibraryStore


def make_import(course_id="c1"):
    doc = Document("d1", course_id, "notes.md", DocumentFormat.MD,
                   MaterialRole.CONCISE_NOTES, fingerprint="hash")
    chunk = Chunk("k1", "d1", "线性代数", LocationType.HEADING, "section-1",
                  ["第一章"], ["t1"], [0.2, 0.8])
    return ImportedDocument(doc, [chunk])


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = Path.cwd() / ("test-temp-" + uuid4().hex)
        self.temp.mkdir()
        self.addCleanup(self.temp.rmdir)
        self.addCleanup((self.temp / "test.db").unlink, missing_ok=True)
        self.store = LibraryStore(self.temp / "test.db")
        self.store.save_course(Course("c1", "课程一"))

    def test_round_trip_and_roles(self):
        imported = make_import()
        self.assertTrue(self.store.save_imported(imported))
        reopened = LibraryStore(self.store.database_path)
        self.assertEqual(reopened.list_documents("c1"), [imported.document])
        self.assertEqual(reopened.load_chunks("c1"), imported.chunks)
        self.assertEqual(reopened.document_roles("c1"), {"d1": MaterialRole.CONCISE_NOTES})

    def test_list_courses(self):
        self.store.save_course(Course("c2", "课程二"))
        self.assertEqual({course.id: course.name for course in self.store.list_courses()},
                         {"c1": "课程一", "c2": "课程二"})

    def test_dedup_and_course_isolation(self):
        self.assertTrue(self.store.save_imported(make_import()))
        self.assertFalse(self.store.save_imported(make_import()))
        self.store.save_course(Course("c2", "课程二"))
        self.assertTrue(self.store.save_imported(make_import("c2")))
        self.assertEqual(len(self.store.load_chunks("c1")), 1)
        self.assertEqual(len(self.store.load_chunks("c2")), 1)

    def test_transaction_rolls_back(self):
        imported = make_import()
        imported.chunks[0].document_id = "wrong"
        with self.assertRaises(ValueError):
            self.store.save_imported(imported)
        self.assertEqual(self.store.list_documents("c1"), [])
