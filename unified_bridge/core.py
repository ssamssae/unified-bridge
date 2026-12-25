"""메신저 부품 하나와 AI 도구 부품 하나를 잇는 뼈대."""

from __future__ import annotations

import hashlib
import logging
import math
import re
import secrets
import threading
import time
from collections import deque
from dataclasses import dataclass, field, fields, replace
from pathlib import Path
from typing import Callable, Deque, Dict, List, Optional, Sequence, Set

from .feedback import link, stuck, stuck_in
from .language import tr
from .locks import FileLock, session_lock
from .outgoing import Item, OutgoingFiles, hint, size_text, split_marks, wants_files
from .ports import ALREADY_ENDED, MessengerPort, ToolAdapter, ToolBusy, ToolRefused
from .state import DailyMarks, SeenNonces, ensure_private_dir
from .types import (
    MEDIA_KINDS,
    OK,
    Attachment,
    Button,
    Capabilities,
    Card,
    Choice,
    ErrorResult,
    FinalResult,
    Inbound,
    Outbound,
    PendingResult,
    QuestionResult,
    Result,
    Turn,
)

log = logging.getLogger("unified_bridge")

_COMBO_ID = re.compile(r"[a-z0-9_]+-[a-z0-9_]+")
_LOG_KEY = secrets.token_bytes(32)  # 켤 때마다 바뀐다. 없으면 로그의 해시로 짧은 글(인증 번호 따위)을 맞혀 볼 수 있다
_DONE = -1  # 여러 개 고르기의 「선택 완료」 단추
_STOP_WORDS = frozenset({"멈춰", "그만", "중지", "stop", "/stop"})  # 이 말만 적어 보내면 하던 일을 멈춘다
_FEEDBACK_WORDS = frozenset({"피드백", "feedback", "/feedback"})  # 이 말만 적어 보내면 글 칸의 주소를 준다
_WRITTEN_SHOWN = 300  # 멈춘 뒤에 보여 주는 글자 수. 어디까지 했는지는 끝을 봐야 안다
_WAIT_NOTICE = 5.0  # 글이 이만큼(초) 줄에 서 있으면 기다린다고 알린다
_NOTICE_RETRY_WAIT = 60.0  # 질문을 못 보냈다는 안내마저 못 갔을 때 쉬는 시간(초)
_MAX_OFFERS = 10  # 답하지 않은 「이 파일을 보낼까요?」. 넘으면 오래된 것부터 잊는다


@dataclass(frozen=True)
class Allowlist:
    """대화 하나와 보낸 사람 하나. 둘 다 맞아야 받는다."""

    chat_id: str
    sender_id: str

    def __post_init__(self) -> None:
        if not self.chat_id.strip() or not self.sender_id.strip():
            raise ValueError("allowlist needs one chat_id and one sender_id")

    def permits(self, inbound: Inbound) -> bool:
        return inbound.chat_id == self.chat_id and inbound.sender_id == self.sender_id


@dataclass(frozen=True)
class Notices:
    """뼈대가 사용자에게 보내는 문구. 도구마다 기존 안내가 다르면 바꿔 넣는다."""

    busy: str = "지금 다른 일을 하고 있어요. 끝난 뒤에 다시 보내 주세요."
    unsupported: str = "이 도구가 받지 못하는 종류예요. 전달하지 않았어요."
    media_missing: str = "보낸 파일을 내려받지 못했어요. 다시 보내 주세요."
    question_closed: str = "이미 끝난 질문이에요."
    answer_failed: str = "답을 전달하지 못했어요. 다시 시도해 주세요."
    answer_on_computer: str = "메신저에서 답할 수 없는 질문이에요. 컴퓨터에서 답해 주세요."
    tool_failed: str = stuck("도구에 문제가 생겨 멈췄어요. 컴퓨터 화면을 확인해 주세요.")
    empty_final: str = "일이 끝났어요. 답 글은 비어 있어요."
    multi_done: str = "선택 완료"
    multi_picked: str = "고른 항목: "
    question_failed: str = "질문을 보내지 못했어요. 컴퓨터에서 답해 주세요."
    question_unknown: str = "질문이 갔는지 확인하지 못했어요. 안 보이면 컴퓨터에서 답해 주세요."
    answer_by_text: str = "여기에 글로 답해도 돼요."
    press_instead: str = "단추로 골라 주세요. 이 글은 넣지 않았어요."
    computer_instead: str = "컴퓨터에서 답할 질문이 떠 있어요. 이 글은 넣지 않았어요."
    answered: str = "고른 답: "
    answered_nothing: str = "없음"
    send_one: str = "이 파일을 보낼까요?"
    send_many: str = "이 파일 %d개를 보낼까요?"
    send_yes: str = "보내기"
    send_no: str = "보내지 않기"
    send_question_failed: str = "파일을 보낼지 묻지 못했어요. 파일을 보내 달라고 다시 말해 주세요."
    files_refused: str = "보내지 않은 파일이 있어요."
    file_failed: str = "%s 파일을 보내지 못했어요. 다시 보내 달라고 말해 주세요."
    file_unknown: str = "%s 파일이 갔는지 확인하지 못했어요. 안 보이면 다시 보내 달라고 말해 주세요."
    stopped: str = "멈췄어요."
    written: str = "여기까지 썼어요:"
    nothing_to_stop: str = "메신저에서 시킨 일 가운데 지금 하고 있는 것이 없어요."
    ended_first: str = "멈추기 전에 일이 끝났어요."
    stop_unsupported: str = "이 도구는 아직 메신저에서 멈출 수 없어요. 하던 일은 이어져요."
    stop_failed: str = stuck("멈추지 못했어요. 컴퓨터 화면을 확인해 주세요.")
    left: str = "기다리던 글 %d개를 아직 넣지 않았어요. 「이어서 하기」를 눌러야 넣어요. 새 글을 보내면 그 글만 넣어요."
    left_unseen: str = "기다리던 글 %d개를 아직 넣지 않았어요. 고르는 단추가 안 보이면 「멈춰」라고 다시 보내 주세요."
    resume: str = "이어서 하기"
    clear: str = "모두 지우기"
    waiting: str = "지금은 넣지 못해 기다려요."
    waiting_turn: str = "앞에서 시킨 일이 끝나면 넣을게요."
    waiting_question: str = "떠 있는 질문에 답하면 이어져요."
    waiting_other: str = "다른 메신저에서 시킨 일이 끝나면 넣을게요."
    waiting_tool: str = "AI 가 컴퓨터에서 다른 일을 하고 있거나, 글을 받을 수 없는 화면이에요. 오래 걸리면 컴퓨터를 봐 주세요."
    feedback: str = (
        "안 되는 것이나 바라는 것을 아래의 글 칸에 적어 주세요. 로그인은 하지 않아요.\n"
        "주소에는 브릿지의 판, AI, 메신저, 컴퓨터의 종류만 들어 있어요. 나눈 말과 파일은 들어 있지 않아요."
    )
    feedback_after: str = "되풀이되면 여기에 알려 주세요:"


@dataclass
class _OpenQuestion:
    result: QuestionResult
    message: Outbound  # 질문. 질문을 그만 보내기로 하면 그것을 알리는 글
    buttons: Dict[str, int]  # 단추 id -> 보기 순번. 이 질문의 단추만 들어 있다
    accepts_text: bool
    card: Optional[Card] = None  # 단추로 묻는 질문의 카드. message 가 안내로 바뀌어도 남는다
    send_at: float = -math.inf  # 이 시각이 되면 message 를 보낸다. 더 보내지 않으면 inf
    failures: int = 0
    gave_up: bool = False
    arrived: bool = False  # 질문이나, 질문을 못 보냈다는 글이 메신저에 갔다
    picked: Set[int] = field(default_factory=set)


@dataclass(frozen=True)
class _Offer:
    """사용자의 허락을 기다리는 파일들."""

    card: Card  # 단추는 보내기, 보내지 않기의 차례다
    items: Sequence[Item]


class Bridge:
    """조합 키 「도구-메신저」 하나에 하나. 한 스레드에서만 쓴다.

    조합들은 state_dir 하나를 같이 쓴다. 그래야 같은 agent_session 의 잠금을 나눠 쓴다.
    """

    def __init__(
        self,
        combo_id: str,
        state_dir: Path,
        agent_session: str,
        allowlist: Allowlist,
        messenger: MessengerPort,
        tool: ToolAdapter,
        notices: Notices = Notices(),
        typing_interval: float = 4.0,
        clock: Callable[[], float] = time.monotonic,
        question_retries: int = 3,
        question_retry_wait: float = 5.0,
        format_answers: bool = True,
    ) -> None:
        """question_retries 는 확실히 안 간 질문을 처음 한 번 말고 더 보내 보는 횟수다.

        format_answers 를 끄면 AI 의 답도 안내문처럼 글자 그대로 보낸다.
        """
        if not _COMBO_ID.fullmatch(combo_id):
            raise ValueError("combo_id must look like tool-messenger")
        self._combo_id = combo_id
        self._allowlist = allowlist
        self._messenger = messenger
        self._tool = tool
        self._notices = replace(notices, **{each.name: tr(getattr(notices, each.name)) for each in fields(notices)})
        self._typing_interval = typing_interval
        self._clock = clock
        self._question_retries = question_retries
        self._question_retry_wait = question_retry_wait
        self._format_answers = format_answers
        self._session_lock = session_lock(state_dir, agent_session)
        self._combo_dir = state_dir / "combos" / combo_id
        self._combo_lock = FileLock(self._combo_dir / "bridge.lock")
        self._seen: Optional[SeenNonces] = None
        self._linked: Optional[DailyMarks] = None  # 오늘 글 칸의 주소를 붙인 오류
        self._link = link(combo_id)
        self._capabilities = Capabilities()
        self._queue: Deque[Turn] = deque()
        self._turn_id: Optional[str] = None
        self._question: Optional[_OpenQuestion] = None
        self._asked: Optional[_OpenQuestion] = None  # 이번 바퀴의 글이 오기 전에 사용자에게 간 질문
        self._typing_at: Optional[float] = None
        self._outgoing: Optional[OutgoingFiles] = None  # 처음 쓸 때 만든다
        self._work_dir = ""  # 지금 일을 맡길 때 본 작업 폴더. 일하는 사이에 바뀌어도 따라가지 않는다
        self._offers: List[_Offer] = []
        self._held: List[Turn] = []  # 멈추기 전에 줄에 섰던 글. 「이어서 하기」를 눌러야 줄로 돌아간다
        self._refused = ""  # 마지막으로 글을 넣지 못한 까닭
        self._blocked = ""  # 줄의 첫 글을 넣지 못한 까닭. 알리는 말이다
        self._blocked_at = 0.0  # 그 까닭으로 기다리기 시작한 시각
        self._told: Set[str] = set()  # 이 줄에서 이미 알린 까닭
        self._left_card: Optional[Card] = None  # 기다리던 글을 어떻게 할지 물은 카드. 이어서 하기, 모두 지우기

    # 수명

    def start(self) -> Result:
        ensure_private_dir(self._combo_dir.parent)
        ensure_private_dir(self._combo_dir)
        if not self._combo_lock.acquire():
            return Result("combo_already_running")
        result = self._start_parts()
        if not result.ok:
            self.close()
        return result

    def _start_parts(self) -> Result:
        try:
            self._seen = SeenNonces(self._combo_dir / "seen.json")
        except (OSError, ValueError, TypeError) as exc:
            self._log_exception("seen_file_unreadable", exc)
            return Result("seen_file_unreadable")
        self._linked = DailyMarks(self._combo_dir / "linked.json")
        try:
            self._capabilities = self._tool.capabilities()
            result = self._messenger.start()
        except Exception as exc:
            # 예외 글에는 토큰이 든 주소가 있을 수 있다. 위로 올리지 않는다.
            self._log_exception("start_failed", exc)
            return Result("start_failed")
        if not result.ok:
            self._log("start_failed", result.error)
        return result

    def _files_out(self) -> Optional[OutgoingFiles]:
        """도구가 파일을 보내지 못하거나 폴더를 만들지 못하면 None.

        쓸 때마다 묻는다. 자동 시작은 AI 창보다 먼저 켜져서, 켤 때는 무엇을 할 수 있는 도구인지 모른다.
        """
        if not self._capabilities.send_files:
            return None
        if self._outgoing is None:
            owner = "%s\n%s" % (self._allowlist.chat_id, self._allowlist.sender_id)
            outgoing = OutgoingFiles(self._combo_dir, owner=owner)
            try:
                outgoing.prepare()
            except OSError as exc:
                self._log_exception("outgoing_unusable", exc)
                return None
            self._outgoing = outgoing
        return self._outgoing

    def run(
        self,
        stop: threading.Event,
        idle_timeout: float = 20.0,
        busy_timeout: float = 1.0,
        retry_wait: float = 5.0,
    ) -> Result:
        """stop 이 켜질 때까지 돈다. 할 일이 있으면 메신저를 짧게만 기다린다."""
        result = self.start()
        if not result.ok:
            return result
        try:
            while not stop.is_set():
                busy = self._turn_id is not None or bool(self._queue)
                if not self.step(busy_timeout if busy else idle_timeout):
                    stop.wait(retry_wait)
        finally:
            self.close()
        return OK

    def close(self) -> None:
        """잠금을 놓는다. 줄에 남은 글은 버린다."""
        self._end_turn()
        self._queue.clear()
        self._held.clear()
        while self._offers:
            self._outgoing.drop(self._offers.pop().items)
        self._combo_lock.release()

    def step(self, timeout: float = 0.0) -> bool:
        """한 바퀴. 메신저에서 글을 받지 못했으면 False."""
        received = True
        try:
            batch = self._messenger.poll(timeout)
        except Exception as exc:
            self._log_exception("messenger_poll_failed", exc)
            batch, received = [], False
        # 이 글들은 이번 바퀴에 띄울 질문을 보기 전에 쓴 것이다. 그 질문의 답으로 치지 않는다.
        self._asked = self._question if self._question is not None and self._question.arrived else None
        # 받은 글보다 도구를 먼저 본다. 기다리는 사이에 답이 끝났거나, 컴퓨터에서 먼저
        # 답해 질문이 바뀌었을 수 있다.
        self._poll_turn()
        for inbound in batch:
            self._receive(inbound)
        while self._queue and self._try_submit(self._queue[0]):
            self._queue.popleft()
        self._tell_waiting()
        return received

    def _tell_waiting(self) -> None:
        """글이 줄에 오래 서 있으면 까닭을 알린다. 한 줄이 이어지는 동안 까닭마다 한 번만 한다."""
        if not self._queue:
            self._blocked, self._told = "", set()
            return
        if self._turn_id is None:
            why = self._refused
        else:
            why = self._notices.waiting_turn if self._question is None else self._notices.waiting_question
        now = self._clock()
        if why != self._blocked:
            self._blocked, self._blocked_at = why, now
        if why in self._told or now - self._blocked_at < _WAIT_NOTICE:
            return
        sent = self._send(Outbound(kind="text", text=self._notices.waiting + " " + why))
        if sent.ok or sent.unknown:
            self._told.add(why)
        else:
            self._blocked_at = now

    # 메신저 -> 도구

    def _receive(self, inbound: Inbound) -> None:
        # 허용 목록이 먼저다. 남이 보낸 id 로 기록을 채우지 못하게 한다.
        if inbound.combo_id != self._combo_id or not self._allowlist.permits(inbound):
            self._log("drop_not_allowed", inbound.text)
        elif not inbound.nonce:
            self._log("drop_no_nonce", inbound.text)
        elif not self._seen.add(inbound.nonce):
            self._log("drop_duplicate", inbound.text)
        elif inbound.kind == "press":
            self._on_press(inbound.press_id)
        elif inbound.kind == "text":
            self._on_text(inbound)
        else:
            self._on_media(inbound)

    def _on_text(self, inbound: Inbound) -> None:
        if not inbound.text.strip():
            # 빈 글은 엔터만 치는 것과 같아서 화면의 질문을 승인할 수 있다.
            self._log("drop_blank", inbound.text)
            return
        word = inbound.text.strip().rstrip(" .!~").lower()
        if word in _STOP_WORDS:
            self._on_stop()
            return
        if word in _FEEDBACK_WORDS:  # AI 에게 넘기지 않는다. 하던 일과 떠 있는 질문은 그대로 둔다
            self._say(self._notices.feedback + "\n\n" + self._link)
            return
        question = self._question
        if question is not None and question is self._asked:
            if question.accepts_text:
                self._answer(Choice(options=tuple(sorted(question.picked)), text=inbound.text))
            else:
                # 「거절」이라고 적은 글이 줄에 섰다가 새 일이 되면 안 된다.
                shown = question.card is not None and not question.gave_up
                self._say(self._notices.press_instead if shown else self._notices.computer_instead)
            return
        self._accept(Turn(text=inbound.text, nonce=inbound.nonce))

    def _on_media(self, inbound: Inbound) -> None:
        files = (Attachment(inbound.kind, inbound.local_path, file_name=inbound.file_name), *inbound.more)
        if not all(item.kind in MEDIA_KINDS and getattr(self._capabilities, item.kind) for item in files):
            self._log("refuse_unsupported", inbound.text)
            self._say(self._notices.unsupported)
        elif not all(item.local_path for item in files):
            self._log("refuse_media_missing", inbound.text)
            self._say(self._notices.media_missing)
        else:
            self._accept(Turn(text=inbound.text, attachments=files, nonce=inbound.nonce))

    def _accept(self, turn: Turn) -> None:
        if not self._queue and self._try_submit(turn):
            return
        if self._capabilities.queue:
            self._queue.append(turn)
        else:
            self._log("refuse_busy", turn.text)
            self._say(self._notices.busy)

    def _try_submit(self, turn: Turn) -> bool:
        """도구에 넣어 봤으면 True. 지금 바빠서 넣지 못했으면 False."""
        if self._turn_id is not None:
            return False
        if not self._session_lock.acquire():
            self._refused = self._notices.waiting_other
            return False
        try:
            self._turn_id = self._tool.submit(self._with_hint(turn))
        except ToolBusy:
            self._session_lock.release()
            self._refused = self._notices.waiting_tool
            return False
        except Exception as exc:
            self._session_lock.release()
            self._log_exception("submit_failed", exc)
            self._say(self._with_link(_notice_of(exc) or self._notices.tool_failed))
            return True
        self._show_typing()
        return True

    def _with_hint(self, turn: Turn) -> Turn:
        """파일을 달라는 말일 수 있는 글에만 보내는 법 한 줄을 붙인다. 언제 붙는지 안내문에 적어 두었다."""
        outgoing = self._files_out()
        if outgoing is None:
            return turn
        self._work_dir = self._tool.work_dir()
        usable = outgoing.begin(self._work_dir)
        if not wants_files(turn.text):
            return turn
        line = hint(usable, str(outgoing.outbox))
        return replace(turn, text=turn.text + "\n\n" + line)

    def _on_press(self, press_id: str) -> None:
        try:
            result = self._messenger.ack_press(press_id)
        except Exception as exc:
            self._log_exception("ack_failed", exc)
        else:
            if not result.ok:
                self._log("ack_failed", result.error)
        if self._left_card is not None and press_id in [button.id for button in self._left_card.buttons]:
            self._on_left_press(self._left_card, press_id == self._left_card.buttons[0].id)
            return
        question = self._question
        index = question.buttons.get(press_id) if question is not None else None
        offer = next((one for one in self._offers if press_id in [button.id for button in one.card.buttons]), None)
        if offer is not None:
            self._settle(offer, press_id == offer.card.buttons[0].id)
        elif question is None or index is None:
            self._say(self._notices.question_closed)
        elif not question.result.multi:
            self._answer(Choice(options=(index,)))
        elif index == _DONE:
            self._answer(Choice(options=tuple(sorted(question.picked))))
        else:
            question.picked ^= {index}
            labels = [question.result.options[i] for i in sorted(question.picked)]
            self._say(self._notices.multi_picked + ", ".join(labels))

    def _answer(self, choice: Choice) -> None:
        try:
            result = self._tool.answer(self._turn_id, choice)
        except Exception as exc:
            self._log_exception("answer_failed", exc)
            notice = _notice_of(exc)
        else:
            if result.ok:
                question, self._question = self._question, None
                if question is not None and question.card is not None:
                    self._close_card(question.card, question.result, choice)
                return
            self._log("answer_failed", result.error)
            notice = result.notice
        self._say(notice or self._notices.answer_failed)

    def _close_card(self, card: Card, asked: QuestionResult, choice: Choice) -> None:
        """답한 카드를 다시 누르지 않게 단추를 없애고 고른 답을 적는다. 못 해도 답은 이미 들어갔다."""
        picked = [asked.options[index] for index in choice.options]
        if choice.text:
            picked.append(choice.text)
        text = self._notices.answered + (", ".join(picked) or self._notices.answered_nothing)
        self._send(Outbound(kind="answered", card=card, text=text))

    # 멈추기

    def _on_stop(self) -> None:
        """하던 일을 멈춘다. 기다리던 글은 지우지 않고 따로 두고, 어떻게 할지 묻는다. 못 멈췄어도 같다."""
        words = self._notices.nothing_to_stop if self._turn_id is None else self._stop_turn()
        self._say(words)  # AI 의 글이 들어 있다. 카드는 꾸밈을 글자 그대로 보여서 거기에 넣지 않는다
        self._held += self._queue
        self._queue.clear()
        if not self._held:
            return
        mark = secrets.token_hex(8)
        self._left_card = Card(
            title=self._notices.left % len(self._held),
            buttons=(Button(mark + ":resume", self._notices.resume), Button(mark + ":clear", self._notices.clear)),
        )
        sent = self._send(Outbound(kind="card", card=self._left_card))
        if not sent.ok:
            self._say(self._notices.left_unseen % len(self._held))

    def _stop_turn(self) -> str:
        """사용자에게 할 말. 멈춘 것을 도구가 확인했을 때만 멈췄다고 하고 turn 을 끝낸다."""
        if not self._capabilities.stop:
            return self._notices.stop_unsupported
        try:
            result = self._tool.stop(self._turn_id)
            if result.error == ALREADY_ENDED:
                self._poll_turn()
                return self._notices.ended_first
            last = self._tool.poll(self._turn_id) if result.ok else None
        except Exception as exc:
            self._log_exception("stop_failed", exc)
            return self._with_link(_notice_of(exc) or self._notices.stop_failed)
        if not result.ok:
            self._log("stop_failed", result.error)
            return self._with_link(result.notice or self._notices.stop_failed)
        if self._question is not None and self._question.card is not None:
            self._send(Outbound(kind="answered", card=self._question.card, text=self._notices.stopped))
        self._end_turn()
        words = [self._notices.stopped]
        # 멈춘 답에 적힌 파일은 보내지 않는다. 다 만들지 않은 것일 수 있다.
        shown = split_marks(last.text)[0].strip() if isinstance(last, FinalResult) else ""
        if shown:
            if len(shown) > _WRITTEN_SHOWN:  # 잘린 낱말은 뺀다
                shown = "… " + shown[-_WRITTEN_SHOWN:].split(None, 1)[-1]
            words.append(self._notices.written + "\n" + shown)
        return "\n\n".join(words + ([result.notice] if result.notice else []))

    def _on_left_press(self, card: Card, resume: bool) -> None:
        held, self._held, self._left_card = self._held, [], None
        if resume:
            self._queue.extendleft(reversed(held))
        picked = self._notices.resume if resume else self._notices.clear
        self._send(Outbound(kind="answered", card=card, text=self._notices.answered + picked))

    # 도구 -> 메신저

    def _poll_turn(self) -> None:
        if self._turn_id is None:
            return
        try:
            result = self._tool.poll(self._turn_id)
        except Exception as exc:
            self._log_exception("tool_poll_failed", exc)
            result = ErrorResult(text=self._notices.tool_failed)
        if isinstance(result, PendingResult):
            self._question = None
            self._show_typing()
        elif isinstance(result, QuestionResult):
            self._show_question(result)
        elif isinstance(result, FinalResult):
            self._end_turn()
            text, paths = result.text, []
            if self._files_out() is not None:
                text, marked = split_marks(text)
                paths = list(result.files) + marked
            if text:  # 꾸미는 것은 이 글뿐이다. 안내문과 카드에는 표시하지 않는다
                self._send(Outbound(kind="text", text=text, answer=self._format_answers))
            elif not paths:
                self._say(self._notices.empty_final)
            if paths:
                self._offer(paths)
        else:
            self._end_turn()
            self._say(self._with_link(result.text or self._notices.tool_failed))

    # AI 가 보내겠다고 한 파일

    def _offer(self, paths: List[str]) -> None:
        """보내도 되는 것만 고른다. 처음 보는 파일은 사용자에게 묻고, 전에 허락한 파일은 바로 보낸다."""
        items, refused = self._outgoing.take(paths, self._work_dir, self._messenger.max_upload)
        if refused:
            self._say("\n- ".join([self._notices.files_refused] + refused))
        known = [item for item in items if self._outgoing.approved(item)]
        fresh = [item for item in items if item not in known]
        self._send_files(known)
        if not fresh:
            return
        title = self._notices.send_one if len(fresh) == 1 else self._notices.send_many % len(fresh)
        mark = secrets.token_hex(8)
        card = Card(
            title="\n- ".join([title] + ["%s (%s)" % (item.shown, size_text(item.size)) for item in fresh]),
            buttons=(Button(mark + ":yes", self._notices.send_yes), Button(mark + ":no", self._notices.send_no)),
        )
        sent = self._send(Outbound(kind="card", card=card))
        if not sent.ok and not sent.unknown:
            self._outgoing.drop(fresh)
            self._say(self._notices.send_question_failed)
            return
        self._offers.append(_Offer(card, fresh))
        if len(self._offers) > _MAX_OFFERS:
            self._outgoing.drop(self._offers.pop(0).items)

    def _settle(self, offer: _Offer, yes: bool) -> None:
        self._offers.remove(offer)
        picked = self._notices.send_yes if yes else self._notices.send_no
        self._send(Outbound(kind="answered", card=offer.card, text=self._notices.answered + picked))
        if yes:
            self._outgoing.approve(offer.items)
            self._send_files(offer.items)
        else:
            self._outgoing.drop(offer.items)

    def _send_files(self, items: Sequence[Item]) -> None:
        for item in items:
            sent = self._send(Outbound(kind="file", file_path=str(item.copy)))
            if not sent.ok:
                words = self._notices.file_unknown if sent.unknown else self._notices.file_failed
                self._say(sent.notice or words % item.name)
        self._outgoing.drop(items)

    def _end_turn(self) -> None:
        self._turn_id = None
        self._question = None
        self._typing_at = None
        self._session_lock.release()

    def _show_question(self, result: QuestionResult) -> None:
        if self._question is None or self._question.result != result:
            self._question = self._open_question(result)
        if self._clock() >= self._question.send_at:
            self._send_question(self._question)

    def _send_question(self, question: _OpenQuestion) -> None:
        """확실히 안 간 질문만 다시 보낸다. 그래도 못 보내면 글로 알린다."""
        sent = self._send(question.message)
        if sent.ok:
            question.send_at = math.inf
            question.arrived = True
            return
        question.failures += 1
        more = question.failures <= self._question_retries
        if question.gave_up:
            # 안내도 못 가면 사용자는 질문이 있는 줄 모른다. 확실히 안 갔으면 갈 때까지 보낸다.
            again = more or not sent.unknown
            question.send_at = self._clock() + _NOTICE_RETRY_WAIT if again else math.inf
        elif more and not sent.unknown:
            question.send_at = self._clock() + self._question_retry_wait
        else:
            reason = "maybe_sent" if sent.unknown else "not_sent"
            self._log("question_undelivered reason=%s tries=%d" % (reason, question.failures), sent.error)
            question.message = self._undelivered_notice(question, sent.unknown)
            question.gave_up = True
            question.failures = 0
            self._send_question(question)

    def _undelivered_notice(self, question: _OpenQuestion, unknown: bool) -> Outbound:
        text = self._notices.question_unknown if unknown else self._notices.question_failed
        if question.accepts_text:
            text += " " + self._notices.answer_by_text
        if not unknown:  # 갔을지도 모르는 질문은 여기서도 되풀이하지 않는다
            text += "\n\n" + question.result.prompt
        return Outbound(kind="text", text=text)

    def _open_question(self, result: QuestionResult) -> _OpenQuestion:
        if not self._capabilities.approval or not (result.options or result.free_text):
            text = self._with_link(result.prompt + "\n\n" + self._notices.answer_on_computer)
            return _OpenQuestion(result, Outbound(kind="text", text=text), {}, accepts_text=False)
        if not result.options:
            return _OpenQuestion(result, Outbound(kind="text", text=result.prompt), {}, accepts_text=True)
        # 질문마다 새 표식을 붙인다. 지난 질문이나 재시작 전 질문의 단추와 겹치지 않는다.
        mark = secrets.token_hex(8)
        labels = dict(enumerate(result.options))
        if result.multi:
            labels[_DONE] = self._notices.multi_done
        buttons = {"%s:%d" % (mark, index): index for index in labels}
        card = Card(
            title=result.prompt,
            buttons=tuple(Button(id=id_, label=labels[index]) for id_, index in buttons.items()),
            single_choice=not result.multi,
        )
        return _OpenQuestion(
            result, Outbound(kind="card", card=card), buttons, accepts_text=result.free_text, card=card
        )

    def _show_typing(self) -> None:
        if not (self._capabilities.typing and self._messenger.supports_typing):
            return
        now = self._clock()
        if self._typing_at is None or now - self._typing_at >= self._typing_interval:
            self._typing_at = now
            self._send(Outbound(kind="typing"))

    def _with_link(self, notice: str) -> str:
        """사용자가 스스로 풀기 어려운 오류면 끝에 글 칸의 주소를 붙인다. 같은 오류에는 하루에 한 번만 한다."""
        trouble = stuck_in(notice)
        if not trouble or not self._linked.first(trouble):
            return notice
        return "%s\n\n%s %s" % (notice, self._notices.feedback_after, self._link)

    def _say(self, text: str) -> None:
        self._send(Outbound(kind="text", text=text))

    def _send(self, outbound: Outbound) -> Result:
        try:
            result = self._messenger.send(outbound)
        except Exception as exc:
            self._log_exception("send_failed", exc)
            return Result("send_raised", unknown=True)  # 보낸 뒤에 난 예외일 수 있다
        if not result.ok:
            self._log("send_failed", result.error)
        return result

    # 로그: 본문·오류 글·토큰 대신 길이와 해시 8자, 예외는 종류 이름만 남긴다.

    def _log(self, event: str, text: str) -> None:
        digest = hashlib.blake2b(text.encode("utf-8", "surrogatepass"), key=_LOG_KEY, digest_size=4).hexdigest()
        log.info("%s combo=%s len=%d hash=%s", event, self._combo_id, len(text), digest)

    def _log_exception(self, event: str, exc: Exception) -> None:
        log.warning("%s combo=%s type=%s", event, self._combo_id, type(exc).__name__)


def _notice_of(exc: Exception) -> str:
    """사용자에게 보여도 된다고 부품이 약속한 문구만 꺼낸다."""
    return exc.notice if isinstance(exc, ToolRefused) else ""
