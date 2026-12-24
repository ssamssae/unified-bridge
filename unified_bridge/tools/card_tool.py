"""커서와 그록의 질문 카드와 도구 허가 카드에 메신저의 답을 넣는 부분.

같은 숫자 키가 화면에 따라 답 고르기도 되고 도구 허가도 된다. 그래서 이렇게 한다.

1. 화면의 카드와 저장 파일의 기다리는 호출이 서로 맞을 때만 메신저에서 답하게 한다. 메신저에는 저장 파일의
   글을 보인다. 화면의 글은 잘려 있을 수 있다.
2. 키를 보낼 때마다 바로 전에 둘을 다시 읽는다. 메신저에 보낸 그 호출이 아니면 보내지 않는다.
3. 고른 것이 화면에 보인 뒤에 넘기고, 카드가 사라진 뒤에 저장된 답까지 맞는지 본다.
4. 「항상 허락」은 메신저에 보이지 않는다.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable, Dict, Mapping, Optional, Sequence, Tuple

from ..invisible import has_invisible, has_odd_space, mark_invisible
from ..language import tr
from ..types import OK, Choice, QuestionResult, Result
from .cards import Card, PermitCard, QuestionCard
from .terminal_text import clean, compact
from .tmux_tool import TmuxTool, Window
from .waiting import Answer, Call, ChatStore, Question

_PERMIT_OPTIONS = _ALLOW, _REJECT = "허락", "거절"  # 허가 질문의 보기. 이번 한 번만 허락한다
_KINDS = {"command": "명령", "edit": "고칠 파일", "delete": "지울 파일", "fetch": "읽을 웹 주소"}
_SUBJECT_MAX = 1500  # 이보다 긴 명령은 메신저에서 다 보기 어렵다
_CHANGE_LINES, _CHANGE_MAX = 10, 600  # 바뀔 글이 길어서 메신저에서 허락할 수 없을 때 보이는 앞부분
_CHANGE_UNREAD = "무엇을 고치는지 읽지 못했어요. 컴퓨터에서 확인하고 허락해 주세요."
CLIPPED_EDIT_TEXT = "고칠 내용이 다 보이지 않아요. 컴퓨터에서 확인하고 허락해 주세요."
_ANSWER_MAX = 500
_SETTLED_SECONDS = 3.0
_UNREAD_SECONDS = 3.0  # 저장 파일은 화면보다 조금 늦을 수 있다

# 까닭 코드마다 사용자에게 보일 문구. {이} 는 그 도구의 이름이다.
CARD_REFUSALS = {
    "window_gone": "{이} 있던 창이 닫혔거나 꺼졌어요. 컴퓨터를 확인해 주세요.",
    "window_scrolled": "컴퓨터에서 창을 위로 올려 둬서 답을 넣지 못했어요. 창을 맨 아래로 내린 뒤 다시 답해 주세요.",
    "card_gone": "지금 화면에 이 질문이 보이지 않아서 답을 넣지 않았어요. 컴퓨터 화면을 확인해 주세요.",
    "card_unfocused": "컴퓨터에서 질문 밖의 다른 곳을 고른 상태라 답을 넣지 않았어요. 컴퓨터에서 답해 주세요.",
    "answer_box_in_use": "컴퓨터에서 답을 적는 중이라 넣지 않았어요. 컴퓨터에서 답해 주세요.",
    "answer_too_long": "답이 너무 길어요. 500자 안으로 줄여서 다시 보내 주세요.",  # _ANSWER_MAX
    "answer_unconfirmed": "답이 들어갔는지 확인하지 못했어요. 다시 답하기 전에 컴퓨터 화면을 확인해 주세요.",
    "answer_differs": "고른 것과 다른 답이 들어갔어요. 컴퓨터 화면을 확인해 주세요.",
    "bad_choice": "이 답은 메신저에서 넣을 수 없어요. 컴퓨터에서 답해 주세요.",
    "empty_choice": "고른 항목이 없어요. 하나 이상 고른 뒤 다시 눌러 주세요.",
}


def refusal_words(refusals: Mapping[str, str], code: str, subject: str) -> str:
    """그 까닭의 문구. 정해 두지 않은 코드면 빈 글. subject 는 이미 화면의 언어로 옮긴 이름이다."""
    return tr(refusals.get(code, "")).replace("{이}", subject)


Key = Tuple[str, int]


@dataclass(frozen=True)
class Asked:
    """메신저에 보낸 카드 하나."""

    key: Key  # (호출 번호, 몇 번째 질문인가). 허가는 0
    call: Call
    result: QuestionResult
    question: Optional[Question] = None  # 허가면 None


@dataclass
class CardState:
    """턴마다 하나."""

    asked: Optional[Asked] = None
    unread_since: Optional[float] = None
    settled: Optional[Key] = None  # 방금 답한 카드. 화면이 늦게 지워져도 다시 묻지 않는다
    settled_until: float = 0.0
    given: Dict[Key, Answer] = field(default_factory=dict)  # 메신저에서 고른 답
    rejected: bool = False  # 메신저에서 허가를 거절했다


class CardTool(TmuxTool):
    _answer_seconds: float

    # 도구마다 채운다.

    def _card(self, window: Window) -> Optional[Card]:
        """지금 화면의 카드."""
        raise NotImplementedError

    def _covered(self, window: Window) -> bool:
        """질문이나 허가가 화면에 떠 있다. 온전히 읽지 못한 것도 센다."""
        raise NotImplementedError

    def _pick(self, window: Window, asked: Asked, card: QuestionCard, wanted: frozenset) -> str:
        """보기를 고르고 넘긴다. 빈 문자열이면 성공이고, 아니면 까닭 코드다."""
        raise NotImplementedError

    def _open_text(self, window: Window, asked: Asked, card: QuestionCard) -> bool:
        """직접 쓰는 칸을 연다."""
        raise NotImplementedError

    def _decide(self, window: Window, card: PermitCard, allow: bool) -> None:
        self._press(window, card.allow if allow else card.reject)

    # 묻기

    def _ask(self, state: CardState, store: Optional[ChatStore], card: Optional[Card], unread: QuestionResult
             ) -> Optional[QuestionResult]:
        """카드가 떠 있을 때 메신저에 보낼 질문. 메신저에서 답할 수 없으면 unread. 아직 모르면 None."""
        asked = _identify(card, store.waiting() if store and card else None)
        now = time.monotonic()
        if asked is None:
            if state.unread_since is None:
                state.unread_since = now
            if now - state.unread_since < _UNREAD_SECONDS:  # 화면을 다시 그리는 중일 수 있다
                return state.asked.result if state.asked is not None else None
            state.asked = None
            return unread
        state.unread_since = None
        if asked.key == state.settled and now < state.settled_until:
            return None
        before, state.asked = state.asked, asked
        if before is not None and before.key != asked.key and before.result == asked.result:
            state.asked = None  # 글이 같은 다른 질문이다. 한 번 끊어야 옛 단추가 듣지 않는다
            return None
        return asked.result

    @staticmethod
    def _forget(state: CardState) -> None:
        """카드가 사라졌다."""
        state.asked = state.unread_since = None

    # 답 넣기

    def _reply(self, state: CardState, window: Window, store: Optional[ChatStore], choice: Choice) -> str:
        """빈 문자열이면 성공이고, 아니면 까닭 코드다."""
        asked = state.asked
        now = self._window(window.pane)
        if now is None or now.pid != window.pid:
            return "window_gone"
        if now.scrolled:
            return "window_scrolled"
        card = self._same(window, store, asked) if asked and store else None
        if asked is None or store is None or card is None:
            return "card_gone"
        if not card.focused:
            return "card_unfocused"
        if isinstance(card, PermitCard):
            code = self._permit(state, window, asked, card, choice)
        else:
            code = self._respond(state, window, store, asked, card, choice)
        code = code or self._confirm(state, window, store, asked)
        if code in ("", "answer_unconfirmed", "answer_differs"):
            # 확인하지 못한 카드가 아직 있으면 새 질문으로 다시 보낸다. 옛 단추는 듣지 않는다.
            state.settled, state.settled_until = asked.key, time.monotonic() + _SETTLED_SECONDS
            state.asked = None
        return code

    def _permit(self, state: CardState, window: Window, asked: Asked, card: PermitCard, choice: Choice) -> str:
        labels = [label for index, label in enumerate(asked.result.options) if (index,) == choice.options]
        if choice.text or not labels:
            return "bad_choice"
        allow = labels == [tr(_ALLOW)]
        self._decide(window, card, allow)
        state.rejected = state.rejected or not allow
        return ""

    def _respond(self, state: CardState, window: Window, store: ChatStore, asked: Asked, card: QuestionCard,
                 choice: Choice) -> str:
        assert asked.question is not None
        text = " ".join(clean(choice.text).split())
        wanted = frozenset(index + 1 for index in choice.options)
        if card.typing or card.typed:
            return "answer_box_in_use"
        if any(not 1 <= number <= len(card.labels) for number in wanted):
            return "bad_choice"
        if text:
            if wanted or card.multi or not card.freeform:
                return "bad_choice"
            if len(text) > _ANSWER_MAX:
                return "answer_too_long"
            code = self._write(window, store, asked, card, text)
        elif not wanted:
            return "empty_choice"
        elif not card.multi and len(wanted) != 1:
            return "bad_choice"
        else:
            code = self._pick(window, asked, card, wanted)
        ids = tuple(option for number, (option, _) in enumerate(asked.question.options, 1) if number in wanted)
        state.given[asked.key] = (ids, text)
        return code

    def _write(self, window: Window, store: ChatStore, asked: Asked, card: QuestionCard, text: str) -> str:
        if not self._open_text(window, asked, card) or not self._wait_card(
            window, asked, lambda now: now.typing and not now.typed
        ):
            return "answer_unconfirmed"
        self._type(window, text)
        if not self._wait_card(window, asked, lambda now: now.typing and compact(now.typed) == compact(text)):
            return "answer_unconfirmed"
        self._press(window, "Enter")
        return ""

    def _confirm(self, state: CardState, window: Window, store: ChatStore, asked: Asked) -> str:
        """카드가 사라졌거나 다음 카드로 넘어갔고, 저장된 답이 메신저에서 고른 것과 같아야 성공이다."""
        def left() -> bool:
            card = self._card(window)
            if card is None:
                return not self._covered(window)
            return not _shows(card, asked)

        if not self._wait(self._answer_seconds, left):
            return "answer_unconfirmed"
        question = asked.question
        if question is None or asked.key[1] + 1 < len(asked.call.questions):
            return ""
        saved: Dict[str, Optional[Dict[str, Answer]]] = {}

        def stored() -> bool:
            saved["answers"] = store.answers(asked.call.id)
            return saved["answers"] is not None

        if not self._wait(self._answer_seconds, stored):
            return "answer_unconfirmed"
        for (call_id, index), (options, text) in state.given.items():
            if call_id != asked.call.id:
                continue
            real = (saved["answers"] or {}).get(asked.call.questions[index].id, ((), ""))
            if frozenset(real[0]) != frozenset(options) or compact(real[1]) != compact(text):
                return "answer_differs"
        return ""

    # 다시 읽기

    def _same(self, window: Window, store: ChatStore, asked: Asked) -> Optional[Card]:
        """메신저에 보낸 그 카드가 지금도 떠 있으면 지금 모습을 준다. 화면을 가장 나중에 읽는다."""
        calls = store.waiting()
        card = self._card(window)
        now = _identify(card, calls)
        return card if now is not None and now.key == asked.key and now.result == asked.result else None

    def _wait_card(self, window: Window, asked: Asked, check: Callable[[QuestionCard], bool]) -> bool:
        def ready() -> bool:
            card = self._card(window)
            return isinstance(card, QuestionCard) and card.focused and _shows(card, asked) and check(card)

        return self._wait(self._answer_seconds, ready)

    def _refused(self, code: str, subject: str) -> Result:
        """code 가 비어 있으면 성공."""
        if not code:
            return OK
        self._log.info("answer_refused code=%s", code)
        return Result(code, notice=refusal_words(CARD_REFUSALS, code, subject))


def _identify(card: Optional[Card], calls: Optional[Tuple[Call, ...]]) -> Optional[Asked]:
    """화면의 카드가 저장 파일의 어느 호출인가. 하나로 정해지지 않으면 None."""
    if card is None or not calls:
        return None
    if isinstance(card, PermitCard):
        found = [call for call in calls if card.shows(call)]
        # 글이 똑같은 명령이 나란히 있으면 어느 것이든 하는 일이 같다.
        folder = found[0].folder or card.folder if found else ""
        extras = "\n".join("%s: %s" % extra for extra in found[0].extras) if found else ""
        words = found[0].subject + folder + extras if found else ""
        if len({(call.subject, call.folder, call.extras) for call in found}) != 1 or not _plain(words) or has_odd_space(words):
            return None
        prompt = tr("도구를 이번 한 번 써도 되는지 물어봐요.\n\n%s:\n%s") % (
            tr(_KINDS[found[0].kind]), found[0].subject.strip("\n"))
        prompt += tr("\n\n폴더:\n") + folder if folder else ""
        prompt += tr("\n\n같이 넘긴 값:\n") + extras if extras else ""
        options: Tuple[str, ...] = tuple(map(tr, _PERMIT_OPTIONS))
        if card.kind == "edit":
            change, whole = _change(found)
            options = options if whole else (tr(_REJECT),)  # 무엇을 고치는지 모르고 허락하게 하지 않는다
            prompt += "\n\n" + (change or tr(_CHANGE_UNREAD))
        return Asked((found[0].id, 0), found[0], QuestionResult(prompt, options))
    asked = [(call, question) for call in calls for question in [card.shows(call)] if question is not None]
    if len(asked) != 1:
        return None
    call, question = asked[0]
    prompt = question.title + (" (%d/%d)" % (card.number, card.count) if card.count > 1 else "")
    result = QuestionResult(prompt, question.labels, question.multi, free_text=card.freeform and not card.multi)
    return Asked((call.id, card.number - 1), call, result, question)


def _shows(card: Card, asked: Asked) -> bool:
    if isinstance(card, PermitCard):
        return asked.question is None and card.shows(asked.call)
    return asked.question is not None and card.number - 1 == asked.key[1] and card.shows(asked.call) is not None


def _change(calls: Sequence[Call]) -> Tuple[str, bool]:
    """(파일에서 바뀔 글, 그 글이 다 보이는가). 모르면 빈 글이다.

    같은 파일을 고치는 일이 나란히 있으면 화면의 것이 어느 쪽인지 모른다.
    """
    if len({call.change for call in calls}) != 1 or not calls[0].change:
        return "", False
    texts = [(tr(label), text.strip("\n")) for label, text in calls[0].change]
    whole = _plain("".join(text for _, text in texts))
    if not whole:
        texts = [(label, "\n".join(text.split("\n")[:_CHANGE_LINES])[:_CHANGE_MAX]) for label, text in texts]
    parts = ["%s:\n%s" % (label, mark_invisible(text) or tr("(없음)")) for label, text in texts]
    return "\n\n".join(parts + ([] if whole else [tr(CLIPPED_EDIT_TEXT)])), whole


def _plain(subject: str) -> bool:
    """메신저에서 그대로 보이는 글인가. 안 보이는 글자가 있거나 너무 길면 컴퓨터에서 보고 정해야 한다."""
    return len(subject) <= _SUBJECT_MAX and not has_invisible(subject)
