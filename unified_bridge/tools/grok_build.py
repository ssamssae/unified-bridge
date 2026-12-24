"""그록 빌드(Grok Build)에 글을 넣고 답을 읽는 부품.

커서는 2026년 11월 30일에 그록 빌드로 이름이 바뀌었다. 창에는 세 가지가 떠 있을 수 있다.

그록 빌드 2.x        grok 명령. cursor-agent 와 agent 명령도 이것을 켜는 컴퓨터가 많다
옛 그록 CLI 1.x      grok 명령
옛 커서 CLI          cursor-agent 와 agent 명령

글을 넣을 때마다 그 창에서 실제로 도는 프로그램을 보고 맞는 부품에 맡긴다. 쓰던 창에서 옛 커서를 끄고
그록 빌드를 켜도 설치를 다시 할 필요가 없다.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional, Sequence, Union

from ..types import Capabilities, Choice, Result, ToolResult, Turn
from .cursor import NAMES as CURSOR_NAMES, CursorTool
from .grok import GrokTool
from .tmux_tool import anywhere

_Part = Union[GrokTool, CursorTool]


class GrokBuildTool:
    """target 은 tmux 대상 창이다(세션 이름, 세션:창.칸, %번호)."""

    def __init__(
        self,
        target: str,
        grok_dir: Optional[Path] = None,
        cursor_dir: Optional[Path] = None,
        tmux: Sequence[str] = ("tmux",),
        ps: Sequence[str] = ("ps",),
        lsof: Sequence[str] = ("lsof",),
        proc_dir: Path = Path("/proc"),
        folder: Callable[[], str] = anywhere,
    ) -> None:
        self._grok = GrokTool(target, grok_dir, tmux, ps, folder=folder)
        self._renamed = GrokTool(target, grok_dir, tmux, ps, names=CURSOR_NAMES)
        self._cursor = CursorTool(target, cursor_dir, tmux, ps, lsof, proc_dir)
        self._renamed._hold = self._cursor._hold = self._grok._hold  # 셋이 같은 창 하나에 붙는다
        self._busy: _Part = self._grok  # 마지막으로 글을 넣은 부품

    def capabilities(self) -> Capabilities:
        """창에 셋 다 없으면 예외를 낸다. 뼈대는 그때 시작을 거절한다."""
        return self._part().capabilities()

    def work_dir(self) -> str:
        return self._part().work_dir()

    def submit(self, turn: Turn) -> str:
        part = self._part()
        turn_id = part.submit(turn)
        self._busy = part
        return turn_id

    def poll(self, turn_id: str) -> ToolResult:
        return self._busy.poll(turn_id)

    def answer(self, turn_id: str, choice: Choice) -> Result:
        return self._busy.answer(turn_id, choice)

    def stop(self, turn_id: str) -> Result:
        return self._busy.stop(turn_id)

    def _part(self) -> _Part:
        """셋 다 없으면 그록 부품을 준다. 그 부품이 창에 없다고 말한다."""
        if self._grok.here() or not self._cursor.here():
            return self._grok
        # 이름은 옛 커서의 명령인데 실제로 도는 파일은 그록인 창이 있다.
        return self._renamed if self._cursor.is_grok() else self._cursor
