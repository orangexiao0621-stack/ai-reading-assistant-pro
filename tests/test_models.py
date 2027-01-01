import unittest

from src.models import (
    Answer, Chunk, Course, Document, DocumentFormat, EvalCase, EvalRun,
    Evidence, LocationType, MaterialRole, ParseStatus, Topic,
)


class ModelTests(unittest.TestCase):
    def test_course_document_chunk_topic(self):
        course = Course("c1", "数据结构")
        document = Document("d1", course.id, "教材.pdf", DocumentFormat.PDF,
                            MaterialRole.DETAILED_TEXTBOOK, page_count=120)
        topic = Topic("t1", course.id, "链表", exam_frequency=3)
        chunk = Chunk("k1", document.id, "链表由节点组成", LocationType.PAGE, 12,
                      topic_ids=[topic.id])
        self.assertIsNotNone(course.created_at.tzinfo)
        self.assertEqual(document.parse_status, ParseStatus.PENDING)
        self.assertEqual(chunk.topic_ids, [topic.id])

    def test_answer_with_evidence(self):
        evidence = Evidence("k1", "d1", "链表由节点组成", LocationType.PAGE, 12, 0.9)
        answer = Answer("什么是链表？", "链表由节点组成", evidence=[evidence])
        self.assertEqual(answer.evidence[0].location_value, 12)
        self.assertFalse(answer.insufficient_evidence)

    def test_evaluation_models(self):
        case = EvalCase("e1", "什么是链表？", "事实", ["d1"], [12])
        run = EvalRun(case.id, ["d1"], [12], retrieval_hit=True, citation_correct=True)
        self.assertEqual(run.case_id, case.id)
        self.assertTrue(run.retrieval_hit)
        self.assertIsNone(run.no_answer_correct)

    def test_empty_text_rejected(self):
        constructors = [
            lambda: Course("c", "  "),
            lambda: Document("d", "c", "", DocumentFormat.PDF, MaterialRole.NOTES),
            lambda: Chunk("k", "d", "\n", LocationType.PAGE, 1),
            lambda: Topic("t", "c", ""),
            lambda: Answer("", "说明"),
            lambda: EvalCase("e", " ", "事实"),
            lambda: Evidence("k", "d", "", LocationType.PAGE, 1, 0.5),
        ]
        for constructor in constructors:
            with self.subTest(constructor=constructor), self.assertRaises(ValueError):
                constructor()

    def test_numeric_validation(self):
        with self.assertRaises(ValueError):
            Document("d", "c", "书.pdf", DocumentFormat.PDF, MaterialRole.NOTES, page_count=-1)
        with self.assertRaises(ValueError):
            Topic("t", "c", "链表", exam_frequency=-1)
        for score in (-0.1, 1.1, float("nan")):
            with self.subTest(score=score), self.assertRaises(ValueError):
                Evidence("k", "d", "原文", LocationType.PAGE, 1, score)
        for score in (0, 1):
            self.assertEqual(Evidence("k", "d", "原文", LocationType.PAGE, 1, score).relevance_score, score)

    def test_default_lists_are_independent(self):
        first = Chunk("k1", "d", "文本", LocationType.PAGE, 1)
        second = Chunk("k2", "d", "文本", LocationType.PAGE, 2)
        first.topic_ids.append("t1")
        first.heading_path.append("第一章")
        self.assertEqual(second.topic_ids, [])
        self.assertEqual(second.heading_path, [])
        first_answer = Answer("问题", "说明")
        second_answer = Answer("问题", "说明")
        first_answer.evidence.append(Evidence("k", "d", "原文", LocationType.PAGE, 1, 1))
        self.assertEqual(second_answer.evidence, [])
        first_case = EvalCase("e1", "问题", "事实")
        second_case = EvalCase("e2", "问题", "事实")
        first_case.expected_document_ids.append("d")
        self.assertEqual(second_case.expected_document_ids, [])
        first_run, second_run = EvalRun("e1"), EvalRun("e2")
        first_run.actual_locations.append(1)
        self.assertEqual(second_run.actual_locations, [])

    def test_enum_values(self):
        document = Document("d", "c", "书.md", "md", "notes", parse_status="ready")
        self.assertIs(document.format, DocumentFormat.MD)
        self.assertIs(document.role, MaterialRole.NOTES)
        self.assertIs(document.parse_status, ParseStatus.READY)
        with self.assertRaises(ValueError):
            Document("d", "c", "书.txt", "txt", MaterialRole.NOTES)


if __name__ == "__main__":
    unittest.main()
