"""클로드가 접어 놓은 입력칸에 있는 글이 우리가 넣은 글인지 본다. tmux 도 파일도 모른다.

창이 낮으면 클로드는 입력칸을 몇 줄만 그리고 나머지는 「↑ 5 more」 로 접는다. 80×24 창에서는 일곱 줄이다. 가려진
글은 읽을 수 없다. 그래서 보이는 글이 넣은 글의 끝부분과 똑같고, 접힌 줄까지 센 수와 줄이 바뀌는 자리가 맞는지를
본다. 줄은 클로드가 하는 대로 나눈다. 2.1.357 의 실물 입력칸과 견주어 맞췄다.
"""

from __future__ import annotations

import unicodedata
from typing import List

from .terminal_text import compact

_MARGIN = 4  # 글이 창보다 이만큼 좁게 들어간다
_TAB = " " * 4
_JOINER = "\u200d"  # 이모지 여럿을 한 글자로 잇는다
_EMOJI_SHAPE = "\ufe0f"  # 앞 글자를 두 칸짜리 이모지로 그린다


def holds(seen: str, columns: int, rows: int, above: int, text: str) -> bool:
    """접힌 입력칸에 text 만 들어 있는가. seen 은 보이는 글이고 rows 는 위로 접힌 above 줄까지 센 수다."""
    if not ends(seen, True, text):
        return False
    narrow, wide = _split(text, columns, wide=False), _split(text, columns, wide=True)
    if narrow != wide:
        return len(narrow) <= rows <= len(wide)
    # 가려진 곳에 다른 글이 있으면 줄이 바뀌는 자리도 달라진다.
    return len(narrow) == rows and _letters("".join(narrow[above:])) == _letters(seen)


def ends(seen: str, folded: bool, text: str) -> bool:
    """입력칸의 글이 text 로 끝난 그대로인가. 접히지 않았으면 text 전체여야 한다."""
    letters, whole = _letters(seen), _letters(text)
    return bool(letters) and (whole.endswith(letters) if folded else whole == letters)


def within(seen: str, folded: bool, text: str) -> bool:
    """text 를 뒤에서부터 지우다가 남은 글인가. 접히지 않았으면 text 의 처음부터여야 한다."""
    letters, whole = _letters(seen), _letters(text)
    return letters in whole if folded else whole.startswith(letters)


def _letters(text: str) -> str:
    """견주기 위한 글. 화면에 그려지지 않는 글자는 뺀다."""
    text = unicodedata.normalize("NFC", compact(text))
    return "".join(ch for ch in text if unicodedata.category(ch) != "Cf")


def _split(text: str, columns: int, wide: bool) -> List[str]:
    """클로드가 나누는 대로 나눈 줄. 이모지는 너비를 정확히 알 수 없어서 좁게도 넓게도 나눠 본다."""
    room = max(columns - _MARGIN, 1)
    rows: List[str] = []
    used = 0

    def put(part: str, width: int) -> None:
        nonlocal used
        if used + width > room:
            rows.append("")
            used = 0
        rows[-1] += part
        used += width

    for line in text.replace("\t", _TAB).split("\n"):
        rows.append("")
        used = 0
        for number, word in enumerate(line.split(" ")):
            if number:
                put(" ", 1)
            widths = _widths(word, wide)
            total = sum(widths)
            if total <= room:
                put(word, total)
                continue
            # 한 줄보다 긴 낱말은 쪼갠다. 다음 줄에서 시작해야 줄이 적게 들면 그렇게 한다.
            if (total - 1) // room < 1 + (total - (room - used) - 1) // room:
                used = room
            for ch, width in zip(word, widths):
                put(ch, width)
    return rows


def _widths(word: str, wide: bool) -> List[int]:
    out: List[int] = []
    before = ""
    for ch in word:
        if ch == _EMOJI_SHAPE:
            width = 1 if wide else 0
        elif unicodedata.category(ch) in ("Cf", "Mn", "Me"):
            width = 0
        elif not wide and (before == _JOINER or "\U0001f3fb" <= ch <= "\U0001f3ff"):
            width = 0  # 앞 이모지에 붙는다. 뒤의 것은 살빛이다
        else:
            width = 2 if unicodedata.east_asian_width(ch) in "WF" else 1
        out.append(width)
        before = ch
    return out
