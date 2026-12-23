"""이미 떠 있는 tmux 창의 AI 도구를 다루는 부품들이 같이 쓰는 바탕.

창과 프로세스를 찾고 글과 키를 넣는 일만 한다. 화면의 뜻과 기록은 도구마다 달라서 모른다.
"""

from __future__ import annotations

import logging
import secrets
import subprocess
import time
from typing import Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple, Type

from ..ports import ToolRefused
from ..types import Turn
from .terminal_text import clean

_ATTACHMENT_LABELS = {"photo": "사진", "file": "파일", "voice": "음성"}


class Window(NamedTuple):
    pane: str
    scrolled: bool
    pid: int  # 창 앞에서 도는 그 도구


class TmuxTool:
    """target 은 tmux 대상 창이다(세션 이름, 세션:창.칸, %번호)."""

    # 도구마다 채운다.
    _name: str
    _log: logging.Logger
    _error: Type[ToolRefused]
    _tmux_refused: Type[ToolRefused]  # tmux 가 0 이 아닌 값으로 끝났다. _error 의 하위 클래스다
    _step: float  # 다시 보기까지 쉬는 초

    def __init__(self, target: str, tmux: Sequence[str], ps: Sequence[str]) -> None:
        if not target.strip():
            raise ValueError("target is empty")
        self._target = exact_target(target.strip())
        self._tmux_command = tuple(tmux)
        self._ps_command = tuple(ps)

    @staticmethod
    def _is_tool(args: str) -> bool:
        """ps 가 보여 준 명령줄이 그 도구인가."""
        raise NotImplementedError

    def _command_timeout(self) -> float:
        raise NotImplementedError

    # 창과 프로세스

    def _window(self, target: str) -> Optional[Window]:
        """창이 없거나, 죽었거나, 앞에서 도는 프로그램이 그 도구가 아니면 None."""
        fields = self._tmux(
            "display-message", "-p", "-t", target,
            "#{pane_id} #{pane_dead} #{pane_in_mode} #{pane_pid}",
        ).split()
        if len(fields) != 4 or fields[1] != "0" or not fields[3].isdigit():
            return None
        pid = self._tool_pid(int(fields[3]))
        return Window(fields[0], fields[2] != "0", pid) if pid else None

    def _tool_pid(self, root: int) -> int:
        children: Dict[int, List[int]] = {}
        processes: Dict[int, Tuple[str, str]] = {}
        # 맥의 ps 는 = 뒤를 전부 제목으로 읽는다. 칸마다 -o 를 따로 줘야 한다.
        columns = ("-axww", "-o", "pid=", "-o", "ppid=", "-o", "stat=", "-o", "args=")
        listing = self._run(self._ps_command + columns, "ps_failed")
        for line in listing.splitlines():
            parts = line.split(None, 3)
            if len(parts) == 4 and parts[0].isdigit() and parts[1].isdigit():
                children.setdefault(int(parts[1]), []).append(int(parts[0]))
                processes[int(parts[0])] = (parts[2], parts[3])
        # 창에서 가까운 것부터 본다. 그 도구가 띄운 같은 도구를 고르지 않는다.
        queue = [root]
        for pid in queue:
            stat, args = processes.get(pid, ("", ""))
            if "+" in stat and self._is_tool(args):
                return pid
            queue.extend(children.get(pid, ()))
        return 0

    def _still_there(self, window: Window) -> Optional[bool]:
        """False 는 죽은 것을 확인했다는 뜻이고, None 은 확인하지 못했다는 뜻이다."""
        try:
            now = self._window(window.pane)
        except self._tmux_refused:
            return False  # tmux 서버가 내려갔다
        except self._error:
            return None
        return now is not None and now.pid == window.pid

    # 화면과 키

    def _capture(self, window: Window) -> str:
        return self._tmux("capture-pane", "-p", "-e", "-t", window.pane)

    def _paste(self, window: Window, text: str) -> None:
        """한 덩이로 넣는다. 사용자의 tmux 버퍼를 덮지 않게 이름을 따로 쓰고 바로 지운다."""
        name = "unified-bridge-" + secrets.token_hex(8)
        self._tmux("load-buffer", "-b", name, "-", stdin=text)
        try:
            self._tmux("paste-buffer", "-d", "-p", "-b", name, "-t", window.pane)
        except self._error:
            self._tmux("delete-buffer", "-b", name)
            raise

    def _press(self, window: Window, key: str) -> None:
        self._tmux("send-keys", "-t", window.pane, key)

    def _type(self, window: Window, text: str) -> None:
        if text.endswith(";"):
            text = text[:-1] + "\\;"  # tmux 는 끝의 ; 를 다음 명령의 시작으로 읽는다
        self._tmux("send-keys", "-t", window.pane, "-l", "--", text)

    # 명령

    def _tmux(self, *args: str, stdin: Optional[str] = None) -> str:
        # -u 가 없으면 로케일이 C 인 서비스에서 한글이 깨질 수 있다.
        return self._run(self._tmux_command + ("-u",) + args, "tmux_failed", stdin, self._tmux_refused)

    def _run(
        self,
        command: Tuple[str, ...],
        code: str,
        stdin: Optional[str] = None,
        refused: Optional[Type[ToolRefused]] = None,
    ) -> str:
        try:
            done = subprocess.run(
                command,
                input=(stdin or "").encode("utf-8", "replace"),
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=self._command_timeout(),
            )
        except (OSError, subprocess.SubprocessError):
            done = None
        # 원래 예외에는 명령줄이 들어 있고, 명령줄에는 답 글이 있을 수 있다.
        if done is None:
            raise self._failure(code)
        if done.returncode != 0:
            raise self._failure(code, refused)
        return done.stdout.decode("utf-8", "replace")

    def _wait(self, seconds: float, check: Callable[[], object]) -> bool:
        deadline = time.monotonic() + seconds
        while not check():
            if time.monotonic() >= deadline:
                return False
            time.sleep(self._step)
        return True

    def _failure(self, code: str, kind: Optional[Type[ToolRefused]] = None) -> ToolRefused:
        self._log.warning("%s code=%s", self._name, code)
        return (kind or self._error)(code)


def exact_target(target: str) -> str:
    """tmux 는 이름을 앞부분만 맞아도 고른다. 다른 창을 집지 않게 똑같은 이름만 받는다."""
    if target[0] in "%@$=":
        return target
    return "=" + target if ":" in target else "=" + target + ":"


def with_attachments(turn: Turn, error: Type[ToolRefused]) -> str:
    """글 뒤에 받은 파일의 경로를 한 줄씩 적는다. 넣을 글자가 없으면 error."""
    lines = [clean(turn.text).strip("\n")]
    for attachment in turn.attachments:
        if clean(attachment.local_path) != attachment.local_path or "\n" in attachment.local_path:
            raise error("bad_attachment_path")
        name = attachment.file_name.replace('"', "'")
        lines.append('[%s: "%s"%s]' % (
            _ATTACHMENT_LABELS[attachment.kind], attachment.local_path, ', 이름: "%s"' % name if name else ""
        ))
    text = "\n".join(line for line in lines if line)
    if not text.strip():
        raise error("empty_prompt")
    return text
