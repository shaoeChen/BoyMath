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


STATIC_DIR = INDEX_HTML.parent


def test_index_html_loads_figure_script_and_version_bumped() -> None:
    html = INDEX_HTML.read_text(encoding="utf-8")

    assert '<script src="/figure.js?v=' in html
    assert html.index("/figure.js?") < html.index("/app.js?")
    assert "app.js?v=20261212-1" not in html


def test_figure_rendering_uses_theme_variables_not_hardcoded_black() -> None:
    sources = {
        name: (STATIC_DIR / name).read_text(encoding="utf-8") for name in ("figure.js", "app.css")
    }
    for name, text in sources.items():
        lowered = text.lower()
        assert "#000" not in lowered, name
        assert "black" not in lowered, name
    css = sources["app.css"]
    assert "--figure-ink:" in css
    assert "stroke: var(--figure-ink)" in css
    assert "stroke: var(--figure-hatch)" in css
    assert "fill: var(--figure-ink)" in css
