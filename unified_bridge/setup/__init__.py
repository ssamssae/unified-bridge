"""설치 화면과 명령. 부르는 곳은 cli.main 하나다."""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, NamedTuple, Optional, Tuple

from ..messengers import discord, slack
from ..messengers.telegram import API_BASE
from ..ports import ToolAdapter, ToolRefused
from ..tools.claude import ClaudeTool
from ..tools.codex import CodexTool
from ..tools.cursor import CursorTool
from ..tools.grok import GrokTool
from ..tools.local_model import DEFAULT_LMSTUDIO_URL, DEFAULT_OLLAMA_URL, LocalModelTool


class SetupError(Exception):
    """사용자에게 그대로 보여 줄 문구. 토큰을 넣지 않는다."""


class Part(NamedTuple):
    id: str
    label: str
    ready: bool


TOOLS = (
    Part("claude", "Claude Code", True),
    Part("codex", "Codex", True),
    Part("cursor", "Cursor", True),
    Part("grok", "Grok", True),
    Part("local", "로컬 모델", True),
)
MESSENGERS = (
    Part("telegram", "텔레그램", True),
    Part("slack", "슬랙", True),
    Part("discord", "디스코드", True),
)
READY_COMBOS = tuple(
    "%s-%s" % (tool.id, messenger.id)
    for tool in TOOLS
    for messenger in MESSENGERS
    if tool.ready and messenger.ready
)
TOKEN_NOT_HERE = """토큰처럼 생긴 글이라 받지 않았어요. 여기는 토큰을 넣는 칸이 아니에요. 토큰은 「토큰」이라고 적힌 칸에서만 물어요.
붙여 넣은 글이 이 화면에 남아 있을 수 있어요. 끝나면 화면을 지워 주세요."""
LOCAL_SERVER_BAD = "설정 파일에 적힌 로컬 모델 서버가 맞지 않아요. setup 으로 다시 설치해 주세요."

# 번호나 y/N 을 묻는 칸에는 이렇게 긴 글이 올 일이 없다. 어느 메신저의 토큰이든 이보다 길다.
_TOKEN_LIKE = re.compile(r"[!-~]{16}")


@dataclass(frozen=True)
class Env:
    """이 컴퓨터. 시험은 임시 홈·가짜 서버·가짜 tmux 를 넣는다."""

    home: Path = field(default_factory=Path.home)
    platform: str = sys.platform
    api_base: str = API_BASE  # 텔레그램
    slack_api: str = slack.API_BASE
    discord_api: str = discord.API_BASE
    connect: Optional[Callable[[str, float], Any]] = None  # 웹소켓을 여는 함수. None 이면 부품의 것을 쓴다
    tmux: Tuple[str, ...] = ("tmux",)
    ps: Tuple[str, ...] = ("ps",)
    lsof: Tuple[str, ...] = ("lsof",)  # 맥에서 커서가 연 파일을 볼 때 쓴다
    proc_dir: Path = Path("/proc")  # 리눅스는 여기서 본다
    ollama: str = DEFAULT_OLLAMA_URL
    lmstudio: str = DEFAULT_LMSTUDIO_URL

    @property
    def windows(self) -> bool:
        return self.platform.startswith("win")

    def tool(self, tool_id: str, target: str) -> ToolAdapter:
        """target 은 config.json 의 agent_session. tmux 대상 창이나, 로컬 모델이면 「서버 주소 모델」이다."""
        if tool_id == "local":
            try:
                server, address, model = target.split(" ", 2)
                return LocalModelTool(server, address, model)
            except ToolRefused as exc:
                raise SetupError(exc.notice) from None
            except ValueError:
                raise SetupError(LOCAL_SERVER_BAD) from None
        if tool_id == "codex":
            return CodexTool(target, codex_dir=self.home / ".codex", tmux=self.tmux, ps=self.ps)
        if tool_id == "cursor":
            return CursorTool(
                target, cursor_dir=self.home / ".cursor", tmux=self.tmux, ps=self.ps, lsof=self.lsof,
                proc_dir=self.proc_dir,
            )
        if tool_id == "grok":
            return GrokTool(target, grok_dir=self.home / ".grok", tmux=self.tmux, ps=self.ps)
        return ClaudeTool(target, projects_dir=self.home / ".claude" / "projects", tmux=self.tmux, ps=self.ps)


def say(text: str = "") -> None:
    print(text, flush=True)


def printable(text: str) -> str:
    """남이 지은 이름을 화면에 낼 때. 터미널을 조종하는 글자를 뺀다."""
    return "".join(char for char in text if char.isprintable())


def ask(question: str, also: Optional["re.Pattern[str]"] = None) -> str:
    """적는 글이 화면에 보이는 칸. 토큰을 잘못 붙였으면 되풀이하지 않고 다시 묻는다.

    also 는 길어도 토큰으로 보지 않을 모양이다.
    """
    while True:
        answer = input(question).strip()
        if not _TOKEN_LIKE.search(answer) or (also is not None and also.fullmatch(answer)):
            return answer
        say(TOKEN_NOT_HERE)


def confirm(question: str) -> bool:
    """그냥 엔터는 아니요다."""
    return ask(question + " [y/N] ").lower() in ("y", "yes", "예", "네")
