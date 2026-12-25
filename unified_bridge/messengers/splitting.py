"""긴 글을 메신저 한도에 맞춰 나눈다."""

from __future__ import annotations

import re
import unicodedata
from bisect import bisect_left
from typing import Callable, List, NamedTuple, Optional

_BLANKS = re.compile(r"\s+")
_FENCE = re.compile(r"\s*(`{3,64})([^`]*)")  # 코드 묶음을 여는 줄
_MAX_FENCE_LINE = 200  # 이보다 긴 줄은 코드 묶음 표시로 보지 않는다


class _Block(NamedTuple):
    """코드 묶음 하나. 숫자는 글에서의 자리다."""

    start: int  # 여는 줄의 처음
    first: int  # 안에 든 첫 글자
    last: int  # 안에 든 마지막 글자의 바로 뒤
    end: int  # 닫는 줄의 끝. 닫지 않은 묶음은 글의 끝보다 하나 크다
    opening: str  # 다음 조각에서 다시 열 때 쓰는 줄
    ticks: str

    def spoiled_by(self, cut: int) -> bool:
        """여기서 자르면 여닫는 줄이 갈라지거나 속이 빈 묶음이 생기는가."""
        return self.start < cut <= self.first or self.last <= cut < self.end


class _Blocks:
    """글의 코드 묶음을 차례대로 담는다. 겹치지 않아서 자를 곳 바로 앞에서 열린 것 하나만 보면 된다."""

    def __init__(self, blocks: List[_Block]) -> None:
        self._blocks = blocks
        self._starts = [block.start for block in blocks]

    def around(self, cut: int) -> Optional[_Block]:
        """cut 을 품은 묶음."""
        at = bisect_left(self._starts, cut) - 1
        return self._blocks[at] if at >= 0 and cut < self._blocks[at].end else None

    def spoiled_by(self, cut: int) -> bool:
        block = self.around(cut)
        return block is not None and block.spoiled_by(cut)


def split_as_sent(text: str, limit: int, sent: Callable[[str], str], fences: bool = True) -> List[str]:
    """sent 로 바꿔 적은 뒤에도 limit 을 넘지 않게 나눈다. 조각은 바꿔 적기 전의 글이다."""
    room = limit
    while True:
        pieces = split_text(text, room, fences)
        longest = max((_units(sent(piece)) for piece in pieces), default=0)
        if longest <= limit:
            return pieces
        room = room * limit // longest  # 한 글자가 많아야 다섯 칸이 되니 limit 의 1/5 앞에서 끝난다


def split_text(text: str, limit: int, fences: bool = True) -> List[str]:
    """UTF-16 limit 칸씩 나눈다. 빈칸뿐인 조각은 뺀다.

    한도 안의 마지막 빈 줄, 줄바꿈, 띄어쓰기 순서로 자를 곳을 찾고, 없을 때만 글자 사이를
    자른다. 자른 곳의 빈칸은 앞 조각에 남긴다. 코드 묶음(```)이 잘리면 앞 조각에서 닫고 뒤
    조각에서 다시 연다. 그것 말고는 더하거나 빼는 글자가 없다. fences 를 끄면 ``` 도 그냥 글자다.
    """
    # 짝 잃은 서로게이트가 있으면 텔레그램이 글 전체를 거절한다.
    text = text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
    if _fit(text, 0, limit) == len(text):
        return [text] if text.strip() else []
    blocks = _Blocks(_code_blocks(text) if fences else [])
    parts = []
    start = 0
    head = ""
    while start < len(text):
        room = limit - _units(head)
        tail = ""
        while True:
            cut = _find_cut(text, start, room - _units(tail), blocks)
            block = blocks.around(cut)
            closing = _closing(text, cut, block)
            if _units(closing) <= _units(tail) or _units(text[start:cut]) + _units(closing) <= room:
                break
            tail = closing  # 닫는 표시가 들어갈 자리를 남기고 다시 찾는다
        if text[start:cut].strip():
            parts.append(head + text[start:cut] + closing)
        head = block.opening + "\n" if block else ""
        start = cut
    return parts


def _closing(text: str, cut: int, block: Optional[_Block]) -> str:
    if block is None:
        return ""
    return block.ticks if text[cut - 1] == "\n" else "\n" + block.ticks


def _find_cut(text: str, start: int, room: int, blocks: _Blocks) -> int:
    end = _fit(text, start, room)
    if end == len(text):
        return end
    found = {}  # 0 띄어쓰기, 1 줄바꿈, 2 빈 줄 -> 그 가운데 마지막 자리
    for blank in _BLANKS.finditer(text, start):
        if blank.start() > end:
            break
        cut = min(blank.end(), end)
        cut = text.rfind("\n", blank.start(), cut) + 1 or cut  # 다음 줄의 들여쓰기는 그 줄에 남긴다
        if blank.start() > start and not blocks.spoiled_by(cut):
            found[min(blank.group().count("\n"), 2)] = cut
    if found:
        return found[max(found)]
    cut = end
    while cut > start and (_inside_emoji(text, cut) or blocks.spoiled_by(cut)):
        cut -= 1
    return cut if cut > start else end  # 자를 수 없는 한 벌이 한도를 넘으면 어쩔 수 없이 자른다


def code_blocks(text: str) -> List[_Block]:
    """글의 코드 묶음. 꾸밈을 읽는 쪽이 나누는 쪽과 같은 눈으로 본다."""
    return _code_blocks(text)


def units(text: str) -> int:
    """UTF-16 으로 몇 칸인가. 텔레그램은 글의 길이와 자리를 이 칸으로 센다."""
    return _units(text)


def _code_blocks(text: str) -> List[_Block]:
    blocks = []
    opened = None  # (여는 줄의 처음, 안쪽의 처음, 여는 줄, 표시)
    position = 0
    for line in text.split("\n"):
        fence = _FENCE.fullmatch(line) if len(line) <= _MAX_FENCE_LINE else None
        if fence and opened is None:
            opened = (position, position + len(line) + 1, line.strip(), fence.group(1))
        elif fence and opened and len(fence.group(1)) >= len(opened[3]) and not fence.group(2).strip():
            blocks.append(_block(text, opened, position, position + len(line)))
            opened = None
        position += len(line) + 1
    if opened:
        blocks.append(_block(text, opened, len(text), len(text) + 1))
    return blocks


def _block(text: str, opened: tuple, inner_end: int, end: int) -> _Block:
    start, inner_start, opening, ticks = opened
    inner = text[inner_start:inner_end]
    first = inner_start + len(inner) - len(inner.lstrip())
    return _Block(start, first, inner_start + len(inner.rstrip()), end, opening, ticks)


def _fit(text: str, start: int, room: int) -> int:
    """start 부터 room 칸 안에 들어가는 끝자리."""
    end = start
    while end < len(text) and room >= _units(text[end]):
        room -= _units(text[end])
        end += 1
    return end


def _units(text: str) -> int:
    return len(text) + sum(char > "\uffff" for char in text)


def _inside_emoji(text: str, index: int) -> bool:
    """text[index] 가 바로 앞 글자와 한 이모지인가."""
    char = text[index]
    if "\u200d" in (char, text[index - 1]):  # 이모지를 잇는 글자
        return True
    if "\U0001f3fb" <= char <= "\U0001f3ff" or "\U000e0020" <= char <= "\U000e007f":  # 피부색, 지역 깃발
        return True
    if _is_flag_half(char):
        first = index
        while first > 0 and _is_flag_half(text[first - 1]):
            first -= 1
        return (index - first) % 2 == 1
    return unicodedata.category(char).startswith("M")  # ❤️ 와 1️⃣ 의 뒤에 붙는 글자


def _is_flag_half(char: str) -> bool:
    return "\U0001f1e6" <= char <= "\U0001f1ff"
