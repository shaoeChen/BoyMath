"""文件與驗證腳本的機械檢查：AGENTS.md、TECHSTACKS.md 與 verify 伺服器 port。"""

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERIFY_DIR = ROOT / "verify"
TECHSTACKS = ROOT / "docs" / "TECHSTACKS.md"
AT_PATH = re.compile(r"`@([A-Za-z0-9_./-]+)`")
SERVE_PORT = re.compile(r"port=\((\d+) if NO_TTS else (\d+)\)|port=(\d+)")


def test_agents_md_stays_within_200_lines():
    lines = (ROOT / "AGENTS.md").read_text(encoding="utf-8").splitlines()
    assert len(lines) <= 200


def test_every_at_path_reference_exists():
    text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    missing = [p for p in AT_PATH.findall(text) if not (ROOT / p).exists()]
    assert missing == []


def _verified_files(pattern: str) -> list[str]:
    """列出符合 pattern 的 verify 檔案（相對路徑，用 / 分隔）。"""
    return sorted(
        str(path.relative_to(ROOT)).replace("\\", "/") for path in VERIFY_DIR.rglob(pattern)
    )


def test_verify_servers_have_unique_ports():
    seen: dict[int, str] = {}
    duplicates: list[str] = []
    for name in _verified_files("*.py"):
        if "serve" not in Path(name).name:
            continue
        text = (ROOT / name).read_text(encoding="utf-8")
        for match in SERVE_PORT.finditer(text):
            for group in match.groups():
                if not group:
                    continue
                port = int(group)
                if port in seen:
                    duplicates.append(f"{port}: {seen[port]} <-> {name}")
                else:
                    seen[port] = name
    assert duplicates == []


def test_every_verify_flow_is_listed_in_techstacks():
    text = TECHSTACKS.read_text(encoding="utf-8")
    flows = set(_verified_files("*_flow.py")) | set(_verified_files("flow.py"))
    flows.add("verify/flow.js")
    missing = sorted(path for path in flows if path not in text)
    assert missing == []


def test_every_verify_server_is_listed_in_techstacks():
    text = TECHSTACKS.read_text(encoding="utf-8")
    servers = [path for path in _verified_files("serve*.py")]
    missing = [path for path in servers if path not in text]
    assert missing == []


def test_pyright_is_wired_into_dev_and_ci():
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    dev_deps = pyproject["dependency-groups"]["dev"]
    assert any(dep.startswith("pyright") for dep in dev_deps)
    include = pyproject["tool"]["pyright"]["include"]
    assert "app" in include
    assert "scripts" in include
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "uv run pyright" in ci
