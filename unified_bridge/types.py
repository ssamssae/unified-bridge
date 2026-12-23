"""메신저 부품·AI 도구 부품·뼈대가 주고받는 자료형."""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import ClassVar, Optional, Tuple, Union

MEDIA_KINDS = ("photo", "file", "voice")
MAX_FILE_NAME = 100  # 글자
# 제어 문자, 보이지 않는 글자(글자 방향을 뒤집는 것 포함), 짝 잃은 서로게이트, 줄·문단 나눔
_NOT_IN_FILE_NAME = ("Cc", "Cf", "Cs", "Zl", "Zp")


@dataclass(frozen=True)
class Result:
    """한 일의 결과. error 가 비어 있으면 ok 다.

    error 에는 토큰과 본문을 넣지 않는다. notice 는 뼈대가 사용자에게 그대로 보내는 짧은 문구다.
    여기에는 경로와 예외 글도 넣지 않는다. 비어 있으면 뼈대의 문구가 나간다.
    unknown 은 보냈는지 모르는 실패다. 전부나 일부가 갔을 수 있어서, 다시 보내면 두 번 갈 수 있다.
    """

    error: str = ""
    notice: str = ""
    unknown: bool = False

    @property
    def ok(self) -> bool:
        return not self.error


OK = Result()


def _clean_file_name(name: str) -> str:
    kept = [ch for ch in name if ch not in "/\\" and unicodedata.category(ch) not in _NOT_IN_FILE_NAME]
    return "".join(kept).strip()[:MAX_FILE_NAME].rstrip()


@dataclass(frozen=True)
class Inbound:
    combo_id: str
    chat_id: str
    sender_id: str
    kind: str  # text | photo | file | voice | press
    text: str = ""
    local_path: str = ""
    press_id: str = ""
    nonce: str = ""  # 메신저 업데이트 id. 비어 있으면 뼈대가 받지 않는다
    file_name: str = ""  # 보낸 사람이 붙인 이름. 보여 주기만 하고 경로로 쓰지 않는다

    def __post_init__(self) -> None:
        object.__setattr__(self, "file_name", _clean_file_name(self.file_name))


@dataclass(frozen=True)
class Button:
    id: str
    label: str


@dataclass(frozen=True)
class Card:
    title: str
    buttons: Tuple[Button, ...] = ()
    single_choice: bool = True


@dataclass(frozen=True)
class Outbound:
    kind: str  # text | typing | card | file | answered
    text: str = ""
    card: Optional[Card] = None
    file_path: str = ""


@dataclass(frozen=True)
class Attachment:
    kind: str  # photo | file | voice
    local_path: str
    file_name: str = ""  # Inbound.file_name 과 같다

    def __post_init__(self) -> None:
        object.__setattr__(self, "file_name", _clean_file_name(self.file_name))


@dataclass(frozen=True)
class Turn:
    text: str
    attachments: Tuple[Attachment, ...] = ()
    nonce: str = ""


@dataclass(frozen=True)
class Capabilities:
    """도구가 켠 것만 참이다."""

    queue: bool = False
    photo: bool = False
    file: bool = False
    voice: bool = False
    approval: bool = False
    typing: bool = False
    windows_native: bool = False


@dataclass(frozen=True)
class Choice:
    """질문의 답. options 는 고른 보기의 0부터 센 순번, text 는 직접 쓴 답이다."""

    options: Tuple[int, ...] = ()
    text: str = ""


@dataclass(frozen=True)
class PendingResult:
    kind: ClassVar[str] = "pending"


@dataclass(frozen=True)
class FinalResult:
    kind: ClassVar[str] = "final"
    text: str = ""
    files: Tuple[str, ...] = ()


@dataclass(frozen=True)
class QuestionResult:
    kind: ClassVar[str] = "question"
    prompt: str
    options: Tuple[str, ...] = ()
    multi: bool = False
    free_text: bool = False


@dataclass(frozen=True)
class ErrorResult:
    kind: ClassVar[str] = "error"
    text: str


ToolResult = Union[PendingResult, FinalResult, QuestionResult, ErrorResult]
