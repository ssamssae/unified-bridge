"""코덱스 화면 한 장을 읽는다. tmux 도 파일도 모른다.

입력은 `tmux capture-pane -p -e` 가 낸 글이다. 코덱스 0.178.0 과 0.180.0 의 실물 화면에 맞췄다. 답은 읽지
않는다. 질문은 기록에서 읽고, 화면에서는 그 질문이 떠 있는지만 견준다. 허가는 기록에 없어서 화면에서 읽는다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Tuple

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
_COMMANDS = re.compile(r"\b\d+ background terminals? running\b")
_INTERRUPTED = "■ Conversation interrupted"
_OTHER_ROW = re.compile(r"\s+(?:[▸└✔✗]|Worked for )")  # 도구나 끝난 답의 줄
# 좁은 창에서는 줄이 바뀐다. 빈칸을 뺀 글에서 찾는다.
_APPROVAL_KEYS = "Pressentertoconfirmoresctocancel"
_CARD_KEYS = "entertosubmit"
_PANEL_KEYS = re.compile(r"entersubmit.*skip")

_TITLE = re.compile(r"  (Would you like to .+\?|Do you want to approve .+\?)")
_OPTION = re.compile(r"(?:›| ) (\d)\. (\S.*)")
_ROW = re.compile(r"  (›| ) (\d)\. (\S.*)")
_CARD_HEAD = re.compile(r"  Question (\d+)/(\d+) \(\d+ unanswered\)")
_PANEL_HEAD = re.compile(r"\W*Queued follow-up inputs")
_PANEL_PLACE = re.compile(r"  \d+ of \d+")
_PANEL_CLOSED = re.compile(r"\s*(?:⇧|shift\+)← to answer")  # 맥은 ⇧, 리눅스는 shift+ 라고 적는다
_CLIPPED = re.compile(r"\[… \d+ lines?\]")
_NOTES = "Add notes"
# 이번 한 번만 허락하는 보기. 다음부터 묻지 않는 보기는 여기에 없다.
_ALLOW_ONCE = re.compile(r"Yes, (?:proceed|just this once|grant these permissions for this turn) \(y\)")

_LIVE_LINES = 8  # 위쪽은 지난 대화다
_KEY_LINES = 4


@dataclass(frozen=True)
class Approval:
    """허가 창. 엔터 하나로 실행된다. 거절하는 보기는 가려질 수 있지만 esc 는 늘 거절이다."""

    title: str
    body: str  # 제목과 보기 사이. 화면에 보인 그대로
    whole: bool  # 무엇을 허락하는지 화면에 다 보인다
    allow: bool  # 이번 한 번만 허락하는 보기가 y 키에 있다
    key: str  # 같은 창이면 같은 값

    @property
    def edits_files(self) -> bool:
        return self.title.endswith("make the following edits?")


@dataclass(frozen=True)
class Panel:
    """질문이 떠서 키를 받는 칸."""

    waits: bool  # 답을 기다리느라 일을 멈춘 카드. 아니면 일하면서 띄운 질문이다
    text: str  # 질문과 보기의 글자. 빈칸과 고른 표시는 뺐다
    cursor: int = 0  # 고른 보기의 번호. 보기가 없으면 0
    number: int = 1  # 몇 번째 질문인가
    notes: Optional[str] = None  # 덧붙이는 칸에 있는 글. 칸이 닫혀 있으면 None


@dataclass(frozen=True)
class Screen:
    composer: Optional[str]  # 입력칸에 있는 글. 칸이 안 보이면 None
    below: str = ""  # 입력칸의 글자. 빈칸은 뺐다
    working: bool = False
    approval: Optional[Approval] = None
    panel: Optional[Panel] = None
    folded: bool = False  # 기다리지 않는 질문이 접혀 있다. Shift+← 로 연다
    writing: bool = False  # 답을 쓰는 중이다. 입력칸 바로 위가 그 글이다
    commands: bool = False  # 코덱스가 띄운 명령이 아직 돈다. 멈춰도 꺼지지 않는다

    @property
    def resting(self) -> bool:
        return self.composer is not None and not self.working


def read_screen(captured: str) -> Screen:
    rows, lines = _read(captured)
    rules = [index for index, line in enumerate(lines) if _RULE.fullmatch(line)]
    if len(rules) >= 2 and _ARROW.match(lines[rules[-2] + 1]):
        top, bottom = rules[-2] + 1, rules[-1]
        live = _tail(lines[:top - 1], _LIVE_LINES)
        spinning = bool(_WORKING_ROW.search(live))
        working = spinning or bool(_WORKING_FOOTER.search("\n".join(lines[bottom + 1:])))
        return Screen(
            composer=_typed(rows[top], lines[top:bottom]),
            below=compact("".join(lines[top:bottom])),
            working=working,
            folded=any(_PANEL_CLOSED.fullmatch(line) for line in live.split("\n")),
            writing=working and not spinning,
            commands=bool(_COMMANDS.search(live)),
        )
    keys = compact(_tail(lines, _KEY_LINES))
    if _APPROVAL_KEYS in keys:
        return Screen(composer=None, approval=_approval(lines))
    if _CARD_KEYS in keys:
        return Screen(composer=None, panel=_card(lines))
    if _PANEL_KEYS.search(keys):
        return Screen(composer=None, panel=_open_panel(lines))
    return Screen(composer=None)


def stopped_text(captured: str) -> str:
    """쓰다가 멈춘 글. 기록에는 남지 않아서 화면에서 읽는다. 긴 글은 앞이 위로 밀려나서 뒷부분만 있다."""
    _, lines = _read(captured)
    end = next((index for index in range(len(lines) - 1, -1, -1) if lines[index].startswith(_INTERRUPTED)), 0)
    text: List[str] = []
    for line in reversed(lines[:end]):
        if line.startswith("• "):
            text.append(line[2:])
            break
        if line and (not line.startswith("  ") or _OTHER_ROW.match(line)):
            return ""
        text.append(line[2:])
    return "\n".join(reversed(text)).strip()


def _read(captured: str) -> Tuple[List[Row], List[str]]:
    rows = cells(captured, on=2, off=22)  # 흐린 글씨는 안내 글이다
    lines = ["".join(ch for ch, _ in row).replace("\u00a0", " ").rstrip() for row in rows]
    while lines and not lines[-1]:
        lines.pop()
    return rows, lines


def _tail(lines: List[str], count: int) -> str:
    return "\n".join([line for line in lines if line.strip()][-count:])


def _typed(row: Row, lines: List[str]) -> str:
    text = "\n".join([lines[0][1:].strip()] + [line.strip() for line in lines[1:]]).strip()
    # 흐린 글씨를 못 그리는 터미널에서는 아는 안내 글만 안내 글로 본다.
    hint = text in _HINTS or all(dim for ch, dim in row[1:] if not ch.isspace())
    return "" if hint and "\n" not in text else text


def _approval(lines: List[str]) -> Approval:
    """허가 창을 아래에서부터 읽는다.

    명령에는 무엇이든 들어갈 수 있다. 제목이나 보기처럼 생긴 줄로 앞의 명령을 숨기지 못하게, 제목 같은 줄이
    둘이면 다 보이는 것으로 치지 않는다.
    """
    first = next((i for i in range(len(lines) - 1, -1, -1) if re.match(r"(?:›| ) 1\. ", lines[i])), len(lines))
    titles = [index for index, line in enumerate(lines) if _TITLE.fullmatch(line)]
    head = titles[-1] if titles and titles[-1] < first else None
    body = [line[2:] for line in lines[head + 1:first]] if head is not None else []
    options = _options(lines[first:])
    shown = "\n".join(body).strip("\n")
    return Approval(
        title=lines[head].strip() if head is not None else "",
        body=shown,
        whole=len(titles) == 1 and head is not None and bool(shown.strip())
        and not _CLIPPED.search(shown),
        allow=bool(options) and _ALLOW_ONCE.fullmatch(options[0]) is not None,
        key=compact("\n".join(lines[head if head is not None else first:])),
    )


def _options(lines: List[str]) -> List[str]:
    """보기의 글. 좁은 창에서 바뀐 줄은 잇는다. 번호가 차례대로가 아니면 읽지 못한 것이다."""
    options: List[str] = []
    for line in lines:
        found = _OPTION.fullmatch(line)
        if found:
            if int(found.group(1)) != len(options) + 1:
                return []
            options.append(found.group(2))
        elif not line or line.startswith("  Press "):
            break
        elif options:
            options[-1] += " " + line.strip()
    return options


def _card(lines: List[str]) -> Optional[Panel]:
    """답을 기다리는 질문 카드."""
    head = next((i for i in range(len(lines) - 1, -1, -1) if _CARD_HEAD.fullmatch(lines[i])), None)
    if head is None:
        return None
    body, notes = lines[head + 1:], None
    rules = [index for index, line in enumerate(body) if _RULE.fullmatch(line.strip())]
    if len(rules) >= 2:  # 덧붙이는 칸이 열려 있다
        notes = " ".join(line.strip() for line in body[rules[-2] + 1:rules[-1]]).lstrip("›").strip()
        notes = "" if notes == _NOTES else notes
        body = body[:rules[-2]]
    text, cursor = _rows(body)
    return Panel(True, text, cursor, int(_CARD_HEAD.fullmatch(lines[head]).group(1)), notes)  # type: ignore[union-attr]


def _open_panel(lines: List[str]) -> Optional[Panel]:
    """일하면서 띄운 질문. 맨 아래 한두 줄은 누를 키다."""
    head = next((i for i in range(len(lines) - 1, -1, -1) if _PANEL_HEAD.fullmatch(lines[i])), None)
    if head is None:
        return None
    body = lines[head + 1:]
    keys = next((i for i, line in enumerate(body) if line.startswith("  enter submit")), len(body))
    text, cursor = _rows([line for line in body[:keys] if not _PANEL_PLACE.fullmatch(line)])
    return Panel(False, text, cursor)


def _rows(lines: List[str]) -> Tuple[str, int]:
    cursor, out = 0, []
    for line in lines:
        found = _ROW.fullmatch(line)
        if found and found.group(1) == "›":
            cursor = int(found.group(2))
            line = line.replace("›", " ", 1)
        out.append(line)
    return compact("".join(out)), cursor
