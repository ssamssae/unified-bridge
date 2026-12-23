"""설정을 읽어 브릿지를 켜고, Ctrl+C 나 SIGTERM 을 받으면 끈다."""

from __future__ import annotations

import signal
import threading
from typing import Any, Callable, List

from ..core import Allowlist, Bridge
from ..ports import MessengerPort
from ..types import Inbound, Result
from . import Env, SetupError, say
from .accounts import ACCOUNTS
from .install import WINDOWS_NOT_READY
from .old_bridges import refuse_if_running
from .pairing import is_code
from .store import Config, Store
from .tool_windows import WORDS, look

_START_ERRORS = {
    "combo_already_running": "이 조합은 이미 켜져 있어요. 두 번 켤 수 없어요.",
    "seen_file_unreadable": "받은 글 기록이 깨져서 켤 수 없어요. remove 로 지우고 다시 설치해 주세요.",
    "start_failed": "브릿지를 켜지 못했어요. %s 창이 떠 있는지 봐 주세요. doctor 로 확인할 수 있어요.",
}
_LOCAL_START_FAILED = "브릿지를 켜지 못했어요. doctor 로 확인해 주세요."


class _Stopped(BaseException):
    """기다리던 요청을 끊는다. Exception 이면 메신저 부품이 통신 오류로 알고 삼킨다."""


class _StoppableMessenger:
    """메신저를 기다리는 동안에만 신호로 바로 끊는다.

    글을 AI 에 넣거나 답을 보내는 중에는 끊지 않는다. 그 일이 끝난 뒤에 멈춘다. 받다가 끊긴
    글은 텔레그램에 받았다고 알리기 전이라서 다음에 켤 때 다시 온다. 디스코드는 글을 쌓아 두지
    않고 슬랙은 받자마자 알리기 때문에, 바로 그 순간에 온 글은 다시 오지 않는다.

    설치가 끝난 뒤에 또 보낸 짝짓기 코드도 여기서 버린다.
    """

    def __init__(
        self, inner: MessengerPort, stop: threading.Event, started: Callable[[], None], pairing_code: str
    ) -> None:
        self.supports_typing = inner.supports_typing
        self.send = inner.send
        self.ack_press = inner.ack_press
        self._inner = inner
        self._stop = stop
        self._started = started
        self._pairing_code = pairing_code
        self._waiting = False

    def start(self) -> Result:
        result = self._interruptible(self._inner.start, Result("stopped"))
        if result.ok:
            self._started()
        return result

    def poll(self, timeout: float) -> List[Inbound]:
        inbounds = self._interruptible(lambda: self._inner.poll(timeout), [])
        return [inbound for inbound in inbounds if not is_code(inbound.text, self._pairing_code)]

    def on_signal(self, *_: Any) -> None:
        self._stop.set()
        if self._waiting:
            self._waiting = False
            raise _Stopped()

    def _interruptible(self, call: Callable[[], Any], stopped: Any) -> Any:
        try:
            self._waiting = True
            try:
                return stopped if self._stop.is_set() else call()
            finally:
                self._waiting = False
        except _Stopped:
            return stopped


def run(env: Env, store: Store, combo: str) -> int:
    if env.windows:
        raise SetupError(WINDOWS_NOT_READY)
    config = store.load(combo)
    refuse_if_running(env, combo, store.tokens(combo))
    stop = threading.Event()
    port = ACCOUNTS[config.messenger].port(env, combo, config.chat_id, store.token_file(combo), store.state_dir)
    messenger = _StoppableMessenger(
        inner=port,
        stop=stop,
        started=lambda: say("%s 브릿지를 켰어요. 끄려면 Ctrl+C 를 누르세요." % combo),
        pairing_code=config.pairing_code,
    )
    bridge = Bridge(
        combo_id=combo,
        state_dir=store.state_dir,
        agent_session=config.agent_session,
        allowlist=Allowlist(chat_id=config.chat_id, sender_id=config.sender_id),
        messenger=messenger,
        tool=env.tool(config.tool, config.agent_session),
    )
    before = {number: signal.signal(number, messenger.on_signal) for number in (signal.SIGINT, signal.SIGTERM)}
    try:
        result = bridge.run(stop)
    finally:
        for number, handler in before.items():
            signal.signal(number, handler)
    if not result.ok and not stop.is_set():
        raise SetupError(_why(env, config, result.error))
    say("브릿지를 껐어요.")
    return 0


def _why(env: Env, config: Config, error: str) -> str:
    """브릿지가 켜지지 않은 까닭."""
    if error == "start_failed" and config.tool == "local":
        return _LOCAL_START_FAILED
    if error == "start_failed" and config.tool == "cursor":  # 이름만 커서인 창일 수 있다
        reason = look(env, config.tool, config.agent_session)[1]
        if reason:
            return reason
    return _START_ERRORS.get(error, error).replace("%s", WORDS[config.tool].name)
