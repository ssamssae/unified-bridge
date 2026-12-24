"""화면에 뜬 질문 카드와 도구 허가 카드. 커서와 그록의 화면 읽기가 같은 모양으로 준다."""

from __future__ import annotations

from dataclasses import dataclass
from typing import FrozenSet, Iterable, Optional, Tuple, Union

from .terminal_text import compact
from .waiting import Call, Question

_FILE_KINDS = ("edit", "delete")


@dataclass(frozen=True)
class QuestionCard:
    """보기 번호는 1부터 센다. 직접 쓰는 칸은 보기에 넣지 않는다."""

    title: str
    labels: Tuple[str, ...]
    multi: bool
    number: int = 1  # 여러 질문 가운데 몇 번째인가
    count: int = 1
    checked: FrozenSet[int] = frozenset()
    cursor: int = 0  # 고를 자리가 놓인 보기. 직접 쓰는 칸은 보기 수 + 1. 모르면 0
    freeform: bool = False  # 직접 쓰는 칸이 있다
    typing: bool = False  # 직접 쓰는 칸을 쓰는 중이다
    typed: str = ""
    focused: bool = True  # 키가 이 카드로 간다

    def shows(self, call: Call) -> Optional[Question]:
        """이 카드가 그 호출의 질문이면 그 질문."""
        if len(call.questions) != self.count or not 1 <= self.number <= self.count:
            return None
        question = call.questions[self.number - 1]
        same = compact(question.title) == compact(self.title) and question.multi == self.multi
        return question if same and _compact_all(question.labels) == _compact_all(self.labels) else None


@dataclass(frozen=True)
class PermitCard:
    """allow 와 reject 는 이번 한 번만 허락하는 키와 거절하는 키다. 넓은 허락은 읽지 않는다."""

    kind: str
    subject: str
    allow: str
    reject: str
    folder: str = ""  # 화면에 보인 명령을 돌릴 폴더
    clipped: bool = False  # 명령이 길어서 앞부분만 보인다
    focused: bool = True

    def shows(self, call: Call) -> bool:
        if not self.kind or call.kind != self.kind:
            return False
        shown, real = compact(self.subject), compact(call.subject)
        if self.clipped:
            return bool(shown) and real.startswith(shown)
        # 파일은 일하는 폴더 아래면 짧게 보여 주기도 한다.
        return shown == real or bool(shown) and self.kind in _FILE_KINDS and real.endswith("/" + shown)


Card = Union[QuestionCard, PermitCard]


def _compact_all(labels: Iterable[str]) -> Tuple[str, ...]:
    return tuple(compact(label) for label in labels)
