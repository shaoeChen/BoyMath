"""AGENTS.md 的機械檢查：行數上限與 @路徑存在性。"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AT_PATH = re.compile(r"`@([A-Za-z0-9_./-]+)`")


def test_agents_md_stays_within_200_lines():
    lines = (ROOT / "AGENTS.md").read_text(encoding="utf-8").splitlines()
    assert len(lines) <= 200


def test_every_at_path_reference_exists():
    text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    missing = [p for p in AT_PATH.findall(text) if not (ROOT / p).exists()]
    assert missing == []
