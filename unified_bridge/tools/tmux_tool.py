"""이미 떠 있는 tmux 창의 AI 도구를 다루는 부품들이 같이 쓰는 바탕.

창과 프로세스를 찾고 글과 키를 넣는 일만 한다. 화면의 뜻과 기록은 도구마다 달라서 모른다.
"""

from __future__ import annotations

import logging
import secrets
import subprocess
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple, Type

from ..feedback import stuck
from ..language import tr
from ..ports import ToolRefused
from ..types import QuestionResult, Turn
from .terminal_text import clean

# 받은 파일을 AI 에게 알리는 줄. (경로, 이름)
_ATTACHMENT_LINES = {"photo": '[사진: "%s"%s]', "file": '[파일: "%s"%s]', "voice": '[음성: "%s"%s]'}

# 뒤에는 뼈대가 「컴퓨터에서 답해 주세요」를 붙인다.
UNKNOWN_TEXT = stuck("컴퓨터의 AI 창에 모르는 화면이 떠 있어서 더 읽지 못하고 있어요. 무언가를 묻는 화면일 수 있어요.")
UNKNOWN_SECONDS = 30.0  # 다시 그리는 중이거나 사람이 잠깐 연 화면으로 볼 때까지
FOLDER_CHANGED_TEXT = (
    "연결한 창의 자리에 다른 폴더의 AI 가 떠 있어서 붙지 않았어요. 연결할 때와 같은 폴더에서 AI 를 켜 주세요. "
    "지금 폴더에서 쓰려면 컴퓨터에서 unified-bridge run <조합> 을 한 번 쳐서 바꿀 수 있어요."
)


def anywhere() -> str:
    """정해 둔 폴더가 없다."""
    return ""


class Window(NamedTuple):
    pane: str
    scrolled: bool
    pid: int  # 창 앞에서 도는 그 도구


@dataclass
class Hold:
    """붙은 창. 칸 번호는 앞의 칸을 닫으면 당겨져서 다른 창을 가리킨다. 그래서 %번호 로 붙들어 둔다.

    saved 는 설정에 적힌 폴더를 읽는다. 켜져 있는 동안에도 사람이 바꿀 수 있어서 견줄 때마다 부른다. 적기 전에 설치한
    사람은 비어 있고, 그러면 처음 붙은 창의 폴더(folder)와 견준다.
    """

    pane: str = ""
    pid: int = 0
    folder: str = ""
    saved: Callable[[], str] = field(default=anywhere)


class TmuxTool:
    """target 은 tmux 대상 창이다(세션 이름, 세션:창.칸, %번호)."""

    # 도구마다 채운다.
    _name: str
    _log: logging.Logger
    _error: Type[ToolRefused]
    _tmux_refused: Type[ToolRefused]  # tmux 가 0 이 아닌 값으로 끝났다. _error 의 하위 클래스다
    _step: float  # 다시 보기까지 쉬는 초

    def __init__(
        self, target: str, tmux: Sequence[str], ps: Sequence[str], folder: Callable[[], str] = anywhere
    ) -> None:
        if not target.strip():
            raise ValueError("target is empty")
        self._target = exact_target(target.strip())
        self._tmux_command = tuple(tmux)
        self._ps_command = tuple(ps)
        self._hold = Hold(saved=folder)

    @staticmethod
    def _is_tool(args: str) -> bool:
        """ps 가 보여 준 명령줄이 그 도구인가."""
        raise NotImplementedError

    def _command_timeout(self) -> float:
        raise NotImplementedError

    # 창과 프로세스

    def here(self) -> bool:
        """창에 그 도구가 떠 있는가."""
        return self._locate() is not None

    def _locate(self) -> Optional[Window]:
        """붙들어 둔 창. 거기에 그 도구가 없으면 설치할 때 고른 자리를 본다."""
        if self._hold.pane:
            try:
                window = self._window(self._hold.pane)
            except self._tmux_refused:
                window = None  # 그 칸이 닫혔다
            if window is not None:
                return window
        return self._window(self._target)

    def _attach(self) -> Optional[Window]:
        """글을 넣을 창. 처음 붙거나, 그 도구가 새로 켜졌거나, 다른 칸이면 정해 둔 폴더일 때만 붙는다."""
        window, hold = self._locate(), self._hold
        if window is None or (window.pane, window.pid) == (hold.pane, hold.pid):
            return window
        folder, wanted = self._folder(window.pane), hold.saved() or hold.folder
        if (hold.pane or wanted) and (not folder or folder != wanted):
            raise self._failure("folder_changed")
        hold.pane, hold.pid, hold.folder = window.pane, window.pid, folder
        return window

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

    def work_dir(self) -> str:
        """그 도구가 켜진 폴더. 도구가 셸에서 cd 해도 바뀌지 않는다. 모르면 빈 문자열."""
        return self._hold.pane and self._folder(self._hold.pane) or self._folder(self._target)

    def _folder(self, target: str) -> str:
        try:
            return self._tmux("display-message", "-p", "-t", target, "#{pane_current_path}").rstrip("\n")
        except self._error:
            return ""

    # 모르는 화면

    @staticmethod
    def _unknown(turn: Any, unknown: bool, seconds: float = UNKNOWN_SECONDS) -> Optional[QuestionResult]:
        """아는 것이 하나도 없는 화면이 이어지면 알릴 말. AI 도구의 판이 올라 창의 모양이 바뀌면 이렇게 된다."""
        now = time.monotonic()
        if not unknown:
            turn.unknown_since = None
        elif turn.unknown_since is None:
            turn.unknown_since = now
        elif now - turn.unknown_since >= seconds:
            return QuestionResult(prompt=tr(UNKNOWN_TEXT))
        return None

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
        lines.append(tr(_ATTACHMENT_LINES[attachment.kind]) % (
            attachment.local_path, tr(', 이름: "%s"') % name if name else ""
        ))
    text = "\n".join(line for line in lines if line)
    if not text.strip():
        raise error("empty_prompt")
    return text
