"""그록 화면 한 장을 읽는다. tmux 도 파일도 모른다.

입력은 `tmux capture-pane -p -e` 가 낸 글이다. 입력칸은 1.0.87 과 2.0.25, 질문 카드와 허가 카드는 2.0.25
실물 화면에 맞췄다. 나머지 표시는 지금 쓰는 그록 브릿지가 실물에서 모은 글자다. 답은 읽지 않는다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Tuple

from .cards import Card, PermitCard, QuestionCard
from .terminal_text import Row, cells

_BOX_TOP = re.compile(r"\s*╭")
_BOX_FIRST = re.compile(r"\s*│\s*❯")
_BOX_ROW = re.compile(r"\s*│")
_BOX_BOTTOM = re.compile(r"\s*╰")
IMAGE_CHIP = re.compile(r"\[Image #\d+\]")

# 답변 글에도 나올 수 있는 말이라 줄에서의 자리까지 맞을 때만 센다. 「Esc:cancel」은 쉬는 화면
# 바닥에도 있어서 넣지 않는다. 뒤에서 도는 명령을 기다리는 동안에는 [stop] 이 사라진다.
_WORKING = re.compile(
    r"\[stop\]\W*$"
    r"|\bctrl\+c:cancel\b"
    r"|^\W*\d+ (?:background )?(?:command|task|agent|subagent|workflow)s? still running\b",
    re.IGNORECASE | re.MULTILINE,
)
_ASKING = re.compile(r"^\W*waiting (?:on|for) answers\b", re.IGNORECASE | re.MULTILINE)
_APPROVAL = re.compile(r"^\s*┃\s*(?:\d\s*)?\(.\) No, reject\b", re.MULTILINE)  # 도구 허가 카드의 보기 하나
# 도구가 뒤에서 도는 명령만 기다릴 때는 이 표시가 없다. 그때의 Ctrl+C 는 멈추기가 아닐 수 있다.
_CANCELS = re.compile(r"\[stop\]\W*$|\bctrl\+c:cancel\b", re.IGNORECASE | re.MULTILINE)
# 초점이 입력칸이나 카드가 아니라 지난 대화 쪽에 있다. 그때 입력칸의 안내 글은 기울임이 아니다.
_AWAY = re.compile(r"\b(?:Space:prompt|Tab:question|Tab:permission)\b")
_TASKS = re.compile(r"^\s*[▾▸] Tasks \d+\s*$", re.MULTILINE)
_PLACEHOLDER = "Build anything"
# 턴이 끝난 줄. 넣은 글(❯)보다 뒤에 있어야 이번 턴의 것이다.
_ENDED = re.compile(r"^\s*(Turn cancelled\b.*|Worked for) [\d.hms ]+\.?$|^[\s│]*❯\s", re.MULTILINE)
# 하위 작업을 멈출지 묻는 창과, 멈추는 중인 화면. 여기에 떨어진 키는 다른 뜻이 된다.
_BLOCKED = re.compile(r"\bstop them\?|^\W*cancelling\b", re.IGNORECASE | re.MULTILINE)

# 카드. 줄마다 앞에 ┃ 가 있고, 바로 밑의 한 줄이 지금 듣는 키를 알려 준다.
_CARD_ROW = re.compile(r"\s*┃(.*)")
_CHOICE = re.compile(r"  (\d|[a-z]) ([(\[])(.)[)\]] (.*)")
_COUNT = re.compile(r"  (?:\[(\d+)/(\d+)\] )?↑/↓ navigate\b")
_FREEFORM, _FREEFORM_HINT = "z", "Type your answer here"
_PERMIT = re.compile(r"  (\d| ) \((.)\) (.*)")
_COMMAND = re.compile(r"  [│┆] ?(.*)")
_COMMAND_ROW = re.compile(r"\s*┃  [│┆]")
_CUT = "… Ctrl+F to expand"
_ALLOW_ONCE = ("Yes, proceed", "Yes", "Yes, allow once")
_REJECT = "No, reject"
_SUBJECTS = (
    ("edit", re.compile(r"Allow Edit to (.+)\?")),
    ("delete", re.compile(r"Allow Delete (.+)\?")),
    ("fetch", re.compile(r"Allow Fetch: (.+)\?")),
)

_LIVE_LINES = 16  # 위쪽은 지난 대화다


@dataclass(frozen=True)
class Screen:
    composer: Optional[str]  # 입력칸에 있는 글. 칸이 안 보이면 None
    working: bool
    asking: bool  # 질문 카드가 떠 있다
    blocked: bool
    approval: bool = False  # 도구 허가 카드가 떠 있다
    card: Optional[Card] = None  # 온전히 읽은 카드
    cancels: bool = False  # Ctrl+C 가 하던 일을 멈추는 때다
    away: bool = False  # 초점이 입력칸이나 카드 밖에 있다
    tasks: bool = False  # 뒤에서 돌린 명령의 목록이 떠 있다
    ended: str = ""  # 이번 턴이 끝난 모양. cancelled | finished

    @property
    def resting(self) -> bool:
        return self.composer is not None and not (
            self.working or self.asking or self.blocked or self.approval
        )

    @property
    def images(self) -> int:
        """입력칸에 붙은 사진 수."""
        return len(IMAGE_CHIP.findall(self.composer or ""))

    @property
    def only_images(self) -> bool:
        return self.images > 0 and not IMAGE_CHIP.sub("", self.composer or "").strip()


def read_screen(captured: str) -> Screen:
    rows = cells(captured, on=3, off=23)  # 기울임은 그록이 써 둔 제안 글이다
    lines = ["".join(ch for ch, _ in row).replace("\u00a0", " ").rstrip() for row in rows]
    while lines and not lines[-1]:
        lines.pop()
    top = _box(lines)
    typed = None
    outside = lines
    if top is not None:
        bottom = next(i for i in range(top, len(lines)) if _BOX_BOTTOM.match(lines[i]))
        footer = lines[bottom + 1:]
        # 기울임을 못 그리는 터미널에서는 바닥 글이 제안이라는 표시다.
        suggested = any("accept suggestion" in line for line in footer)
        typed = "" if suggested else _typed(rows[top:bottom])
        outside = lines[:top - 1] + footer
    live = "\n".join([line for line in outside if line.strip()][-_LIVE_LINES:])
    away = bool(_AWAY.search(live))
    if away and typed == _PLACEHOLDER:
        typed = ""
    ends = [found.group(1) or "" for found in _ENDED.finditer(live)]
    return Screen(
        composer=typed,
        working=bool(_WORKING.search(live)),
        asking=bool(_ASKING.search(live)),
        blocked=bool(_BLOCKED.search(live)),
        approval=bool(_APPROVAL.search(live)),
        card=_card([_unfold(row) for row in cells(captured, on=4, off=24)]) if top is None else None,
        cancels=bool(_CANCELS.search(live)),
        away=away,
        tasks=bool(_TASKS.search(live)),
        ended={"T": "cancelled", "W": "finished"}.get(ends[-1][:1], "") if ends else "",
    )


def _unfold(row: Row) -> str:
    """화면의 한 줄. 명령의 줄을 접은 자리에 그린 표시는 빈칸으로 되돌린다.

    그록은 그 자리의 빈칸을 밑줄 친 「·」로 그린다. 앞줄의 끝에 오고, 자리가 없으면 다음 줄 맨 앞의 ┆ 바로 뒤에 온다.
    밑줄이 없거나 줄 가운데 있는 「·」는 명령의 글자다. 그것까지 떼면 다른 명령이 기록과 같아 보인다.
    """
    text = [" " if ch == "\u00a0" else ch for ch, _ in row]
    head = _COMMAND_ROW.match("".join(text))
    if head:
        places = range(head.end(), len("".join(text).rstrip()))
        for order in (places, reversed(places)):
            for place in order:
                if row[place] != ("·", True):
                    break
                text[place] = " "
    return "".join(text).rstrip()


def _card(lines: List[str]) -> Optional[Card]:
    """화면 맨 아래의 카드. 하나라도 모르는 모양이면 None."""
    shown = [line for line in lines if line.strip()]
    if len(shown) < 2 or _CARD_ROW.match(shown[-1]) or not _CARD_ROW.match(shown[-2]):
        return None
    keys = shown[-1].strip()
    start = len(shown) - 1
    while start and _CARD_ROW.match(shown[start - 1]):
        start -= 1
    rows = [_CARD_ROW.match(line).group(1).rstrip() for line in shown[start:-1]]  # type: ignore[union-attr]
    return _permit_card(rows, keys) if any(row.startswith("  ›  ") for row in rows) else _question_card(rows, keys)


def _question_card(rows: List[str], keys: str) -> Optional[QuestionCard]:
    counts = [number for number, row in enumerate(rows) if _COUNT.match(row)]
    if len(counts) != 1:
        return None
    title: List[str] = []
    choices: List[Tuple[str, str, str]] = []  # (키, 고른 표시, 이름)
    boxes = set()  # 하나만 고르면 ( ), 여러 개면 [ ]
    for row in rows[:counts[0]]:
        found = _CHOICE.fullmatch(row)
        if found:
            choices.append((found.group(1), found.group(3), found.group(4)))
            boxes.add(found.group(2))
        elif not row.strip():
            continue
        elif choices and row.startswith(" " * 8):  # 긴 이름의 다음 줄
            choices[-1] = choices[-1][:2] + (choices[-1][2] + " " + row.strip(),)
        elif choices:
            return None
        else:
            title.append(row.strip())
    marks = {mark for _, mark, _ in choices}
    last = choices[-1] if choices and choices[-1][0] == _FREEFORM else None
    options = choices[:-1] if last else choices
    if not title or not options or len(boxes) != 1 or not marks <= set(" ○●xX✔"):
        return None
    if [key for key, _, _ in options] != [str(number) for number in range(1, len(options) + 1)]:
        return None  # 숫자 키로 고를 수 없는 보기가 있다
    typed = last[2] if last else ""
    typing = typed.startswith("❯")
    count = _COUNT.match(rows[counts[0]])
    return QuestionCard(
        title=" ".join(title),
        labels=tuple(label for _, _, label in options),
        multi=boxes == {"["},
        number=int(count.group(1) or 1),  # type: ignore[union-attr]
        count=int(count.group(2) or 1),  # type: ignore[union-attr]
        checked=frozenset(number for number, (_, mark, _) in enumerate(options, 1) if mark not in " ○"),
        freeform=last is not None,
        typing=typing,
        typed="" if typed == _FREEFORM_HINT else typed.lstrip("❯").strip(),
        focused=keys.startswith("Enter:submit") if typing else keys.startswith("Tab:next answer"),
    )


def _permit_card(rows: List[str], keys: str) -> Optional[PermitCard]:
    title: List[str] = []
    command: List[str] = []
    allow, reject = [], []
    for row in rows:
        choice, part = _PERMIT.fullmatch(row), _COMMAND.fullmatch(row)
        if choice:
            label = choice.group(3)
            if label in _ALLOW_ONCE:
                allow.append(choice.group(1))
            elif label.startswith(_REJECT):
                reject.append(choice.group(1))
        elif allow or reject:
            continue
        elif part:
            command.append(part.group(1))
        elif row.startswith("  ›  "):
            title = [row[5:].strip()]
        elif title and not command and row.startswith(" " * 5):
            title.append(row.strip())
    if len(allow) != 1 or len(reject) != 1 or not (allow[0] + reject[0]).isdigit():
        return None
    kind, subject = "command", "\n".join(command)
    if not command:
        found = [(name, match.group(1)) for name, match in
                 ((name, pattern.fullmatch("".join(title))) for name, pattern in _SUBJECTS) if match]
        kind, subject = found[0] if found else ("", "")
    return PermitCard(
        kind=kind, subject=subject, allow=allow[0], reject=reject[0],
        clipped=any(row.strip() == _CUT for row in rows),
        focused=re.match(r"\d+/\d+:select\b", keys) is not None,
    )


def _box(lines: List[str]) -> Optional[int]:
    """맨 아래에 있는 온전한 입력칸의 첫 줄."""
    for top in range(len(lines) - 1, 0, -1):
        if not _BOX_FIRST.match(lines[top]) or not _BOX_TOP.match(lines[top - 1]):
            continue
        below = next((line for line in lines[top + 1:] if not _BOX_ROW.match(line)), "")
        return top if _BOX_BOTTOM.match(below) else None
    return None


def _typed(rows: List[Row]) -> str:
    out = []
    for number, row in enumerate(rows):
        text = "".join(ch for ch, suggested in row if not suggested).replace("\u00a0", " ").strip()
        text = text[1:-1] if text.endswith("│") and len(text) > 1 else text[1:]
        out.append(text.replace("❯", "", 1).strip() if number == 0 else text.strip())
    return "\n".join(out).strip()
