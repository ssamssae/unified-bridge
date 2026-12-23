"""코덱스 화면 한 장을 읽는다. tmux 도 파일도 모른다.

입력은 `tmux capture-pane -p -e` 가 낸 글이다. 코덱스 0.178.0 과 0.180.0 의 실물 화면에 맞췄다.
화면에서는 상태만 읽고 답과 질문은 읽지 않는다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional

from .terminal_text import Row, cells, compact

# 입력칸은 가로줄 두 개 사이에 있다. 지난 글, 허가 보기, 업데이트 창의 고른 줄도 › 로 시작하지만
# 바로 위에 가로줄이 없다. 셸 명령을 넣는 칸은 › 대신 ! 로 시작한다.
_RULE = re.compile(r"─{3,}")
_ARROW = re.compile(r"›(?: |$)")
PASTE_CHIP = re.compile(r"\[PastedContent\d+chars\]")  # 긴 글은 이렇게 줄여 보여 준다. 빈칸을 뺀 글에서 찾는다
_HINTS = ("Ask Codex to do anything", "Ask a follow-up question")

# 답을 쓰는 동안에는 도는 줄이 사라지고 바닥의 안내만 바뀐다. 그래서 두 곳을 다 본다.
_WORKING_ROW = re.compile(r"^[^\w\s]\s+\S.*\((?:\d+[hm] )*\d+s • esc to interrupt\)", re.MULTILINE)
_WORKING_FOOTER = re.compile(r"\besc to interrupt\b")
# 좁은 창에서는 줄이 바뀐다. 빈칸을 뺀 글에서 찾는다.
_APPROVAL_KEYS = "Pressentertoconfirmoresctocancel"
_QUESTION_KEYS = "entertosubmit"

_LIVE_LINES = 8  # 위쪽은 지난 대화다
_KEY_LINES = 4


@dataclass(frozen=True)
class Screen:
    composer: Optional[str]  # 입력칸에 있는 글. 칸이 안 보이면 None
    below: str = ""  # 입력칸의 글자. 빈칸은 뺐다
    working: bool = False
    asking: bool = False  # 질문 카드가 떠 있다
    approval: bool = False  # 허가를 기다린다

    @property
    def resting(self) -> bool:
        return self.composer is not None and not self.working


def read_screen(captured: str) -> Screen:
    rows = cells(captured, on=2, off=22)  # 흐린 글씨는 안내 글이다
    lines = ["".join(ch for ch, _ in row).replace("\u00a0", " ").rstrip() for row in rows]
    rules = [index for index, line in enumerate(lines) if _RULE.fullmatch(line)]
    if len(rules) >= 2 and _ARROW.match(lines[rules[-2] + 1]):
        top, bottom = rules[-2] + 1, rules[-1]
        return Screen(
            composer=_typed(rows[top], lines[top:bottom]),
            below=compact("".join(lines[top:bottom])),
            working=bool(
                _WORKING_ROW.search(_tail(lines[:top - 1], _LIVE_LINES))
                or _WORKING_FOOTER.search("\n".join(lines[bottom + 1:]))
            ),
        )
    keys = compact(_tail(lines, _KEY_LINES))
    return Screen(composer=None, asking=_QUESTION_KEYS in keys, approval=_APPROVAL_KEYS in keys)


def _tail(lines: List[str], count: int) -> str:
    return "\n".join([line for line in lines if line.strip()][-count:])


def _typed(row: Row, lines: List[str]) -> str:
    text = "\n".join([lines[0][1:].strip()] + [line.strip() for line in lines[1:]]).strip()
    # 흐린 글씨를 못 그리는 터미널에서는 아는 안내 글만 안내 글로 본다.
    hint = text in _HINTS or all(dim for ch, dim in row[1:] if not ch.isspace())
    return "" if hint and "\n" not in text else text
