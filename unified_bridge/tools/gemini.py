"""제미나이(구글 Antigravity CLI, 명령 agy)와 말을 주고받는 부품.

구글이 다른 화면을 씌워 쓰라고 낸 길(agy acp, Agent Client Protocol)만 쓴다. 화면을 읽거나 키를 누르지 않고,
로그인 값도 보지 않는다. agy 1.6.3 으로 재 본 것:

- 글 하나에 프로세스 하나를 켠다. 켜 둔 프로세스는 컴퓨터에서 이어서 한 말을 모르고, 새로 켜서 대화를 다시
  열면 안다. 그래서 폴더의 가장 최근 대화를 그때그때 연다. 컴퓨터에서는 그 폴더에서 agy -c 로 잇는다.
- 뒤에서 도는 명령이 있으면 agy 는 그것이 끝날 때까지 답을 끝내지 않는다. 개발 서버는 끝나지 않는다. 말을
  마치고 명령만 남았으면 그때까지의 말을 먼저 보내고, 새 글을 받을 수 있게 열어 둔다.
- session/cancel 은 뒤에서 도는 명령도 끈다.

받는 일만 뒤 스레드가 하고 나머지는 poll 과 stop 안에서 한다. 로그에는 대화 본문을 넣지 않는다.
"""

from __future__ import annotations

import base64
import logging
import os
import re
import secrets
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple, Union

from ..feedback import stuck
from ..language import tr
from ..ports import ALREADY_ENDED, ToolBusy, ToolRefused
from ..types import (
    MEDIA_KINDS,
    OK,
    Attachment,
    Capabilities,
    Choice,
    ErrorResult,
    FinalResult,
    PendingResult,
    QuestionResult,
    Result,
    ToolResult,
    Turn,
)
from .acp import AcpProcess, Message
from .gemini_ask import Form, Permit, cancelled, declined, read_form, read_permit, withdrawn
from .local_files import image_type

log = logging.getLogger("unified_bridge.gemini")

# 이 말만 보내면 새 대화를 시작한다. 슬랙은 / 로 시작하는 글을 봇에게 주지 않아서 보통 말로도 된다
NEW_WORDS = frozenset({"/new", "새 대화", "새대화", "new chat"})
START_SECONDS = 60.0  # 켜서 대화를 열 때까지
REST_SECONDS = 3.0  # 말을 마친 뒤 이만큼 조용하면, 뒤의 명령만 남은 것으로 본다
STOP_SECONDS = 5.0
MAX_ONE = 20 * 1024 * 1024  # 구글이 정한 한도. 붙이는 것 하나와 모두
MAX_ALL = 30 * 1024 * 1024

MISSING_TEXT = "컴퓨터에 제미나이(Antigravity CLI)가 없어요. 설치한 뒤 다시 보내 주세요."
FOLDER_TEXT = "제미나이가 일할 폴더가 없어요. unified-bridge setup 으로 다시 골라 주세요."
WIDE_TEXT = "홈 폴더나 그 위의 폴더에서는 쓸 수 없어요. 제미나이는 일하는 폴더 안의 파일을 묻지 않고 읽어요. 그 안의 폴더 하나를 골라 주세요."
LOGIN_TEXT = "제미나이에 로그인돼 있지 않아요. 컴퓨터에서 agy login 으로 로그인한 뒤 다시 보내 주세요."
QUOTA_TEXT = "제미나이의 사용량 한도에 걸린 것 같아요. /usage 를 보내면 남은 양이 나와요. 슬랙에서는 앞을 한 칸 띄워요."
START_TEXT = stuck("제미나이가 켜지지 않았어요. 컴퓨터에서 agy 가 켜지는지 봐 주세요.")
CLOSED_TEXT = "제미나이가 답을 마치지 못하고 꺼졌어요. 다시 보내 주세요."
ERROR_TEXT = stuck("제미나이가 오류를 냈어요. 잠시 뒤에 다시 보내 주세요.")
NEW_TEXT = "새 대화를 시작할게요. 다음 글부터 앞의 말을 모르는 새 대화예요."
NEW_LATER_TEXT = "뒤에서 도는 명령이 있어서 새 대화를 시작하지 않았어요. 「멈춰」라고 보낸 뒤 다시 보내 주세요."
LOST_TEXT = "※ 앞의 대화를 열지 못해서 새 대화로 시작했어요."
REJECTED_TEXT = "거절해서 하지 않았어요."
SKIPPED_TEXT = "※ 메신저에 옮길 수 없는 질문이 있어서 답하지 않고 넘겼어요."
CUT_TEXT = "※ 답이 길거나 일이 많아서 제미나이가 중간에 끝냈어요. 이어서 하라고 보내면 이어서 해요."
REFUSED_TEXT = "제미나이가 이 말에는 답하지 않겠다고 했어요."
RUNNING_TEXT = "※ 뒤에서 도는 명령이 있어요. 끝나면 소식을 보낼게요. 그사이 글을 보내면 이어서 하고, 「멈춰」라고 보내면 그 명령도 꺼요."
LEFT_TEXT = "제미나이를 강제로 껐어요. 뒤에서 돌리던 명령은 컴퓨터에 남아 있을 수 있어요."
STOP_UNSEEN_TEXT = "제미나이가 멈췄는지 확인하지 못했어요. 컴퓨터를 확인해 주세요."
EMPTY_PROMPT_TEXT = "보낼 글이 없어요."
BAD_KIND_TEXT = "이 종류는 제미나이에 보낼 수 없어요."
UNREADABLE_TEXT = "받은 파일을 열지 못했어요. 다시 보내 주세요."
TOO_BIG_TEXT = "제미나이에는 하나에 20MB, 모두 30MB 까지 붙일 수 있어요. 줄이거나 나눠서 보내 주세요."
SOUND_FORMAT_TEXT = "이 음성 형식은 못 읽어요. 메신저에서 바로 녹음하거나 MP3 로 보내 주세요."
PHOTO_FORMAT_TEXT = "이 사진 형식은 못 읽어요. JPG 나 PNG 로 보내 주세요."

# 글 없이 왔을 때 대신 넣는 말
ASK_PHOTO = "이 사진에 무엇이 있는지 알려 주세요."
ASK_FILE = "이 파일의 내용을 짧게 정리해 주세요."
ASK_VOICE = "음성으로 보낸 말이에요. 듣고 답해 주세요."

_MODE = "default"  # 고치기와 명령을 늘 묻는다
_AUTH_REQUIRED = -32000
_LIMITED = re.compile(r"quota|rate.?limit|resource.?exhausted|\b429\b|usage limit", re.IGNORECASE)
_FILE_LINK = re.compile(r"\[([^\]\n]+)\]\(file://[^)\s]*\)")  # 컴퓨터의 경로는 메신저에서 열리지 않는다
_OVER = ("completed", "failed")

_SOUNDS = (
    (re.compile(rb"OggS"), "audio/ogg"), (re.compile(rb"RIFF....WAVE", re.DOTALL), "audio/wav"),
    (re.compile(rb"....ftyp", re.DOTALL), "audio/mp4"), (re.compile(rb"fLaC"), "audio/flac"),
    (re.compile(rb"\x1aE\xdf\xa3"), "audio/webm"), (re.compile(rb"\xff[\xf0\xf1\xf8\xf9]"), "audio/aac"),
    (re.compile(rb"ID3|\xff[\xe0-\xff]"), "audio/mpeg"),
)

_Ask = Union[Permit, Form]


class _Rest:
    """말을 마치고 뒤의 명령만 기다리는 때. 글을 받으면 이어서 한다."""

    def __init__(self, question: QuestionResult) -> None:
        self.question = question


@dataclass
class _Turn:
    id: str
    blocks: List[Message]  # 아직 넣지 않은 글. 넣은 뒤에는 비어 있다
    folders: List[str]  # 받은 파일이 있는 폴더
    began: float
    result: Optional[ToolResult] = None
    said: List[str] = field(default_factory=list)  # 마지막 도구를 쓴 뒤의 말. 조각으로 온다
    before: str = ""  # 그 앞의 말. 뒤에 아무 말이 없을 때만 쓴다
    step: str = ""  # 지금 말하는 토막의 번호
    tools: Dict[str, Tuple[str, bool]] = field(default_factory=dict)  # 번호 -> (이름, 아직 돈다)
    asks: List[_Ask] = field(default_factory=list)  # 답을 기다리는 허가와 질문. 온 차례다
    shown: Optional[Union[_Ask, _Rest]] = None  # 지금 메신저에 보인 것
    rest: Optional[_Rest] = None
    quiet_since: Optional[float] = None  # 한 번의 말이 끝난 때. 그 뒤에 무엇이든 오면 None
    prompt: int = 0  # 마지막으로 넣은 글의 요청 번호
    rejected: bool = False
    stopping: bool = False
    notes: List[str] = field(default_factory=list)  # 답 뒤에 붙여 알리는 말

    def text(self) -> str:
        return _FILE_LINK.sub(r"\1", "".join(self.said).strip() or self.before)


class GeminiTool:
    """folder 는 제미나이가 일할 폴더. 대화는 그 폴더의 가장 최근 것을 잇는다."""

    def __init__(
        self,
        folder: str,
        home: Optional[Path] = None,
        command: Sequence[str] = (),
        clock: Callable[[], float] = time.monotonic,
        rest_seconds: float = REST_SECONDS,
        start_seconds: float = START_SECONDS,
        stop_seconds: float = STOP_SECONDS,
    ) -> None:
        self._folder = os.path.realpath(folder) if folder else ""
        self._home = home or Path.home()
        self._command = tuple(command)
        self._clock = clock
        self._rest_seconds = rest_seconds
        self._start_seconds = start_seconds
        self._stop_seconds = stop_seconds
        self._turn: Optional[_Turn] = None
        self._agent: Optional[AcpProcess] = None
        self._session = ""
        self._fresh = False  # 다음 글은 새 대화다
        self._waiting: Dict[int, Callable[[Message, Message], None]] = {}  # 요청 번호 -> (답, 오류)를 받을 함수

    # 뼈대가 부르는 것

    def capabilities(self) -> Capabilities:
        """쓸 수 없으면 까닭을 말하고 멈춘다. 로그인했는지는 글을 보낼 때 안다."""
        self._ready()
        return Capabilities(queue=True, photo=True, file=True, voice=True, approval=True, typing=True,
                            windows_native=False, send_files=True, stop=True)

    def work_dir(self) -> str:
        return self._folder

    def submit(self, turn: Turn) -> str:
        if self._turn is not None:
            raise ToolBusy()
        command = self._ready()
        new = _Turn("gemini-" + secrets.token_hex(8), [], [], self._clock())
        if _asks_new(turn.text) and not turn.attachments:
            self._fresh, new.result = True, FinalResult(tr(NEW_TEXT))
            self._turn = new
            return new.id
        new.blocks, new.folders = _blocks(turn)
        try:
            self._agent = AcpProcess(command, self._folder)
        except OSError:
            raise ToolRefused("gemini_not_started", tr(START_TEXT)) from None
        self._turn, self._session, self._waiting = new, "", {}
        self._ask_agent("initialize", {
            "protocolVersion": 1,
            "clientCapabilities": {"fs": {"readTextFile": False, "writeTextFile": False}, "terminal": False,
                                   "elicitation": {"form": {}}},
            "clientInfo": {"name": "unified-bridge", "title": "Unified Bridge", "version": "1"},
        }, self._on_ready)
        log.info("event=submit chars=%d files=%d", len(turn.text), len(turn.attachments))
        return new.id

    def poll(self, turn_id: str) -> ToolResult:
        turn = self._current(turn_id)
        self._pump()
        if turn.result is not None:
            self._turn = None
            return turn.result
        now: Optional[Union[_Ask, _Rest]] = turn.asks[0] if turn.asks else self._resting(turn)
        if turn.shown is not None and turn.shown is not now:
            # 보이던 것이 저절로 끝났다. 글이 똑같은 다음 질문을 옛 단추로 답하지 않게 한 번 끊는다.
            turn.shown = None
            return PendingResult()
        turn.shown = now
        return now.question if now is not None else PendingResult()

    def answer(self, turn_id: str, choice: Choice) -> Result:
        turn = self._current(turn_id)
        shown, agent = turn.shown, self._agent
        if shown is None or agent is None or turn.result is not None:
            return Result("no_question")
        if isinstance(shown, _Rest):
            if _asks_new(choice.text):
                return Result("still_running", notice=tr(NEW_LATER_TEXT))
            turn.rest, turn.quiet_since = None, None
            self._prompt([{"type": "text", "text": _words(choice.text)}])
        elif isinstance(shown, Permit):
            turn.rejected = turn.rejected or not shown.allows(choice)
            agent.reply(shown.id, shown.reply(choice))
            turn.asks.remove(shown)
        else:
            trouble = shown.take(choice)
            if trouble:
                return Result("bad_answer", notice=trouble)
            if shown.done:
                agent.reply(shown.id, shown.reply())
                turn.asks.remove(shown)
        turn.shown = None
        return OK

    def stop(self, turn_id: str) -> Result:
        turn = self._current(turn_id)
        self._pump()
        if turn.result is not None or self._agent is None:
            return Result(ALREADY_ENDED)
        if not turn.prompt:  # 글을 아직 넣지 않았다
            return OK if self._end(FinalResult(), kill=True) else Result("stop_unconfirmed", notice=tr(STOP_UNSEEN_TEXT))
        turn.stopping = True
        self._drop_asks(turn)
        self._agent.notify("session/cancel", {"sessionId": self._session})
        deadline = time.monotonic() + self._stop_seconds
        while turn.result is None and time.monotonic() < deadline:
            time.sleep(0.05)
            self._pump()
        if turn.result is None:  # 우리가 켠 프로세스라서 끄면 확실히 멈춘다
            dead = self._end(FinalResult(turn.text()), kill=True)
            return Result(notice=tr(LEFT_TEXT)) if dead else Result("stop_unconfirmed", notice=tr(STOP_UNSEEN_TEXT))
        return OK if turn.stopping else Result(ALREADY_ENDED)

    # 켜고 대화 열기: 인사 → 대화 찾기 → 열기 → 묻는 상태로 → 글 넣기

    def _ready(self) -> Tuple[str, ...]:
        """agy 를 켜는 명령."""
        if not self._folder or not os.path.isdir(self._folder):
            raise ToolRefused("folder_missing", tr(FOLDER_TEXT))
        home = os.path.realpath(self._home)
        if os.path.commonpath([home, self._folder]) == self._folder:
            raise ToolRefused("folder_wide", tr(WIDE_TEXT))
        program = self._command or tuple(filter(None, [find_agy(self._home)]))
        if not program:
            raise ToolRefused("gemini_missing", tr(MISSING_TEXT))
        return (*program, "acp")

    def _on_ready(self, _: Message, error: Message) -> None:
        if error:
            self._fail(error)
        elif self._fresh:
            self._open_new()
        else:
            self._ask_agent("session/list", {"cwd": self._folder}, self._on_list)

    def _on_list(self, result: Message, error: Message) -> None:
        if error:
            self._fail(error)
            return
        listed = result.get("sessions")
        found = [one for one in listed if isinstance(one, dict) and isinstance(one.get("sessionId"), str)
                 and os.path.realpath(str(one.get("cwd") or "")) == self._folder] if isinstance(listed, list) else []
        if not found:
            self._open_new()
            return
        latest = max(found, key=lambda one: str(one.get("updatedAt") or ""))["sessionId"]
        self._ask_agent("session/resume", dict(self._place(), sessionId=latest),
                        lambda _, trouble: self._on_open({"sessionId": latest}, trouble, resumed=True))

    def _open_new(self) -> None:
        self._ask_agent("session/new", self._place(), self._on_open)

    def _place(self) -> Message:
        assert self._turn is not None
        return {"cwd": self._folder, "mcpServers": [], "additionalDirectories": self._turn.folders}

    def _on_open(self, result: Message, error: Message, resumed: bool = False) -> None:
        assert self._turn is not None
        if error and resumed and error.get("code") != _AUTH_REQUIRED:
            self._turn.notes.append(tr(LOST_TEXT))
            self._open_new()
        elif error or not isinstance(result.get("sessionId"), str):
            self._fail(error)
        else:
            self._session = result["sessionId"]
            self._ask_agent("session/set_mode", {"sessionId": self._session, "modeId": _MODE}, self._on_mode)

    def _on_mode(self, _: Message, error: Message) -> None:
        assert self._turn is not None
        if error:  # 묻지 않는 상태일 수 있다. 글을 넣지 않는다
            self._fail(error)
            return
        blocks, self._turn.blocks = self._turn.blocks, []
        self._prompt(blocks)

    def _prompt(self, blocks: List[Message]) -> None:
        """도는 중에 넣으면 앞의 요청이 끝난 것으로 오고, 이 요청이 이어받는다."""
        assert self._turn is not None
        number = self._ask_agent("session/prompt", {"sessionId": self._session, "prompt": blocks},
                                 lambda result, error: self._on_done(number, result, error))
        self._turn.prompt = number

    def _ask_agent(self, method: str, params: Message, then: Callable[[Message, Message], None]) -> int:
        assert self._agent is not None
        number = self._agent.request(method, params)
        self._waiting[number] = then
        return number

    # agy 가 보낸 것

    def _pump(self) -> None:
        turn = self._turn
        if turn is None or turn.result is not None or self._agent is None:
            return
        for message in self._agent.messages():
            if message is None:
                self._end(ErrorResult(_with(turn.text(), tr(CLOSED_TEXT if turn.prompt else START_TEXT))))
            else:
                try:
                    self._on_message(turn, message)
                except Exception as exc:  # 모르는 모양이 왔다. 알지 못하는 채로 이어 가지 않는다
                    log.warning("event=message_unread type=%s", type(exc).__name__)
                    self._end(ErrorResult(_with(turn.text(), tr(ERROR_TEXT))), kill=True)
            if turn.result is not None:
                return
        if not turn.prompt and self._clock() - turn.began > self._start_seconds:
            log.warning("event=start_timeout")
            self._end(ErrorResult(tr(START_TEXT)), kill=True)

    def _on_message(self, turn: _Turn, message: Message) -> None:
        method, params, id_ = message.get("method"), _dict(message.get("params")), message.get("id")
        if method is None:
            then = self._waiting.pop(id_, None) if isinstance(id_, int) else None
            if then is not None:
                then(_dict(message.get("result")), _dict(message.get("error")))
        elif method == "session/update":
            self._on_update(turn, _dict(params.get("update")))
        elif method == "$/cancel_request":
            turn.asks = [ask for ask in turn.asks if ask.id != params.get("requestId")]
        elif id_ is None:
            return
        elif method == "session/request_permission":
            self._add(turn, read_permit(id_, params, self._folder), cancelled())
        elif method == "elicitation/create":
            itself = turn.tools.get(str(params.get("toolCallId")), ("", False))[0] == "ask_question"
            form = read_form(id_, params, itself)
            if form is None:
                log.warning("event=form_unread")
                turn.notes.append(tr(SKIPPED_TEXT))
                self._agent_now().reply(id_, declined())
            else:
                self._add(turn, form, withdrawn())
        else:
            self._agent_now().refuse(id_)

    def _add(self, turn: _Turn, ask: _Ask, refusal: Message) -> None:
        turn.quiet_since = turn.rest = None
        if turn.stopping:
            self._agent_now().reply(ask.id, refusal)
        else:
            turn.asks.append(ask)

    def _on_update(self, turn: _Turn, update: Message) -> None:
        kind = update.get("sessionUpdate")
        if kind == "usage_update":  # 한 번의 말이 끝날 때마다 온다. 바로 뒤에 도구가 이어질 수 있다
            turn.quiet_since = self._clock()
            return
        if kind == "agent_message_chunk":
            text, step = _dict(update.get("content")).get("text"), str(update.get("messageId") or "")
            if isinstance(text, str):
                if turn.said and step != turn.step:
                    turn.said.append("\n\n")
                turn.step = step
                turn.said.append(text)
        elif kind in ("tool_call", "tool_call_update"):
            self._on_tool(turn, update, kind == "tool_call")
        else:
            return
        turn.quiet_since = turn.rest = None

    @staticmethod
    def _on_tool(turn: _Turn, update: Message, new: bool) -> None:
        number, over = str(update.get("toolCallId") or ""), update.get("status") in _OVER
        name = str(update.get("name") or turn.tools.get(number, ("", False))[0])
        turn.tools[number] = (name, not over)
        if over:  # 답하기 전에 끝난 도구의 질문은 더 답할 수 없다
            turn.asks = [ask for ask in turn.asks if ask.call != number]
        if new:
            turn.before = "".join(turn.said).strip() or turn.before
            turn.said.clear()

    def _resting(self, turn: _Turn) -> Optional[_Rest]:
        """말을 마쳤는데 도는 도구가 남아 있다. 앞의 말은 여기서 보내고, 다음 답에는 넣지 않는다."""
        if turn.rest is None and turn.prompt and turn.quiet_since is not None and (
            self._clock() - turn.quiet_since >= self._rest_seconds and any(runs for _, runs in turn.tools.values())
        ):
            turn.rest = _Rest(QuestionResult(_with(turn.text(), tr(RUNNING_TEXT)), free_text=True))
            turn.said.clear()
            turn.before = ""
        return turn.rest

    # 끝내기

    def _on_done(self, number: int, result: Message, error: Message) -> None:
        turn = self._turn
        if turn is None or number != turn.prompt:
            return  # 이어받은 글이 있다
        if error:
            self._fail(error)
            return
        reason, text = result.get("stopReason"), turn.text()
        turn.stopping = turn.stopping and reason == "cancelled"
        if turn.stopping:
            self._end(FinalResult(text))
            return
        if not text and turn.rejected:
            text = tr(REJECTED_TEXT)
        if reason == "refusal":
            text = _with(text, tr(REFUSED_TEXT))
        elif reason != "end_turn":
            log.warning("event=cut_short")
            text = _with(text, tr(CUT_TEXT))
        self._end(FinalResult("\n\n".join(filter(None, (text, *dict.fromkeys(turn.notes))))))

    def _fail(self, error: Message) -> None:
        assert self._turn is not None
        code, words = error.get("code"), str(error.get("message") or "")
        log.warning("event=failed code=%s", code if isinstance(code, int) else "none")
        notice = tr(LOGIN_TEXT if code == _AUTH_REQUIRED else QUOTA_TEXT if _LIMITED.search("%s %s" % (code, words)) else ERROR_TEXT)
        self._end(ErrorResult(_with(self._turn.text(), notice)))

    def _end(self, result: ToolResult, kill: bool = False) -> bool:
        """턴의 결과를 정하고 프로세스를 보낸다. kill 이면 꺼진 것을 봤는지 돌려준다."""
        turn, agent = self._turn, self._agent
        assert turn is not None
        turn.result, turn.asks, turn.shown, turn.rest = result, [], None, None
        if turn.said or turn.before or turn.tools:  # 새 대화가 이미 생겼다
            self._fresh = False
        self._agent = None
        if agent is None:
            return True
        if kill:
            return agent.kill()
        agent.leave()
        return True

    def _drop_asks(self, turn: _Turn) -> None:
        for ask in turn.asks:
            self._agent_now().reply(ask.id, cancelled() if isinstance(ask, Permit) else withdrawn())
        turn.asks, turn.shown = [], None

    def _agent_now(self) -> AcpProcess:
        assert self._agent is not None
        return self._agent

    def _current(self, turn_id: str) -> _Turn:
        if self._turn is None or self._turn.id != turn_id:
            raise ToolRefused("unknown_turn")
        return self._turn


def _asks_new(text: str) -> bool:
    return text.strip().rstrip(".!~").lower() in NEW_WORDS


def _words(text: str) -> str:
    """슬랙에서 /usage 를 보내려면 앞을 한 칸 띄워야 한다. agy 는 맨 앞에 있어야 명령으로 안다."""
    return text.strip() if text.lstrip().startswith("/") else text


def find_agy(home: Path) -> str:
    """agy 의 자리. 공식 설치는 ~/.local/bin 에 넣는데, 자동 시작은 그 폴더를 모를 수 있다."""
    usual = home / ".local" / "bin" / "agy"
    return shutil.which("agy") or (str(usual) if os.access(usual, os.X_OK) else "")


def _blocks(turn: Turn) -> Tuple[List[Message], List[str]]:
    """넣을 덩어리들과, 읽게 해 줄 폴더들."""
    if any(item.kind not in MEDIA_KINDS for item in turn.attachments):
        raise ToolRefused("bad_attachment", tr(BAD_KIND_TEXT))
    if not turn.text.strip() and not turn.attachments:
        raise ToolRefused("empty_prompt", tr(EMPTY_PROMPT_TEXT))
    blocks: List[Message] = []
    folders: List[str] = []
    size = 0
    for item in turn.attachments:
        block, data = _attach(item)
        size += len(data)
        if size > MAX_ALL:
            raise ToolRefused("too_big", tr(TOO_BIG_TEXT))
        blocks.append(block)
        folder = os.path.dirname(os.path.realpath(item.local_path))
        if block["type"] == "resource_link" and folder not in folders:
            folders.append(folder)
    words = _words(turn.text)
    if not words.strip():
        kinds = {item.kind for item in turn.attachments}
        words = tr(ASK_VOICE if "voice" in kinds else ASK_PHOTO if "photo" in kinds else ASK_FILE)
    return [{"type": "text", "text": words}, *blocks], folders


def _attach(item: Attachment) -> Tuple[Message, bytes]:
    """그림·소리·PDF 는 내용을 넣고, 다른 파일은 자리만 알려 준다. 넣은 내용도 같이 준다."""
    try:
        with open(item.local_path, "rb") as handle:
            data = handle.read(MAX_ONE + 1)
    except (OSError, ValueError):
        raise ToolRefused("unreadable", tr(UNREADABLE_TEXT)) from None
    picture = image_type(data)
    if picture or item.kind == "photo":  # 사진을 파일로 보내는 사람도 있다
        if not picture:
            raise ToolRefused("photo_format", tr(PHOTO_FORMAT_TEXT))
        return {"type": "image", "mimeType": picture, "data": _inline(data)}, data
    path = Path(os.path.realpath(item.local_path))
    if item.kind == "voice":
        sound = next((mime for shape, mime in _SOUNDS if shape.match(data)), "")
        if not sound:
            raise ToolRefused("sound_format", tr(SOUND_FORMAT_TEXT))
        return {"type": "audio", "mimeType": sound, "data": _inline(data)}, data
    if data.startswith(b"%PDF"):
        inside = {"uri": path.as_uri(), "mimeType": "application/pdf", "blob": _inline(data)}
        return {"type": "resource", "resource": inside}, data
    return {"type": "resource_link", "uri": path.as_uri(), "name": item.file_name or path.name}, b""


def _inline(data: bytes) -> str:
    if len(data) > MAX_ONE:
        raise ToolRefused("too_big", tr(TOO_BIG_TEXT))
    return base64.b64encode(data).decode("ascii")


def _with(text: str, note: str) -> str:
    return "\n\n".join(part for part in (text, note) if part)


def _dict(value: Any) -> Message:
    return value if isinstance(value, dict) else {}
