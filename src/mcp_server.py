"""将课程只读工具注册为本地 MCP 服务。"""

from typing import Annotated

from mcp.server import Extension, MCPServer
from mcp.types import CallToolResult, TextContent, ToolAnnotations
from pydantic import BeforeValidator

from src.embedding import EmbeddingProvider
from src.storage import LibraryStore
from src.tools import (ToolRegistry, _validate_arguments, call_tool, create_list_documents_tool,
                       create_search_materials_tool, create_verify_citations_tool)
from src.trace import ExecutionTrace


def _nonempty_string(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("参数必须为非空字符串")
    return value


def _positive_integer(value):
    if type(value) is not int or value < 1:
        raise ValueError("参数必须为正整数")
    return value


def _string_list(value):
    if not isinstance(value, list) or any(
        not isinstance(item, str) or not item.strip() for item in value
    ):
        raise ValueError("参数必须为非空字符串组成的列表")
    return value


NonemptyString = Annotated[str, BeforeValidator(_nonempty_string)]
PositiveInteger = Annotated[int, BeforeValidator(_positive_integer)]
StringList = Annotated[list[str], BeforeValidator(_string_list)]


class _ChineseArgumentValidation(Extension):
    """在 SDK 转换参数前复用工具规则，返回中文参数错误。"""

    identifier = "org.example/course-arguments"

    def __init__(self, registry: ToolRegistry):
        self.schemas = {spec.name: spec.parameters for spec in registry.list_specs()}

    async def intercept_tool_call(self, params, ctx, call_next):
        if params.name in self.schemas:
            try:
                _validate_arguments(params.arguments or {}, self.schemas[params.name])
            except ValueError as exc:
                return CallToolResult(isError=True, content=[TextContent(text=str(exc))])
        return await call_next(ctx)


def create_mcp_server(store: LibraryStore, embedding_provider: EmbeddingProvider) -> MCPServer:
    """创建服务，使用传入的存储和向量服务，便于离线测试。"""
    registry = ToolRegistry()
    for spec, function in (create_search_materials_tool(store, embedding_provider),
                           create_list_documents_tool(store), create_verify_citations_tool()):
        registry.register(spec, function)

    server = MCPServer("课程资料助手", extensions=[_ChineseArgumentValidation(registry)])
    read_only = ToolAnnotations(read_only_hint=True)

    def invoke(name: str, arguments: dict):
        return call_tool(registry, name, arguments, ExecutionTrace())

    @server.tool(annotations=read_only)
    def search_materials(course_id: NonemptyString, question: NonemptyString,
                         top_k: PositiveInteger = 6) -> list[dict]:
        """混合检索指定课程资料，返回包含原文位置的证据卡。"""
        return invoke("search_materials", {"course_id": course_id, "question": question, "top_k": top_k})

    @server.tool(annotations=read_only)
    def list_documents(course_id: NonemptyString) -> list[dict]:
        """列出指定课程的资料名称、角色和页数。"""
        return invoke("list_documents", {"course_id": course_id})

    @server.tool(annotations=read_only)
    def verify_citations(cited_ids: StringList, available_ids: StringList) -> dict:
        """检查引用编号是否都存在于可用证据编号中。"""
        return invoke("verify_citations", {"cited_ids": cited_ids, "available_ids": available_ids})

    return server
