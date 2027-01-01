import unittest

from src.app import configuration_hint, course_id, location_label, role_label
from src.models import LocationType, MaterialRole


class AppHelpersTests(unittest.TestCase):
    def test_course_id_is_stable(self):
        self.assertEqual(course_id(" 数据结构 "), course_id("数据结构"))
        self.assertEqual(course_id("Ａ  B"), course_id("a b"))
        self.assertNotEqual(course_id("数据结构"), course_id("操作系统"))
        with self.assertRaises(ValueError):
            course_id("  ")

    def test_all_roles_have_chinese_labels(self):
        self.assertEqual([role_label(role) for role in MaterialRole],
                         ["考点表", "精简知识点", "详细教材", "课件", "笔记", "其他"])

    def test_location_labels(self):
        self.assertEqual(location_label(LocationType.PAGE, 3), "第 3 页")
        self.assertEqual(location_label(LocationType.SLIDE, 2), "第 2 张幻灯片")
        self.assertEqual(location_label(LocationType.PARAGRAPH, 4), "第 4 段")
        self.assertEqual(location_label(LocationType.HEADING, "目录"), "标题位置：目录")

    def test_configuration_hint(self):
        self.assertIn("DASHSCOPE_API_KEY", configuration_hint(None))
        self.assertIsNotNone(configuration_hint("  "))
        self.assertIsNone(configuration_hint("configured"))
