"""이미 떠 있는 tmux 창의 커서 CLI(cursor-agent)에 글을 넣고 답을 읽는 부품.

커서를 켜거나 끄지 않는다. 글은 tmux 로 넣고, 답은 커서가 남기는 기록에서 읽는다. 화면에서는 입력칸이
비었는지, 일하는 중인지, 무엇을 묻고 있는지만 읽는다.

cursor-agent 라는 이름이 그록 실행 파일을 가리키는 컴퓨터가 있다. 그 창은 기록도 그록 자리에 남는다.
실제로 도는 파일을 보고 가르며, 그록이거나 확인하지 못하면 붙지 않고 까닭을 말한다.

질문 카드와 도구 허가에는 메신저의 답을 넣는다(card_tool). 실물을 확인하지 못한 허가 화면은 알리기만 한다.

로그와 예외에는 짧은 영어 코드만 남긴다. 본문과 답은 남기지 않는다.
"""

from __future__ import annotations

import logging
import os
import re
import secrets
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

from ..feedback import stuck
from ..language import tr
from ..ports import ToolBusy, ToolRefused
from ..types import (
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
from .card_tool import CARD_REFUSALS, Asked, CardState, refusal_words
from .cards import Card, PermitCard, QuestionCard
from .cursor_record import Conversation, Opened, chats_in, opened_by, program_of
from .cursor_screen import IMAGE_CHIP, Screen, read_screen
from .grok_record import RecordedQuestion
from .stop_tool import STOPPED_LATE_TEXT, StopState, StopTool
from .terminal_text import compact
from .tmux_tool import FOLDER_CHANGED_TEXT, Window, with_attachments
from .waiting import CURSOR, ChatStore

log = logging.getLogger("unified_bridge.cursor")

GONE_TEXT = "커서 창이 닫혔거나 커서가 꺼졌어요. 컴퓨터를 확인해 주세요."
UNVERIFIED_TEXT = stuck("커서 창의 상태를 확인하지 못했어요. 컴퓨터를 확인해 주세요.")
FAILED_TEXT = "커서가 답하다가 오류를 냈어요. 컴퓨터 화면을 확인해 주세요."
INTERRUPTED_TEXT = "컴퓨터에서 작업을 멈췄어요."
REPLACED_TEXT = "컴퓨터에서 다른 글이나 새 대화를 넣어서 이 글의 답을 받지 못했어요. 컴퓨터 화면을 확인해 주세요."
STOPPED_TEXT = stuck("커서가 답을 남기지 않고 멈췄어요. 컴퓨터 화면을 확인해 주세요.")
UNREAD_ANSWER_TEXT = stuck("커서의 대화 기록을 찾지 못해서 답을 읽지 못했어요. 컴퓨터 화면을 확인해 주세요.")
# 아래 둘에는 뼈대가 「컴퓨터에서 답해 주세요」를 붙인다.
APPROVAL_TEXT = "커서가 컴퓨터 화면에서 허가를 기다려요."
UNREAD_QUESTION_TEXT = stuck("커서가 물어보고 있어요. 질문을 읽지 못했어요.")

# 까닭 코드마다 사용자에게 보일 문구. 여기 없는 코드에는 뼈대의 문구가 나간다.
REFUSALS = {
    "slash_command_unsupported": "「/」로 시작하는 명령은 메신저에서 쓸 수 없어요. 컴퓨터에서 직접 입력해 주세요.",
    "empty_prompt": "전달할 글자가 없어요. 글을 적어서 다시 보내 주세요.",
    "bad_attachment_path": "파일을 저장한 곳의 이름 때문에 커서에 전달하지 못했어요.",
    "cursor_not_in_window": GONE_TEXT,
    "folder_changed": FOLDER_CHANGED_TEXT,
    "grok_in_window": "이 창은 이름만 커서이고 실제로는 그록 빌드가 돌고 있어서 글을 넣지 않았어요. 다시 보내 주세요.",
    "program_unverified": "이 창에서 도는 프로그램이 그록 빌드나 커서인지 확인하지 못해서 붙지 않았어요. 컴퓨터를 확인해 주세요.",
    "session_unknown": stuck("커서의 대화 기록을 찾지 못해서 전달하지 않았어요. 컴퓨터를 확인해 주세요."),
    "paste_unconfirmed": "글이 커서 입력칸에 들어갔는지 확인하지 못해서 보내지 않았어요. 컴퓨터 화면을 확인해 주세요.",
    "landing_unconfirmed": "커서가 글을 받았는지 확인하지 못했어요. 다시 보내기 전에 컴퓨터 화면을 확인해 주세요.",
    **CARD_REFUSALS,
}

_SLASH_COMMAND = re.compile(r"/[A-Za-z][\w:-]*(?:\s|$)")
_OPEN_MENU = re.compile(r"(?:^|\s)[@/]\S*$")
NAMES = frozenset({"cursor-agent", "agent"})
_HEADLESS = frozenset({"-p", "--print"})
_COMMAND_TIMEOUT = 5.0
_CHUNK_BYTES = 512
_TAIL_LETTERS = 12
_STOP_TRIES = 8  # 허가가 여럿 줄 서 있으면 하나씩 거절된다


class CursorToolError(ToolRefused):
    """코드 한 낱말과, 그 코드에 정해 둔 문구만 담는다."""

    def __init__(self, code: str) -> None:
        super().__init__(code, refusal_words(REFUSALS, code, tr("커서가")))


class _TmuxRefused(CursorToolError):
    """tmux 가 0 이 아닌 값으로 끝났다. 시간 초과나 실행 실패와 달리 tmux 의 대답이다."""


@dataclass(frozen=True)
class Timing:
    """기다리는 시간(초). poll 은 아무것도 기다리지 않는다."""

    paste: float = 3.0  # 붙여 넣은 조각이 입력칸에 보일 때까지
    enter: float = 3.0  # 엔터가 먹히지 않은 것으로 보고 한 번 더 칠 때까지
    landing: float = 12.0  # 그 뒤로 넣은 글이 기록에 적힐 때까지
    answer: float = 5.0  # 넣은 답이 화면과 저장 파일에 보일 때까지
    stop: float = 8.0  # Ctrl+C 를 누른 뒤 멈춘 것이 보일 때까지
    armed: float = 6.0  # 한 번 더 누르면 꺼진다는 표시가 사라질 때까지
    settle: float = 3.0  # 끝 표시가 없을 때, 쉬는 화면이 이만큼 이어지면 끝난 것으로 본다
    idle_grace: float = 60.0  # 답 없이 쉬는 화면을 멈춘 것으로 볼 때까지
    unverified: float = 60.0  # 창 상태를 이어서 확인하지 못할 때 그만둘 때까지
    step: float = 0.1


@dataclass
class _Turn:
    id: str
    window: Window
    record: Conversation
    question: Optional[QuestionResult] = None  # 지금 떠 있는 질문
    cards: CardState = field(default_factory=CardState)
    stop: StopState = field(default_factory=StopState)
    idle_since: Optional[float] = None
    unknown_since: Optional[float] = None  # 모르는 화면이 뜬 때
    unverified_since: Optional[float] = None  # 창 상태를 확인하지 못하기 시작한 때


class CursorTool(StopTool):
    """target 은 tmux 대상 창이다(세션 이름, 세션:창.칸, %번호)."""

    _name = "cursor_tool"
    _log = log
    _error = CursorToolError
    _tmux_refused = _TmuxRefused

    def __init__(
        self,
        target: str,
        cursor_dir: Optional[Path] = None,
        tmux: Sequence[str] = ("tmux",),
        ps: Sequence[str] = ("ps",),
        lsof: Sequence[str] = ("lsof",),
        proc_dir: Path = Path("/proc"),
        timing: Timing = Timing(),
    ) -> None:
        super().__init__(target, tmux, ps)
        self._cursor_dir = cursor_dir or Path.home() / ".cursor"
        self._lsof = tuple(lsof)
        self._proc_dir = proc_dir
        self._timing = timing
        self._step = timing.step
        self._answer_seconds = timing.answer
        self._turn: Optional[_Turn] = None

    def is_grok(self) -> bool:
        """이름은 커서인데 실제로 도는 파일이 그록인 창인가."""
        window = self._locate()
        opened = self._opened(window) if window else None
        return opened is not None and program_of(opened.programs) == "grok"

    # 뼈대가 부르는 함수

    def capabilities(self) -> Capabilities:
        """창에 커서가 없으면 예외를 낸다. 뼈대는 그때 시작을 거절한다."""
        self._require_cursor()
        return Capabilities(
            queue=True, photo=True, file=True, voice=True, approval=True, typing=True, send_files=True, stop=True
        )

    def submit(self, turn: Turn) -> str:
        text = _prompt(turn)
        window, opened = self._require_cursor()
        screen = self._screen(window)
        if window.scrolled or not screen.resting or screen.composer:
            raise ToolBusy()
        chats = chats_in(opened.files)
        # 새 창의 커서는 첫 글을 받은 뒤에야 대화 파일을 연다. 그때는 넣은 뒤에 어느 대화인지 정해진다.
        if len(chats) > 1 or not (chats or screen.new_chat):
            raise self._failure("session_unknown")

        photos = tuple(item.local_path for item in turn.attachments if item.kind == "photo")
        record = Conversation(self._cursor_dir, chats, text, photos)
        current = _Turn("cursor-" + secrets.token_hex(8), window, record)
        for chunk in _chunks(text):
            if not self._put(window, chunk, bool(photos)):
                raise self._failure("paste_unconfirmed")
        if not self._land(current):
            raise self._failure("landing_unconfirmed")
        self._turn = current
        return current.id

    def poll(self, turn_id: str) -> ToolResult:
        turn = self._current(turn_id)
        result = self._progress(turn)
        if isinstance(result, (FinalResult, ErrorResult)):
            self._turn = None
        return result

    def answer(self, turn_id: str, choice: Choice) -> Result:
        turn = self._current(turn_id)
        return self._refused(self._reply(turn.cards, turn.window, self._store(turn), choice), tr("커서가"))

    def stop(self, turn_id: str) -> Result:
        return self._halt(self._current(turn_id), tr("커서가"))

    # 멈추기

    def _composer(self, window: Window) -> Optional[str]:
        return self._screen(window).composer

    def _over(self, turn: _Turn) -> bool:
        self._follow(turn)
        return bool(turn.record.log.ended or turn.record.log.replaced or turn.record.left)

    def _at_work(self, turn: _Turn) -> bool:
        return self._screen(turn.window).working or self._covered(turn.window)

    def _cancel(self, turn: _Turn) -> bool:
        """질문과 허가 화면의 Ctrl+C 는 그것만 건너뛰거나 거절하고, 커서는 이어서 일한다. 한 번 더 누른다."""
        window, old = turn.window, turn.record.aborted_at()
        for _ in range(_STOP_TRIES):
            screen = self._screen(window)
            covered = self._covered(window)
            if not (covered or screen.working) or not self._disarmed(window):
                break  # 쉬는 화면에서 두 번 누르면 커서가 꺼진다
            turn.stop.draft = screen.composer or ""
            turn.stop.pressed = True
            self._press(window, "C-c")
            if not covered:
                return self._wait(self._timing.stop, lambda: self._cancelled(turn, old))
            if not self._wait(self._timing.stop, lambda: not self._covered(window) or self._card(window) != screen.card):
                break
        return self._cancelled(turn, old)

    def _cancelled(self, turn: _Turn, old: int) -> bool:
        """글만 쓰던 중에 멈추면 커서는 넣은 글을 입력칸에 돌려놓고, 기록에는 그 글 없이 「중단」만 적는다.

        old 는 키를 누르기 전에 적혀 있던 중단의 때.
        """
        self._follow(turn)
        screen = self._screen(turn.window)
        returned = not turn.stop.draft and bool(screen.composer)
        return screen.resting and (returned or turn.record.aborted_at() not in (0, old))

    def _disarmed(self, window: Window) -> bool:
        """Ctrl+C 를 누른 뒤 잠깐은 한 번 더 누르면 커서가 꺼진다. 화면 바닥의 표시가 사라질 때까지 기다린다."""
        return self._wait(self._timing.armed, lambda: not self._screen(window).armed)

    def _clear(self, window: Window) -> bool:
        """글이 든 입력칸의 Ctrl+C 한 번은 그 글을 다 지운다. C-u 는 보이는 한 줄만 지운다."""
        if not self._disarmed(window) or not self._screen(window).resting:
            return False
        self._press(window, "C-c")
        return self._wait(self._timing.paste, lambda: self._screen(window).composer == "")

    # 글 넣기

    def _put(self, window: Window, chunk: str, photos: bool) -> bool:
        """한 조각을 넣고 입력칸에 보일 때까지 기다린다. 그 전에 친 엔터나 다음 조각은 섞이거나 먹힌다.

        긴 글은 입력칸 안에서 위로 밀려서 끝만 보인다. 사진 경로는 [Image #1] 로 바뀐다.
        """
        before = self._screen(window).below
        end = compact(chunk)[-_TAIL_LETTERS:]
        self._paste(window, chunk)

        def shown(changed: bool = True) -> bool:
            screen = self._screen(window)
            there = end in screen.below or photos and IMAGE_CHIP.search(screen.below) is not None
            return bool(screen.composer) and there and (screen.below != before or not changed)

        # 같은 글자가 이어지는 글은 한 조각이 더 들어가도 화면이 그대로일 수 있다.
        return self._wait(self._timing.paste, shown) or shown(changed=False)

    def _land(self, turn: _Turn) -> bool:
        """커서가 글을 받았으면 True. 글은 다시 넣지 않는다."""
        before = self._screen(turn.window)
        self._press(turn.window, "Enter")
        if self._wait(self._timing.enter, lambda: self._landed(turn)):
            return True
        now = self._screen(turn.window)
        if now.resting and now.composer and compact(now.composer) == compact(before.composer or ""):
            self._press(turn.window, "Enter")  # 엔터가 먹히지 않아 글이 입력칸에 그대로 있다
        # 글만 쓰는 답이면 커서는 넣은 글을 답이 끝날 무렵에야 기록에 적는다. 입력칸이 비고 일을 시작했으면
        # 받은 것이다. 여기서 오래 기다리면 그동안 멈추라는 말을 듣지 못한다.
        return self._wait(self._timing.landing, lambda: self._landed(turn) or self._taken(turn.window))

    def _taken(self, window: Window) -> bool:
        screen = self._screen(window)
        return screen.composer == "" and screen.working

    def _landed(self, turn: _Turn) -> bool:
        self._follow(turn)
        return turn.record.log.started

    def _follow(self, turn: _Turn) -> None:
        opened = self._opened(turn.window)
        turn.record.follow(chats_in(opened.files) if opened else None)

    # 답 읽기

    def _progress(self, turn: _Turn) -> ToolResult:
        alive = self._still_there(turn.window)
        self._follow(turn)
        record = turn.record.log
        if turn.stop.done:
            return FinalResult(text=turn.record.answer())
        if record.ended == "success":
            return FinalResult(text=turn.record.answer())
        if record.ended:
            stopped = tr(STOPPED_LATE_TEXT) if turn.stop.pressed else tr(INTERRUPTED_TEXT)
            return ErrorResult(stopped if record.ended == "aborted" else tr(FAILED_TEXT))
        if record.replaced:
            return ErrorResult(tr(REPLACED_TEXT))
        if turn.record.left:
            return _last_result(turn, tr(REPLACED_TEXT))
        if alive is False:
            return _last_result(turn, tr(GONE_TEXT))

        screen = self._look(turn) if alive else None
        if screen is None:
            return self._unverified(turn)
        now = time.monotonic()
        if turn.unverified_since is not None:
            if turn.idle_since is not None:  # 못 본 동안은 쉰 시간으로 세지 않는다
                turn.idle_since += now - turn.unverified_since
            turn.unverified_since = None
        if not screen.resting:
            turn.idle_since = None
        elif turn.idle_since is None:
            turn.idle_since = now
        idle = now - turn.idle_since if turn.idle_since is not None else -1.0
        if record.answer and idle >= self._timing.settle:
            return FinalResult(text=turn.record.answer())
        if idle >= self._timing.idle_grace:
            return ErrorResult(tr(STOPPED_TEXT) if record.started else tr(UNREAD_ANSWER_TEXT))
        known = screen.composer is not None or screen.asking or screen.approval or screen.working
        turn.question = self._unknown(turn, not known) or self._question(turn, screen)
        return turn.question or PendingResult()

    def _unverified(self, turn: _Turn) -> ToolResult:
        """창을 확인하지 못했다. 이미 보낸 질문은 그대로 두고, 너무 오래 이어지면 그만둔다."""
        if turn.unverified_since is None:
            turn.unverified_since = time.monotonic()
        if time.monotonic() - turn.unverified_since >= self._timing.unverified:
            return _last_result(turn, tr(UNVERIFIED_TEXT))
        return turn.question or PendingResult()

    # 질문과 도구 허가

    def _question(self, turn: _Turn, screen: Screen) -> Optional[QuestionResult]:
        if not (screen.asking or screen.approval):
            self._forget(turn.cards)
            return None  # 커서는 답을 받은 뒤에야 질문을 기록에 적기도 한다. 끝난 질문을 보내지 않는다
        questions, unread = turn.record.log.questions, QuestionResult(prompt=tr(APPROVAL_TEXT))
        if screen.asking:
            unread = _question_result(questions) if questions else QuestionResult(prompt=tr(UNREAD_QUESTION_TEXT))
        return self._ask(turn.cards, self._store(turn), screen.card, unread)

    def _store(self, turn: _Turn) -> Optional[ChatStore]:
        return ChatStore(Path(turn.record.store), CURSOR) if turn.record.store else None

    def _card(self, window: Window) -> Optional[Card]:
        return self._screen(window).card

    def _covered(self, window: Window) -> bool:
        screen = self._screen(window)
        return screen.asking or screen.approval or screen.instead

    def _pick(self, window: Window, asked: Asked, card: QuestionCard, wanted: frozenset) -> str:
        """Space 가 표시를 바꾸고 Enter 가 넘긴다. 숫자 키는 듣지 않는다."""
        checked = card.checked
        for number in sorted(wanted - checked if not card.multi else checked ^ wanted):
            checked = checked ^ {number} if card.multi else wanted
            if not self._go(window, asked, number):
                return "answer_unconfirmed"
            self._press(window, "Space")
            if not self._wait_card(window, asked, lambda now: now.checked == checked):
                return "answer_unconfirmed"
        # 고르지 않은 줄에서 친 Enter 가 그 줄까지 넣지 않게 고른 줄에서 친다.
        if not self._go(window, asked, max(wanted)):
            return "answer_unconfirmed"
        self._press(window, "Enter")
        return ""

    def _go(self, window: Window, asked: Asked, number: int) -> bool:
        """고를 자리를 한 줄씩 옮긴다. 화면에서 옮겨진 것을 본 뒤에 다음 키를 친다."""
        for _ in range(len(asked.question.options) + 1 if asked.question else 0):
            card = self._card(window)
            if not isinstance(card, QuestionCard) or not card.cursor:
                return False
            if card.cursor == number:
                return True
            step = 1 if card.cursor < number else -1
            target = card.cursor + step
            self._press(window, "Down" if step > 0 else "Up")
            if not self._wait_card(window, asked, lambda now: now.cursor == target):
                return False
        card = self._card(window)
        return isinstance(card, QuestionCard) and card.cursor == number

    def _open_text(self, window: Window, asked: Asked, card: QuestionCard) -> bool:
        if not self._go(window, asked, len(card.labels) + 1):
            return False
        self._press(window, "Space")
        return True

    def _decide(self, window: Window, card: PermitCard, allow: bool) -> None:
        super()._decide(window, card, allow)
        if not allow:
            # 명령을 거절하면 대신 할 일을 묻는 빈 칸이 뜬다. 다른 도구는 바로 거절된다.
            self._wait(self._timing.enter, lambda: not self._screen(window).approval)
            if self._screen(window).instead:
                self._press(window, "Enter")

    # 창

    def _current(self, turn_id: str) -> _Turn:
        if self._turn is None or self._turn.id != turn_id:
            raise self._failure("unknown_turn")
        return self._turn

    def _require_cursor(self) -> Tuple[Window, Opened]:
        window = self._attach()
        if window is None:
            raise self._failure("cursor_not_in_window")
        opened = self._opened(window)
        program = program_of(opened.programs) if opened else ""
        if opened is None or program != "cursor":
            raise self._failure("grok_in_window" if program == "grok" else "program_unverified")
        return window, opened

    def _opened(self, window: Window) -> Optional[Opened]:
        return opened_by(window.pid, self._proc_dir, self._lsof, _COMMAND_TIMEOUT, self._cursor_dir)

    def _look(self, turn: _Turn) -> Optional[Screen]:
        """화면을 읽지 못하면 None."""
        try:
            return self._screen(turn.window)
        except CursorToolError:
            return None

    def _screen(self, window: Window) -> Screen:
        return read_screen(self._capture(window))

    @staticmethod
    def _is_tool(args: str) -> bool:
        """커서일 수 있는 이름. 진짜 커서인지는 _require_cursor 가 실행 파일로 가린다."""
        words = args.split()
        # 커서는 node 의 옵션과 index.js 를 앞에 두고, 사람이 친 인자를 그 뒤에 둔다.
        script = next((index for index, word in enumerate(words) if word.endswith("/index.js")), 0)
        return os.path.basename(words[0]) in NAMES and _HEADLESS.isdisjoint(words[script + 1:script + 2])

    def _command_timeout(self) -> float:
        return _COMMAND_TIMEOUT


def _prompt(turn: Turn) -> str:
    text = with_attachments(turn, CursorToolError)
    if _SLASH_COMMAND.match(text.lstrip()):
        # 명령은 기록에 글로 남지 않아 확인할 수 없고, 답이 없어 끝도 알 수 없다.
        raise CursorToolError("slash_command_unsupported")
    if text[0] in "!&?/":
        text = " " + text  # 첫 글자 ! 는 셸 명령, & 는 클라우드, ? 는 도움말, / 는 명령 목록을 연다
    if _OPEN_MENU.search(text):
        text += " "  # 끝의 @이름 은 고르는 목록을 띄워 둔다. 그때 친 엔터는 보내기가 아니라 고르기다
    return text


def _chunks(text: str) -> List[str]:
    """커서는 한 번에 읽은 만큼만 글자로 바꿔서, 읽는 경계에 걸린 한글이 깨진다. 작게 나눠 넣는다."""
    chunks, size = [""], 0
    for char in text:
        width = len(char.encode("utf-8", "replace"))
        if size + width > _CHUNK_BYTES:
            chunks.append("")
            size = 0
        chunks[-1] += char
        size += width
    return chunks


def _last_result(turn: _Turn, reason: str) -> ToolResult:
    """더 기다리지 않고 끝낼 때. 받아 둔 답 글이 있으면 그 글을 준다."""
    answer = turn.record.answer()
    return FinalResult(text=answer) if answer else ErrorResult(reason)


def _question_result(questions: Tuple[RecordedQuestion, ...]) -> QuestionResult:
    """메신저에서 고를 수 없어서 보기까지 글에 적는다."""
    parts = []
    for question in questions:
        lines = [question.title]
        for number, (label, detail) in enumerate(question.options, 1):
            lines.append("%d. %s" % (number, label) + ("\n   " + detail if detail else ""))
        parts.append("\n".join(lines))
    return QuestionResult(prompt="\n\n".join(parts), multi=any(question.multi for question in questions))
