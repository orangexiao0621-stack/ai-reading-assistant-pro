"""供后续工作流复用的课程工具与调用入口。"""

from dataclasses import dataclass
from datetime import datetime, timezone
from time import perf_counter
from typing import Callable

from src.embedding import EmbeddingProvider
from src.hybrid_retrieval import search_hybrid
from src.storage import LibraryStore
from src.trace import ExecutionTrace, TraceStep


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict


class ToolRegistry:
    def __init__(self):
        self._tools = {}

    def register(self, spec: ToolSpec, function: Callable) -> None:
        if spec.name in self._tools:
            raise ValueError("工具名称已注册")
        self._tools[spec.name] = (spec, function)

    def get(self, name: str) -> Callable:
        if name not in self._tools:
            raise _ArgumentError("未知工具")
        return self._tools[name][1]

    def list_specs(self) -> list[ToolSpec]:
        return [spec for spec, _ in self._tools.values()]


def _parameters(properties: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": properties, "required": required,
            "additionalProperties": False}


def create_search_materials_tool(store: LibraryStore, embedding_provider: EmbeddingProvider):
    spec = ToolSpec("search_materials", "混合检索课程资料并返回证据卡", _parameters({
        "course_id": {"type": "string", "minLength": 1},
        "question": {"type": "string", "minLength": 1},
        "top_k": {"type": "integer", "minimum": 1, "default": 6},
    }, ["course_id", "question"]))

    def search_materials(course_id: str, question: str, top_k: int = 6) -> list[dict]:
        chunks = store.load_chunks(course_id)
        results = search_hybrid(question, chunks, embedding_provider, top_k=top_k,
                                candidate_k=max(20, top_k))
        documents = {doc.id: doc for doc in store.list_documents(course_id)}
        maximum = max((item.score for item in results), default=0)
        cards = []
        for index, item in enumerate(results, 1):
            chunk = item.chunk
            doc = documents[chunk.document_id]
            cards.append({"evidence_id": f"E{index}", "filename": doc.filename,
                          "role": doc.role.value,
                          "location": {"type": chunk.location_type.value, "value": chunk.location_value},
                          "excerpt": chunk.text, "relevance": item.score / maximum if maximum else 0.0})
        return cards

    return spec, search_materials


def create_list_documents_tool(store: LibraryStore):
    spec = ToolSpec("list_documents", "列出课程资料的文件名、角色和页数", _parameters({
        "course_id": {"type": "string", "minLength": 1},
    }, ["course_id"]))

    def list_documents(course_id: str) -> list[dict]:
        return [{"filename": doc.filename, "role": doc.role.value, "page_count": doc.page_count}
                for doc in store.list_documents(course_id)]

    return spec, list_documents


def create_verify_citations_tool():
    ids = {"type": "array", "items": {"type": "string", "minLength": 1}}
    spec = ToolSpec("verify_citations", "检查引用编号是否在可用证据中", _parameters({
        "cited_ids": ids, "available_ids": ids,
    }, ["cited_ids", "available_ids"]))

    def verify_citations(cited_ids: list[str], available_ids: list[str]) -> dict:
        available = set(available_ids)
        invalid = [key for key in cited_ids if key not in available]
        return {"valid": not invalid, "invalid_ids": invalid}

    return spec, verify_citations


class _ArgumentError(ValueError):
    pass


def _validate_value(value, schema: dict, name: str) -> None:
    kind = schema["type"]
    if kind == "string":
        if not isinstance(value, str) or len(value.strip()) < schema.get("minLength", 0):
            raise _ArgumentError(f"参数 {name} 必须为非空字符串")
    elif kind == "integer":
        if type(value) is not int or value < schema.get("minimum", value):
            raise _ArgumentError(f"参数 {name} 必须为符合下限的整数")
    elif kind == "array":
        if not isinstance(value, list):
            raise _ArgumentError(f"参数 {name} 必须为列表")
        for item in value:
            _validate_value(item, schema["items"], name)
    else:
        raise _ArgumentError("不支持的参数类型")


def _validate_arguments(arguments, schema: dict) -> None:
    if not isinstance(arguments, dict):
        raise _ArgumentError("工具参数必须为字典")
    properties = schema["properties"]
    if any(key not in arguments for key in schema.get("required", [])):
        raise _ArgumentError("缺少必填参数")
    if any(key not in properties for key in arguments):
        raise _ArgumentError("存在未知参数")
    for key, value in arguments.items():
        _validate_value(value, properties[key], key)


def call_tool(registry: ToolRegistry, name: str, arguments: dict, trace: ExecutionTrace):
    started_at = datetime.now(timezone.utc).isoformat()
    start = perf_counter()
    status, error = "failed", None
    try:
        function = registry.get(name)
        spec = next(spec for spec in registry.list_specs() if spec.name == name)
        _validate_arguments(arguments, spec.parameters)
        result = function(**arguments)
        status = "success"
        return result
    except _ArgumentError as exc:
        error = str(exc)
        raise ValueError(error) from None
    except Exception as exc:
        # 外部异常可能包含调用数据，轨迹只保存异常类型。
        error = f"工具调用失败（{type(exc).__name__}）"
        raise ValueError(error) from None
    finally:
        trace.add_step(TraceStep(len(trace.steps) + 1, name,
            arguments if isinstance(arguments, dict) else {}, status, started_at,
            (perf_counter() - start) * 1000, error))
