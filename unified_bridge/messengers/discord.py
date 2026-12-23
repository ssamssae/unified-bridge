"""디스코드 1:1 대화(DM) 메신저 부품. 표준 라이브러리와 옆의 websocket.py 만 쓴다.

받기는 게이트웨이(웹소켓)로, 보내기는 HTTP 로 한다. 봇 토큰은 HTTP 머리글과 게이트웨이의 첫
인사에 들어간다. 그래서 통신 예외와 서버가 준 글은 이 파일 밖으로 내보내지 않는다.
Result.error·예외·로그에는 여기 적힌 문구와 요청 이름, 응답 번호만 나간다.

숫자의 근거는 2026-12-22 에 읽은 디스코드 공식 문서(https://docs.discord.com/developers)다.
"""

from __future__ import annotations

import json
import logging
import os
import random
import re
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from dataclasses import replace
from pathlib import Path
from typing import Any, Callable, Deque, Dict, List, NamedTuple, Optional, Tuple

from ..types import OK, Button, Card, Inbound, Outbound, Result
from .splitting import split_text

log = logging.getLogger("unified_bridge.discord")

API_BASE = "https://discord.com/api/v10"
GATEWAY_QUERY = "/?v=10&encoding=json"
# DIRECT_MESSAGES 하나. events/gateway 의 「List of Intents」에서 1:1 대화의 MESSAGE_CREATE 가 여기 들어
# 있다. 봇과의 1:1 대화 글은 특권 인텐트 MESSAGE_CONTENT 없이도 내용이 온다(「Message Content Intent」).
# 단추 누름 INTERACTION_CREATE 는 그 목록에 없다. 인텐트로 켜는 이벤트가 아니다.
INTENTS = 1 << 12
# 형식은 「User Agent」 절. 이 프로그램을 소개하는 주소와 판 번호다. 판 번호는 pyproject.toml 과 같아야 한다.
USER_AGENT = "DiscordBot (https://kangdaejong.com/bridge/, 0.0.1)"

MAX_TEXT = 2000  # 글자. resources/message 「Create Message」
MAX_LABEL = 80  # 글자. components/reference 「Button Structure」
MAX_BUTTON_ID = 100  # 글자. 같은 곳
ROW_BUTTONS = 5  # 같은 문서 「Action Row Structure」
MAX_BUTTONS = 25
MAX_UPLOAD = 20 * 1024 * 1024  # reference 「Uploading Files」의 기본 한도
UPLOAD_TIMEOUT = 120.0
ACK_TIMEOUT = 3.0  # 누름에는 3초 안에 답해야 한다. interactions/receiving-and-responding
RETRIES = 3  # 처음 한 번 말고 더 해 보는 횟수
RETRY_WAIT = 2.0
MAX_FLOOD_WAIT = 60.0  # 이보다 오래 쉬라고 하면 기다리지 않고 실패로 돌려준다

START_WAIT = 30.0  # 켤 때 게이트웨이가 받아 줄 때까지 기다리는 시간
MIN_WAIT = 0.05  # 웹소켓의 recv(0) 은 이미 받아 둔 것만 본다. 새로 온 것을 읽으려면 이만큼은 기다린다
FIRST_RECONNECT_WAIT = 1.0
MAX_RECONNECT_WAIT = 120.0  # 하루에 새로 인사할 수 있는 횟수가 1000번이라 이보다 자주 하지 않는다
STEADY = 60.0  # 이만큼 이어져 있었으면 다시 잇는 간격을 처음으로 돌린다
SESSION_KEEP = 300.0  # 끊긴 세션은 「몇 분」만 남는다. 이보다 오래 못 이으면 새로 시작한다
SPARE_STARTS = 10  # 새로 인사할 횟수를 다 쓰면 디스코드가 봇 토큰을 바꾼다. 이만큼 남으면 멈춘다
SEEN_EVENTS = 1000

TOKEN_FILE_OPEN = "토큰 파일을 다른 사용자도 볼 수 있어요. 권한을 0600 으로 바꿔 주세요."
TOKEN_FILE_BAD = "토큰 파일을 읽을 수 없거나 토큰 모양이 아니에요."
TOKEN_REFUSED = "디스코드가 봇 토큰을 받아 주지 않았어요. 토큰을 다시 확인해 주세요."
INTENT_REFUSED = "디스코드가 이 봇에 1:1 대화를 받을 권한을 주지 않았어요. 개발자 화면에서 봇 설정을 봐 주세요."
GATEWAY_REFUSED = "디스코드가 연결을 받아 주지 않았어요. (%d)"
TOO_MANY_STARTS = "오늘 디스코드에 새로 연결할 수 있는 횟수를 거의 다 썼어요. 더 하면 봇 토큰이 바뀌어서 멈췄어요. 몇 시간 뒤에 다시 켜 주세요."
FORBIDDEN = "봇이 이 대화에 글을 보낼 수 없어요. 봇을 차단하지 않았는지, 봇과 같은 서버에 있는지 봐 주세요."
CHAT_MISSING = "디스코드에서 이 대화를 찾지 못했어요."
FLOODED = "디스코드가 잠시 쉬라고 했어요. 조금 뒤에 다시 해 주세요."
UNREACHABLE = "디스코드에 연결하지 못했어요."
NO_ANSWER = "디스코드가 제대로 답하지 않았어요."
MAYBE_SENT = "디스코드가 답하지 않아서 보냈는지 알 수 없어요. 두 번 가지 않게 다시 보내지 않았어요."
UPLOAD_TOO_BIG = "파일이 20MB 를 넘어서 디스코드로 보낼 수 없어요. 컴퓨터에서 확인해 주세요."
FILES_NOT_READY = "디스코드에서는 아직 파일과 사진을 받지 못해요. 같이 쓴 글도 전달하지 않았어요. 글만 다시 보내 주세요."
UNSUPPORTED = "글만 받을 수 있어요. 이 메시지는 전달하지 않았어요."

_TOKEN = re.compile(r"[A-Za-z0-9._-]+")

# 게이트웨이 칸 종류와 닫힘 번호. topics/opcodes-and-status-codes
_DISPATCH, _HEARTBEAT, _IDENTIFY, _RESUME, _RECONNECT, _INVALID_SESSION, _ACK = 0, 1, 2, 6, 7, 9, 11
_REFUSED_CODES = {4004: TOKEN_REFUSED, 4014: INTENT_REFUSED}
_REFUSED_CODES.update({code: GATEWAY_REFUSED % code for code in (4010, 4011, 4012, 4013)})
_NEW_SESSION_CODES = (4007, 4009)

_USER_MESSAGES = (0, 19)  # DEFAULT, REPLY. 나머지는 고정·통화 같은 알림이다
_DM_CHANNEL = 1
_COMPONENT_PRESS = 3
_BUTTON = 2
_ACK_ONLY = 6  # DEFERRED_UPDATE_MESSAGE. 받았다고만 하고 화면은 그대로 둔다
_NO_MENTIONS = {"parse": []}

_DONE = "done"
_REFUSED = "refused"  # 디스코드가 안 된다고 답했다
_UNSENT = "unsent"  # 요청이 다 나가기 전에 끊겼다
_UNKNOWN = "unknown"  # 요청은 나갔는데 결과를 모른다

Connect = Callable[[str, float], Any]  # websocket.py 의 connect 와 같은 모양


class DiscordError(Exception):
    """poll 이 글을 받지 못했다. 글에 토큰이 없다.

    retry_in 은 이 시간 뒤에 다시 이어도 되는지다. None 이면 다시 이어도 소용없다.
    """

    def __init__(self, reason: str, retry_in: Optional[float] = None) -> None:
        super().__init__(reason)
        self.retry_in = retry_in


class _Reply(NamedTuple):
    state: str
    code: int = 0
    result: Any = None
    retry_after: float = 0.0


class DiscordPort:
    """1:1 대화 하나를 맡는 MessengerPort. 한 스레드에서만 쓴다.

    chat_id 는 1:1 대화의 채널 번호다. 토큰 파일에는 토큰 한 줄이나 {"token": "..."} 를 넣는다.
    심장 신호는 poll 안에서 보낸다. 뼈대가 오래 멈춰서 디스코드가 끊으면, 다음 poll 이 이어 받는다.
    """

    supports_typing = True

    def __init__(
        self,
        combo_id: str,
        token_file: Path,
        chat_id: str,
        api_base: str = API_BASE,
        request_timeout: float = 30.0,
        connect: Optional[Connect] = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        jitter: Callable[[], float] = random.random,
    ) -> None:
        self._combo_id = combo_id
        self._token_file = token_file
        self._chat_id = str(chat_id)
        self._api_base = api_base.rstrip("/")
        self._request_timeout = request_timeout
        self._connect = connect
        self._sleep = sleep
        self._clock = clock
        self._jitter = jitter
        self._opener = urllib.request.build_opener(_NoRedirect)
        self._token = ""
        self._gateway: Optional[_Gateway] = None
        self._send_after = 0.0  # 429 를 받으면 이 시각까지 보내지 않는다
        self._seen: Deque[str] = deque(maxlen=SEEN_EVENTS)
        self._acks: Dict[str, List[Result]] = {}  # 단추 id -> 이번에 받은 누름에 답한 결과들
        self._sent_id = ""  # 마지막으로 보낸 글의 번호
        self._card_ids: Dict[str, str] = {}  # 단추 id -> 그 단추가 달린 글의 번호

    # MessengerPort

    def start(self) -> Result:
        self._token, error = _read_token(self._token_file)
        if error:
            return Result(error)
        self._gateway = _Gateway(
            token=self._token,
            connect=self._connect or _websocket_connect(),
            find_url=self._find_gateway,
            timeout=self._request_timeout,
            sleep=self._sleep,
            clock=self._clock,
            jitter=self._jitter,
        )
        try:
            # 인사가 통하면 READY 가 첫 이벤트로 온다.
            ready = self._gateway.next_event(self._clock() + START_WAIT)
        except DiscordError as exc:
            return Result(str(exc))
        return OK if ready else Result(UNREACHABLE)

    def poll(self, timeout: float) -> List[Inbound]:
        self._acks.clear()
        deadline = self._clock() + max(timeout, MIN_WAIT)
        inbounds: List[Inbound] = []
        while True:
            try:
                event = self._gateway.next_event(deadline)
            except DiscordError:
                if inbounds:
                    return inbounds
                raise
            if event is None:
                return inbounds
            try:
                inbound = self._to_inbound(*event)
            except Exception as exc:
                # 모양이 다른 이벤트 하나 때문에 뒤의 글까지 막히지 않게 한다.
                log.warning("discord_event_unreadable type=%s", type(exc).__name__)
                continue
            if inbound is not None:
                inbounds.append(inbound)
                deadline = self._clock()  # 이미 받아 둔 것만 마저 보고 바로 돌려준다

    def send(self, outbound: Outbound) -> Result:
        if outbound.kind == "text":
            return self._send_text(outbound.text)
        if outbound.kind == "typing":
            return self._deliver("typing", "POST", self._chat_path("typing"), _json_body({}), patient=False)
        if outbound.kind == "card" and outbound.card is not None:
            return self._send_card(outbound.card)
        if outbound.kind == "answered" and outbound.card is not None:
            return self._close_card(outbound.card, outbound.text)
        if outbound.kind == "file":
            return self._send_file(Path(outbound.file_path))
        return Result("보낼 수 없는 종류예요.")

    def ack_press(self, press_id: str) -> Result:
        """디스코드에는 누름을 받자마자 답했다. 여기서는 그 결과를 돌려준다.

        뼈대는 앞의 글을 도구에 넣고 나서야 이 함수를 부른다. 그때는 3초가 지났을 수 있다.
        """
        results = self._acks.get(press_id)
        return results.pop(0) if results else Result("이번에 받은 단추 누름이 아니에요.")

    # 받기

    def _find_gateway(self) -> str:
        """새로 인사할 게이트웨이 주소. 잠깐 안 되는 것이면 빈 문자열."""
        reply = self._ask("gateway", "GET", "/gateway/bot", None, retries=0)
        if reply.code == 401:
            raise DiscordError(TOKEN_REFUSED)
        if reply.code == 429:
            raise DiscordError(FLOODED, retry_in=reply.retry_after)
        if reply.state != _DONE:
            return ""
        starts = reply.result["session_start_limit"]
        if starts["remaining"] <= SPARE_STARTS:
            raise DiscordError(TOO_MANY_STARTS, retry_in=starts["reset_after"] / 1000.0)
        return reply.result["url"]

    def _to_inbound(self, name: str, data: Dict[str, Any]) -> Optional[Inbound]:
        if name == "MESSAGE_CREATE":
            convert = self._read_message
        elif name == "INTERACTION_CREATE":
            convert = self._read_press
        else:
            return None
        channel_type = data.get("channel_type", (data.get("channel") or {}).get("type", _DM_CHANNEL))
        if data.get("guild_id") or channel_type != _DM_CHANNEL:
            log.info("discord_drop_not_direct")
            return None
        if data["id"] in self._seen:
            log.info("discord_drop_repeated")
            return None
        self._seen.append(data["id"])
        return convert(data)

    def _read_message(self, message: Dict[str, Any]) -> Optional[Inbound]:
        author = message["author"]
        # 봇이 보낸 글도 이벤트로 돌아온다.
        if author.get("bot") or message.get("webhook_id") or message["type"] not in _USER_MESSAGES:
            return None
        text = message.get("content", "")
        attached = bool(message.get("attachments"))
        if text and not attached:
            return self._inbound(message, author, "text", text=text)
        # 남의 대화에는 답하지 않는다. 글은 뼈대가 허용 목록으로 버린다.
        if message["channel_id"] == self._chat_id:
            self._send_text(FILES_NOT_READY if attached else UNSUPPORTED)
        return None

    def _read_press(self, press: Dict[str, Any]) -> Optional[Inbound]:
        if press["type"] != _COMPONENT_PRESS or press["data"]["component_type"] != _BUTTON:
            return None
        button_id = press["data"]["custom_id"]
        inbound = self._inbound(press, press["user"], "press", press_id=button_id)
        if inbound.chat_id == self._chat_id:
            self._acks.setdefault(button_id, []).append(self._answer_press(press))
            # 갔는지 모르던 카드도 단추가 눌리면 어느 글인지 안다.
            self._card_ids[button_id] = press["message"]["id"]
        return inbound

    def _inbound(self, data: Dict[str, Any], sender: Dict[str, Any], kind: str, **fields: str) -> Inbound:
        return Inbound(self._combo_id, data["channel_id"], sender["id"], kind, nonce=data["id"], **fields)

    def _answer_press(self, press: Dict[str, Any]) -> Result:
        # 이 요청은 봇의 전체 요청 한도에 들지 않는다. 쉬라는 시각을 기다리지 않는다.
        path = "/interactions/%s/%s/callback" % (press["id"], urllib.parse.quote(press["token"], safe=""))
        reply = self._ask("ack", "POST", path, _json_body({"type": _ACK_ONLY}), timeout=ACK_TIMEOUT, retries=0)
        return Result(_explain(reply))

    # 보내기

    def _chat_path(self, rest: str) -> str:
        return "/channels/%s/%s" % (urllib.parse.quote(self._chat_id, safe=""), rest)

    def _send_text(self, text: str, rows: Optional[List[Dict[str, Any]]] = None) -> Result:
        parts = split_text(text, MAX_TEXT)
        if not parts:
            log.warning("discord_failed what=message reason=blank_text")
            return Result("보낼 글이 비어 있어요.")
        for number, part in enumerate(parts, 1):
            params: Dict[str, Any] = {"content": part, "allowed_mentions": _NO_MENTIONS}
            if rows and number == len(parts):
                params["components"] = rows
            result = self._deliver("message", "POST", self._chat_path("messages"), _json_body(params))
            if not result.ok:
                # 앞 조각이 갔으면 처음부터 다시 보낼 때 그 조각이 두 번 간다.
                return result if number == 1 else replace(result, unknown=True)
        return OK

    def _send_card(self, card: Card) -> Result:
        if len(card.buttons) > MAX_BUTTONS:
            log.warning("discord_failed what=card reason=too_many_buttons")
            return Result("디스코드 카드에는 단추를 25개까지만 달 수 있어요.")
        if not all(0 < len(button.id) <= MAX_BUTTON_ID for button in card.buttons):
            log.warning("discord_failed what=card reason=button_id")
            return Result("단추 id 가 비었거나 100자를 넘어요.")
        result = self._send_text(_card_text(card), _button_rows(card.buttons))
        # 단추는 마지막 조각에 달려 있다.
        self._card_ids = {button.id: self._sent_id for button in card.buttons} if result.ok else {}
        return result

    def _close_card(self, card: Card, note: str) -> Result:
        """단추를 없애고 note 를 덧붙인다. 못 고쳐도 일에는 지장이 없어서 한 번만 해 본다."""
        message_id = next((self._card_ids[button.id] for button in card.buttons if button.id in self._card_ids), None)
        if message_id is None:
            return Result("고칠 카드를 찾지 못했어요.")
        shown = split_text(_card_text(card), MAX_TEXT)[-1] + "\n\n" + note
        first, *rest = split_text(shown, MAX_TEXT)
        body = _json_body({"content": first, "components": [], "allowed_mentions": _NO_MENTIONS})
        path = self._chat_path("messages/" + urllib.parse.quote(message_id, safe=""))
        result = self._deliver("edit", "PATCH", path, body, patient=False)
        for part in rest:  # 덧붙인 글이 한도를 넘었다
            if result.ok:
                result = self._send_text(part)
        return result

    def _send_file(self, path: Path) -> Result:
        try:
            if not path.is_file():
                return Result("보낼 파일이 없어요.")
            with open(path, "rb") as handle:
                data = handle.read(MAX_UPLOAD + 1)
        except (OSError, ValueError):
            return Result("보낼 파일을 읽지 못했어요.")
        if len(data) <= MAX_UPLOAD:
            body = _file_body(path.name, data)
            result = self._deliver("file", "POST", self._chat_path("messages"), body, timeout=UPLOAD_TIMEOUT)
            if result.error != UPLOAD_TOO_BIG:
                return result
        self._send_text(UPLOAD_TOO_BIG)
        return Result(UPLOAD_TOO_BIG)

    def _deliver(
        self,
        what: str,
        method: str,
        path: str,
        body: Tuple[bytes, str],
        timeout: Optional[float] = None,
        patient: bool = True,
    ) -> Result:
        """patient 가 아니면 한 번만 해 보고 기다리지 않는다."""
        wait = self._send_after - self._clock()
        if wait > 0:
            if not patient or wait > MAX_FLOOD_WAIT:
                return Result(FLOODED)
            self._sleep(wait)
        reply = self._ask(what, method, path, body, timeout=timeout, retries=RETRIES if patient else 0)
        if reply.code == 429:
            self._send_after = self._clock() + reply.retry_after
        if reply.state == _UNKNOWN:
            return Result(MAYBE_SENT, unknown=True)
        if isinstance(reply.result, dict):
            self._sent_id = reply.result.get("id", "")
        return Result(_explain(reply))

    # 요청

    def _ask(
        self,
        what: str,
        method: str,
        path: str,
        body: Optional[Tuple[bytes, str]],
        timeout: Optional[float] = None,
        retries: int = RETRIES,
    ) -> _Reply:
        """처리되지 않은 것이 확실한 실패만 다시 한다."""
        while True:
            reply = self._ask_once(method, path, body, timeout or self._request_timeout)
            if reply.state == _DONE:
                return reply
            log.warning("discord_failed what=%s state=%s code=%d", what, reply.state, reply.code)
            wait = _retry_wait(reply)
            if wait is None or retries <= 0:
                return reply
            retries -= 1
            self._sleep(wait)

    def _ask_once(self, method: str, path: str, body: Optional[Tuple[bytes, str]], timeout: float) -> _Reply:
        """예외를 _Reply 로 바꾼다. 예외와 서버의 글은 여기서 버린다."""
        data, content_type = body or (None, "")
        headers = {"Authorization": "Bot " + self._token, "User-Agent": USER_AGENT}
        if content_type:
            headers["Content-Type"] = content_type
        try:
            request = urllib.request.Request(self._api_base + path, data=data, headers=headers, method=method)
            with self._opener.open(request, timeout=timeout) as response:
                answer = response.read()
                return _Reply(_DONE, result=json.loads(answer) if answer else None)
        except urllib.error.HTTPError as exc:
            return _refusal(exc)
        except urllib.error.URLError:
            # urllib 은 요청을 다 내보내기 전의 실패만 URLError 로 감싼다.
            return _Reply(_UNSENT)
        except Exception:
            return _Reply(_UNKNOWN)


class _Gateway:
    """게이트웨이 연결. 끊기면 스스로 다시 잇고, 세션이 남아 있으면 놓친 이벤트부터 이어 받는다."""

    def __init__(
        self,
        token: str,
        connect: Connect,
        find_url: Callable[[], str],
        timeout: float,
        sleep: Callable[[float], None],
        clock: Callable[[], float],
        jitter: Callable[[], float],
    ) -> None:
        self._token = token
        self._connect = connect
        self._find_url = find_url
        self._timeout = timeout
        self._sleep = sleep
        self._clock = clock
        self._jitter = jitter
        self._stopped = ""  # 다시 이으면 안 되는 까닭
        self._socket: Any = None
        self._opened_at = 0.0
        self._beat_every = 0.0
        self._beat_at = 0.0
        self._beat_answered = True
        self._failures = 0
        self._retry_at = clock()
        self._session_id = ""
        self._resume_url = ""
        self._last_seq: Optional[int] = None
        self._greeted = False  # 이번 연결에서 이벤트를 받았다. 인사나 이어 받기가 통했다는 뜻이다
        self._session_left_at = 0.0  # 세션이 마지막으로 이어져 있던 시각

    def next_event(self, deadline: float) -> Optional[Tuple[str, Dict[str, Any]]]:
        """이벤트의 이름과 내용. deadline 까지 없으면 None. 다시 이을 수 없으면 DiscordError."""
        while True:
            if self._stopped:
                raise DiscordError(self._stopped)
            if self._socket is None:
                now = self._clock()
                if self._retry_at > now:
                    self._sleep(max(min(self._retry_at, deadline) - now, 0.0))
                if self._retry_at > deadline:
                    return None
                self._open()
                continue
            now = self._clock()
            beat_due = now >= self._beat_at
            if beat_due and self._beat_answered:
                self._beat()
                continue
            # 다음 신호를 보낼 때까지 앞 신호의 답이 없다. 뼈대가 다른 일을 하는 동안 와 있을 수
            # 있으니 온 것부터 다 읽어 보고, 그래도 없으면 끊는다.
            wait = MIN_WAIT if beat_due else max(min(deadline, self._beat_at) - now, 0.0)
            try:
                text = self._socket.recv(wait)
                event = self._handle(json.loads(text)) if text is not None else None
            except Exception as exc:
                self._lose(type(exc).__name__, _close_code(exc))
                continue
            if event is not None:
                return event
            if text is None and beat_due:
                self._lose("no_heartbeat_answer")
            elif text is None and self._clock() >= deadline:
                return None

    def _open(self) -> None:
        """한 번 이어 본다. 안 되면 다시 해 볼 시각만 정한다."""
        resuming = bool(self._session_id)
        try:
            url = self._resume_url if resuming else self._find_url()
            if not url:
                self._lose("no_gateway_url")
                return
            socket = self._connect(url.rstrip("/") + GATEWAY_QUERY, self._timeout)
            hello = json.loads(socket.recv(self._timeout))
            self._beat_every = hello["d"]["heartbeat_interval"] / 1000.0
        except DiscordError as exc:
            if exc.retry_in is None:
                self._stopped = str(exc)
            else:
                self._retry_at = self._clock() + exc.retry_in
            log.error("discord_gateway_refused reason=%s", exc)
            raise
        except Exception as exc:
            self._lose(type(exc).__name__, _close_code(exc))
            return
        self._socket = socket
        self._opened_at = self._clock()
        self._beat_at = self._opened_at + self._beat_every * self._jitter()
        self._beat_answered = True
        self._greeted = False
        if resuming:
            self._send(_RESUME, {"token": self._token, "session_id": self._session_id, "seq": self._last_seq})
        else:
            about = {"os": os.name, "browser": "unified-bridge", "device": "unified-bridge"}
            self._send(_IDENTIFY, {"token": self._token, "intents": INTENTS, "properties": about})

    def _handle(self, payload: Dict[str, Any]) -> Optional[Tuple[str, Dict[str, Any]]]:
        kind, data = payload["op"], payload.get("d")
        if kind == _DISPATCH:
            self._last_seq = payload["s"]
            self._greeted = True
            if payload["t"] == "READY":
                self._session_id, self._resume_url = data["session_id"], data["resume_gateway_url"]
            return payload["t"], data
        if kind == _ACK:
            self._beat_answered = True
        elif kind == _HEARTBEAT:  # 디스코드가 지금 보내 달라고 했다
            self._beat()
        elif kind == _RECONNECT:
            self._lose("asked_to_reconnect")
        elif kind == _INVALID_SESSION:
            self._lose("invalid_session", session_over=data is not True)
        return None

    def _beat(self) -> None:
        self._beat_at = self._clock() + self._beat_every
        self._beat_answered = False
        self._send(_HEARTBEAT, self._last_seq)

    def _send(self, kind: int, data: Any) -> None:
        try:
            self._socket.send_text(json.dumps({"op": kind, "d": data}))
        except Exception as exc:
            self._lose(type(exc).__name__, _close_code(exc))

    def _lose(self, why: str, code: int = 0, session_over: bool = False) -> None:
        """연결을 놓고 다시 이을 시각을 정한다."""
        log.warning("discord_gateway_lost why=%s code=%d", why, code)
        now = self._clock()
        socket, self._socket = self._socket, None
        if socket is not None:
            if now - self._opened_at >= STEADY:
                self._failures = 0
            if self._greeted:
                self._session_left_at = now
            if session_over:
                socket.close()
            # 세션을 이어 받을 때는 close 를 부르지 않는다. close 는 1000 번으로 닫는데, 그러면
            # 디스코드가 세션을 없애서 그 사이의 글을 잃는다(events/gateway 「Initiating a Disconnect」).
            # 가리키는 곳이 없어지면 파이썬이 연결만 끊고, 세션은 남는다.
        if session_over or code in _NEW_SESSION_CODES or now - self._session_left_at > SESSION_KEEP:
            self._session_id = ""
            self._last_seq = None
        if code in _REFUSED_CODES:
            self._stopped = _REFUSED_CODES[code]
            log.error("discord_gateway_refused reason=%s", self._stopped)
        wait = FIRST_RECONNECT_WAIT * 2 ** min(self._failures, 10)
        self._retry_at = now + min(wait, MAX_RECONNECT_WAIT)
        self._failures += 1


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """urllib 은 다른 곳으로 옮겨 갈 때 토큰이 든 머리글도 넘긴다. 따라가지 않는다."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def _websocket_connect() -> Connect:
    # 소켓을 바꿔 끼운 곳에서는 이 파일이 없어도 된다.
    from .websocket import connect

    return connect


def _close_code(exc: Exception) -> int:
    code = getattr(exc, "code", 0)  # WebSocketClosed 에만 있다
    return code if isinstance(code, int) else 0


def _read_token(path: Path) -> Tuple[str, str]:
    """(토큰, 오류 문구). 둘 중 하나는 빈 문자열이다."""
    try:
        with open(path, encoding="utf-8-sig") as handle:
            if os.name != "nt" and os.fstat(handle.fileno()).st_mode & 0o077:
                return "", TOKEN_FILE_OPEN
            text = handle.read().strip()
        token = json.loads(text)["token"] if text.startswith("{") else text
    except (OSError, ValueError, KeyError):
        return "", TOKEN_FILE_BAD
    if not isinstance(token, str) or not _TOKEN.fullmatch(token):
        return "", TOKEN_FILE_BAD
    return token, ""


def _json_body(params: Dict[str, Any]) -> Tuple[bytes, str]:
    return json.dumps(params).encode("ascii"), "application/json"


def _file_body(name: str, data: bytes) -> Tuple[bytes, str]:
    boundary = secrets.token_hex(16)
    for char in '"\r\n':
        name = name.replace(char, urllib.parse.quote(char))
    head = (
        '--%s\r\nContent-Disposition: form-data; name="payload_json"\r\n'
        "Content-Type: application/json\r\n\r\n%s\r\n"
        '--%s\r\nContent-Disposition: form-data; name="files[0]"; filename="%s"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n"
        % (boundary, json.dumps({"allowed_mentions": _NO_MENTIONS}), boundary, name)
    )
    body = head.encode("utf-8", "replace") + data + ("\r\n--%s--\r\n" % boundary).encode("ascii")
    return body, "multipart/form-data; boundary=" + boundary


def _card_text(card: Card) -> str:
    """단추에 다 못 쓴 보기는 글에 적는다. 이미 글에 있으면 그대로 둔다."""
    cut = [button.label for button in card.buttons if _label(button) != _one_line(button.label)]
    missing = ["- " + label for label in cut if label not in card.title]
    return "\n".join([card.title + "\n"] + missing) if missing else card.title


def _button_rows(buttons: Tuple[Button, ...]) -> List[Dict[str, Any]]:
    shown = [{"type": _BUTTON, "style": 2, "label": _label(button), "custom_id": button.id} for button in buttons]
    return [{"type": 1, "components": shown[at : at + ROW_BUTTONS]} for at in range(0, len(shown), ROW_BUTTONS)]


def _label(button: Button) -> str:
    label = _one_line(button.label)
    fitted = split_text(label, MAX_LABEL)
    if len(fitted) > 1:
        return split_text(label, MAX_LABEL - 1)[0].rstrip() + "…"
    return label or "-"  # 빈 단추가 하나라도 있으면 디스코드가 카드 전체를 거절한다


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _refusal(error: urllib.error.HTTPError) -> _Reply:
    code = error.code
    retry_after = RETRY_WAIT
    try:
        with error:
            retry_after = float(error.headers.get("Retry-After") or RETRY_WAIT)
            retry_after = float(json.loads(error.read())["retry_after"])
    except Exception:
        pass  # 디스코드 앞의 서버가 막으면 JSON 이 아니다. 그때는 머리글의 값을 쓴다
    # 502 는 요청을 처리할 곳이 없었다는 뜻이고 503 도 받지 않은 것이다. 다른 5xx 는 처리하다
    # 실패한 것이라 글이 갔는지 모른다.
    unknown = code >= 500 and code not in (502, 503)
    return _Reply(_UNKNOWN if unknown else _REFUSED, code, None, retry_after)


def _retry_wait(reply: _Reply) -> Optional[float]:
    """다시 하기 전에 쉴 시간. 다시 하면 안 되거나 소용없으면 None."""
    if reply.code == 429:
        return reply.retry_after if reply.retry_after <= MAX_FLOOD_WAIT else None
    return RETRY_WAIT if reply.state == _UNSENT or reply.code in (502, 503) else None


def _explain(reply: _Reply) -> str:
    """사용자에게 보여 줄 문구. 성공이면 빈 문자열."""
    if reply.state == _DONE:
        return ""
    if reply.state == _UNSENT:
        return UNREACHABLE
    if reply.state == _UNKNOWN:
        return NO_ANSWER
    words = {401: TOKEN_REFUSED, 403: FORBIDDEN, 404: CHAT_MISSING, 413: UPLOAD_TOO_BIG, 429: FLOODED}
    return words.get(reply.code, "디스코드가 요청을 거절했어요. (%d)" % reply.code)
