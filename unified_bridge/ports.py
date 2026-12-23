"""뼈대에 꽂는 두 부품의 약속."""

from __future__ import annotations

from typing import List, Protocol

from .types import Capabilities, Choice, Inbound, Outbound, Result, ToolResult, Turn


class ToolBusy(Exception):
    """submit 이 낸다. 도구가 지금 글을 받을 수 없고, 아무것도 넣지 않았다는 뜻이다."""


class ToolRefused(Exception):
    """submit 과 answer 가 낸다. 뼈대는 notice 를 사용자에게 그대로 보낸다.

    notice 에 본문·토큰·경로를 넣지 않는다. 비어 있으면 뼈대의 문구가 나간다. code 와 다른
    예외의 글은 사용자에게도 로그에도 나가지 않는다.
    """

    def __init__(self, code: str = "", notice: str = "") -> None:
        super().__init__(code)
        self.notice = notice


class MessengerPort(Protocol):
    """배달만 한다. 재전송과 글 나누기도 메신저마다 달라서 부품이 맡는다.

    Result.error 와 로그에 토큰·본문을 넣지 않는다. send 가 보냈는지 모르면 Result.unknown 을 켠다.
    뼈대는 확실히 안 간 질문만 다시 보낸다.
    """

    supports_typing: bool

    def start(self) -> Result: ...

    def poll(self, timeout: float) -> List[Inbound]:
        """timeout 초까지 기다린다. 새 글이 없으면 빈 목록."""
        ...

    def send(self, outbound: Outbound) -> Result:
        """answered 는 새 글이 아니다. 앞서 보낸 card 의 단추를 없애고 그 글 끝에 text 를 덧붙인다.

        못 고쳤으면 오류만 돌려준다. 뼈대는 다시 해 보지 않는다.
        """
        ...

    def ack_press(self, press_id: str) -> Result: ...


class ToolAdapter(Protocol):
    """그 도구의 세션만 안다."""

    def capabilities(self) -> Capabilities: ...

    def submit(self, turn: Turn) -> str:
        """turn_id 를 돌려준다. 바쁘면 ToolBusy. 다른 예외가 나면 뼈대는 다시 넣지 않는다.

        사용자에게 까닭을 알리려면 ToolRefused.
        """
        ...

    def poll(self, turn_id: str) -> ToolResult:
        """기다리지 않는다.

        질문이 떠 있는 동안에는 같은 question 을 계속 돌려준다. pending 을 돌려주면 뼈대는
        그 질문이 끝난 것으로 본다. 예외는 그 turn 의 끝으로 본다.
        """
        ...

    def answer(self, turn_id: str, choice: Choice) -> Result:
        """ok 를 돌려준 뒤의 poll 은 답한 질문을 다시 돌려주지 않는다.

        사용자에게 까닭을 알리려면 Result.notice.
        """
        ...
