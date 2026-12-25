"""텔레그램 봇 API 메신저 부품. 표준 라이브러리 urllib 만 쓴다.

요청 주소에 토큰이 들어 있다. 그래서 urllib 예외와 서버가 준 글은 이 파일 밖으로 내보내지
않는다. Result.error·예외·로그에는 여기 적힌 문구와 메서드 이름, 응답 번호만 나간다.
"""

from __future__ import annotations

import json
import logging
import math
import os
import re
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import replace
from pathlib import Path
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Tuple

from ..state import ensure_private_dir
from ..invisible import mark_invisible
from ..types import OK, Card, Inbound, Outbound, Result
from .files import MAX_DOWNLOAD, TooBig, private_file, safe_suffix, save
from ..language import tr
from .markdown import runs_of
from .splitting import split_text, units

log = logging.getLogger("unified_bridge.telegram")

API_BASE = "https://api.telegram.org"
MAX_TEXT = 4096  # UTF-16 칸
MAX_CALLBACK = 64  # 바이트
MAX_UPLOAD = 50 * 1024 * 1024
UPLOAD_TIMEOUT = 120.0
RETRIES = 3  # 처음 한 번 말고 더 해 보는 횟수
RETRY_WAIT = 2.0
COMMANDS = [{"command": "stop", "description": "하던 일 멈추기"}]
COMMANDS_TIMEOUT = 10.0
# 끄지 않으면 텔레그램 서버가 글의 첫 주소를 연다. AI 가 비밀을 주소에 적었으면 아무도 누르지 않아도 새 나간다.
NO_PREVIEW = {"is_disabled": True}
MAX_FLOOD_WAIT = 60.0  # 이보다 오래 쉬라고 하면 기다리지 않고 실패로 돌려준다
MAX_ENTITIES = 100  # 글 하나의 꾸밈. 넘는 것은 텔레그램이 버려서 링크의 주소가 사라진다

TOKEN_FILE_OPEN = "토큰 파일을 다른 사용자도 볼 수 있어요. 권한을 0600 으로 바꿔 주세요."
TOKEN_FILE_BAD = "토큰 파일을 읽을 수 없거나 토큰 모양이 아니에요."
TOKEN_REFUSED = "텔레그램이 봇 토큰을 받아 주지 않았어요. 토큰을 다시 확인해 주세요."
STATE_DIR_BAD = "상태 폴더를 만들 수 없어요."
WEBHOOK_ON = "이 봇에 웹훅이 걸려 있어서 글을 받을 수 없어요. 웹훅을 쓰는 곳에서 먼저 꺼 주세요."
OTHER_POLLER = "다른 프로그램이 같은 봇으로 글을 받고 있어요. 그 프로그램을 끄거나 봇을 따로 만들어 주세요."
FORBIDDEN = "봇이 이 대화에 글을 보낼 수 없어요. 텔레그램에서 봇을 시작했는지, 차단하지 않았는지 봐 주세요."
FLOODED = "텔레그램이 잠시 쉬라고 했어요. 조금 뒤에 다시 해 주세요."
UNREACHABLE = "텔레그램에 연결하지 못했어요."
NO_ANSWER = "텔레그램이 제대로 답하지 않았어요."
MAYBE_SENT = "텔레그램이 답하지 않아서 보냈는지 알 수 없어요. 두 번 가지 않게 다시 보내지 않았어요."
DOWNLOAD_TOO_BIG = "20MB 가 넘는 파일은 텔레그램 봇이 받을 수 없어요. 줄이거나 나눠서 보내 주세요."
UPLOAD_TOO_BIG = "파일이 50MB 를 넘어서 텔레그램으로 보낼 수 없어요. 컴퓨터에서 확인해 주세요."
UNSUPPORTED = "글, 사진, 문서 파일, 음성만 받을 수 있어요. 이 메시지는 전달하지 않았어요."

_TOKEN = re.compile(r"([0-9]+):[A-Za-z0-9_-]+")
_MEDIA = (("photo", "photo"), ("document", "file"), ("voice", "voice"), ("audio", "voice"))
_OTHER_CONTENT = ("video", "video_note", "sticker", "location", "contact", "poll")

_DONE = "done"
_REFUSED = "refused"  # 텔레그램이 안 된다고 답했다
_UNSENT = "unsent"  # 요청이 다 나가기 전에 끊겼다
_UNKNOWN = "unknown"  # 요청은 나갔는데 결과를 모른다


class TelegramError(Exception):
    """poll 이 글을 받지 못했다. 글에 토큰이 없다."""


class _Reply(NamedTuple):
    state: str
    code: int = 0
    result: Any = None
    description: str = ""  # 서버가 준 글. 판정에만 쓰고 밖으로 내보내지 않는다
    retry_after: float = 0.0


class TelegramPort:
    """개인 대화 하나를 맡는 MessengerPort. 한 스레드에서만 쓴다.

    state_dir 는 Bridge 에 준 것과 같은 폴더다. 토큰 파일에는 토큰 한 줄이나
    {"token": "..."} 를 넣는다.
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
        request_timeout: float = 30.0,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._combo_id = combo_id
        self._dirs = [state_dir, state_dir / "combos", state_dir / "combos" / combo_id]
        self._dirs += [self._dirs[-1] / "telegram", self._dirs[-1] / "telegram" / "files"]
        self._files_dir = self._dirs[-1]
        self._offset_file = self._dirs[-2] / "offset.json"
        self._token_file = token_file
        self._chat_id = str(chat_id)
        self._api_base = api_base.rstrip("/")
        self._request_timeout = request_timeout
        self._sleep = sleep
        self._clock = clock
        self._token = ""
        self._offset: Optional[int] = None
        self._saved_offset: Optional[int] = None
        self._poll_after = 0.0  # 429 를 받으면 이 시각까지 묻지 않는다
        self._send_after = 0.0
        self._presses: Dict[str, List[str]] = {}  # 단추 id -> 이번에 받은 누름의 query id 들
        self._sent_id: Optional[int] = None  # 마지막으로 보낸 글의 번호
        self._card_ids: Dict[str, int] = {}  # 단추 id -> 그 단추가 달린 글의 번호

    # MessengerPort

    def start(self) -> Result:
        self._token, error = _read_token(self._token_file)
        if error:
            return Result(error)
        try:
            for path in self._dirs:
                ensure_private_dir(path)
        except OSError:
            return Result(tr(STATE_DIR_BAD))
        reply = self._ask("getMe", _json_body({}))
        if reply.state == _DONE:
            self._offset = self._saved_offset = self._load_offset()
            # 웹훅과 다른 폴러는 getUpdates 를 해 봐야 안다. 여기서 본 글은 확인 처리하지
            # 않으므로 poll 이 다시 받는다.
            reply = self._ask("getUpdates", self._updates_body(0, limit=1))
        if reply.state == _DONE and self._chat_id:  # 짝짓기 때는 대화를 아직 모른다
            # 이 대화의 「메뉴」에 /stop 을 보인다. 못 해도 「멈춰」라고 적으면 되므로 그냥 간다.
            commands = [dict(each, description=tr(each["description"])) for each in COMMANDS]
            menu = {"commands": commands, "scope": {"type": "chat", "chat_id": self._chat_id}}
            self._ask("setMyCommands", _json_body(menu), timeout=COMMANDS_TIMEOUT, retries=0)
        return Result(_explain(reply))

    def poll(self, timeout: float) -> List[Inbound]:
        # 다시 불렀다는 것은 뼈대가 앞 묶음을 다 처리했다는 뜻이다. 그 전에 확인 처리하면
        # 처리하다 꺼졌을 때 글을 잃는다. 다시 온 글은 뼈대가 nonce 로 거른다.
        self._save_offset()
        self._presses.clear()
        wait = self._poll_after - self._clock()
        if wait > 0:
            self._sleep(min(wait, max(timeout, 0.0)))
            return []
        seconds = max(0, math.ceil(timeout))
        reply = self._ask("getUpdates", self._updates_body(seconds), timeout=seconds + self._request_timeout, retries=0)
        if reply.code == 429:
            self._poll_after = self._clock() + reply.retry_after
            return []
        if reply.state != _DONE:
            raise TelegramError(_explain(reply))
        inbounds = []
        for update in reply.result:
            self._offset = update["update_id"] + 1
            try:
                inbound = self._to_inbound(update)
            except Exception as exc:
                # 모양이 다른 글 하나 때문에 뒤의 글까지 막히지 않게 한다.
                log.warning("telegram_update_unreadable type=%s", type(exc).__name__)
                continue
            if inbound is not None:
                inbounds.append(inbound)
        return inbounds

    def send(self, outbound: Outbound) -> Result:
        if outbound.kind == "text":
            return self._send_text(outbound.text, styled=outbound.answer)
        if outbound.kind == "typing":
            body = _json_body({"chat_id": self._chat_id, "action": "typing"})
            return self._deliver("sendChatAction", body, patient=False)
        if outbound.kind == "card" and outbound.card is not None:
            return self._send_card(outbound.card)
        if outbound.kind == "answered" and outbound.card is not None:
            return self._close_card(outbound.card, outbound.text)
        if outbound.kind == "file":
            return self._send_file(Path(outbound.file_path))
        return Result(tr("보낼 수 없는 종류예요."))

    def ack_press(self, press_id: str) -> Result:
        queries = self._presses.get(press_id)
        if not queries:
            return Result(tr("이번에 받은 단추 누름이 아니에요."))
        body = _json_body({"callback_query_id": queries.pop(0)})
        return self._deliver("answerCallbackQuery", body, patient=False)

    # 받기

    def _updates_body(self, seconds: int, **extra: int) -> Tuple[bytes, str]:
        params = dict(extra, timeout=seconds, allowed_updates=["message", "callback_query"])
        if self._offset is not None:
            params["offset"] = self._offset
        return _json_body(params)

    def _to_inbound(self, update: Dict[str, Any]) -> Optional[Inbound]:
        press = update.get("callback_query")
        message = (press or update).get("message")
        if not message or message["chat"]["type"] != "private":
            log.info("telegram_drop_not_private")
            return None
        chat_id = str(message["chat"]["id"])
        # 남의 대화는 뼈대가 허용 목록으로 버린다. 그 전에 파일을 받거나 답하지 않는다.
        mine = chat_id == self._chat_id

        def inbound(kind: str, **fields: str) -> Inbound:
            sender_id = str((press or message)["from"]["id"])
            nonce = str(update["update_id"])
            return Inbound(self._combo_id, chat_id, sender_id, kind, nonce=nonce, **fields)

        if press:
            if mine:
                self._presses.setdefault(press["data"], []).append(press["id"])
                # 갔는지 모르던 카드도 단추가 눌리면 어느 글인지 안다.
                self._card_ids[press["data"]] = message["message_id"]
            return inbound("press", press_id=press["data"])
        if "text" in message:
            return inbound("text", text=message["text"])
        for name, kind in _MEDIA:
            if name in message:
                try:
                    local_path = self._receive_file(message[name], update["update_id"]) if mine else ""
                except TooBig:
                    self._send_text(tr(DOWNLOAD_TOO_BIG))
                    return None
                # 사진은 목록으로 오고, 사진과 음성에는 이름이 없다.
                file_name = message[name].get("file_name", "") if isinstance(message[name], dict) else ""
                return inbound(
                    kind, text=message.get("caption", ""), local_path=local_path, file_name=file_name
                )
        if mine and any(name in message for name in _OTHER_CONTENT):
            self._send_text(tr(UNSUPPORTED))
        return None

    def _receive_file(self, media: Any, update_id: int) -> str:
        """저장한 경로. 받지 못했으면 빈 문자열이고, 그때는 뼈대가 사용자에게 알린다."""
        if isinstance(media, list):  # 사진은 크기별로 여러 장이 온다
            media = max(media, key=lambda size: size["width"] * size["height"])
        if media.get("file_size", 0) > MAX_DOWNLOAD:
            raise TooBig
        reply = self._ask("getFile", _json_body({"file_id": media["file_id"]}))
        if "file is too big" in reply.description:
            raise TooBig
        remote = reply.result.get("file_path") if reply.state == _DONE else None
        if not remote:
            return ""
        # 이름은 업데이트 번호로 새로 짓는다. 확장자만, 글자를 가려서 남긴다.
        target = self._files_dir / ("%d%s" % (update_id, safe_suffix(remote)))
        path = "/file/bot%s/%s" % (self._token, urllib.parse.quote(remote))
        reply = self._ask("download", None, path=path, read=lambda response: save(response, target, MAX_DOWNLOAD))
        return str(target) if reply.state == _DONE else ""

    def _load_offset(self) -> Optional[int]:
        """없거나 깨졌으면 None. 그러면 텔레그램이 아직 들고 있는 글부터 받는다."""
        try:
            saved = json.loads(self._offset_file.read_text(encoding="utf-8"))
            # 봇을 새로 만들면 번호도 새로 시작한다. 옛 번호를 쓰면 새 글을 잃는다.
            return int(saved["offset"]) if saved["bot"] == self._bot_id() else None
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def _save_offset(self) -> None:
        if self._offset != self._saved_offset:
            with private_file(self._offset_file) as handle:
                handle.write(json.dumps({"bot": self._bot_id(), "offset": self._offset}).encode("ascii"))
            self._saved_offset = self._offset

    def _bot_id(self) -> str:
        return self._token.split(":")[0]

    # 보내기

    def _send_text(
        self, text: str, keyboard: Optional[List[List[Dict[str, str]]]] = None, styled: bool = False
    ) -> Result:
        """styled 는 AI 의 답이다. 나눈 조각마다 꾸밈을 따로 읽어서 자리가 조각 안에서 맞는다."""
        parts = split_text(text, MAX_TEXT, fences=keyboard is None)
        if not parts:
            log.warning("telegram_failed what=sendMessage reason=blank_text")
            return Result(tr("보낼 글이 비어 있어요."))
        for number, part in enumerate(parts, 1):
            params: Dict[str, Any] = {"chat_id": self._chat_id, "text": part, "link_preview_options": NO_PREVIEW}
            if keyboard and number == len(parts):
                params["reply_markup"] = {"inline_keyboard": keyboard}
            plain = None
            shown = _shown(part) if styled else None
            if shown is not None:
                plain = _json_body(params)
                params.update(text=shown[0], entities=shown[1])
            result = self._deliver("sendMessage", _json_body(params), plain=plain)
            if not result.ok:
                # 앞 조각이 갔으면 처음부터 다시 보낼 때 그 조각이 두 번 간다.
                return result if number == 1 else replace(result, unknown=True)
        return OK

    def _send_card(self, card: Card) -> Result:
        if not all(0 < len(button.id.encode("utf-8")) <= MAX_CALLBACK for button in card.buttons):
            log.warning("telegram_failed what=card reason=button_id")
            return Result(tr("단추 id 가 비었거나 64바이트를 넘어요."))
        keyboard = [[{"text": mark_invisible(button.label), "callback_data": button.id}] for button in card.buttons]
        result = self._send_text(mark_invisible(card.title), keyboard)
        # 단추는 마지막 조각에 달려 있다.
        self._card_ids = {button.id: self._sent_id for button in card.buttons} if result.ok else {}
        return result

    def _close_card(self, card: Card, note: str) -> Result:
        """단추를 없애고 note 를 덧붙인다. 못 고쳐도 일에는 지장이 없어서 한 번만 해 본다."""
        message_id = next((self._card_ids[button.id] for button in card.buttons if button.id in self._card_ids), None)
        if message_id is None:
            return Result(tr("고칠 카드를 찾지 못했어요."))
        shown = split_text(mark_invisible(card.title), MAX_TEXT, fences=False)[-1] + "\n\n" + mark_invisible(note)
        first, *rest = split_text(shown, MAX_TEXT, fences=False)
        # 단추를 같이 보내지 않으면 텔레그램은 있던 단추를 없앤다.
        params = {"chat_id": self._chat_id, "message_id": message_id, "text": first, "link_preview_options": NO_PREVIEW}
        result = self._deliver("editMessageText", _json_body(params), patient=False)
        for part in rest:  # 덧붙인 글이 한도를 넘었다
            if result.ok:
                result = self._send_text(part)
        return result

    def _send_file(self, path: Path) -> Result:
        try:
            if not path.is_file():
                return Result(tr("보낼 파일이 없어요."))
            with open(path, "rb") as handle:
                data = handle.read(MAX_UPLOAD + 1)
        except (OSError, ValueError):
            return Result(tr("보낼 파일을 읽지 못했어요."))
        if len(data) <= MAX_UPLOAD:
            body = _file_body(self._chat_id, path.name, data)
            result = self._deliver("sendDocument", body, timeout=UPLOAD_TIMEOUT)
            if result.error != tr(UPLOAD_TOO_BIG):
                return result
        return Result(tr(UPLOAD_TOO_BIG), notice=tr(UPLOAD_TOO_BIG))

    def _deliver(
        self,
        method: str,
        body: Tuple[bytes, str],
        timeout: Optional[float] = None,
        patient: bool = True,
        plain: Optional[Tuple[bytes, str]] = None,
    ) -> Result:
        """patient 가 아니면 한 번만 해 보고 기다리지 않는다. plain 은 꾸밈을 뺀 같은 글이다."""
        wait = self._send_after - self._clock()
        if wait > 0:
            if not patient or wait > MAX_FLOOD_WAIT:
                return Result(tr(FLOODED))
            self._sleep(wait)
        retries = RETRIES if patient else 0
        reply = self._ask(method, body, timeout=timeout, repeatable=False, retries=retries)
        if plain is not None and reply.state == _REFUSED and reply.code == 400:
            # 텔레그램이 꾸밈을 받지 않았다. 글은 가지 않았으니 꾸밈 없이 한 번만 다시 보낸다.
            log.warning("telegram_entities_refused what=%s", method)
            reply = self._ask(method, plain, timeout=timeout, repeatable=False, retries=retries)
        if reply.code == 429:
            self._send_after = self._clock() + reply.retry_after
        if reply.state == _UNKNOWN:
            return Result(tr(MAYBE_SENT), unknown=True)
        if isinstance(reply.result, dict):
            self._sent_id = reply.result.get("message_id")
        return Result(_explain(reply))

    # 요청

    def _ask(
        self,
        name: str,
        body: Optional[Tuple[bytes, str]],
        path: str = "",
        timeout: Optional[float] = None,
        read: Optional[Callable[[Any], Any]] = None,
        repeatable: bool = True,
        retries: int = RETRIES,
    ) -> _Reply:
        """repeatable 은 두 번 해도 되는 요청이다. 아니면 결과를 모를 때 다시 하지 않는다."""
        while True:
            reply = self._ask_once(
                path or "/bot%s/%s" % (self._token, name), body, timeout or self._request_timeout, read or _read_result
            )
            if reply.state == _DONE:
                return reply
            log.warning("telegram_failed what=%s state=%s code=%d", name, reply.state, reply.code)
            wait = _retry_wait(reply, repeatable)
            if wait is None or retries <= 0:
                return reply
            retries -= 1
            self._sleep(wait)

    def _ask_once(
        self, path: str, body: Optional[Tuple[bytes, str]], timeout: float, read: Callable[[Any], Any]
    ) -> _Reply:
        """예외를 _Reply 로 바꾼다. 예외에는 토큰이 든 주소가 있으므로 여기서 버린다."""
        data, content_type = body or (None, "")
        headers = {"Content-Type": content_type} if content_type else {}
        try:
            request = urllib.request.Request(self._api_base + path, data=data, headers=headers)
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return _Reply(_DONE, result=read(response))
        except TooBig:
            raise
        except urllib.error.HTTPError as exc:
            return _refusal(exc)
        except urllib.error.URLError:
            # urllib 은 요청을 다 내보내기 전의 실패만 URLError 로 감싼다.
            return _Reply(_UNSENT)
        except Exception:
            return _Reply(_UNKNOWN)


def _read_token(path: Path) -> Tuple[str, str]:
    """(토큰, 오류 문구). 둘 중 하나는 빈 문자열이다."""
    try:
        with open(path, encoding="utf-8-sig") as handle:
            if os.name != "nt" and os.fstat(handle.fileno()).st_mode & 0o077:
                return "", tr(TOKEN_FILE_OPEN)
            text = handle.read().strip()
        token = json.loads(text)["token"] if text.startswith("{") else text
    except (OSError, ValueError, KeyError):
        return "", tr(TOKEN_FILE_BAD)
    if not isinstance(token, str) or not _TOKEN.fullmatch(token):
        return "", tr(TOKEN_FILE_BAD)
    return token, ""


def _json_body(params: Dict[str, Any]) -> Tuple[bytes, str]:
    return json.dumps(params).encode("ascii"), "application/json"


def _shown(part: str) -> Optional[Tuple[str, List[Dict[str, Any]]]]:
    """(별표와 괄호를 벗긴 글, entities). 꾸밀 것이 없거나 너무 많으면 None 이고, 그때는 글자 그대로 보낸다.

    parse_mode 는 켜지 않는다. 글 속의 특수 글자 하나로 글 전체가 거절된다. 자리는 UTF-16 칸으로 센다.
    """
    runs = runs_of(part)
    raw = "".join(run.text for run in runs)
    text = raw.strip()
    # 텔레그램은 글의 앞뒤 빈칸을 뗀다. 그만큼 자리를 당기고, 글 밖으로 나간 것은 자른다.
    position, size = -units(raw[: len(raw) - len(raw.lstrip())]), units(text)
    spans: List[List[Any]] = []  # [종류, 처음, 끝, 같은 것끼리 잇는 표시, 더 적을 값]
    for run in runs:
        end = position + units(run.text)
        kinds = (
            ("text_link", bool(run.url), run.link, {"url": run.url}),
            ("bold", run.bold, 0, {}),
            ("code", run.code, None, {}),
            ("pre", run.block, None, {"language": run.language} if run.language else {}),
        )
        for kind, on, mark, extra in kinds:
            if not on:
                continue
            last = next((span for span in reversed(spans) if span[0] == kind), None)
            if last is not None and mark is not None and last[2] == position and last[3] == mark:
                last[2] = end  # 굵은 글 속의 링크처럼 토막이 갈렸어도 꾸밈은 하나다
            else:
                spans.append([kind, position, end, mark, extra])
        position = end
    entities = []
    for kind, start, end, _, extra in spans:
        start, end = max(start, 0), min(end, size)
        if end > start:
            entities.append({"type": kind, "offset": start, "length": end - start, **extra})
    if not entities or len(entities) > MAX_ENTITIES:
        return None
    return text, sorted(entities, key=lambda entity: (entity["offset"], -entity["length"]))


def _file_body(chat_id: str, name: str, data: bytes) -> Tuple[bytes, str]:
    boundary = secrets.token_hex(16)
    for char in '"\r\n':
        name = name.replace(char, urllib.parse.quote(char))
    head = (
        '--%s\r\nContent-Disposition: form-data; name="chat_id"\r\n\r\n%s\r\n'
        '--%s\r\nContent-Disposition: form-data; name="document"; filename="%s"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n" % (boundary, chat_id, boundary, name)
    )
    body = head.encode("utf-8", "replace") + data + ("\r\n--%s--\r\n" % boundary).encode("ascii")
    return body, "multipart/form-data; boundary=" + boundary


def _read_result(response: Any) -> Any:
    return json.load(response)["result"]


def _refusal(error: urllib.error.HTTPError) -> _Reply:
    code = error.code
    try:
        with error:
            body = json.loads(error.read())
        description = str(body.get("description", ""))
        retry_after = float(body.get("parameters", {}).get("retry_after", RETRY_WAIT))
    except Exception:
        description, retry_after = "", RETRY_WAIT
    # 504 는 중간 서버가 기다리다 그만둔 것이라 처리됐는지 모른다.
    return _Reply(_UNKNOWN if code == 504 else _REFUSED, code, None, description, retry_after)


def _retry_wait(reply: _Reply, repeatable: bool) -> Optional[float]:
    """다시 하기 전에 쉴 시간. 다시 하면 안 되거나 소용없으면 None."""
    if reply.state == _UNKNOWN:
        return RETRY_WAIT if repeatable else None
    if reply.code == 429:
        return reply.retry_after if reply.retry_after <= MAX_FLOOD_WAIT else None
    return RETRY_WAIT if reply.state == _UNSENT or reply.code >= 500 else None


def _explain(reply: _Reply) -> str:
    """사용자에게 보여 줄 문구. 성공이면 빈 문자열."""
    if reply.state == _DONE:
        return ""
    if reply.state == _UNSENT:
        return tr(UNREACHABLE)
    if reply.state == _UNKNOWN:
        return tr(NO_ANSWER)
    if reply.code == 409:
        return tr(WEBHOOK_ON) if "webhook" in reply.description.lower() else tr(OTHER_POLLER)
    words = {401: tr(TOKEN_REFUSED), 403: tr(FORBIDDEN), 404: tr(TOKEN_REFUSED), 413: tr(UPLOAD_TOO_BIG),
             429: tr(FLOODED)}
    return words.get(reply.code) or tr("텔레그램이 요청을 거절했어요. (%d)") % reply.code
