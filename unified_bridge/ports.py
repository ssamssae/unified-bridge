"""뼈대에 꽂는 두 부품의 약속."""

from __future__ import annotations

from typing import List, Protocol

from .types import Capabilities, Choice, Inbound, Outbound, Result, ToolResult, Turn


ALREADY_ENDED = "already_ended"  # stop 이 준다. 멈추기 전에 일이 끝났다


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
    max_upload: int  # 보낼 수 있는 파일 하나의 크기(바이트)

    def start(self) -> Result: ...

    def poll(self, timeout: float) -> List[Inbound]:
        """timeout 초까지 기다린다. 새 글이 없으면 빈 목록."""
        ...

    def send(self, outbound: Outbound) -> Result:
        """answered 는 새 글이 아니다. 앞서 보낸 card 의 단추를 없애고 그 글 끝에 text 를 덧붙인다.

        못 고쳤으면 오류만 돌려준다. 뼈대는 다시 해 보지 않는다. file 을 못 보냈으면 뼈대가 알린다.
        사용자가 할 일이 있으면 Result.notice 에 적는다.
        """
        ...

    def ack_press(self, press_id: str) -> Result: ...


class ToolAdapter(Protocol):
    """그 도구의 세션만 안다."""

    def capabilities(self) -> Capabilities: ...

    def work_dir(self) -> str:
        """AI 가 켜진 폴더의 절대 경로. 모르면 빈 문자열.

        send_files 를 켠 도구에만 묻는다. 이 폴더 안의 파일은 사용자에게 물어보고 메신저로 보낸다.
        """
        ...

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

    def stop(self, turn_id: str) -> Result:
        """하던 일을 멈춘다. Capabilities.stop 을 켠 도구에만 부른다. 멈춘 것을 확인했을 때만 ok 다.

        ok 뒤의 poll 은 FinalResult 이고, text 는 멈추기 전까지 쓴 글이다. 쓴 글이 없으면 비어 있다.
        그 사이에 일이 끝났으면 ALREADY_ENDED 를 주고, poll 은 보통 때처럼 답을 준다. 못 멈췄으면 그
        turn 은 이어진다. notice 는 사용자에게 할 말이고, ok 와 함께 줄 수도 있다.
        """
        ...
