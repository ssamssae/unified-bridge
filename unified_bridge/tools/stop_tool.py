"""커서와 그록이 하던 일을 메신저에서 멈추는 부분.

두 도구 모두 멈추는 키는 Ctrl+C 다. 그런데 같은 키가 쉬는 화면에서는 도구를 끄는 키이고, 질문이나 허가
화면에서는 그것만 건너뛰는 키다. 그래서 이렇게 한다.

1. 일하는 중이거나 카드가 떠 있는 것을 본 뒤에만 누른다. 쉬는 화면에서는 누르지 않는다.
2. 멈춘 것을 화면이나 기록에서 본 뒤에만 멈췄다고 한다.
3. 답을 시작하기 전에 멈추면 넣은 글이 입력칸으로 돌아온다. 두면 다음 글을 못 넣으므로 지운다. 사람이 치다
   만 글은 건드리지 않는다.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from ..language import tr
from ..ports import ALREADY_ENDED
from ..types import OK, Result
from .card_tool import CARD_REFUSALS, CardTool, refusal_words
from .tmux_tool import Window

STOPPED_LATE_TEXT = "하던 일이 이제 멈췄어요."
LEFTOVER_TEXT = "컴퓨터의 AI 창 입력칸에 보낸 글이 남아 있어요. 지워야 다음 글을 보낼 수 있어요."
RUNNING_TEXT = "뒤에서 돌리던 명령은 컴퓨터에 남아 있을 수 있어요. 컴퓨터의 AI 창을 확인해 주세요."

# 까닭 코드마다 사용자에게 보일 문구. {이} 는 그 도구의 이름이다.
_REFUSALS = {
    "window_gone": CARD_REFUSALS["window_gone"],
    "stop_scrolled": "컴퓨터에서 창을 위로 올려 둬서 멈추지 못했어요. 창을 맨 아래로 내린 뒤 다시 보내 주세요.",
    "stop_not_working": "{이} 일하는 중인지 확인하지 못해서 멈추지 않았어요. 컴퓨터 화면을 확인해 주세요.",
    "stop_unconfirmed": "멈췄는지 확인하지 못했어요. 컴퓨터 화면을 확인해 주세요.",
}


@dataclass
class StopState:
    """턴마다 하나."""

    draft: str = ""  # 키를 누르기 전에 입력칸에 있던, 사람이 치던 글
    pressed: bool = False  # 메신저에서 멈추라고 해서 Ctrl+C 를 눌렀다
    done: bool = False  # 그래서 멈춘 것을 확인했다


class StopTool(CardTool):
    # 도구마다 채운다. turn 에는 window 와 stop 이 있다.

    def _composer(self, window: Window) -> Optional[str]:
        """입력칸에 있는 글. 칸이 안 보이면 None."""
        raise NotImplementedError

    def _clear(self, window: Window) -> bool:
        """쉬는 화면의 입력칸을 비운다."""
        raise NotImplementedError

    def _left_running(self, window: Window) -> bool:
        """멈춘 뒤에도 뒤에서 도는 명령이 화면에 남아 있다."""
        return False

    def _over(self, turn: Any) -> bool:
        """멈출 것도 없이 끝났다."""
        raise NotImplementedError

    def _at_work(self, turn: Any) -> bool:
        """지금 Ctrl+C 를 눌러도 도구를 끄는 키가 되지 않는다."""
        raise NotImplementedError

    def _cancel(self, turn: Any) -> bool:
        """키를 누르고, 멈춘 것을 확인했으면 True."""
        raise NotImplementedError

    def _halt(self, turn: Any, subject: str) -> Result:
        code = self._stop_code(turn)
        if code:
            self._log.info("stop_refused code=%s", code)
            return Result(code, notice=refusal_words(_REFUSALS, code, subject))
        turn.stop.done = True
        if not turn.stop.draft and self._composer(turn.window) and not self._clear(turn.window):
            return Result(notice=tr(LEFTOVER_TEXT))
        return Result(notice=tr(RUNNING_TEXT)) if self._left_running(turn.window) else OK

    def _stop_code(self, turn: Any) -> str:
        """빈 문자열이면 멈췄고, 아니면 까닭 코드다."""
        window = self._window(turn.window.pane)
        if window is None or window.pid != turn.window.pid:
            return "window_gone"
        if window.scrolled:
            return "stop_scrolled"
        if not self._wait(self._answer_seconds, lambda: self._over(turn) or self._at_work(turn)):
            return "stop_not_working"
        if self._over(turn):
            return ALREADY_ENDED
        if self._cancel(turn):
            return ""
        return ALREADY_ENDED if self._over(turn) else "stop_unconfirmed"
