"""簡體轉台灣正體的測試（spec 0029）：簡體要轉，正體一字不動。"""

import json
import shutil
import subprocess
from pathlib import Path

import opencc
import pytest

from app.agent import prompts
from app.traditional import SHARED_CHARS, has_simplified, to_traditional


def test_simplified_pattern_name_becomes_traditional():
    assert to_traditional("由文字条件列方程式求解") == "由文字條件列方程式求解"


def test_fully_simplified_sentence_is_converted():
    assert to_traditional("这里有几个题目，答案确定吗？") == "這裡有幾個題目，答案確定嗎？"


def test_mixed_clause_is_converted_as_a_whole():
    assert to_traditional("題型条件與方程式") == "題型條件與方程式"
    assert to_traditional("一元一次方程式应用題") == "一元一次方程式應用題"


def test_traditional_clause_next_to_simplified_clause_is_left_as_is():
    # 「只需要」若交給 OpenCC 會被改成「隻需要」；同一句裡正體的子句不能被拖下水。
    text = "這題的条件很清楚，社群多半只需要台灣的課本。"

    assert to_traditional(text) == "這題的條件很清楚，社群多半只需要台灣的課本。"


@pytest.mark.parametrize(
    "text",
    [
        "由文字條件列方程式求解",
        "台灣只出一題，才回來核對",
        "社群多半只需要 README 與程式碼就能貢獻",
        "題庫會被模型生成的題目污染",
        "題型卡是把教法套到題目的橋樑",
        "皇后走了三公里，面積是乾淨的整數",
        "一隻雞和幾隻兔，準確算出答案",
        "同底數冪化簡（先約分再乘方）",
    ],
)
def test_traditional_text_is_untouched(text):
    assert not has_simplified(text)
    assert to_traditional(text) == text


def test_prompts_are_untouched():
    # prompt 是全正體的長文，最能暴露誤轉。
    texts = [
        prompts.solve_prompt([("因數與倍數", ["最大公因數"])]),
        prompts.practice_prompt("最大公因數", 3),
        prompts.pattern_guide_prompt("因數與倍數", "最大公因數", "求 12 與 18 的最大公因數"),
        prompts.practice_solution_prompt("求 12 與 18 的最大公因數", "6"),
        prompts.parent_report_prompt("{}"),
    ]

    for text in texts:
        assert to_traditional(text) == text


def test_json_and_latex_survive_conversion():
    reply = json.dumps({"say": "先算面积", "math": "\\dfrac{3}{4} \\times 2"}, ensure_ascii=False)

    converted = json.loads(to_traditional(reply))

    assert converted == {"say": "先算面積", "math": "\\dfrac{3}{4} \\times 2"}


def test_empty_and_non_chinese_text_pass_through():
    assert to_traditional("") == ""
    assert to_traditional("x^2 + 3 = 12") == "x^2 + 3 = 12"


def test_clause_made_only_of_shared_chars_is_left_as_is():
    # 已知限制：「然后」兩字都是正體也在用的字，單獨成子句時沒有簡體證據，不轉。
    assert to_traditional("然后，这里") == "然后，這裡"


def test_shared_chars_match_installed_opencc_dictionary(tmp_path: Path):
    """SHARED_CHARS 是從 OpenCC 字表抄來的；升級 OpenCC 後字表變了就要重抄。"""
    package_dir = Path(opencc.__file__).parent / "clib"
    tool = shutil.which("opencc_dict", path=str(package_dir / "bin"))
    source = package_dir / "share" / "opencc" / "STCharacters.ocd2"
    if tool is None or not source.exists():
        pytest.skip("這個平台的 OpenCC 套件沒有附 opencc_dict 或字表")
    dumped = tmp_path / "st.txt"
    subprocess.run(
        [tool, "-i", str(source), "-o", str(dumped), "-f", "ocd2", "-t", "text"], check=True
    )

    shared = set()
    for line in dumped.read_text(encoding="utf-8").splitlines():
        char, candidates = line.split("\t")
        if char in candidates.split(" "):
            shared.add(char)

    assert shared == set(SHARED_CHARS)
