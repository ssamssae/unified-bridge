"""슬랙 1:1 대화 메신저 부품. 받기는 Socket Mode, 보내기는 Web API 다. 표준 라이브러리만 쓴다.

토큰은 요청 머리에, 소켓 주소의 물음표 뒤에는 입장표가 들어 있다. 그래서 예외와 서버가 준 글은
이 파일 밖으로 내보내지 않는다. Result.error·예외·로그에는 여기 적힌 문구와 메서드 이름,
영문 소문자로 된 슬랙 오류 이름만 나간다.
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from dataclasses import replace
from pathlib import Path
from typing import Any, Callable, Deque, Dict, List, NamedTuple, Optional, Sequence, Tuple

from ..invisible import mark_invisible
from ..types import OK, Attachment, Button, Card, Inbound, Outbound, Result
from .files import (
    ELSEWHERE, NOTHING, REFUSED, TOO_BIG, FileNotReceived, Inbox, Remote, inbound_fields, is_socket_of, kind_of,
)
from ..language import tr
from .markdown import runs_of
from .splitting import split_as_sent

log = logging.getLogger("unified_bridge.slack")

API_BASE = "https://slack.com/api"
FILES_BASE = "https://files.slack.com"  # 슬랙이 갖고 있는 파일은 여기 있다. 토큰은 여기에만 보낸다
SOCKET_DOMAIN = "slack.com"  # reference/methods/apps.connections.open 의 예는 wss-….slack.com 이다
MAX_TEXT = 4000  # 글 하나. 바꿔 적은 &lt; 까지 센다
MAX_SECTION = 3000  # 단추가 달린 글. 꾸민 답도 같은 rich_text 라서 이 길이로 나눈다
MAX_ELEMENTS = 200  # 꾸민 답 하나에 넣는 토막. 넘으면 꾸미지 않는다
MAX_ACTION_ID = 255
MAX_BUTTON_LABEL = 75
BUTTONS_PER_ROW = 25
RETRIES = 3  # 처음 한 번 말고 더 해 보는 횟수
RETRY_WAIT = 2.0
MAX_FLOOD_WAIT = 60.0  # 이보다 오래 쉬라고 하면 기다리지 않고 실패로 돌려준다
RECONNECT_WAIT = 1.0  # 다시 연결하는 간격. 두 배씩 늘린다
MAX_RECONNECT_WAIT = 60.0
STEADY = 60.0  # 연결이 이만큼 버텼으면 간격을 처음부터 다시 센다
MAX_SILENCE = 600.0  # 이만큼 조용하면 말없이 끊긴 연결일 수 있어서 새로 연다
REMEMBERED_EVENTS = 1000
# 슬랙은 이 말 대신 「(앱 이름) 앱이 작업 중」을 보여 줬다(2026-12-23). 비어 있지 않기만 하면 된다.
WORKING = "작업 중"
MAX_UPLOAD = 50 * 1024 * 1024  # 슬랙의 한도는 이보다 크다. 텔레그램과 같게 둔다
# 끄지 않으면 슬랙 서버가 글 속의 주소를 연다. AI 가 비밀을 주소에 적었으면 아무도 누르지 않아도 새 나간다. 둘 다
# 끄면 열지 않는다(messaging/unfurling-links-in-messages). 고치는 chat.update 에는 이 칸이 없고, 열지도 않는다.
# 셋 다 2026-12-24 에 우리 서버의 기록으로 확인했다.
NO_PREVIEW = {"unfurl_links": False, "unfurl_media": False}
STATUS_REFRESH = 60.0  # 슬랙은 2분이 지나면 표시를 스스로 지운다. 그 전에 다시 켠다

TOKEN_FILE_OPEN = "토큰 파일을 다른 사용자도 볼 수 있어요. 권한을 0600 으로 바꿔 주세요."
TOKEN_FILE_BAD = "토큰 파일을 읽을 수 없거나 토큰 모양이 아니에요. 봇 토큰은 xoxb-, 앱 토큰은 xapp- 로 시작해요."
BOT_TOKEN_REFUSED = "슬랙이 봇 토큰(xoxb-)을 받아 주지 않았어요. 토큰을 다시 확인해 주세요."
APP_TOKEN_REFUSED = "슬랙이 앱 토큰(xapp-)을 받아 주지 않았어요. 토큰을 다시 확인해 주세요."
SCOPE_MISSING = (
    "슬랙 앱의 권한이 모자라요. 봇에는 chat:write, im:history, files:read, files:write, "
    "앱 토큰에는 connections:write 가 있어야 해요."
)
HOW_TO_ALLOW_FILES = (
    "api.slack.com/apps → 내 앱 → OAuth & Permissions → Bot Token Scopes(봇 토큰 범위)에 files:read 와 files:write 를 "
    "넣고, 같은 화면의 Reinstall to 를 눌러 주세요. 토큰은 그대로라서 setup 을 다시 하지 않아도 돼요."
)
FILES_NOT_ALLOWED = (
    "이 슬랙 앱에는 파일을 읽는 권한(files:read)이 없어서 받지 못했어요. 이 메시지는 전달하지 않았어요.\n"
    "컴퓨터에서 %s 그다음 파일을 다시 보내 주세요."
)  # %s 는 HOW_TO_ALLOW_FILES
FORBIDDEN = "봇이 이 대화에 글을 보낼 수 없어요. 슬랙에서 봇과의 1:1 대화가 열려 있는지 봐 주세요."
FLOODED = "슬랙이 잠시 쉬라고 했어요. 조금 뒤에 다시 해 주세요."
UNREACHABLE = "슬랙에 연결하지 못했어요."
SOCKET_ELSEWHERE = "슬랙이 알려 준 연결 주소가 slack.com 이 아니라서 연결하지 않았어요."
NO_ANSWER = "슬랙이 제대로 답하지 않았어요."
MAYBE_SENT = "슬랙이 제대로 답하지 않아서 보냈는지 알 수 없어요. 두 번 가지 않게 다시 보내지 않았어요."
DOWNLOAD_TOO_BIG = "20MB 가 넘는 파일은 받을 수 없어요. 같이 보낸 것도 전달하지 않았어요. 줄이거나 나눠서 보내 주세요."
FILE_ELSEWHERE = "슬랙에 직접 올린 파일만 받을 수 있어요. 이 메시지는 전달하지 않았어요. 파일을 내려받아서 올려 주세요."
UPLOAD_NOT_ALLOWED = (
    "이 슬랙 앱에는 파일을 올리는 권한(files:write)이 없어서 보내지 못했어요.\n"
    "컴퓨터에서 %s 그다음 파일을 다시 보내 달라고 말해 주세요."
)
UPLOAD_TOO_BIG = "파일이 50MB 를 넘어서 슬랙으로 보내지 않았어요. 컴퓨터에서 확인해 주세요."

_BOT_TOKEN = re.compile(r"xoxb-[A-Za-z0-9-]+")
_APP_TOKEN = re.compile(r"xapp-[A-Za-z0-9-]+")
_CODE = re.compile(r"[a-z_]{1,50}")  # 슬랙 오류 이름. 토큰은 숫자와 줄표가 있어서 맞지 않는다
_MARKUP = re.compile(r"<([^<>|]*)(?:\|([^<>]*))?>")
_SCHEME = re.compile(r"(?:https?://|mailto:|tel:)")
_CODE_LANGUAGE = re.compile(r"^( {0,3}`{3,})[^\s`][^`\n]*$", re.MULTILINE)  # 코드 묶음을 여는 줄의 ```python

_FLOOD = "ratelimited"
_TOKEN_ERRORS = (
    "invalid_auth", "not_authed", "account_inactive", "token_revoked", "token_expired", "not_allowed_token_type",
)
_CHAT_ERRORS = ("channel_not_found", "not_in_channel", "is_archived", "messages_tab_disabled", "restricted_action")
# 슬랙은 이 오류가 나도 일부가 처리됐을 수 있다고 한다.
_MAYBE_DONE = ("internal_error", "fatal_error", "service_unavailable")
# 꾸민 블록을 슬랙이 받지 않는다는 답. 글은 가지 않았다. invalid_blocks_format 도 첫 이름으로 시작한다.
# 3000자와 토막 200개는 어림값이라서, 그 안이어도 블록이 너무 길다고 할 수 있다.
_BLOCKS_REFUSED = ("invalid_blocks", "msg_blocks_too_long")

_DONE = "done"
_REFUSED = "refused"  # 슬랙이 안 된다고 답했다
_UNSENT = "unsent"  # 요청이 다 나가기 전에 끊겼다
_UNKNOWN = "unknown"  # 요청은 나갔는데 결과를 모른다


class SlackError(Exception):
    """poll 이 다시 연결하지 못했다. 글에 토큰이 없다."""


class _Reply(NamedTuple):
    state: str
    code: str = ""  # 슬랙 오류 이름이나 HTTP 응답 번호
    result: Any = None
    retry_after: float = 0.0  # 쉬라고 했을 때만 0 보다 크다


def _connect(url: str, timeout: float) -> Any:
    from .websocket import connect

    return connect(url, timeout)


class SlackPort:
    """1:1 대화 하나를 맡는 MessengerPort. 한 스레드에서만 쓴다.

    state_dir 는 Bridge 에 준 것과 같은 폴더다. 토큰 파일에는
    {"bot_token": "xoxb-...", "app_token": "xapp-..."} 를 넣는다. chat_id 는 D 로 시작하는 1:1
    대화의 번호다. connect 는 websocket.connect 와 같은 약속을 지켜야 한다.
    """

    supports_typing = True
    max_upload = MAX_UPLOAD

    def __init__(
        self,
        combo_id: str,
        state_dir: Path,
        token_file: Path,
        chat_id: str,
        api_base: str = API_BASE,
        files_base: str = FILES_BASE,
        connect: Callable[[str, float], Any] = _connect,
        request_timeout: float = 30.0,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._combo_id = combo_id
        self._token_file = token_file
        self._chat_id = chat_id
        self._api_base = api_base.rstrip("/")
        self._connect = connect
        self._request_timeout = request_timeout
        self._sleep = sleep
        self._clock = clock
        self._inbox = Inbox(state_dir, combo_id, "slack", files_base, request_timeout, sleep)
        self._bot_token = ""
        self._app_token = ""
        self._bot_user = ""
        self._socket: Any = None
        self._opened_at = 0.0
        self._heard_at = 0.0
        self._open_after = 0.0  # 이 시각까지 다시 연결하지 않는다
        self._open_wait = 0.0  # 다음에 또 끊기면 쉴 시간
        self._send_after = 0.0  # 429 를 받으면 이 시각까지 보내지 않는다
        self._events: Deque[str] = deque(maxlen=REMEMBERED_EVENTS)  # 이미 받은 이벤트 번호
        self._sent_ts: Optional[str] = None  # 마지막으로 보낸 글의 번호
        self._card_ts: Dict[str, str] = {}  # 단추 id -> 그 단추가 달린 글의 번호
        self._asked_ts = ""  # 마지막으로 받은 글의 번호
        self._working_ts = ""  # 「작업 중」을 켜 둔 글의 번호
        self._status_after = 0.0  # 이 시각까지 「작업 중」을 다시 켜지 않는다

    # MessengerPort

    def start(self) -> Result:
        self._bot_token, self._app_token, error = _read_tokens(self._token_file)
        if error:
            return Result(error)
        reply = self._ask("auth.test", {}, self._bot_token)
        if reply.state != _DONE:
            return Result(_explain(reply))
        self._bot_user = str(reply.result.get("user_id", ""))
        return Result(self._open(RETRIES))

    def poll(self, timeout: float) -> List[Inbound]:
        """글이나 단추 누름 하나를 받으면 바로 돌아온다. 남은 것은 소켓에 있고 다음 poll 이 받는다."""
        deadline = self._clock() + timeout
        if self._socket is not None and self._clock() - self._heard_at >= MAX_SILENCE:
            self._hang_up("silent")
        if self._socket is None:
            wait = self._open_after - self._clock()
            if wait > 0:
                self._sleep(min(wait, max(timeout, 0.0)))
                return []
            error = self._open(retries=0)
            if error:
                raise SlackError(error)
        while self._socket is not None:
            raw = self._receive(max(deadline - self._clock(), 0.0))
            if raw is None:
                break
            inbound = self._open_envelope(raw)
            if inbound is not None:
                return [inbound]
            if self._clock() > deadline:
                break
        return []

    def send(self, outbound: Outbound) -> Result:
        if outbound.kind == "typing":
            return self._show_working()
        if outbound.kind == "answered" and outbound.card is not None:
            return self._close_card(outbound.card, outbound.text)
        result = self._send_new(outbound)
        self._hide_working()
        return result

    def _send_new(self, outbound: Outbound) -> Result:
        if outbound.kind == "text":
            return self._send_text(outbound.text, styled=outbound.answer)
        if outbound.kind == "card" and outbound.card is not None:
            return self._send_card(outbound.card)
        if outbound.kind == "file":
            return self._send_file(Path(outbound.file_path))
        return Result(tr("보낼 수 없는 종류예요."))

    def ack_press(self, press_id: str) -> Result:
        """슬랙은 봉투를 받았다는 답을 누름의 답으로 친다. 그 답은 poll 이 이미 했다."""
        return OK

    # 연결

    def _open(self, retries: int) -> str:
        """소켓을 연다. 못 열면 오류 문구를 돌려주고 다음에 열 때를 늦춘다."""
        reply = self._ask("apps.connections.open", {}, self._app_token, retries=retries)
        error = _explain(reply, tr(APP_TOKEN_REFUSED))
        if not error and not is_socket_of(reply.result.get("url"), SOCKET_DOMAIN):
            log.warning("slack_failed what=connect reason=elsewhere")
            error = tr(SOCKET_ELSEWHERE)
        if not error:
            try:
                self._socket = self._connect(reply.result["url"], self._request_timeout)
            except Exception as exc:
                log.warning("slack_failed what=connect type=%s", type(exc).__name__)
                error = tr(UNREACHABLE)
        if error:
            self._delay_open(reply.retry_after)
        else:
            self._opened_at = self._heard_at = self._clock()
        return error

    def _hang_up(self, reason: str) -> None:
        log.info("slack_disconnected reason=%s", reason)
        socket, self._socket = self._socket, None
        try:
            socket.close()
        except Exception:
            pass  # 이미 끊긴 소켓이다
        if self._clock() - self._opened_at >= STEADY:
            self._open_wait = 0.0
        self._delay_open()

    def _delay_open(self, at_least: float = 0.0) -> None:
        self._open_after = self._clock() + max(self._open_wait, at_least)
        self._open_wait = min(max(self._open_wait * 2, RECONNECT_WAIT), MAX_RECONNECT_WAIT)

    def _receive(self, timeout: float) -> Optional[str]:
        try:
            raw = self._socket.recv(timeout)
        except Exception as exc:
            self._hang_up(type(exc).__name__)
            return None
        if raw is not None:
            self._heard_at = self._clock()
        return raw

    # 받기

    def _open_envelope(self, raw: str) -> Optional[Inbound]:
        try:
            envelope = json.loads(raw)
            if "envelope_id" in envelope:
                self._ack(envelope["envelope_id"])
            kind = envelope["type"]
            if kind == "disconnect":  # 곧 닫을 테니 새로 열라는 신호다
                self._hang_up(_code(envelope.get("reason")) or "asked")
            elif kind == "hello" and envelope.get("num_connections", 1) > 1:
                # 슬랙은 연결 가운데 하나에만 글을 준다. 방금 끊은 연결이 아직 세어졌을 수도 있다.
                log.warning("slack_other_connections")
            elif kind == "events_api":
                return self._to_text(envelope["payload"])
            elif kind == "interactive":
                return self._to_press(envelope["payload"])
        except Exception as exc:
            # 모양이 다른 글 하나 때문에 뒤의 글까지 막히지 않게 한다.
            log.warning("slack_envelope_unreadable type=%s", type(exc).__name__)
        return None

    def _ack(self, envelope_id: str) -> None:
        """3초 안에 답하지 않으면 슬랙이 같은 이벤트를 다시 준다."""
        try:
            self._socket.send_text(json.dumps({"envelope_id": envelope_id}))
        except Exception as exc:
            # 글은 이미 받았으니 넘긴다. 다시 와도 이벤트 번호로 거른다.
            self._hang_up(type(exc).__name__)

    def _to_text(self, payload: Dict[str, Any]) -> Optional[Inbound]:
        event = payload["event"]
        if event["type"] != "message" or event.get("channel_type") != "im":
            log.info("slack_drop_not_private")
            return None
        # 봇이 쓴 글을 되받으면 스스로에게 답하게 된다.
        if event.get("bot_id") or event.get("user") in (None, self._bot_user):
            return None
        if event.get("subtype") not in (None, "file_share"):  # 고친 글, 지운 글, 스레드 방송
            return None
        event_id = payload["event_id"]
        if not self._first_time(event_id):
            return None
        # 남의 대화는 뼈대가 허용 목록으로 버린다. 그 전에 파일을 받거나 답하지 않는다.
        mine = event["channel"] == self._chat_id
        if mine:
            self._asked_ts = event.get("thread_ts") or event.get("ts") or ""
        fields: Dict[str, Any] = {"kind": "text"}
        if event.get("files") or event.get("subtype"):
            files = self._receive_files(event_id, event.get("files") or [{}]) if mine else NOTHING
            if not files:
                return None
            fields = inbound_fields(files)
        text = _typed(event.get("text") or "")
        return Inbound(self._combo_id, event["channel"], event["user"], text=text, nonce=event_id, **fields)

    def _receive_files(self, event_id: str, files: List[Dict[str, Any]]) -> Sequence[Attachment]:
        """저장한 파일. 까닭을 사용자에게 알렸으면 비어 있다."""
        try:
            return self._inbox.receive(
                event_id, [_remote(item) for item in files], {"Authorization": "Bearer " + self._bot_token})
        except FileNotReceived as exc:
            told = {TOO_BIG: tr(DOWNLOAD_TOO_BIG), REFUSED: tr(FILES_NOT_ALLOWED) % tr(HOW_TO_ALLOW_FILES),
                    ELSEWHERE: tr(FILE_ELSEWHERE)}.get(exc.why)
        if told is None:
            return NOTHING
        self._send_text(told)
        return ()

    def _to_press(self, payload: Dict[str, Any]) -> Optional[Inbound]:
        if payload["type"] != "block_actions":
            return None
        action, place = payload["actions"][0], payload["container"]
        chat_id, press_id = place["channel_id"], action["action_id"]
        if not chat_id.startswith("D"):
            log.info("slack_drop_not_private")
            return None
        if chat_id == self._chat_id:
            # 갔는지 모르던 카드도 단추가 눌리면 어느 글인지 안다.
            self._card_ts[press_id] = place["message_ts"]
        # 누름에는 이벤트 번호가 없다. 누른 시각과 단추 id 가 그 일을 한다.
        nonce = "%s:%s" % (action["action_ts"], press_id)
        if not self._first_time(nonce):
            return None
        return Inbound(self._combo_id, chat_id, payload["user"]["id"], "press", press_id=press_id, nonce=nonce)

    def _first_time(self, nonce: str) -> bool:
        """재시작 뒤에 다시 온 것은 뼈대가 거른다."""
        if nonce in self._events:
            log.info("slack_drop_duplicate")
            return False
        self._events.append(nonce)
        return True

    # 보내기

    def _show_working(self) -> Result:
        """받은 글 밑에 「작업 중」을 켠다. 새 글이 아니라서 알림이 울리지 않는다.

        못 켜도 일에는 지장이 없다. 그때도 1분 뒤에나 다시 해 본다. 뼈대는 몇 초마다 부른다.
        """
        ts = self._working_ts or self._asked_ts
        if not ts or (self._working_ts and self._clock() < self._status_after):
            return OK
        reply = self._set_status(ts, tr(WORKING))
        self._working_ts = ts
        self._status_after = self._clock() + max(STATUS_REFRESH, reply.retry_after)
        return Result(_explain(reply))

    def _hide_working(self) -> None:
        """슬랙은 1:1 대화에 답을 보내도 표시를 지우지 않는다. 지우지 못하면 2분 뒤에 스스로 사라진다."""
        ts, self._working_ts = self._working_ts, ""
        if ts:
            self._set_status(ts, "")

    def _set_status(self, ts: str, status: str) -> _Reply:
        params = {"channel_id": self._chat_id, "thread_ts": ts, "status": status}
        return self._ask("assistant.threads.setStatus", params, self._bot_token, retries=0)

    def _send_text(self, text: str, styled: bool = False) -> Result:
        """styled 는 AI 의 답이다. 꾸밀 것이 있을 때만 다른 길로 간다."""
        if styled and any(run.styled for run in runs_of(text)):
            return self._send_pieces(_pieces(text, MAX_SECTION), styled=True)
        return self._send_pieces(_pieces(text, MAX_TEXT))

    def _send_pieces(self, pieces: List[str], card: Optional[Card] = None, styled: bool = False) -> Result:
        """카드의 단추는 마지막 조각에 단다. styled 면 조각마다 꾸밈을 따로 읽는다."""
        if not pieces:
            log.warning("slack_failed what=chat.postMessage reason=blank_text")
            return Result(tr("보낼 글이 비어 있어요."))
        for number, piece in enumerate(pieces, 1):
            params: Dict[str, Any] = {"channel": self._chat_id, "text": _escape(piece), **NO_PREVIEW}
            plain = None
            shown = _shown(piece) if styled else None
            if card:
                params["mrkdwn"] = False  # 알림에 나오는 글이다
                params["blocks"] = [_written(piece)] + (_button_rows(card.buttons) if number == len(pieces) else [])
            elif shown is not None:
                plain = dict(params)
                # text 는 알림에 나온다. 별표를 벗긴 글을 넣고, 거기서도 사람을 부르지 않게 바꿔 적는다.
                params.update(text=_escape(shown[0]), mrkdwn=False, blocks=[shown[1]])
            result = self._deliver("chat.postMessage", params, plain=plain)
            if not result.ok:
                # 앞 조각이 갔으면 처음부터 다시 보낼 때 그 조각이 두 번 간다.
                return result if number == 1 else replace(result, unknown=True)
        return OK

    def _send_card(self, card: Card) -> Result:
        if not all(0 < len(button.id) <= MAX_ACTION_ID for button in card.buttons):
            log.warning("slack_failed what=card reason=button_id")
            return Result(tr("단추 id 가 비었거나 255자를 넘어요."))
        result = self._send_pieces(_card_pieces(_card_text(card)), card)
        sent = self._sent_ts if result.ok else None
        self._card_ts = {button.id: sent for button in card.buttons} if sent else {}
        return result

    def _close_card(self, card: Card, note: str) -> Result:
        """단추를 없애고 note 를 덧붙인다. 못 고쳐도 일에는 지장이 없어서 한 번만 해 본다."""
        ts = next((self._card_ts[button.id] for button in card.buttons if button.id in self._card_ts), None)
        if ts is None:
            return Result(tr("고칠 카드를 찾지 못했어요."))
        shown = _card_pieces(_card_text(card))[-1] + "\n\n" + mark_invisible(note)
        first, *rest = _card_pieces(shown)
        # blocks 를 빼면 있던 단추가 남을 수 있다. 단추 없는 blocks 로 통째로 바꾼다.
        params = {"channel": self._chat_id, "ts": ts, "text": _escape(first), "blocks": [_written(first)]}
        result = self._deliver("chat.update", params, patient=False)
        if rest and result.ok:  # 덧붙인 글이 한도를 넘었다
            result = self._send_pieces(rest, Card(""))
        return result

    def _send_file(self, path: Path) -> Result:
        """자리를 받고, 올리고, 대화에 붙인다. 붙이기 전에는 아무에게도 보이지 않아서 다시 해도 된다."""
        try:
            if not path.is_file():
                return Result(tr("보낼 파일이 없어요."))
            with open(path, "rb") as handle:
                data = handle.read(MAX_UPLOAD + 1)
        except (OSError, ValueError):
            return Result(tr("보낼 파일을 읽지 못했어요."))
        if len(data) > MAX_UPLOAD:
            return Result(tr(UPLOAD_TOO_BIG), notice=tr(UPLOAD_TOO_BIG))
        place = self._ask(
            "files.getUploadURLExternal", {"filename": path.name, "length": len(data)}, self._bot_token, form=True)
        if place.code == "missing_scope":
            words = tr(UPLOAD_NOT_ALLOWED) % tr(HOW_TO_ALLOW_FILES)
            return Result(words, notice=words)
        if place.state != _DONE:
            return Result(_explain(place))
        try:
            self._inbox.upload(place.result.get("upload_url") or "", data)
        except FileNotReceived as exc:
            return Result(tr("슬랙에 파일을 올리지 못했어요. (%s)") % exc.why)
        shared = {"files": [{"id": place.result.get("file_id"), "title": path.name}], "channel_id": self._chat_id}
        return self._deliver("files.completeUploadExternal", shared)

    def _deliver(
        self, method: str, params: Dict[str, Any], patient: bool = True, plain: Optional[Dict[str, Any]] = None
    ) -> Result:
        """patient 가 아니면 한 번만 해 보고 기다리지 않는다. plain 은 꾸밈을 뺀 같은 글이다."""
        wait = self._send_after - self._clock()
        if wait > 0:
            if not patient or wait > MAX_FLOOD_WAIT:
                return Result(tr(FLOODED))
            self._sleep(wait)
        retries = RETRIES if patient else 0
        reply = self._ask(method, params, self._bot_token, repeatable=False, retries=retries)
        if plain is not None and reply.state == _REFUSED and reply.code.startswith(_BLOCKS_REFUSED):
            # 슬랙이 꾸밈을 받지 않았다. 글은 가지 않았으니 꾸밈 없이 한 번만 다시 보낸다.
            log.warning("slack_blocks_refused what=%s", method)
            reply = self._ask(method, plain, self._bot_token, repeatable=False, retries=retries)
        if reply.retry_after:
            self._send_after = self._clock() + reply.retry_after
        if reply.state == _UNKNOWN:
            return Result(tr(MAYBE_SENT), unknown=True)
        if reply.state == _DONE:
            self._sent_ts = reply.result.get("ts")
        return Result(_explain(reply))

    # 요청

    def _ask(
        self,
        method: str,
        params: Dict[str, Any],
        token: str,
        repeatable: bool = True,
        retries: int = RETRIES,
        form: bool = False,
    ) -> _Reply:
        """repeatable 은 두 번 해도 되는 요청이다. 아니면 결과를 모를 때 다시 하지 않는다.

        form 은 JSON 을 읽지 않는 메서드다.
        """
        while True:
            reply = self._ask_once(method, params, token, form)
            if reply.state == _DONE:
                return reply
            log.warning("slack_failed what=%s state=%s code=%s", method, reply.state, reply.code)
            wait = _retry_wait(reply, repeatable)
            if wait is None or retries <= 0:
                return reply
            retries -= 1
            self._sleep(wait)

    def _ask_once(self, method: str, params: Dict[str, Any], token: str, form: bool) -> _Reply:
        """예외를 _Reply 로 바꾼다."""
        body = urllib.parse.urlencode(params) if form else json.dumps(params)
        content_type = "application/x-www-form-urlencoded" if form else "application/json; charset=utf-8"
        try:
            request = urllib.request.Request(
                "%s/%s" % (self._api_base, method), data=body.encode("ascii"), headers={"Content-Type": content_type}
            )
            # 다른 주소로 돌려보내져도 토큰은 따라가지 않는다.
            request.add_unredirected_header("Authorization", "Bearer " + token)
            try:
                response = urllib.request.urlopen(request, timeout=self._request_timeout)
            except urllib.error.HTTPError as exc:
                response = exc  # 실패 응답도 읽는 법은 같다
            with response:
                return _judge(response.code, response.headers.get("Retry-After"), response.read())
        except urllib.error.URLError:
            # urllib 은 요청을 다 내보내기 전의 실패만 URLError 로 감싼다.
            return _Reply(_UNSENT)
        except Exception:
            return _Reply(_UNKNOWN)


def _remote(shared: Dict[str, Any]) -> Remote:
    name = shared.get("name") or ""
    kind = kind_of(shared.get("mimetype") or "", name)
    if shared.get("media_display_type") == "audio":  # 슬랙에서 녹음한 것은 형식이 영상으로 적히기도 한다
        kind = "voice"
    url = shared.get("url_private_download") or shared.get("url_private") or ""
    return Remote(kind, name, shared.get("size") or 0, url)


def _read_tokens(path: Path) -> Tuple[str, str, str]:
    """(봇 토큰, 앱 토큰, 오류 문구). 오류가 있으면 토큰은 빈 문자열이다."""
    try:
        with open(path, encoding="utf-8-sig") as handle:
            if os.name != "nt" and os.fstat(handle.fileno()).st_mode & 0o077:
                return "", "", tr(TOKEN_FILE_OPEN)
            tokens = json.load(handle)
        bot, app = tokens["bot_token"], tokens["app_token"]
        if _BOT_TOKEN.fullmatch(bot) and _APP_TOKEN.fullmatch(app):
            return bot, app, ""
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return "", "", tr(TOKEN_FILE_BAD)


def _judge(status: int, retry_after: Optional[str], raw: bytes) -> _Reply:
    try:
        body = json.loads(raw)
    except ValueError:
        body = None
    if not isinstance(body, dict):
        body = {}
    if status == 200 and body.get("ok") is True:
        return _Reply(_DONE, result=body)
    code = _code(body.get("error"))
    if status == 429 or code == _FLOOD:
        return _Reply(_REFUSED, _FLOOD, retry_after=_seconds(retry_after))
    if status >= 500 or code in _MAYBE_DONE or (status == 200 and "error" not in body):
        return _Reply(_UNKNOWN, code or str(status))
    return _Reply(_REFUSED, code or str(status))


def _code(value: Any) -> str:
    """서버가 준 이름. 우리가 아는 모양이 아니면 버린다."""
    return value if isinstance(value, str) and _CODE.fullmatch(value) else ""


def _seconds(value: Optional[str]) -> float:
    try:
        return float(max(int(value or ""), 1))
    except ValueError:
        return RETRY_WAIT


def _retry_wait(reply: _Reply, repeatable: bool) -> Optional[float]:
    """다시 하기 전에 쉴 시간. 다시 하면 안 되거나 소용없으면 None."""
    if reply.retry_after:
        return reply.retry_after if reply.retry_after <= MAX_FLOOD_WAIT else None
    if reply.state == _UNSENT or (reply.state == _UNKNOWN and repeatable):
        return RETRY_WAIT
    return None


def _explain(reply: _Reply, token_refused: str = BOT_TOKEN_REFUSED) -> str:
    """사용자에게 보여 줄 문구. 성공이면 빈 문자열."""
    if reply.state == _DONE:
        return ""
    if reply.state == _UNSENT:
        return tr(UNREACHABLE)
    if reply.state == _UNKNOWN:
        return tr(NO_ANSWER)
    if reply.code in _TOKEN_ERRORS:
        return token_refused
    if reply.code in _CHAT_ERRORS:
        return tr(FORBIDDEN)
    words = {_FLOOD: tr(FLOODED), "missing_scope": tr(SCOPE_MISSING)}
    return words.get(reply.code, tr("슬랙이 요청을 거절했어요. (%s)") % reply.code)


# 글


def _typed(text: str) -> str:
    """슬랙이 바꿔 적은 링크와 &lt; 를 사람이 친 글로 되돌린다."""
    text = _MARKUP.sub(_unwrap, text)
    return text.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")


def _unwrap(match: "re.Match[str]") -> str:
    target, label = match.group(1), match.group(2) or ""
    if target[:1] in ("@", "#"):  # 사람, 채널
        return target[0] + (label or target[1:])
    if target[:1] == "!":  # @here 같은 부름
        return label or "@" + target[1:]
    bare = _SCHEME.sub("", target, count=1)
    if not label or label in (target, bare) or label + "/" == bare:
        return label or target
    return "%s (%s)" % (label, target)


def _escape(text: str) -> str:
    """AI 가 쓴 <!channel> 같은 글이 사람을 부르지 않게 한다."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _pieces(text: str, limit: int) -> List[str]:
    """바꿔 적은 뒤에도 limit 을 넘지 않게 나눈다. 조각은 바꿔 적기 전의 글이다."""
    text = _CODE_LANGUAGE.sub(r"\1", text)  # 슬랙은 언어 이름을 몰라서 코드의 첫 줄로 보여 준다
    return split_as_sent(text, limit, _escape)


def _card_pieces(text: str) -> List[str]:
    """카드의 글에서는 아무것도 바꾸지 않는다."""
    return split_as_sent(text, MAX_SECTION, _escape, fences=False)


def _card_text(card: Card) -> str:
    """단추에 다 안 들어가는 보기는 글에 모두 적는다."""
    long = ["• " + button.label for button in card.buttons if len(button.label) > MAX_BUTTON_LABEL]
    return mark_invisible("\n\n".join([card.title] + (["\n".join(long)] if long else [])))


def _shown(piece: str) -> Optional[Tuple[str, Dict[str, Any]]]:
    """(별표와 괄호를 벗긴 글, rich_text 블록). 꾸밀 것이 없거나 토막이 너무 많으면 None 이다.

    글 토막(text)과 링크(link)만 만든다. 사람이나 채널을 부르는 토막(user, broadcast)은 만들지 않아서
    AI 가 쓴 <!channel> 과 <@U…> 는 글자로만 보인다.
    """
    runs = runs_of(piece.strip())
    if not any(run.styled for run in runs):
        return None
    elements: List[Dict[str, Any]] = []
    section: List[Dict[str, Any]] = []
    count = 0

    def close() -> None:
        """코드 묶음은 스스로 줄을 바꾼다. 그 앞의 줄바꿈 하나는 뺀다."""
        last = section[-1] if section else {}
        if last.get("type") == "text" and "style" not in last and last["text"].endswith("\n"):
            last["text"] = last["text"][:-1]
            if not last["text"]:
                section.pop()
        if section:
            elements.append({"type": "rich_text_section", "elements": list(section)})
            section.clear()

    after_block = False
    for run in runs:
        text = run.text[1:] if after_block and not run.styled and run.text.startswith("\n") else run.text
        after_block = run.block
        count += 1
        if run.block:
            close()
            elements.append({"type": "rich_text_preformatted", "elements": [{"type": "text", "text": text}]})
        elif text:
            element: Dict[str, Any] = {"type": "text", "text": text}
            if run.url:
                element = {"type": "link", "url": run.url, "text": text}
            style = {name: True for name in ("bold", "code") if getattr(run, name)}
            if style:
                element["style"] = style
            section.append(element)
    close()
    if count > MAX_ELEMENTS:
        return None
    return "".join(run.text for run in runs), {"type": "rich_text", "elements": elements}


def _written(text: str) -> Dict[str, Any]:
    """글자 그대로 보인다.

    section 의 mrkdwn 은 별표 둘 사이를 굵게 하고 별표를 없애서, 다른 명령으로 보인다. section 의 plain_text 는
    줄바꿈과 겹친 빈칸을 없애고 &amp; 를 & 로 바꾼다. 둘 다 진짜 화면에서 확인했다.
    """
    return {"type": "rich_text", "elements": [{"type": "rich_text_section", "elements": [{"type": "text", "text": text}]}]}


def _button_rows(buttons: Sequence[Button]) -> List[Dict[str, Any]]:
    elements = [
        {"type": "button", "action_id": button.id, "text": _label(button)}
        for button in buttons
    ]
    rows = range(0, len(elements), BUTTONS_PER_ROW)
    return [{"type": "actions", "elements": elements[start : start + BUTTONS_PER_ROW]} for start in rows]


def _label(button: Button) -> Dict[str, Any]:
    """emoji 를 켜 두면 :x: 가 그림이 된다."""
    return {"type": "plain_text", "text": _short(mark_invisible(button.label)), "emoji": False}


def _short(label: str) -> str:
    return label if len(label) <= MAX_BUTTON_LABEL else label[: MAX_BUTTON_LABEL - 1] + "…"
