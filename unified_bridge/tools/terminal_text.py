"""AI 도구 화면의 글자를 다루는 함수. 어느 도구의 화면인지 모른다."""

from __future__ import annotations

import re
import unicodedata
from typing import List, Tuple

_ESCAPE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[@-Z\\-_]")
_INVISIBLE = re.compile("[\u200b-\u200d\u2060\ufeff\ufe00-\ufe0f]")

Row = List[Tuple[str, bool]]


def compact(text: str) -> str:
    """줄바꿈 자리가 달라도 같은 글이면 같은 값. 화면은 이모지의 변형 선택자를 그리지 않는다."""
    return "".join(_INVISIBLE.sub("", text).split())


def clean(text: str) -> str:
    """제어 문자를 뺀다. ESC 가 남으면 붙여 넣기를 끝내고 키를 누를 수 있다."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return "".join(ch for ch in text if ch in "\n\t" or unicodedata.category(ch) not in ("Cc", "Cs"))


def cells(captured: str, on: int, off: int) -> List[Row]:
    """`tmux capture-pane -p -e` 가 낸 글을 줄로 나누고, 글자마다 그 글자 모양(SGR)인지 붙인다.

    on 은 그 모양을 켜는 번호, off 는 끄는 번호다(흐린 글씨는 2 와 22, 기울임은 3 과 23).
    tmux 는 앞줄의 글자 모양을 다음 줄로 이어 쓴다.
    """
    rows: List[Row] = [[]]
    styled = False
    pos = 0
    for match in _ESCAPE.finditer(captured + "\x1b[0m"):
        for ch in captured[pos:match.start()]:
            if ch == "\n":
                rows.append([])
            else:
                rows[-1].append((ch, styled))
        pos = match.end()
        code = match.group(0)
        if code.startswith("\x1b[") and code.endswith("m"):
            styled = _styled_after(code[2:-1], styled, on, off)
    return rows


def _styled_after(params: str, styled: bool, on: int, off: int) -> bool:
    values = [int(value) if value.isdigit() else 0 for value in params.split(";")]
    index = 0
    while index < len(values):
        value = values[index]
        if value in (0, off):
            styled = False
        elif value == on:
            styled = True
        elif value in (38, 48, 58) and index + 1 < len(values):
            index += {5: 2, 2: 4}.get(values[index + 1], 0)  # 색 값은 글자 모양이 아니다
        index += 1
    return styled
