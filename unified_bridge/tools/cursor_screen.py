"""커서 화면 한 장을 읽는다. tmux 도 파일도 모른다.

입력은 `tmux capture-pane -p -e` 가 낸 글이다. 입력칸과 문구는 커서 2026.12.04 프로그램이 그리는 대로
맞췄다. 화면에서는 상태만 읽고 답과 질문은 읽지 않는다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Tuple

from .terminal_text import Row, cells, compact

# 입력칸은 화살표로 시작한다. 셸 명령(!)이나 클라우드(&)로 바뀐 칸은 화살표가 없다.
_ARROW = re.compile(r"\s{0,3}→(?: |$)")
_MENU_ROW = re.compile(r"/\S+\s{2,}\S")  # 명령 목록에서 고른 줄도 화살표로 시작한다
_BAR_BOTTOM = re.compile(r"\s*▀{3,}")
_STOP_HINT = re.compile(r"\s*ctrl\+c to stop\s*$")
IMAGE_CHIP = re.compile(r"\[Image\s*#\d+\]")

# 빈 입력칸에 흐리게 그리는 안내 글.
_NEW_CHAT = "Plan, search, build anything"
_IDLE_HINTS = (_NEW_CHAT, "Add a follow-up", "Add a follow-up — /plan to review and build")
_ASK_HINT = "Answer questions (Enter"
_APPROVE_HINTS = ("Waiting for decision (y/n", "Approve mode switch (y/n)")
# 다른 것을 묻는 안내 글에는 누를 키가 적혀 있다. 이때 친 글은 보내는 글이 아니다.
_OTHER_HINT = re.compile(r"\by/n\b|\bEsc\b|\bEnter\b")

# 답변 글에도 나올 수 있는 말이라 줄에서의 자리까지 맞을 때만 센다.
_WORKING = re.compile(r"^\s*[\u2801-\u28ff]{1,3}\s+\S|^\s*┌─ follow-ups ─", re.MULTILINE)
_APPROVAL = re.compile(
    r"^\W*(?:Run this command(?: outside the sandbox)?|Run this MCP tool|Delete this file|Write to this file"
    r"|Read this file|Allow this web search|Allow this web fetch|Proceed with this edit)\?\W*$",
    re.MULTILINE,
)
_ASKING = re.compile(r"^\W*Question \d+ of \d+\W*$", re.MULTILINE)
# 허가 보기와 질문 카드의 누를 키. 고른 보기도 화살표로 시작해서 입력칸과 헷갈린다.
_CARD_KEY = re.compile(
    r"\((?:shift\+tab|tab|enter|esc|\w)(?: or (?:esc|\w))*\)\W*$|\bEnter next/submit\b", re.IGNORECASE
)

_LIVE_LINES = 16  # 위쪽은 지난 대화다
_CARD_LINES = 40  # 질문과 허가는 입력칸 자리에 크게 뜬다


@dataclass(frozen=True)
class Screen:
    composer: Optional[str]  # 입력칸에 있는 글. 칸이 안 보이거나 다른 것을 묻는 칸이면 None
    below: str = ""  # 입력칸부터 화면 끝까지의 글자. 빈칸은 뺐다
    new_chat: bool = False  # 아직 아무 글도 넣지 않은 대화다
    working: bool = False
    asking: bool = False  # 질문 카드가 떠 있다
    approval: bool = False  # 허가를 기다린다

    @property
    def resting(self) -> bool:
        return self.composer is not None and not self.working


def read_screen(captured: str) -> Screen:
    rows = cells(captured, on=2, off=22)  # 흐린 글씨는 안내 글이다
    lines = ["".join(ch for ch, _ in row).replace("\u00a0", " ").rstrip() for row in rows]
    while lines and not lines[-1]:
        lines.pop()
    top = _composer_top(lines)
    keys = next((i for i in range(len(lines) - 1, -1, -1) if _CARD_KEY.search(lines[i])), -1)
    card = _tail(lines[:keys + 1], _CARD_LINES) if top is None or top <= keys else ""
    asking, approval = bool(_ASKING.search(card)), bool(_APPROVAL.search(card))
    if top is None or asking or approval:  # 질문과 허가가 뜨면 입력칸은 사라진다
        working = bool(_WORKING.search(_tail(lines, _LIVE_LINES)))
        return Screen(composer=None, working=working, asking=asking, approval=approval)
    box, bottom = _box(lines, top)
    text = _STOP_HINT.sub("", box)
    hint = _hint(rows[top], text)
    return Screen(
        composer=text if hint is None else None if _OTHER_HINT.search(hint) else "",
        below=compact("".join(lines[top:])),
        new_chat=hint is not None and hint.startswith(_NEW_CHAT),
        working=text != box or bool(_WORKING.search(_tail(lines[:top] + lines[bottom:], _LIVE_LINES))),
        asking=hint is not None and hint.startswith(_ASK_HINT),
        approval=hint is not None and hint.startswith(_APPROVE_HINTS),
    )


def _tail(lines: List[str], count: int) -> str:
    return "\n".join([line for line in lines if line.strip()][-count:])


def _composer_top(lines: List[str]) -> Optional[int]:
    for index in range(len(lines) - 1, -1, -1):
        found = _ARROW.match(lines[index])
        if found and not _MENU_ROW.match(lines[index][found.end():]):
            return index
    return None


def _box(lines: List[str], top: int) -> Tuple[str, int]:
    """입력칸의 글과, 칸이 끝난 다음 줄. 테두리가 없는 터미널에서는 빈 줄을 끝으로 본다."""
    bottom = next((i for i in range(top, len(lines)) if _BAR_BOTTOM.match(lines[i])), None)
    if bottom is None:
        bottom = next((i for i in range(top, len(lines)) if not lines[i]), len(lines))
    first = _ARROW.sub("", lines[top], count=1)
    return "\n".join([first.strip()] + [line.strip() for line in lines[top + 1:bottom]]).strip(), bottom


def _hint(row: Row, text: str) -> Optional[str]:
    """빈 칸이면 안내 글, 글이 있으면 None. 칸이 비면 화살표도 흐리다."""
    text = " ".join(text.split())  # 좁은 창에서는 안내 글도 줄이 바뀐다
    if next(dim for ch, dim in row if ch == "→"):
        return text
    # 흐린 글씨를 못 그리는 터미널에서는 아는 안내 글만 안내 글로 본다.
    known = not text or text in _IDLE_HINTS or text.startswith(_APPROVE_HINTS + (_ASK_HINT,))
    return text if known else None
