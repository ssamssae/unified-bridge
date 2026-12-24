"""커서 화면 한 장을 읽는다. tmux 도 파일도 모른다.

입력은 `tmux capture-pane -p -e` 가 낸 글이다. 입력칸과 문구는 커서 2026.12.04 프로그램이 그리는 대로,
질문 카드와 허가 카드는 그 판의 실물 화면에 맞췄다. 답은 읽지 않는다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Tuple

from .cards import Card, PermitCard, QuestionCard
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

# 질문 카드는 테두리 상자 안에 있다.
_FRAME_TOP, _FRAME_BOTTOM = re.compile(r" ┌─+┐?$"), re.compile(r" └─+┘?$")
_FRAME_ROW = re.compile(r" │ ?(.*?)\s*│?$")
_NUMBER = re.compile(r"Question (\d+) of (\d+)")
_CHOICE = re.compile(r"  ([› ]) \[(.)\] (.*)")
_MULTI = " (multi-select)"
_OTHER, _OTHER_EMPTY = "Other:", "(type to answer)"
_KEYS = "↑/↓ option"
# 허가 카드는 가로줄 밑에 있다. 「이번 한 번만」인 것을 실물로 본 보기만 읽는다.
_RULE = re.compile(r"─{8,}")
_ORDER = re.compile(r" Approval \d+ of \d+")
_OPTION = re.compile(r"  [→ ] (.+) \(([^()]+)\)")
_PERMITS = {
    " Run this command?": ("command", re.compile(r" \$  (.+) in (\S.*)", re.DOTALL), "Run (once)"),
    " Delete this file?": ("delete", re.compile(r" Delete file: (.+)", re.DOTALL), "Delete"),
    " Allow this web fetch?": ("fetch", re.compile(r" \S+ Web Fetch: (.+)", re.DOTALL), "Fetch"),
}
# 명령을 거절하면 대신 할 일을 묻는다. 빈 칸에서 엔터를 치면 거절만 한다.
_INSTEAD_HINT = "Tell the agent what to do instead (Enter to send, empty to skip"

_ARMED = "Press Ctrl+C again to exit"

_LIVE_LINES = 16  # 위쪽은 지난 대화다
_CARD_LINES = 40  # 질문과 허가는 입력칸 자리에 크게 뜬다


@dataclass(frozen=True)
class Screen:
    composer: Optional[str]  # 입력칸에 있는 글. 칸이 안 보이거나 다른 것을 묻는 칸이면 None
    below: str = ""  # 입력칸부터 화면 끝까지의 글자. 빈칸은 뺐다
    new_chat: bool = False  # 아직 아무 글도 넣지 않은 대화다
    working: bool = False
    asking: bool = False  # 질문 카드가 떠 있다
    armed: bool = False  # 지금 Ctrl+C 를 누르면 커서가 꺼진다
    approval: bool = False  # 허가를 기다린다
    instead: bool = False  # 명령을 거절한 뒤 대신 할 일을 묻는 빈 칸이다
    card: Optional[Card] = None  # 온전히 읽은 카드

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
        read = _question_card if asking else _permit_card
        return Screen(composer=None, working=working, asking=asking, approval=approval, card=read(lines))
    box, bottom = _box(lines, top)
    text = _STOP_HINT.sub("", box)
    hint = _hint(rows[top], text)
    return Screen(
        composer=text if hint is None else None if _OTHER_HINT.search(hint) else "",
        below=compact("".join(lines[top:])),
        new_chat=hint is not None and hint.startswith(_NEW_CHAT),
        armed=any(line.strip() == _ARMED for line in lines[bottom:]),
        working=text != box or bool(_WORKING.search(_tail(lines[:top] + lines[bottom:], _LIVE_LINES))),
        asking=hint is not None and hint.startswith(_ASK_HINT),
        approval=hint is not None and hint.startswith(_APPROVE_HINTS),
        instead=hint is not None and hint.startswith(_INSTEAD_HINT),
    )


def _question_card(lines: List[str]) -> Optional[QuestionCard]:
    """맨 아래 상자의 질문. 하나라도 모르는 모양이면 None."""
    bottom = next((i for i in range(len(lines) - 1, -1, -1) if _FRAME_BOTTOM.fullmatch(lines[i])), 0)
    top = next((i for i in range(bottom - 1, -1, -1) if _FRAME_TOP.fullmatch(lines[i])), None)
    if top is None:
        return None
    inside = [_FRAME_ROW.fullmatch(line) for line in lines[top + 1:bottom]]
    rows = [row.group(1) if row else "" for row in inside]
    start = next((i for i, row in enumerate(rows) if _NUMBER.fullmatch(row)), None)
    if start is None or not all(inside) or not rows[-1].startswith(_KEYS):
        return None
    number, count = map(int, _NUMBER.fullmatch(rows[start]).groups())  # type: ignore[union-attr]
    title: List[str] = []
    choices: List[Tuple[str, str, str]] = []  # (고를 자리, 고른 표시, 이름)
    for row in rows[start + 1:-1]:
        found = _CHOICE.fullmatch(row)
        if found:
            choices.append((found.group(1), found.group(2), found.group(3)))
        elif not row.strip():
            continue
        elif not choices:
            title.append(row.strip())
        elif row.startswith(" " * 8):  # 긴 이름의 다음 줄
            choices[-1] = choices[-1][:2] + (choices[-1][2] + " " + row.strip(),)
        else:
            return None
    heading, mark = " ".join(title), "%d. " % number
    if not heading.startswith(mark) or len(choices) < 2 or not choices[-1][2].startswith(_OTHER):
        return None
    multi = heading.endswith(_MULTI)
    typed = choices[-1][2][len(_OTHER):].strip()
    checked = frozenset(index for index, (_, box, _) in enumerate(choices, 1) if box != " ")
    return QuestionCard(
        title=heading[len(mark):-len(_MULTI)] if multi else heading[len(mark):],
        labels=tuple(label for _, _, label in choices[:-1]),
        multi=multi,
        number=number,
        count=count,
        checked=checked - {len(choices)},
        cursor=next((index for index, (cursor, _, _) in enumerate(choices, 1) if cursor == "›"), 0),
        freeform=True,
        typing=len(choices) in checked,
        typed="" if typed == _OTHER_EMPTY else typed,
    )


def _permit_card(lines: List[str]) -> Optional[PermitCard]:
    asked = next((i for i in range(len(lines) - 1, -1, -1) if _APPROVAL.fullmatch(lines[i])), 0)
    top = next((i for i in range(asked - 1, -1, -1) if _RULE.fullmatch(lines[i])), None)
    if top is None or lines[asked] not in _PERMITS:
        return None
    kind, pattern, once = _PERMITS[lines[asked]]
    shown = [line for line in lines[top + 1:asked] if line.strip() and not _ORDER.fullmatch(line)]
    subject = pattern.fullmatch("\n".join(shown))
    options = [found.groups() for found in map(_OPTION.fullmatch, lines[asked + 1:]) if found]
    allow = [key for label, key in options if label == once]
    reject = [key for _, key in options if key in ("n", "esc or n")]
    if subject is None or allow != ["y"] or len(reject) != 1:
        return None
    folder = " ".join(subject.group(2).split()) if kind == "command" else ""
    folder = "" if folder == "." else folder  # 켠 폴더 그대로다
    return PermitCard(kind=kind, subject=subject.group(1), allow="y", reject="n", folder=folder)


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
