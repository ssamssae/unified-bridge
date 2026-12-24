"""한 번 쓰는 코드로 대화 상대를 등록하는 일. 텔레그램 봇에게 하는 요청도 여기 있다.

설치가 끝나기 전에는 토큰을 설정 폴더에 쓰지 않는다. 텔레그램은 요청 주소에 토큰이 있으므로
urllib 예외를 이 파일 밖으로 내보내지 않는다.
"""

from __future__ import annotations

import json
import math
import re
import secrets
import time
import urllib.error
import urllib.request
from collections import Counter
from typing import Any, Callable, Dict, NamedTuple, Optional

from ..language import tr
from ..messengers import slack
from ..messengers.discord import DiscordError
from ..messengers.telegram import FLOODED, OTHER_POLLER, TOKEN_REFUSED, UNREACHABLE, WEBHOOK_ON
from ..ports import MessengerPort
from . import SetupError, printable, say

CODE_SECONDS = 600.0
MAX_GUESSES = 5  # 한 사람이 틀릴 수 있는 횟수
EXPIRED = "짝짓기 코드를 쓸 수 있는 10분이 지났어요. 저장한 것은 없어요. setup 을 다시 해 주세요."
TOO_MANY_GUESSES = (
    "틀린 코드를 %d번 보낸 사람이 있어서 그 사람의 글은 더 보지 않아요. "
    "본인이라면 Ctrl+C 로 그만두고 setup 을 다시 해 주세요."
)

_LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # 서로 헷갈리는 I·L·O·0·1 은 뺐다
_CODE_LENGTH = 8
_LONG_POLL = 20.0
_REQUEST_TIMEOUT = 30.0
_RETRY_WAIT = 2.0
_CONFIRM_TRIES = 5


class Reply(NamedTuple):
    error: str = ""  # 비어 있으면 성공
    result: Any = None
    again: bool = False  # 잠깐 안 된 것이라 다시 해 볼 만하다
    wait: float = _RETRY_WAIT
    missing: str = ""  # 성공했지만 안 되는 것이 있을 때, 무엇이 안 되고 어떻게 고치는지


class Person(NamedTuple):
    chat_id: str
    sender_id: str
    name: str


class BotApi:
    def __init__(self, token: str, api_base: str) -> None:
        self.token = token
        self._api_base = api_base.rstrip("/")

    def updates(self, offset: Optional[int], seconds: int) -> Reply:
        """offset 앞의 글은 텔레그램이 지운다."""
        params: Dict[str, Any] = {"timeout": seconds, "allowed_updates": ["message"]}
        if offset is not None:
            params["offset"] = offset
        return self.call("getUpdates", params, seconds + _REQUEST_TIMEOUT)

    def call(self, method: str, params: Dict[str, Any], timeout: float = _REQUEST_TIMEOUT) -> Reply:
        url = "%s/bot%s/%s" % (self._api_base, self.token, method)
        try:
            request = urllib.request.Request(
                url, data=json.dumps(params).encode("ascii"), headers={"Content-Type": "application/json"}
            )
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return Reply(result=json.load(response)["result"])
        except urllib.error.HTTPError as exc:
            return _refusal(exc)
        except Exception:
            return Reply(tr(UNREACHABLE), again=True)


def new_code() -> str:
    return "".join(secrets.choice(_LETTERS) for _ in range(_CODE_LENGTH))


def pretty(code: str) -> str:
    return code[:4] + "-" + code[4:]


def is_code(text: str, code: str) -> bool:
    """띄어쓰기·줄표·대소문자는 달라도 된다."""
    return secrets.compare_digest(_typed(text).encode("utf-8", "replace"), code.encode("utf-8", "replace"))


def _typed(text: str) -> str:
    return "".join(char for char in text if char.isalnum()).upper()


class Guesses:
    """누가 코드를 맞혔는지. 너무 많이 틀린 사람은 그 뒤에 맞혀도 받지 않는다.

    코드처럼 생긴 글만 센다. 인사말이나, 봇에 쌓여 있던 옛 글 때문에 주인이 막히면 안 된다.
    """

    def __init__(self, code: str) -> None:
        self._code = code
        self._wrong: Dict[str, int] = Counter()

    def right(self, sender_id: str, text: str) -> bool:
        if self._wrong[sender_id] >= MAX_GUESSES:
            return False
        if is_code(text, self._code):
            return True
        if re.fullmatch("[A-Z0-9]{%d}" % _CODE_LENGTH, _typed(text)):
            self._wrong[sender_id] += 1
            if self._wrong[sender_id] == MAX_GUESSES:
                say(tr(TOO_MANY_GUESSES) % MAX_GUESSES)
        return False


def wait_for_code(
    api: BotApi,
    code: str,
    seconds: float = CODE_SECONDS,
    clock: Callable[[], float] = time.time,  # monotonic 은 노트북이 잠든 동안 멈춘다
    sleep: Callable[[float], None] = time.sleep,
) -> Person:
    """텔레그램에서 그 코드를 개인 대화로 보낸 사람. 틀린 글과 단체방 글은 대꾸 없이 버린다."""
    guesses = Guesses(code)
    deadline = clock() + seconds
    offset: Optional[int] = None
    while True:
        left = deadline - clock()
        if left <= 0:
            raise SetupError(tr(EXPIRED))
        reply = api.updates(offset, math.ceil(min(left, _LONG_POLL)))
        if clock() >= deadline:
            raise SetupError(tr(EXPIRED))
        if reply.error:
            if not reply.again:
                raise SetupError(reply.error)
            sleep(min(reply.wait, max(deadline - clock(), 0.0)))
            continue
        person = None
        for update in reply.result:
            offset = update["update_id"] + 1
            person = person or _match(update, guesses)
        if person is not None:
            _forget(api, offset, sleep)
            return person


def wait_on_port(
    port: MessengerPort,
    code: str,
    name: str,
    seconds: float = CODE_SECONDS,
    clock: Callable[[], float] = time.time,
) -> Person:
    """슬랙·디스코드에서 그 코드를 보낸 사람. 서버 채널과 단체 대화의 글은 부품이 이미 버렸다.

    부품은 보낸 사람의 이름을 주지 않는다. 그 자리에 name 을 적는다.
    """
    guesses = Guesses(code)
    deadline = clock() + seconds
    while True:
        left = deadline - clock()
        if left <= 0:
            raise SetupError(tr(EXPIRED))
        try:
            inbounds = port.poll(min(left, _LONG_POLL))
        except (slack.SlackError, DiscordError) as exc:
            if _is_final(exc):
                raise SetupError(tr(str(exc))) from None
            continue  # 부품이 쉬었다가 다시 잇는다
        if clock() >= deadline:
            raise SetupError(tr(EXPIRED))
        for inbound in inbounds:
            if inbound.kind == "text" and guesses.right(inbound.sender_id, inbound.text):
                return Person(inbound.chat_id, inbound.sender_id, name)


def _is_final(exc: Exception) -> bool:
    """기다려도 소용없는 실패인지."""
    if isinstance(exc, DiscordError):
        return exc.retry_in is None
    return str(exc) not in (tr(slack.UNREACHABLE), tr(slack.NO_ANSWER), tr(slack.FLOODED))


def _forget(api: BotApi, offset: Optional[int], sleep: Callable[[float], None]) -> None:
    """코드 글과 그 뒤에 쌓인 글을 텔레그램에서 비운다.

    비우지 않으면 브릿지를 켰을 때 코드 글이 AI 에게 간다. 비우지 못하면 설치도 멈춘다.
    """
    tries = _CONFIRM_TRIES
    while True:
        reply = api.updates(offset, 0)
        if not reply.error:
            if not reply.result:
                return
            offset = reply.result[-1]["update_id"] + 1
            continue
        tries -= 1
        if not reply.again or tries <= 0:
            raise SetupError(reply.error)
        sleep(min(reply.wait, _LONG_POLL))


def _match(update: Dict[str, Any], guesses: Guesses) -> Optional[Person]:
    message = update.get("message") or {}
    chat, sender = message.get("chat") or {}, message.get("from") or {}
    if chat.get("type") != "private" or not sender or sender.get("is_bot"):
        return None
    if not guesses.right(str(sender["id"]), message.get("text", "")):
        return None
    return Person(str(chat["id"]), str(sender["id"]), printable(str(sender.get("first_name", "")))[:40])


def _refusal(error: urllib.error.HTTPError) -> Reply:
    code = error.code
    try:
        with error:
            body = json.loads(error.read())
        webhook = "webhook" in str(body.get("description", "")).lower()
        wait = float(body.get("parameters", {}).get("retry_after", _RETRY_WAIT))
    except Exception:
        webhook, wait = False, _RETRY_WAIT
    if code in (401, 404):
        return Reply(tr(TOKEN_REFUSED))
    if code == 409:
        return Reply(tr(WEBHOOK_ON) if webhook else tr(OTHER_POLLER))
    if code == 429:
        return Reply(tr(FLOODED), again=True, wait=wait)
    return Reply(tr("텔레그램이 요청을 거절했어요. (%d)") % code, again=code >= 500)
