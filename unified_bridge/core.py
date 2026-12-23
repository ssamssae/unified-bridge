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
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Deque, Dict, Optional, Set

from .locks import FileLock, session_lock
from .ports import MessengerPort, ToolAdapter, ToolBusy, ToolRefused
from .state import SeenNonces, ensure_private_dir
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
_DONE = -1  # 여러 개 고르기의 「선택 완료」 단추
_NOTICE_RETRY_WAIT = 60.0  # 질문을 못 보냈다는 안내마저 못 갔을 때 쉬는 시간(초)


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
    tool_failed: str = "도구에 문제가 생겨 멈췄어요. 컴퓨터 화면을 확인해 주세요."
    empty_final: str = "일이 끝났어요. 답 글은 비어 있어요."
    multi_done: str = "선택 완료"
    multi_picked: str = "고른 항목: "
    question_failed: str = "질문을 보내지 못했어요. 컴퓨터에서 답해 주세요."
    question_unknown: str = "질문이 갔는지 확인하지 못했어요. 안 보이면 컴퓨터에서 답해 주세요."
    answer_by_text: str = "여기에 글로 답해도 돼요."
    answered: str = "고른 답: "
    answered_nothing: str = "없음"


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
    picked: Set[int] = field(default_factory=set)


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
    ) -> None:
        """question_retries 는 확실히 안 간 질문을 처음 한 번 말고 더 보내 보는 횟수다."""
        if not _COMBO_ID.fullmatch(combo_id):
            raise ValueError("combo_id must look like tool-messenger")
        self._combo_id = combo_id
        self._allowlist = allowlist
        self._messenger = messenger
        self._tool = tool
        self._notices = notices
        self._typing_interval = typing_interval
        self._clock = clock
        self._question_retries = question_retries
        self._question_retry_wait = question_retry_wait
        self._session_lock = session_lock(state_dir, agent_session)
        self._combo_dir = state_dir / "combos" / combo_id
        self._combo_lock = FileLock(self._combo_dir / "bridge.lock")
        self._seen: Optional[SeenNonces] = None
        self._capabilities = Capabilities()
        self._queue: Deque[Turn] = deque()
        self._turn_id: Optional[str] = None
        self._question: Optional[_OpenQuestion] = None
        self._typing_at: Optional[float] = None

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
        self._combo_lock.release()

    def step(self, timeout: float = 0.0) -> bool:
        """한 바퀴. 메신저에서 글을 받지 못했으면 False."""
        received = True
        try:
            batch = self._messenger.poll(timeout)
        except Exception as exc:
            self._log_exception("messenger_poll_failed", exc)
            batch, received = [], False
        # 받은 글보다 도구를 먼저 본다. 기다리는 사이에 답이 끝났거나, 컴퓨터에서 먼저
        # 답해 질문이 바뀌었을 수 있다.
        self._poll_turn()
        for inbound in batch:
            self._receive(inbound)
        while self._queue and self._try_submit(self._queue[0]):
            self._queue.popleft()
        return received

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
        question = self._question
        if question is not None and question.accepts_text:
            self._answer(Choice(options=tuple(sorted(question.picked)), text=inbound.text))
            return
        self._accept(Turn(text=inbound.text, nonce=inbound.nonce))

    def _on_media(self, inbound: Inbound) -> None:
        if inbound.kind not in MEDIA_KINDS or not getattr(self._capabilities, inbound.kind):
            self._log("refuse_unsupported", inbound.text)
            self._say(self._notices.unsupported)
        elif not inbound.local_path:
            self._log("refuse_media_missing", inbound.text)
            self._say(self._notices.media_missing)
        else:
            attachment = Attachment(inbound.kind, inbound.local_path, file_name=inbound.file_name)
            self._accept(Turn(text=inbound.text, attachments=(attachment,), nonce=inbound.nonce))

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
        if self._turn_id is not None or not self._session_lock.acquire():
            return False
        try:
            self._turn_id = self._tool.submit(turn)
        except ToolBusy:
            self._session_lock.release()
            return False
        except Exception as exc:
            self._session_lock.release()
            self._log_exception("submit_failed", exc)
            self._say(_notice_of(exc) or self._notices.tool_failed)
            return True
        self._show_typing()
        return True

    def _on_press(self, press_id: str) -> None:
        try:
            result = self._messenger.ack_press(press_id)
        except Exception as exc:
            self._log_exception("ack_failed", exc)
        else:
            if not result.ok:
                self._log("ack_failed", result.error)
        question = self._question
        index = question.buttons.get(press_id) if question is not None else None
        if question is None or index is None:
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
            if result.text or not result.files:
                self._say(result.text or self._notices.empty_final)
            for path in result.files:
                self._send(Outbound(kind="file", file_path=path))
        else:
            self._end_turn()
            self._say(result.text or self._notices.tool_failed)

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
            text = result.prompt + "\n\n" + self._notices.answer_on_computer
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

    # 로그: 본문·오류 글·토큰 대신 길이와 해시 앞 8자, 예외는 종류 이름만 남긴다.

    def _log(self, event: str, text: str) -> None:
        digest = hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:8]
        log.info("%s combo=%s len=%d hash=%s", event, self._combo_id, len(text), digest)

    def _log_exception(self, event: str, exc: Exception) -> None:
        log.warning("%s combo=%s type=%s", event, self._combo_id, type(exc).__name__)


def _notice_of(exc: Exception) -> str:
    """사용자에게 보여도 된다고 부품이 약속한 문구만 꺼낸다."""
    return exc.notice if isinstance(exc, ToolRefused) else ""
