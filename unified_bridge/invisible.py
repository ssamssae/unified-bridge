"""안 보이는 글자를 보이게 한다.

방향을 뒤집는 글자나 폭 없는 글자가 명령에 들어 있으면, 사람이 보고 허락한 것과 실제로 도는 것이 다를 수
있다. 카드에 넣는 글은 모두 여기를 지난다.
"""

from __future__ import annotations

import unicodedata

_CATEGORIES = ("Cc", "Cf", "Co", "Cs", "Zl", "Zp")
# 유니코드의 갈래로는 글자나 기호인데 빈칸처럼 보이는 것
_BLANK = frozenset("\u034f\u115f\u1160\u17b4\u17b5\u2800\u3164\uffa0")
# 유니코드가 「그리지 않는다」고 정한 글자(Default_Ignorable_Code_Point) 가운데 갈래로는 걸리지 않는 것
_IGNORED = (("\u180b", "\u180f"), ("\u2065", "\u2065"), ("\ufff0", "\ufff8"), ("\U000e0000", "\U000e0fff"))
_JOINER = "\u200d"
_KEYCAP = "\u20e3"


def has_invisible(text: str) -> bool:
    return mark_invisible(text) != text


def mark_invisible(text: str) -> str:
    """안 보이는 글자를 [U+202E] 처럼 적는다. 줄바꿈과 탭, 이모지를 이루는 글자는 그대로 둔다."""
    return "".join(
        "[U+%04X]" % ord(char) if _hidden(char) and not _in_emoji(text, index) else char
        for index, char in enumerate(text)
    )


def has_odd_space(text: str) -> bool:
    return mark_odd_spaces(text) != text


def mark_odd_spaces(text: str) -> str:
    """보통 빈칸처럼 보이지만 다른 글자를 [U+00A0] 처럼 적는다.

    명령에서는 낱말을 나누지 않아서 「파일 둘」로 보이는 것이 파일 하나일 수 있다. 보통 글에는 흔한 글자라서(프랑스어의
    물음표 앞, 일본어의 빈칸) 허락할 명령·주소·이름에만 쓴다.
    """
    return "".join("[U+%04X]" % ord(char) if char != " " and unicodedata.category(char) == "Zs" else char for char in text)


def _hidden(char: str) -> bool:
    if char in "\n\t":
        return False
    return (char in _BLANK or "\ufe00" <= char <= "\ufe0f" or unicodedata.category(char) in _CATEGORIES
            or any(first <= char <= last for first, last in _IGNORED))


def _in_emoji(text: str, index: int) -> bool:
    """이모지의 모양을 정하는 뒷글자나, 이모지 여럿을 하나로 잇는 글자인가."""
    char, before, after = text[index], text[index - 1:index], text[index + 1:index + 2]
    if char == "\ufe0f":
        return after == _KEYCAP or _is_picture(before)
    if char == _JOINER:
        return (before == "\ufe0f" or _is_picture(before)) and _is_picture(after)
    return False


def _is_picture(char: str) -> bool:
    if not char or char in _BLANK:
        return False
    return unicodedata.category(char) == "So" or "\U0001f3fb" <= char <= "\U0001f3ff"  # 뒤는 피부색
