"""前端靜態檔的寫法規則中，eslint 管不到 HTML 的部分。"""

from html.parser import HTMLParser
from pathlib import Path

INDEX_HTML = Path(__file__).resolve().parent.parent / "app" / "static" / "index.html"


class _InlineHandlerFinder(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.found: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for name, _ in attrs:
            if name.startswith("on"):
                self.found.append(f"<{tag} {name}> line {self.getpos()[0]}")


def test_index_html_has_no_inline_event_handlers() -> None:
    finder = _InlineHandlerFinder()
    finder.feed(INDEX_HTML.read_text(encoding="utf-8"))
    assert finder.found == []
