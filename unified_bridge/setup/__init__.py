"""설치 화면과 명령. 부르는 곳은 cli.main 하나다."""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, NamedTuple, Optional, Tuple

from ..language import of_computer, tr
from ..messengers import discord, slack
from ..messengers.telegram import API_BASE
from ..ports import ToolAdapter, ToolRefused
from ..tools.claude import ClaudeTool
from ..tools.codex import CodexTool
from ..tools.gemini import GeminiTool
from ..tools.grok_build import GrokBuildTool
from ..tools.local_model import DEFAULT_LMSTUDIO_URL, DEFAULT_OLLAMA_URL, LocalModelTool
from ..tools.tmux_tool import anywhere
from ..tools.transcribe import Transcriber


class SetupError(Exception):
    """사용자에게 그대로 보여 줄 문구. 토큰을 넣지 않는다."""


class Part(NamedTuple):
    id: str
    label: str
    ready: bool


TOOLS = (
    Part("claude", "Claude Code", True),
    Part("codex", "Codex", True),
    Part("grok", "그록 빌드 (Grok Build)", True),
    Part("local", "로컬 모델", True),
    Part("gemini", "제미나이 (Google Antigravity CLI)", True),
)
WINDOWLESS = ("local", "gemini")  # tmux 창이 없는 도구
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
# 커서가 그록 빌드로 이름을 바꾸기 전에 설치한 조합 -> 지금 이름. 새로 설치하지는 않지만 설치돼 있으면 그대로 쓴다.
OLD_COMBOS = {"cursor-%s" % messenger.id: "grok-%s" % messenger.id for messenger in MESSENGERS}
TOKEN_NOT_HERE = """토큰처럼 생긴 글이라 받지 않았어요. 여기는 토큰을 넣는 칸이 아니에요. 토큰은 「토큰」이라고 적힌 칸에서만 물어요.
붙여 넣은 글이 이 화면에 남아 있을 수 있어요. 끝나면 화면을 지워 주세요."""
# agent_session 의 서버 자리에 ollama 대신 이것이 있으면, 이 컴퓨터 밖에서 도는 모델을 써도 된다고 허락한 것이다
OUTSIDE_OK = "ollama-cloud"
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
    slack_files: str = slack.FILES_BASE
    discord_api: str = discord.API_BASE
    discord_files: str = discord.FILES_BASE
    connect: Optional[Callable[[str, float], Any]] = None  # 웹소켓을 여는 함수. None 이면 부품의 것을 쓴다
    tmux: Tuple[str, ...] = ("tmux",)
    ps: Tuple[str, ...] = ("ps",)
    lsof: Tuple[str, ...] = ("lsof",)  # 맥에서 옛 커서가 연 파일을 볼 때 쓴다
    proc_dir: Path = Path("/proc")  # 리눅스는 여기서 본다
    agy: Tuple[str, ...] = ()  # 제미나이를 켜는 명령. 비어 있으면 찾는다
    ollama: str = DEFAULT_OLLAMA_URL
    lmstudio: str = DEFAULT_LMSTUDIO_URL
    language: str = field(default_factory=of_computer)  # 고른 적이 없을 때 쓸 언어
    # 자동 시작. program 은 등록 파일에 적을 명령이고, 비어 있으면 지금 도는 파이썬으로 이 꾸러미를 켠다
    program: Tuple[str, ...] = ()
    launchctl: Tuple[str, ...] = ("launchctl",)
    systemctl: Tuple[str, ...] = ("systemctl",)
    service_tag: str = ""  # 시험이 진짜 등록과 섞이지 않게 이름 끝에 붙인다

    @property
    def windows(self) -> bool:
        return self.platform.startswith("win")

    def tool(self, tool_id: str, target: str, folder: Callable[[], str] = anywhere) -> ToolAdapter:
        """target 은 config.json 의 agent_session. tmux 대상 창이나, 로컬 모델이면 「서버 주소 모델」, 제미나이면 폴더다.

        folder 가 폴더를 주면 그 폴더에서 켠 AI 에만 붙는다.
        """
        if tool_id == "gemini":
            return GeminiTool(target, home=self.home, command=self.agy)
        if tool_id == "local":
            try:
                server, address, model = target.split(" ", 2)
                return LocalModelTool(
                    "ollama" if server == OUTSIDE_OK else server, address, model,
                    transcriber=Transcriber(self.home, self.platform), outside_allowed=server == OUTSIDE_OK,
                )
            except ToolRefused as exc:
                raise SetupError(tr(exc.notice)) from None
            except ValueError:
                raise SetupError(tr(LOCAL_SERVER_BAD)) from None
        if tool_id == "codex":
            return CodexTool(target, codex_dir=self.home / ".codex", tmux=self.tmux, ps=self.ps, folder=folder)
        if tool_id in ("grok", "cursor"):
            return GrokBuildTool(
                target, grok_dir=self.home / ".grok", cursor_dir=self.home / ".cursor", tmux=self.tmux, ps=self.ps,
                lsof=self.lsof, proc_dir=self.proc_dir, folder=folder,
            )
        return ClaudeTool(target, projects_dir=self.home / ".claude" / "projects", tmux=self.tmux, ps=self.ps, folder=folder)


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
        say(tr(TOKEN_NOT_HERE))


def confirm(question: str) -> bool:
    """그냥 엔터는 아니요다."""
    return ask(question + " [y/N] ").lower() in ("y", "yes", "예", "네")
