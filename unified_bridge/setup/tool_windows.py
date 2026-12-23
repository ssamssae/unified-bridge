"""떠 있는 tmux 창 가운데 고른 AI 도구가 도는 곳을 찾는다. 창을 만들거나 글을 넣지 않는다.

로컬 모델은 창이 없다. local_server.py 에 있다.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from typing import Dict, List, NamedTuple, Optional, Tuple

from ..ports import ToolRefused
from ..tools.cursor_record import program_of
from ..types import Capabilities
from . import Env, SetupError, printable


class Words(NamedTuple):
    """화면 문구에 넣는 이름. 뒤에 붙는 조사가 도구마다 다르다."""

    name: str
    subject: str
    object: str
    command: str = ""  # 터미널에서 켜는 명령


WORDS = {
    "claude": Words("클로드", "클로드가", "클로드를", "claude"),
    "codex": Words("코덱스", "코덱스가", "코덱스를", "codex"),
    "cursor": Words("커서", "커서가", "커서를", "cursor-agent"),
    "grok": Words("그록", "그록이", "그록을", "grok"),
    "local": Words("로컬 모델", "로컬 모델이", "로컬 모델을"),
}

_HOW_TO_START = """{subject} 떠 있는 tmux 창을 찾지 못했어요. 이렇게 켠 뒤 setup 을 다시 해 주세요.

  1. tmux new-session -s {session}
  2. 열린 창에서 {command} 를 치고 엔터

창은 그대로 두고 나오려면 Ctrl+B 를 누른 다음 D 를 누르세요."""
TMUX_MISSING = "tmux 가 없어요. tmux 를 설치한 뒤 다시 해 주세요."
TMUX_SILENT = "tmux 가 답하지 않아요. 잠시 뒤에 다시 해 주세요."
PS_FAILED = "떠 있는 프로그램 목록을 읽지 못했어요. ps 명령이 되는지 봐 주세요."
CURSOR_IS_GROK = """커서가 떠 있는 tmux 창을 찾지 못했어요. 이 컴퓨터의 cursor-agent 명령은 커서가 아니라 그록을 켜요.
그렇게 켠 창에는 붙지 않아요. 진짜 커서를 켠 뒤 setup 을 다시 하거나, setup 에서 그록을 골라 주세요."""

# 이름은 그 도구인데 속은 다르거나 확인하지 못한 창. 부품이 말한 까닭을 그대로 보여 준다.
_LOOKALIKE = ("grok_in_window", "program_unverified")

_TIMEOUT = 5.0
# 세션 이름에는 콜론이 들어갈 수 없다. 폴더 이름에는 무엇이든 들어갈 수 있어서 맨 뒤에 둔다.
_FORMAT = "#{pane_id} #{window_index}.#{pane_index} #{session_name}:#{pane_current_path}"
_PANE = re.compile(r"(%\d+) (\d+\.\d+) ([^:]+):(.*)")


class ToolWindow(NamedTuple):
    target: str
    label: str
    capabilities: Optional[Capabilities] = None  # None 이면 붙지 않는 창이다
    reason: str = ""  # 붙지 않는 까닭


def how_to_start(tool: str) -> str:
    words = WORDS[tool]
    path = shutil.which(words.command)
    if tool == "cursor" and path and program_of((os.path.realpath(path),)) == "grok":
        return CURSOR_IS_GROK
    return _HOW_TO_START.format(subject=words.subject, session=tool, command=words.command)


def find_windows(env: Env, tool: str) -> List[ToolWindow]:
    """그 도구가 도는 창. 이름만 같아서 붙지 않는 창도 까닭과 함께 준다."""
    found: Dict[str, ToolWindow] = {}
    seen = set()
    for line in _list_panes(env):
        fields = _PANE.fullmatch(line)
        if fields is None or fields.group(1) in seen:  # 묶인 세션들은 같은 칸을 여러 번 보여 준다
            continue
        pane, place, session, folder = fields.groups()
        seen.add(pane)
        # = 이 없으면 tmux 는 이름의 앞부분만 맞는 다른 세션도 고른다.
        target = "=%s:%s" % (session, place)
        capabilities, reason = look(env, tool, target)
        if capabilities or reason:
            home = str(env.home)
            if folder == home or folder.startswith(home + "/"):
                folder = "~" + folder[len(home):]
            label = printable("%s:%s  %s" % (session, place, folder))
            found[pane] = ToolWindow(target, label, capabilities, reason)
    return list(found.values())


def look(env: Env, tool: str, target: str) -> Tuple[Optional[Capabilities], str]:
    """(그 창의 도구가 할 수 있는 일, 붙지 않는 까닭). 브릿지가 켜질 때 하는 검사와 같다.

    그 도구가 없는 창이면 둘 다 비어 있다.
    """
    try:
        return env.tool(tool, target).capabilities(), ""
    except ToolRefused as exc:
        if str(exc) == "ps_failed":
            raise SetupError(PS_FAILED) from None
        return None, exc.notice if str(exc) in _LOOKALIKE else ""


def _list_panes(env: Env) -> List[str]:
    try:
        done = subprocess.run(
            # -u 가 없으면 로케일이 C 일 때 한글 이름이 깨진다.
            env.tmux + ("-u", "list-panes", "-a", "-F", _FORMAT),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=_TIMEOUT,
        )
    except FileNotFoundError:
        raise SetupError(TMUX_MISSING) from None
    except (OSError, subprocess.SubprocessError):
        raise SetupError(TMUX_SILENT) from None
    if done.returncode != 0:
        return []  # tmux 가 켜져 있지 않다
    return done.stdout.decode("utf-8", "replace").split("\n")
