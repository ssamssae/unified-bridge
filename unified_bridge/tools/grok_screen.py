"""그록 화면 한 장을 읽는다. tmux 도 파일도 모른다.

입력은 `tmux capture-pane -p -e` 가 낸 글이다. 입력칸은 1.0.87 과 2.0.25, 질문 카드와 허가 카드는 2.0.25
실물 화면에 맞췄다. 나머지 표시는 지금 쓰는 그록 브릿지가 실물에서 모은 글자다. 화면에서는 상태만 읽고
답과 질문은 읽지 않는다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional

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
# 하위 작업을 멈출지 묻는 창과, 멈추는 중인 화면. 여기에 떨어진 키는 다른 뜻이 된다.
_BLOCKED = re.compile(r"\bstop them\?|^\W*cancelling\b", re.IGNORECASE | re.MULTILINE)

_LIVE_LINES = 16  # 위쪽은 지난 대화다


@dataclass(frozen=True)
class Screen:
    composer: Optional[str]  # 입력칸에 있는 글. 칸이 안 보이면 None
    working: bool
    asking: bool  # 질문 카드가 떠 있다
    blocked: bool
    approval: bool = False  # 도구 허가 카드가 떠 있다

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
    return Screen(
        composer=typed,
        working=bool(_WORKING.search(live)),
        asking=bool(_ASKING.search(live)),
        blocked=bool(_BLOCKED.search(live)),
        approval=bool(_APPROVAL.search(live)),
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
