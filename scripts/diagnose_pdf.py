"""诊断大 PDF 为什么解析失败：只读检查，不导入、不向量化、不花钱。"""

from pathlib import Path

import fitz

PDF_PATH = Path(__file__).resolve().parents[1] / "data" / "samples" / "data-structures" / "数据结构图书.pdf"


def main() -> None:
    print("文件：", PDF_PATH.name)
    print("大小 MB：", round(PDF_PATH.stat().st_size / 1024 / 1024, 1))
    try:
        document = fitz.open(PDF_PATH)
    except Exception as error:
        print("打开失败：", type(error).__name__, error)
        return
    print("页数：", document.page_count)
    print("需要密码：", document.needs_pass)
    print("已加密：", document.is_encrypted)
    total_chars = 0
    empty_pages = 0
    for index in range(document.page_count):
        text = document.load_page(index).get_text().strip()
        total_chars += len(text)
        if not text:
            empty_pages += 1
    print("可提取文字总字数：", total_chars)
    print("无文字页数：", empty_pages)
    print("诊断完成")


if __name__ == "__main__":
    main()
