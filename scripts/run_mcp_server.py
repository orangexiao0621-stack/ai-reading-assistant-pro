"""以标准输入输出启动课程资料 MCP 服务。"""

from pathlib import Path
import sys

project_root = Path(__file__).resolve().parents[1]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from src.app import load_local_env
from src.embedding import QwenEmbeddingProvider
from src.mcp_server import create_mcp_server
from src.storage import LibraryStore


def main() -> None:
    load_local_env()
    database = project_root / "data" / "library.db"
    database.parent.mkdir(parents=True, exist_ok=True)
    store = LibraryStore(database)
    provider = QwenEmbeddingProvider()
    create_mcp_server(store, provider).run(transport="stdio")


if __name__ == "__main__":
    main()
