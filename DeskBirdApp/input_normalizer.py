"""将常见中文输入变体归一化为规则解析器可处理的形式。"""

import re


FULLWIDTH_TRANSLATION = str.maketrans(
    {
        "０": "0",
        "１": "1",
        "２": "2",
        "３": "3",
        "４": "4",
        "５": "5",
        "６": "6",
        "７": "7",
        "８": "8",
        "９": "9",
        "（": "(",
        "）": ")",
        "＋": "+",
        "－": "-",
        "×": "*",
        "÷": "/",
        "＊": "*",
        "／": "/",
        "％": "%",
        "．": ".",
        "　": " ",
    }
)

_DIGITS = {
    "零": 0,
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
}


def chinese_number(value):
    text = (value or "").strip()
    if text.isdigit():
        return int(text)
    if text == "十":
        return 10
    if "十" in text:
        left, right = text.split("十", 1)
        tens = _DIGITS.get(left, 1) if left else 1
        ones = _DIGITS.get(right, 0) if right else 0
        return tens * 10 + ones
    return _DIGITS.get(text, 0)


def normalize_input(text):
    value = (text or "").translate(FULLWIDTH_TRANSLATION)

    def replace_ordinal(match):
        amount = chinese_number(match.group(1))
        return "第{}条".format(amount) if amount else match.group(0)

    return re.sub(
        r"第([零一二两三四五六七八九十]+)条",
        replace_ordinal,
        value,
    )


def normalize_expression(text):
    return normalize_input(text).strip()
