"""클로드 코드 화면 한 장을 읽는다. tmux 도 파일도 모른다.

입력은 `tmux capture-pane -p -e` 가 낸 글이다. 흐린 글씨(SGR 2)를 알아야 빈 입력칸의
제안 글과 사람이 치던 글을 가를 수 있다.

입력칸이 보이면 질문 화면도 승인 화면도 아니다. 두 화면은 입력칸을 덮는다. 그래서 답변
글에 「1. Yes」 같은 줄이 있어도 입력칸이 보이는 한 승인 화면으로 읽지 않는다.

창 위에는 지난 대화가 그대로 보이고, 거기에는 AI 가 무엇이든 적을 수 있다. 허가 창을 질문으로 읽으면
사용자는 다른 것을 보고 허락하게 된다. 그래서 허가 창인지부터 보고, 질문은 창의 가로줄 바로 밑에 머리가
있을 때만 읽는다. 대화의 글은 두 칸 들여 그려서 첫 칸부터 그은 가로줄이 될 수 없다.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import FrozenSet, List, Optional, Tuple

from .claude_permit import Permit, asks_trust, read_permit
from .terminal_text import cells, compact

_RULE = re.compile(r"[─▔]{8,}")
_OPTION = re.compile(r"^(\s*(?:❯\s*)?)(\d{1,2})\.\s+(\S.*)$")
_STEP = re.compile(r"^\s*(❯\s*)?(?:Submit|Next)$")
_CHECKBOX = re.compile(r"^\[([ ✔xX])\]\s*")
_FREEFORM = re.compile(r"type something(?: else)?\.?", re.IGNORECASE)
_CHAT = re.compile(r"^\s*(?:❯\s*)?(?:\d{1,2}\.\s+)?chat about this$", re.IGNORECASE)
_HEADER_OLD = re.compile(r"^\s*(?:←\s+)?[☐☒]\s+\S")
_HEADER_NEW = re.compile(r"^\s*Ask(?: · | {2,})\S")
_TABS = re.compile(r"^\s*←\s.*→$|^\s*Ask {2,}\S.*\sSubmit$")
_CLIPPED = re.compile(r"^[↑↓] \d+ more lines?(?: · \+\d+ more options?)?$")
_MORE_OPTIONS = re.compile(r"\+\d+ more options?$")
_TITLE_ROW = re.compile(r"^─* \S.* ─+$")
# 창이 낮으면 입력칸의 위나 아래를 접는다. 윗줄에는 대화 이름이 이어서 나올 수 있고, 이름이 길면 사이의 가로줄이 없다.
_FOLDED_ABOVE = re.compile(r"─+ ↑ (\d+) more .*─")
_FOLDED_BELOW = re.compile(r"─+ ↓ (\d+) more ─+")
_REVIEW = "Ready to submit your answers?"
_REVIEW_LABELS = ("Submit answers", "Cancel")

_HINTS = frozenset({
    "enter to select", "enter to submit", "enter to confirm", "space to toggle",
    "↑/↓ to navigate", "tab/arrow keys to navigate", "←/→ to switch", "tab to switch questions",
    "n to add notes", "ctrl+g to edit in vim", "esc to cancel",
})
# 이 안내가 있으면 커서가 놓인 줄이 직접 쓰는 칸이다. 그 줄의 글은 보기 이름이 아니다.
_TYPING_HINTS = frozenset({"enter to submit", "ctrl+g to edit in vim"})

_WORKING = re.compile(
    r"^\s*[·✢✳✶✻✽*]\s*(?:[A-Za-z][A-Za-z'-]*|Compacting conversation)(?:…|\.{3})"
    r"|esc to interrupt",
    re.IGNORECASE | re.MULTILINE,
)
_APPROVAL = re.compile(
    r"^\s*(?:❯\s*)?1\.\s*yes\b"
    r"|^\s*❯\s*(?:\d\.\s*)?(?:yes|no|allow|deny)\b"
    r"|\bdo you want to (?:proceed|allow|make|create|run|delete|continue)\b"
    r"|\brequires approval\b",
    re.IGNORECASE | re.MULTILINE,
)


_LIVE_LINES = 16  # 위쪽은 지난 대화다


@dataclass(frozen=True)
class Option:
    label: str
    detail: str = ""


@dataclass(frozen=True)
class ScreenQuestion:
    """화면에 떠 있는 질문. 보기 번호는 1부터 센다."""

    readable: bool
    title: str = ""
    options: Tuple[Option, ...] = ()  # 직접 쓰는 칸은 뺀다
    multi: bool = False
    tabs: bool = False  # 질문이 여러 개라 하나씩 넘어간다
    preview: bool = False  # 숫자를 눌러도 커서만 옮겨 간다. 엔터를 눌러야 고른다
    review: bool = False  # 답을 모두 고른 뒤의 제출 확인
    freeform: int = 0  # 직접 쓰는 칸의 번호. 없으면 0
    typed: str = ""  # 직접 쓰는 칸에 이미 있는 글
    cursor: int = 0  # 커서가 놓인 번호. 보기 줄이 아니면 0
    on_step: bool = False  # 커서가 Submit·Next 줄에 있다
    checked: FrozenSet[int] = frozenset()

    @property
    def key(self) -> Tuple[str, ...]:
        """커서와 체크가 움직여도 같은 질문이면 같은 값. 제목과 보기 이름이 같아도 설명이 다르면 다른 질문이다.

        미리보기가 있는 질문은 설명 자리에 상자의 조각이 섞일 수 있어서 설명을 보지 않는다.
        """
        return (plain(self.title),) + tuple(
            plain(option.label if self.preview else option.label + option.detail) for option in self.options)


@dataclass(frozen=True)
class Box:
    """입력칸의 모양."""

    columns: int  # 창의 너비
    rows: int  # 접힌 줄까지 센 수
    above: int = 0  # 위로 접혀 보이지 않는 줄의 수
    below: int = 0

    @property
    def folded(self) -> bool:
        return bool(self.above or self.below)


@dataclass(frozen=True)
class Screen:
    composer: Optional[str]  # 입력칸에 사람이 친 글. 접혔으면 보이는 부분만이다. 칸이 안 보이면 None
    working: bool
    question: Optional[ScreenQuestion]
    approval: bool
    permit: Optional[Permit] = None  # 아는 모양의 허가 창. approval 인데 None 이면 모르는 모양이다
    trust: bool = False  # 처음 연 폴더를 믿을지 묻는다
    box: Optional[Box] = None  # 입력칸이 보일 때만 있다


def read_screen(captured: str) -> Screen:
    rows = cells(captured, on=2, off=22)
    lines = ["".join(ch for ch, _ in row).replace("\u00a0", " ").rstrip() for row in rows]
    while lines and not lines[-1]:
        lines.pop()
    composer, box = _composer(rows, lines)
    live = "\n".join(lines[-_LIVE_LINES:])
    working = bool(_WORKING.search(live))
    if composer is not None:
        return Screen(composer, working, None, False, box=box)
    # 허가 창에서는 보통 빈칸이 아닌 빈칸(U+00A0)이 그대로 있어야 명령에 든 것을 알아본다.
    exact = ["".join(ch for ch, _ in row).rstrip(" ") for row in rows]
    permit = read_permit(_without_name(exact[:len(lines)]))
    question = _question(lines) if permit is None else None
    approval = permit is not None or question is None and bool(_APPROVAL.search(live))
    return Screen(None, working, question, approval, permit, asks_trust(lines))


def _composer(rows: List[List[Tuple[str, bool]]], lines: List[str]) -> Tuple[Optional[str], Optional[Box]]:
    """가로줄 사이의 입력칸. 첫 줄은 「❯」로 시작하고, 위가 접혔으면 그 줄은 보이지 않는다.

    흐린 글씨는 제안 글이라 빈 칸으로 본다.
    """
    for top in range(len(lines) - 1, 0, -1):
        above = _FOLDED_ABOVE.fullmatch(lines[top - 1])
        # 윗줄에는 대화 이름이 들어갈 수 있다. 이름이 길면 가로줄 한 칸만 남는다.
        first = lines[top].startswith("❯") and not _OPTION.match(lines[top]) and lines[top - 1].endswith("─")
        if above is None and not first:
            continue
        ends = (i for i in range(top + 1, len(lines)) if _RULE.fullmatch(lines[i]) or _FOLDED_BELOW.fullmatch(lines[i]))
        bottom = next(ends, None)
        if bottom is None:
            continue
        below = _FOLDED_BELOW.fullmatch(lines[bottom])
        if (above or below) and not _only_text(lines[top + (above is None):bottom], lines[bottom + 1:]):
            continue
        typed = [
            "".join(ch if not dim else "" for ch, dim in rows[i][1 if i == top and above is None else 0:])
            for i in range(top, bottom)
        ]
        hidden = [int(fold.group(1)) if fold else 0 for fold in (above, below)]
        box = Box(_width(lines[bottom]), bottom - top + sum(hidden), *hidden)
        return "\n".join(typed).replace("\u00a0", " ").strip(), box
    return None, None


def _only_text(shown: List[str], under: List[str]) -> bool:
    """접힌 입력칸이 맞는가. 글은 두 칸 들여 그리고, 밑에는 고를 것이 없다. 허가 창을 입력칸으로 읽으면 안 된다."""
    return all(not line or line.startswith("  ") for line in shown) and not any("❯" in line for line in under)


def plain(text: str) -> str:
    """견주기 위한 글. 여러 줄이면 클로드가 줄마다 │ 를 그린다."""
    return compact(text.replace("│", ""))


def _question(lines: List[str]) -> Optional[ScreenQuestion]:
    lines = _without_name(lines)
    hints = _pop_hints(lines)
    clipped = False
    while lines and (not lines[-1] or _CLIPPED.match(lines[-1].strip())):
        clipped = clipped or bool(lines[-1])
        if _MORE_OPTIONS.search(lines[-1]):
            return ScreenQuestion(readable=False)
        lines.pop()
    if not hints and _REVIEW not in (line.strip() for line in lines[-6:]):
        return None

    top = _top(lines)
    head = top if top is not None and (_HEADER_OLD.match(lines[top]) or _HEADER_NEW.match(lines[top])) else None
    body = lines[head + 1:] if head is not None else lines[top or 0:]
    if "n to add notes" in hints:
        body = _without_preview_box(body)
    parsed = _options(body, typing=bool(hints & _TYPING_HINTS))
    chat = any(_CHAT.match(line) for line in body)
    if head is None:
        # 같은 안내를 쓰는 다른 고르기 화면(/model 따위)은 질문이 아니다.
        asked = chat or bool(parsed and parsed.freeform)
        return ScreenQuestion(readable=False) if asked else None
    review = _is_review(lines[head], parsed) and not chat
    if clipped or parsed is None or not parsed.title or not (parsed.freeform or chat or review):
        return ScreenQuestion(readable=False)  # 질문에는 늘 직접 쓰는 칸이나 「Chat about this」 가 있다
    return ScreenQuestion(
        readable=True,
        title=parsed.title,
        options=parsed.options,
        multi=parsed.multi,
        tabs=bool(_TABS.match(lines[head])),
        preview="n to add notes" in hints,
        review=review,
        freeform=parsed.freeform,
        typed=parsed.typed,
        cursor=parsed.cursor,
        on_step=parsed.on_step,
        checked=parsed.checked,
    )


def _top(lines: List[str]) -> Optional[int]:
    """창의 가로줄 바로 밑의 줄. 위가 잘려 가로줄이 안 보이면 None. 질문은 「Chat about this」 위에도 줄을 긋는다."""
    tops = [i + 1 for i in range(len(lines) - 1) if _RULE.fullmatch(lines[i]) and not _CHAT.match(lines[i + 1])]
    return tops[-1] if tops else None


def _is_review(header: str, parsed: Optional[ScreenQuestion]) -> bool:
    """답을 모두 고른 뒤의 제출 확인인가. 보기 이름만 보면 안 된다. AI 가 질문의 보기를 그렇게 지을 수 있다."""
    if parsed is None or parsed.freeform or tuple(option.label for option in parsed.options) != _REVIEW_LABELS:
        return False
    names = re.split(r" {2,}", header.strip())[1:-1]  # 「Ask  색 ✔   크기 ✔   Submit」
    return "☐" not in header and all(name.endswith("✔") for name in names if header.lstrip().startswith("Ask"))


def _without_name(lines: List[str]) -> List[str]:
    """이름 붙은 대화는 질문 창과 허가 창 맨 아래에 이름을 그린다."""
    lines = list(lines)
    if lines and _TITLE_ROW.match(lines[-1]) and not _RULE.fullmatch(lines[-1]):
        lines.pop()
        while lines and not lines[-1]:
            lines.pop()
    return lines


def _pop_hints(lines: List[str]) -> FrozenSet[str]:
    """맨 아래 조작 안내를 떼어 낸다. 좁은 창에서는 세 줄까지 접힌다."""
    for count in (3, 2, 1):
        block = lines[-count:]
        if len(block) < count or not all(block):
            continue
        parts = [" ".join(part.split()).lower() for part in " ".join(block).split("·")]
        if parts[-1] == "esc to cancel" and len(parts) > 1 and _HINTS.issuperset(parts):
            del lines[-count:]
            return frozenset(parts)
    return frozenset()


def _options(body: List[str], typing: bool) -> Optional[ScreenQuestion]:
    title: List[str] = []
    labels: List[str] = []
    details: List[List[str]] = []
    cursor = 0
    on_step = False
    column = None
    for line in body:
        text = line.strip()
        if not text or _RULE.fullmatch(text) or _CHAT.match(line):
            continue
        match = _OPTION.match(line)
        # 설명 안의 「1. …」 같은 줄과 가르려고 번호 순서와 칸 자리를 같이 본다.
        if match and int(match.group(2)) == len(labels) + 1 and column in (None, match.end(1)):
            column = match.end(1)
            labels.append(match.group(3).strip())
            details.append([])
            if "❯" in match.group(1):
                cursor = len(labels)
        elif not labels:
            title.append(re.sub(r"^│\s?", "", text))
        elif _STEP.match(line):
            on_step = on_step or "❯" in line
        else:
            details[-1].append(text)
    if len(labels) < 2:
        return None

    multi = bool(_CHECKBOX.match(labels[0]))
    checked = frozenset(
        number for number, label in enumerate(labels, 1)
        if _CHECKBOX.match(label) and _CHECKBOX.match(label).group(1) != " "
    )
    labels = [_CHECKBOX.sub("", label) for label in labels]
    freeform = 0
    typed = ""
    if _FREEFORM.fullmatch(labels[-1]):
        freeform = len(labels)
    elif typing and cursor == len(labels):
        freeform = cursor
        typed = " ".join([labels[-1]] + details[-1])
    options = [Option(label, " ".join(detail)) for label, detail in zip(labels, details)]
    if freeform:
        options.pop()
    if not options:
        return None
    return ScreenQuestion(
        readable=True, title=" ".join(title), options=tuple(options), multi=multi,
        freeform=freeform, typed=typed, cursor=cursor, on_step=on_step, checked=checked,
    )


def _without_preview_box(body: List[str]) -> List[str]:
    """보기 오른쪽에 그린 미리보기 상자를 잘라 낸다. 상자가 시작하는 칸부터 전부 버린다."""
    left = None
    out = []
    for line in body:
        corner = line.find("┌")
        if left is None and corner >= 0:
            left = _width(line[:corner])
        out.append(line if left is None or _RULE.fullmatch(line) else _cut(line, left))
    return out


def _cut(line: str, width: int) -> str:
    used = 0
    for index, ch in enumerate(line):
        used += _width(ch)
        if used > width:
            return line[:index].rstrip()
    return line


def _width(text: str) -> int:
    return sum(
        0 if unicodedata.combining(ch) else 2 if unicodedata.east_asian_width(ch) in "WF" else 1
        for ch in text
    )
