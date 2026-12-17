"""把模型產出裡的簡體字轉成台灣正體，已經是正體的文字原樣保留（spec 0029）。"""

from __future__ import annotations

import re
from functools import lru_cache

import opencc

# OpenCC 簡轉繁字表（STCharacters）裡「繁體也照樣在用」的字：轉換候選包含字本身，
# 例如 台（臺／台）、只（只／隻）、后（後／后）。這些字單獨出現不能當成簡體的證據，
# 否則正體文字會被改寫。由 tests/test_traditional.py 對照安裝中的 OpenCC 字典驗證。
SHARED_CHARS = frozenset(
    "㐹万丑丰了于云亘仆仇价仿伙余佛佣俊修借僵克党具冢冬准凌几凶出划刮制千升卜占卷厂厘只台叶吁吃合"
    "吊同后向吣呆周咨咸咽哄唇喂噪回困坐坯堤夫夸奸姜娘它家尸局岩岳巨布帘席干幸广庵弦彩征御志念恤愈"
    "愿戚扇才扎托扣折抵拐拿挂挨挽捆捍据搜斗斤斫旋昆暗曲札朱朴杆杠杯杰松板极果柜栗核梁棱檗欲沈沾泛"
    "注浚涂涌淀游溪漓澄焰熏狸玩琅璇症皂矩确硷私秋种穗筑筱糊系累耇胄背胜胡腊腌膻致舍芸苔苹范荐蒙蔑"
    "藤虫蚝蜡蝎表谷豆象跖辟适郁酸采里雇雕面"
)

# 子句是判斷單位：子句裡有簡體專用字就視為整句用簡體寫，整句交給 OpenCC 依詞組轉換；
# 單位切小，是為了不讓同一句裡正體的子句被 OpenCC 的詞組誤判改寫（例：只需要→隻需要）。
# JSON 回覆裡的雙引號與換行也是界線，讓不同欄位各自判斷。
_CLAUSE_BREAK = re.compile(r'([\s"。！？!?，,、；;：:「」『』（）()]+)')

_s2t = opencc.OpenCC("s2t")
_s2tw = opencc.OpenCC("s2tw")


@lru_cache(maxsize=8192)
def _is_simplified_only(char: str) -> bool:
    # s2t 與 s2tw 都要改才算簡體：s2t 會把台灣慣用的「群」改成異體，s2tw 會把正體的
    # 「污」「樑」改成台灣標準異體；這兩種都是正體字，不能拿來當簡體的證據。
    return char not in SHARED_CHARS and _s2t.convert(char) != char and _s2tw.convert(char) != char


def has_simplified(text: str) -> bool:
    """文字裡是否有正體不會用到的簡體專用字。"""
    return any(_is_simplified_only(char) for char in text)


def to_traditional(text: str) -> str:
    """含簡體專用字的子句用 OpenCC s2tw 轉成台灣正體；其他子句一字不動。"""
    if not text or not has_simplified(text):
        return text
    parts = _CLAUSE_BREAK.split(text)
    return "".join(_s2tw.convert(part) if has_simplified(part) else part for part in parts)
