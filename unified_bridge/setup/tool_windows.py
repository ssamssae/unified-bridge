"""떠 있는 tmux 창 가운데 고른 AI 도구가 도는 곳을 찾는다. 창을 만들거나 글을 넣지 않는다.

로컬 모델과 제미나이는 창이 없다. local_server.py 와 gemini_folder.py 에 있다.
"""

from __future__ import annotations

import re
import subprocess
from typing import Dict, List, NamedTuple, Optional, Tuple

from ..invisible import mark_invisible, mark_odd_spaces
from ..language import tr
from ..ports import ToolRefused
from ..types import Capabilities
from . import Env, SetupError, printable


class Words(NamedTuple):
    """화면 문구에 넣는 이름. 뒤에 붙는 조사가 도구마다 다르다."""

    name: str
    subject: str
    object: str
    command: str = ""  # 터미널에서 켜는 명령
    old_command: str = ""  # 이름이 바뀌기 전의 명령


WORDS = {
    "claude": Words("클로드", "클로드가", "클로드를", "claude"),
    "codex": Words("코덱스", "코덱스가", "코덱스를", "codex"),
    "grok": Words("그록 빌드", "그록 빌드가", "그록 빌드를", "grok", "cursor-agent"),
    "local": Words("로컬 모델", "로컬 모델이", "로컬 모델을"),
    "gemini": Words("제미나이", "제미나이가", "제미나이를", "agy"),
}
WORDS["cursor"] = WORDS["grok"]  # 이름이 바뀌기 전에 설치한 조합

_HOW_TO_START = """{subject} 떠 있는 tmux 창을 찾지 못했어요. 이렇게 켠 뒤 setup 을 다시 해 주세요.

  1. tmux new-session -s {session}
  2. 열린 창에서 {command} 를 치고 엔터

창은 그대로 두고 나오려면 Ctrl+B 를 누른 다음 D 를 누르세요."""
TMUX_MISSING = "tmux 가 없어요. tmux 를 설치한 뒤 다시 해 주세요."
TMUX_SILENT = "tmux 가 답하지 않아요. 잠시 뒤에 다시 해 주세요."
PS_FAILED = "떠 있는 프로그램 목록을 읽지 못했어요. ps 명령이 되는지 봐 주세요."

# 이름은 그 도구인데 속을 확인하지 못한 창. 부품이 말한 까닭을 그대로 보여 준다.
_LOOKALIKE = ("program_unverified", "folder_changed")

_TIMEOUT = 5.0
# 세션 이름에는 콜론이 들어갈 수 없다. 폴더 이름에는 무엇이든 들어갈 수 있어서 맨 뒤에 둔다.
_FORMAT = "#{pane_id} #{window_index}.#{pane_index} #{session_name}:#{pane_current_path}"
_PANE = re.compile(r"(%\d+) (\d+\.\d+) ([^:]+):(.*)")


class ToolWindow(NamedTuple):
    target: str
    label: str
    capabilities: Optional[Capabilities] = None  # None 이면 붙지 않는 창이다
    reason: str = ""  # 붙지 않는 까닭
    folder: str = ""


def words_of(tool: str) -> Words:
    """지금 언어의 이름들."""
    return Words(*map(tr, WORDS[tool]))


def how_to_start(tool: str) -> str:
    words = words_of(tool)
    return tr(_HOW_TO_START).format(subject=words.subject, session=tool, command=words.command)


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
            label = printable("%s:%s  %s" % (session, place, shown_folder(env, folder)))
            found[pane] = ToolWindow(target, label, capabilities, reason, folder)
    return list(found.values())


def look(env: Env, tool: str, target: str, folder: str = "") -> Tuple[Optional[Capabilities], str]:
    """(그 창의 도구가 할 수 있는 일, 붙지 않는 까닭). 브릿지가 켜질 때 하는 검사와 같다.

    그 도구가 없는 창이면 둘 다 비어 있다.
    """
    try:
        return env.tool(tool, target, lambda: folder).capabilities(), ""
    except ToolRefused as exc:
        if str(exc) == "ps_failed":
            raise SetupError(tr(PS_FAILED)) from None
        return None, tr(exc.notice) if str(exc) in _LOOKALIKE else ""


def folder_now(env: Env, tool: str, target: str) -> str:
    """그 자리에 지금 떠 있는 AI 가 켜진 폴더. AI 가 없거나 모르면 빈 문자열."""
    part = env.tool(tool, target)
    try:
        part.capabilities()
    except ToolRefused:
        return ""
    return part.work_dir()


def shown_folder(env: Env, folder: str) -> str:
    """홈은 ~ 로 줄이고, 안 보이는 글자는 [U+200B] 처럼 적는다. 그래야 그런 글자만 다른 두 폴더를 가릴 수 있다."""
    home = str(env.home)
    if folder == home or folder.startswith(home + "/"):
        folder = "~" + folder[len(home):]
    return mark_odd_spaces(mark_invisible(folder)).replace("\n", "[U+000A]").replace("\t", "[U+0009]")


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
        raise SetupError(tr(TMUX_MISSING)) from None
    except (OSError, subprocess.SubprocessError):
        raise SetupError(tr(TMUX_SILENT)) from None
    if done.returncode != 0:
        return []  # tmux 가 켜져 있지 않다
    return done.stdout.decode("utf-8", "replace").split("\n")
