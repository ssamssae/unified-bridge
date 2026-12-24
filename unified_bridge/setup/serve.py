"""자동 시작이 켜는 브릿지. launchd 나 systemd 가 「service run <조합>」으로 부른다.

터미널에서 켠 run 과 다른 점은 셋이다. AI 창이 없어도 켜져서 기다린다. 기다리면 풀릴 일은 쉬었다가 다시
해 본다. 고쳐야 풀리는 일이면 까닭을 적고 끝낸다. 화면이 없어서 기록은 파일에 남긴다.
"""

from __future__ import annotations

import json
import logging
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
from logging.handlers import RotatingFileHandler
from typing import Any, Dict, List, Mapping, Optional, Sequence

from ..language import tr
from ..ports import MessengerPort, ToolAdapter, ToolRefused
from ..state import ensure_private_dir
from ..types import Capabilities, Choice, Inbound, Outbound, Result, ToolResult, Turn
from . import WINDOWLESS, Env, SetupError
from .accounts import ACCOUNTS
from .gemini_folder import why_not
from .old_bridges import refuse_if_running
from .pairing import Reply
from .runner import _START_ERRORS, connect
from .store import Store
from .tool_windows import words_of

# 끝나는 값. 등록 파일(service.py)이 이 값으로 다시 켤지 정한다.
GAVE_UP = 0  # 다시 켜도 소용없다. launchd 는 0 으로 끝난 것만 다시 켜지 않는다
STOPPED = 75  # 밖에서 껐다. 등록이 남아 있으면 다시 켠다

FIRST_WAIT = 5.0
LONGEST_WAIT = 60.0
TRIES = 8  # 이어서 이만큼 실패하면 그만둔다. 인터넷이 없거나 다른 브릿지가 켜져 있는 것은 세지 않는다
STEADY = 600.0  # 이만큼 켜져 있었으면 앞의 실패는 잊는다
LOG_BYTES = 500_000  # 기록 파일 하나의 크기. 지난 것 하나를 더 둔다

BY_HAND = "터미널에서 켜 둔 브릿지가 있어요. 그쪽을 Ctrl+C 로 끄면 1분 안에 이어받아요."
CRASHED = "브릿지가 오류로 멈췄어요. (%s)"
_ABSENT = "컴퓨터에 %s 창이 아직 없어서 글을 전달하지 않았어요. 창을 켠 뒤 다시 보내 주세요."
_WINDOW_TIMEOUT = 30.0

log = logging.getLogger("unified_bridge.service")


class _Later(Exception):
    """기다리면 풀릴 수 있는 일. counts 면 TRIES 번까지만 해 본다."""

    def __init__(self, reason: str, counts: bool = False) -> None:
        super().__init__(reason)
        self.counts = counts


def absent(tool: str) -> str:
    return tr(_ABSENT) % words_of(tool).name


def serve(env: Env, store: Store, combo: str, window_command: Sequence[str]) -> int:
    usual = os.umask(0o077)
    with open(os.devnull, "w") as nowhere:
        stderr, sys.stderr = sys.stderr, nowhere  # 파이썬이 저절로 찍는 오류에는 주소나 글이 섞일 수 있다
        handler = _open_log(store, combo)
        try:
            return _Service(env, store, combo).run(window_command, usual)
        finally:
            logging.getLogger("unified_bridge").removeHandler(handler)
            handler.close()
            sys.stderr = stderr
            os.umask(usual)


def read_note(store: Store, combo: str) -> Dict[str, str]:
    """마지막으로 적은 상태. 없거나 못 읽으면 비어 있다."""
    try:
        note = json.loads(store.service_note(combo).read_text(encoding="utf-8"))
        return {key: str(note[key]) for key in ("state", "reason", "at")}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def _open_log(store: Store, combo: str) -> logging.Handler:
    path = store.service_log(combo)
    ensure_private_dir(path.parent.parent)
    ensure_private_dir(path.parent)
    handler = RotatingFileHandler(path, maxBytes=LOG_BYTES, backupCount=1, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    logging.getLogger("unified_bridge").addHandler(handler)
    logging.getLogger("unified_bridge").setLevel(logging.WARNING)
    log.setLevel(logging.INFO)
    return handler


class _Service:
    def __init__(self, env: Env, store: Store, combo: str) -> None:
        self._env = env
        self._store = store
        self._combo = combo
        self._stop = threading.Event()
        self._cut: Any = None  # 지금 메신저를 기다리는 것을 끊는 함수
        self._noted = ("", "")

    def run(self, window_command: Sequence[str], umask: int) -> int:
        before = {number: signal.signal(number, self._on_signal) for number in (signal.SIGINT, signal.SIGTERM)}
        try:
            if window_command:
                _open_window(window_command, umask)
            return self._keep_running()
        finally:
            for number, handler in before.items():
                signal.signal(number, handler)

    def _on_signal(self, *_: Any) -> None:
        self._stop.set()
        if self._cut is not None:
            self._cut()

    def _keep_running(self) -> int:
        failures = tries = 0
        while not self._stop.is_set():
            began = time.monotonic()
            counts = True
            try:
                self._once()
                continue
            except SetupError as exc:
                return self._give_up(str(exc))
            except _Later as exc:
                reason, counts = str(exc), exc.counts
            except Exception as exc:
                reason = tr(CRASHED) % type(exc).__name__  # 예외의 글에는 토큰이 든 주소가 있을 수 있다
            finally:
                self._cut = None
            if time.monotonic() - began > STEADY:
                failures = tries = 0
            failures += counts
            if failures >= TRIES:
                return self._give_up(reason)
            self._note("waiting", reason)
            self._stop.wait(min(FIRST_WAIT * 2 ** min(tries, 10), LONGEST_WAIT))
            tries += 1
        self._note("off")
        return STOPPED

    def _once(self) -> None:
        """한 번 켠다. 밖에서 끌 때까지 돌아오지 않는다. SetupError 는 고쳐야 풀리는 일이다."""
        config, tokens = self._store.load(self._combo), self._store.tokens(self._combo)
        tool = self._env.tool(config.tool, config.agent_session, lambda: self._store.load(self._combo).folder)
        if config.tool not in WINDOWLESS:
            tool = WaitingTool(tool, absent(config.tool))
        trouble = why_not(self._env, config.agent_session) if config.tool == "gemini" else ""
        if trouble:  # 폴더가 나중에 이어지는 디스크에 있을 수 있다
            raise _Later(trouble, counts=True)
        try:
            refuse_if_running(self._env, self._combo, tokens)
        except SetupError as exc:
            raise _Later(str(exc)) from None
        checked: List[_Checked] = []

        def check_first(port: MessengerPort) -> MessengerPort:
            checked.append(_Checked(port, self._env, self._combo, tokens))
            return checked[0]

        bridge, self._cut = connect(
            self._env, self._store, self._combo, config, tool, self._stop,
            started=lambda: self._note("on"), wrap=check_first,
        )
        result = bridge.run(self._stop)
        if result.ok or self._stop.is_set():
            return
        if result.error == "combo_already_running":
            raise _Later(tr(BY_HAND))
        problem = checked[0].problem
        if problem.error and not problem.again:
            raise SetupError(problem.error)
        if result.error == "seen_file_unreadable":
            raise SetupError(tr(_START_ERRORS[result.error]))
        # start_failed 는 예외였다는 뜻이고, 나머지는 메신저 부품이 사용자에게 하는 말이다.
        reason = tr(CRASHED) % result.error if result.error == "start_failed" else tr(result.error)
        raise _Later(reason, counts=not problem.again)

    def _give_up(self, reason: str) -> int:
        self._note("stopped", reason)
        return GAVE_UP

    def _note(self, state: str, reason: str = "") -> None:
        """service status 와 doctor 가 읽는 상태. 바뀔 때만 적는다."""
        if (state, reason) == self._noted:
            return
        self._noted = (state, reason)
        words = tr({"on": "켰어요", "waiting": "기다려요", "stopped": "멈췄어요", "off": "껐어요"}[state])
        log.info("%s%s", words, ": " + " ".join(reason.split()) if reason else "")
        path = self._store.service_note(self._combo)
        fd, temp = tempfile.mkstemp(dir=str(path.parent), prefix=".service-")
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"state": state, "reason": reason, "at": time.strftime("%Y-%m-%d %H:%M:%S")}, handle,
                      ensure_ascii=False)
        os.replace(temp, path)


def _open_window(command: Sequence[str], umask: int) -> None:
    """손님이 고른 명령을 한 번 실행한다. 같은 이름의 세션이 있으면 tmux 가 거절하고, 그대로 둔다.

    umask 는 이 프로그램이 바꾸기 전의 것이다. 여기서 켜진 AI 가 만드는 파일은 손님의 보통 권한을 따른다.
    """
    try:
        done = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=_WINDOW_TIMEOUT, umask=umask)
        log.info(tr("AI 창을 켜는 명령을 실행했어요. (끝난 값 %d)"), done.returncode)
    except (OSError, subprocess.SubprocessError) as exc:
        log.info(tr("AI 창을 켜는 명령을 실행하지 못했어요. (%s)"), type(exc).__name__)


class _Checked:
    """연결하기 전에 토큰부터 확인하는 메신저. 고쳐야 할 일인지 기다릴 일인지가 거기서 갈린다."""

    def __init__(self, inner: MessengerPort, env: Env, combo: str, tokens: Mapping[str, str]) -> None:
        self.supports_typing = inner.supports_typing
        self.max_upload = inner.max_upload
        self.poll = inner.poll
        self.send = inner.send
        self.ack_press = inner.ack_press
        self.problem = Reply()
        self._inner = inner
        self._env = env
        self._account = ACCOUNTS[combo.split("-")[1]]
        self._tokens = tokens

    def start(self) -> Result:
        for slot in self._account.slots:
            reply = self._account.check(self._env, slot.key, self._tokens[slot.key])
            if reply.error:
                self.problem = reply
                return Result(reply.error)
        return self._inner.start()


class WaitingTool:
    """AI 창이 아직 없어도 브릿지를 켜 둔다. 글이 올 때마다 창을 찾고, 찾은 뒤로는 그 도구 그대로다."""

    def __init__(self, inner: ToolAdapter, notice: str) -> None:
        self._inner = inner
        self._notice = notice
        self._found: Optional[Capabilities] = None

    def capabilities(self) -> Capabilities:
        return _Abilities(self)  # type: ignore[return-value]

    def now(self) -> Capabilities:
        """창을 못 찾았으면 다 된다고 한다. 그래야 사진도 submit 까지 가서 까닭을 듣는다."""
        try:
            return self._look()
        except ToolRefused:
            return Capabilities(queue=True, photo=True, file=True, voice=True, approval=True, typing=True)

    def work_dir(self) -> str:
        """창을 못 찾았으면 빈 문자열이다."""
        try:
            self._look()
        except ToolRefused:
            return ""
        return self._inner.work_dir()

    def submit(self, turn: Turn) -> str:
        try:
            self._look()
        except ToolRefused as exc:
            code = str(exc)
            if code == "tmux_failed" or code.endswith("_not_in_window"):
                raise ToolRefused(code, self._notice) from None
            raise
        return self._inner.submit(turn)

    def poll(self, turn_id: str) -> ToolResult:
        return self._inner.poll(turn_id)

    def answer(self, turn_id: str, choice: Choice) -> Result:
        return self._inner.answer(turn_id, choice)

    def stop(self, turn_id: str) -> Result:
        return self._inner.stop(turn_id)

    def _look(self) -> Capabilities:
        if self._found is None:
            self._found = self._inner.capabilities()
        return self._found


class _Abilities:
    """Capabilities 자리에 넣는다. 뼈대는 켤 때 한 번만 묻는데, 그때는 창이 없을 수 있다."""

    def __init__(self, tool: WaitingTool) -> None:
        self._tool = tool

    def __getattr__(self, name: str) -> Any:
        return getattr(self._tool.now(), name)
