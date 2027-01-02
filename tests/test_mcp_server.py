"""使用临时数据库和假向量服务测试 MCP 工具。"""

import asyncio
from pathlib import Path
import sys
import unittest
from uuid import uuid4

from mcp import Client, StdioServerParameters
from src.import_pipeline import ImportedDocument
from src.mcp_server import create_mcp_server
from src.models import Chunk, Course, Document, DocumentFormat, LocationType, MaterialRole
from src.storage import LibraryStore


class FakeEmbedding:
    def embed_texts(self, texts):
        return [[1.0, 0.0] for _ in texts]


class McpServerTests(unittest.TestCase):
    def setUp(self):
        database = Path.cwd() / ("test-mcp-" + uuid4().hex + ".db")
        self.database = database
        self.addCleanup(database.unlink, missing_ok=True)
        store = LibraryStore(database)
        store.save_course(Course("c1", "数据结构"))
        document = Document("d1", "c1", "notes.md", DocumentFormat.MD,
                            MaterialRole.CONCISE_NOTES, page_count=2)
        chunk = Chunk("k1", "d1", "KMP 算法", LocationType.PAGE, 1, embedding=[1.0, 0.0])
        store.save_imported(ImportedDocument(document, [chunk]))
        self.server = create_mcp_server(store, FakeEmbedding())

    def test_discovery_and_calls(self):
        async def check():
            tools = await self.server.list_tools()
            self.assertEqual({tool.name for tool in tools},
                             {"search_materials", "list_documents", "verify_citations"})
            self.assertTrue(all(tool.annotations.read_only_hint for tool in tools))
            for name, arguments, expected in (
                ("search_materials", {"course_id": "c1", "question": "KMP"}, "KMP"),
                ("list_documents", {"course_id": "c1"}, "notes.md"),
                ("verify_citations", {"cited_ids": ["E2"], "available_ids": ["E1"]}, "E2"),
            ):
                result = await self.server.call_tool(name, arguments)
                self.assertIn(expected, str(result))
        asyncio.run(check())

    def test_stdio_protocol(self):
        code = (
            "from src.mcp_server import create_mcp_server\n"
            "from src.storage import LibraryStore\n"
            "class Fake:\n"
            " def embed_texts(self, texts): return [[1.0, 0.0] for _ in texts]\n"
            f"create_mcp_server(LibraryStore({str(self.database)!r}), Fake()).run(transport='stdio')\n"
        )

        async def check():
            params = StdioServerParameters(command=sys.executable, args=["-c", code], cwd=Path.cwd())
            async with Client(params) as client:
                tools = await client.list_tools()
                self.assertEqual(len(tools.tools), 3)
                result = await client.call_tool("list_documents", {"course_id": "c1"})
                self.assertIn("notes.md", str(result))
                invalid = await client.call_tool("search_materials", {})
                self.assertTrue(invalid.is_error)
                self.assertIn("缺少必填参数", str(invalid))
        asyncio.run(check())

    def test_invalid_arguments_are_reported_in_chinese(self):
        async def check():
            for name, arguments in (
                ("search_materials", {"course_id": "c1", "question": " ", "top_k": 1}),
                ("search_materials", {"course_id": "c1", "question": "KMP", "top_k": 0}),
                ("list_documents", {"course_id": 1}),
                ("verify_citations", {"cited_ids": [1], "available_ids": []}),
            ):
                try:
                    result = await self.server.call_tool(name, arguments)
                except Exception as exc:
                    self.assertIn("参数必须", str(exc))
                else:
                    self.assertTrue(result.isError)
                    self.assertIn("参数必须", str(result))
        asyncio.run(check())
