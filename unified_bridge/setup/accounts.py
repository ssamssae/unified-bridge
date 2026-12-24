"""메신저마다 다른 설치 절차. 토큰을 넣는 칸, 토큰 확인, 짝짓기, 브릿지에 꽂을 부품을 한곳에 둔다."""

from __future__ import annotations

import json
import os
import re
import tempfile
import urllib.error
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, Mapping, NamedTuple, Optional, Tuple

from ..language import tr
from ..messengers import discord, slack
from ..messengers.telegram import TelegramPort
from ..ports import MessengerPort
from . import Env, SetupError, printable
from .pairing import BotApi, Person, Reply, wait_for_code, wait_on_port

TOKEN_SHAPE = "봇 토큰 모양이 아니에요. BotFather 가 준 토큰을 통째로 붙여 넣어 주세요."
BOT_TAKEN = """이 봇은 %s 조합이 이미 쓰고 있어요. 봇 하나를 두 조합이 같이 쓰면 글을 서로 가로채요.
BotFather 에게 /newbot 을 보내 새 봇을 만들고, 그 토큰을 붙여 넣어 주세요."""
TOKEN_GIVE_UP = "토큰을 확인하지 못했어요. BotFather 에게서 토큰을 다시 받아 setup 을 해 주세요."

SLACK_BOT_SHAPE = """여기에는 봇 토큰만 넣어요. 봇 토큰은 xoxb- 로 시작해요. 방금 넣은 것은 달라서 받지 않았어요.
xapp- 로 시작하는 앱 토큰은 이다음에 따로 물어요."""
SLACK_APP_SHAPE = """여기에는 앱 토큰만 넣어요. 앱 토큰은 xapp- 로 시작해요. 방금 넣은 것은 달라서 받지 않았어요.
앱 토큰은 api.slack.com/apps → 내 앱 → Basic Information → App-Level Tokens 에 있어요."""
SLACK_TAKEN = """이 슬랙 앱은 %s 조합이 이미 쓰고 있어요. 앱 하나를 두 조합이 같이 쓰면 글을 서로 가로채요.
api.slack.com/apps 에서 새 앱을 만들고, 그 앱의 토큰을 붙여 넣어 주세요."""
# 뒤에 slack.HOW_TO_ALLOW_FILES 가 온다
SLACK_NO_FILES = (
    "이 앱에는 파일 권한(%s)이 없어요. 글은 돼요. files:read 가 없으면 사진·파일·음성을 보내지 못하고, "
    "files:write 가 없으면 AI 가 만든 파일을 받지 못해요. 고치려면 "
)
SLACK_GIVE_UP = "토큰을 확인하지 못했어요. api.slack.com/apps 에서 토큰을 다시 보고 setup 을 해 주세요."

DISCORD_SHAPE = """봇 토큰 모양이 아니에요. 봇 토큰은 점(.) 두 개로 나뉜 긴 글이에요.
Application ID, Public Key, Client Secret 이 아니라 Bot 화면의 Token 을 넣어 주세요."""
DISCORD_TAKEN = """이 봇은 %s 조합이 이미 쓰고 있어요. 봇 하나를 두 조합이 같이 쓰면 두 AI가 같은 글을 받아요.
discord.com/developers/applications 에서 새 앱을 만들고, 그 봇의 토큰을 붙여 넣어 주세요."""
DISCORD_GIVE_UP = "토큰을 확인하지 못했어요. 디스코드 개발자 화면에서 토큰을 다시 받아 setup 을 해 주세요."
INTENT_PLACE = """켜는 곳: discord.com/developers/applications → 내 앱 → Bot → Privileged Gateway Intents
         → Message Content Intent 를 켜고 Save Changes"""
INTENT_OFF = (
    "이 봇은 글 읽기 허가(Message Content Intent)가 꺼져 있어요. 1:1 대화는 꺼진 채로도 돼요.\n"
    "코드를 보냈는데 아무 일이 없으면 그때 켜고 setup 을 다시 해 주세요.\n"
)

_TIMEOUT = 30.0
_NAME_LENGTH = 40
# 디스코드 앱의 flags. GATEWAY_MESSAGE_CONTENT 와 GATEWAY_MESSAGE_CONTENT_LIMITED.
_READS_CONTENT = 1 << 18 | 1 << 19
_SLACK_BOT_SCOPES = {"chat:write", "im:history"}
_SLACK_FILE_SCOPES = ("files:read", "files:write")
_SLACK_TOKEN_ERRORS = (
    "invalid_auth", "not_authed", "account_inactive", "token_revoked", "token_expired", "not_allowed_token_type",
)


class Slot(NamedTuple):
    """토큰을 넣는 칸 하나."""

    key: str  # token.json 에 적는 이름. 부품이 정한 것이다
    name: str
    guide: str
    prompt: str
    shape: "re.Pattern[str]"
    mismatch: str
    owner: "re.Pattern[str]"  # 토큰을 다시 받아도 그대로인 앞부분

    def owner_of(self, token: str) -> str:
        """어느 봇의 토큰인지. 앞부분을 모르겠으면 토큰 전체로 견준다."""
        found = self.owner.match(token)
        return found.group() if found else token


class Account:
    name: str
    subject: str  # 조사까지
    slots: Tuple[Slot, ...]
    taken: str  # %s 는 그 봇을 쓰는 조합
    give_up: str
    how_to_pair: str
    after_pairing = ""
    shows_typing: bool  # 「입력 중」 표시
    receives_files = False  # 메신저에서 보낸 사진·파일·음성을 부품이 받는지

    def check(self, env: Env, key: str, token: str) -> Reply:
        """메신저에 물어본다. 성공하면 result 가 화면에 보일 봇 이름이다. 이름이 없는 토큰이면 빈 문자열."""
        raise NotImplementedError

    def pair_guide(self, env: Env, tokens: Mapping[str, str]) -> str:
        return tr(self.how_to_pair)

    def listen(self, env: Env, combo: str, tokens: Mapping[str, str]) -> Callable[[str], Person]:
        """글을 받을 준비를 한다. 돌려주는 함수는 그 코드를 보낸 사람이 나올 때까지 기다린다."""
        raise NotImplementedError

    def port(self, env: Env, combo: str, chat_id: str, token_file: Path, state_dir: Path) -> MessengerPort:
        raise NotImplementedError


class _Telegram(Account):
    name, subject = "텔레그램", "텔레그램이"
    slots = (
        Slot(
            key="token",
            name="봇 토큰",
            guide="3/3  봇 토큰을 붙여 넣고 엔터를 누르세요. 입력은 화면에 보이지 않아요.\n"
            "     토큰은 텔레그램의 @BotFather 에게 /newbot 을 보내면 받을 수 있어요.",
            prompt="토큰: ",
            shape=re.compile(r"[0-9]+:[A-Za-z0-9_-]+"),  # 텔레그램 부품이 받는 모양과 같다
            mismatch=TOKEN_SHAPE,
            owner=re.compile(r"[0-9]+(?=:)"),
        ),
    )
    taken = BOT_TAKEN
    give_up = TOKEN_GIVE_UP
    how_to_pair = "휴대폰 텔레그램에서 봇을 열고 시작을 누른 뒤, 이 코드를 보내 주세요."
    after_pairing = "지금까지 봇에 쌓인 글은 AI에게 넘기지 않고 비웠어요."
    shows_typing = TelegramPort.supports_typing
    receives_files = True

    _USERNAME = re.compile(r"[A-Za-z0-9_]+")

    def check(self, env: Env, key: str, token: str) -> Reply:
        reply = BotApi(token, env.api_base).call("getMe", {})
        if reply.error:
            return reply
        username = str(reply.result.get("username", ""))
        return Reply(result="@" + username if self._USERNAME.fullmatch(username) else tr("봇"))

    def listen(self, env: Env, combo: str, tokens: Mapping[str, str]) -> Callable[[str], Person]:
        api = BotApi(tokens["token"], env.api_base)
        return lambda code: wait_for_code(api, code)

    def port(self, env: Env, combo: str, chat_id: str, token_file: Path, state_dir: Path) -> MessengerPort:
        return TelegramPort(
            combo_id=combo, state_dir=state_dir, token_file=token_file, chat_id=chat_id, api_base=env.api_base
        )


class _SocketAccount(Account):
    """연결을 열어 두고 글을 받는 메신저. 짝짓기도 브릿지가 쓸 부품으로 해서, 되면 브릿지도 받는다."""

    def listen(self, env: Env, combo: str, tokens: Mapping[str, str]) -> Callable[[str], Person]:
        with _nameless_file(tokens) as token_file:
            # 대화를 아직 모른다. 비워 두면 부품은 누구에게도 답하지 않고 받은 1:1 글만 넘긴다.
            port = self.port(env, combo, "", token_file, Path())
            result = port.start()
        if not result.ok:
            raise SetupError(self.explain(result.error))
        return lambda code: wait_on_port(port, code, tr(self.name) + tr(" 사용자"))

    def explain(self, error: str) -> str:
        return tr(error)


class _Slack(_SocketAccount):
    name, subject = "슬랙", "슬랙이"
    slots = (
        Slot(
            key="bot_token",
            name="봇 토큰",
            guide="3/3  슬랙은 토큰이 두 개예요. 하나씩 물어요. 입력은 화면에 보이지 않아요.\n\n"
            "첫째, 봇 토큰. xoxb- 로 시작해요.\n"
            "     api.slack.com/apps → 내 앱 → OAuth & Permissions → Bot User OAuth Token\n"
            "     그 화면의 Bot Token Scopes 에 chat:write, im:history, files:read, files:write 가 있어야 해요.",
            prompt="봇 토큰(xoxb-): ",
            shape=re.compile(r"xoxb-[A-Za-z0-9-]+"),
            mismatch=SLACK_BOT_SHAPE,
            owner=re.compile(r"xoxb(?:-[0-9]+){1,2}(?=-)"),  # 워크스페이스 번호와 봇 번호
        ),
        Slot(
            key="app_token",
            name="앱 토큰",
            guide="\n둘째, 앱 토큰. xapp- 로 시작해요. 같은 앱의 것이어야 해요.\n"
            "     api.slack.com/apps → 내 앱 → Basic Information → App-Level Tokens",
            prompt="앱 토큰(xapp-): ",
            shape=re.compile(r"xapp-[A-Za-z0-9-]+"),
            mismatch=SLACK_APP_SHAPE,
            owner=re.compile(r"xapp-[0-9]+-[A-Z0-9]+(?=-)"),  # 앱 번호
        ),
    )
    taken = SLACK_TAKEN
    give_up = SLACK_GIVE_UP
    how_to_pair = (
        "슬랙의 앱 목록에서 봇을 눌러 1:1 대화를 열고, 이 코드를 보내 주세요.\n"
        "글 쓰는 칸이 없으면 앱 설정의 App Home 에서 Messages Tab 을 켜 주세요."
    )
    shows_typing = slack.SlackPort.supports_typing
    receives_files = True

    def check(self, env: Env, key: str, token: str) -> Reply:
        # 둘째 요청은 연결할 주소만 받는다. 연결하지 않으니 켜져 있는 브릿지의 글을 가로채지 않는다.
        method, refused = {
            "bot_token": ("auth.test", slack.BOT_TOKEN_REFUSED),
            "app_token": ("apps.connections.open", slack.APP_TOKEN_REFUSED),
        }[key]
        url = "%s/%s" % (env.slack_api.rstrip("/"), method)
        answer = _ask(url, "Bearer " + token, b"{}", Content_Type="application/json")
        if answer is None:
            return Reply(tr(slack.UNREACHABLE), again=True)
        if answer.body.get("ok") is not True:
            return _slack_refusal(answer, refused)
        if key == "app_token":
            return Reply(result="")
        header = answer.headers.get("X-OAuth-Scopes")
        scopes = None if header is None else {scope.strip() for scope in header.split(",")}
        if scopes is not None and not _SLACK_BOT_SCOPES <= scopes:
            return Reply(tr(slack.SCOPE_MISSING) + tr(" 권한을 더한 뒤에는 앱을 워크스페이스에 다시 설치해 주세요."))
        missing = [scope for scope in _SLACK_FILE_SCOPES if scopes is not None and scope not in scopes]
        name, team = _shown(answer.body.get("user")), _shown(answer.body.get("team"))
        return Reply(
            result=("@" + name if name else tr("봇")) + (tr(" (워크스페이스: %s)") % team if team else ""),
            # 이 권한이 없는 앱도 글은 된다. 옛날에 만든 앱이 멈추지 않게 알려 주기만 한다.
            missing=tr(SLACK_NO_FILES) % ", ".join(missing) + tr(slack.HOW_TO_ALLOW_FILES) if missing else "",
        )

    def port(self, env: Env, combo: str, chat_id: str, token_file: Path, state_dir: Path) -> MessengerPort:
        connect = {} if env.connect is None else {"connect": env.connect}
        return slack.SlackPort(
            combo_id=combo, state_dir=state_dir, token_file=token_file, chat_id=chat_id, api_base=env.slack_api,
            files_base=env.slack_files, **connect
        )


class _Discord(_SocketAccount):
    name, subject = "디스코드", "디스코드가"
    slots = (
        Slot(
            key="token",
            name="봇 토큰",
            guide="3/3  봇 토큰을 붙여 넣고 엔터를 누르세요. 입력은 화면에 보이지 않아요.\n"
            "     discord.com/developers/applications → 내 앱 → Bot → Reset Token",
            prompt="봇 토큰: ",
            shape=re.compile(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"),
            mismatch=DISCORD_SHAPE,
            owner=re.compile(r"[^.]+(?=\.)"),  # 봇 번호를 바꿔 적은 것
        ),
    )
    taken = DISCORD_TAKEN
    give_up = DISCORD_GIVE_UP
    how_to_pair = "디스코드에서 봇을 눌러 1:1 대화(DM)를 열고, 이 코드를 보내 주세요. 봇과 같은 서버에 있어야 열려요."
    shows_typing = discord.DiscordPort.supports_typing
    receives_files = True

    def check(self, env: Env, key: str, token: str) -> Reply:
        answer = self._get(env, "/users/@me", token)
        if answer is None:
            return Reply(tr(discord.UNREACHABLE), again=True)
        if answer.status == 200 and answer.body:
            return Reply(result=_shown(answer.body.get("username")) or tr("봇"))
        if answer.status == 401:
            return Reply(tr(discord.TOKEN_REFUSED))
        if answer.status == 429:
            return Reply(tr(discord.FLOODED), again=True)
        if answer.status == 200 or answer.status >= 500:
            return Reply(tr(discord.NO_ANSWER), again=True)
        return Reply(tr("디스코드가 요청을 거절했어요. (%d)") % answer.status)

    def pair_guide(self, env: Env, tokens: Mapping[str, str]) -> str:
        """허가가 꺼진 것이 확실할 때만 말한다. 못 물어봤으면 넘어간다."""
        answer = self._get(env, "/applications/@me", tokens["token"])
        flags = answer.body.get("flags") if answer is not None and answer.status == 200 else None
        if isinstance(flags, int) and not flags & _READS_CONTENT:
            return tr(INTENT_OFF) + tr(INTENT_PLACE) + "\n\n" + tr(self.how_to_pair)
        return tr(self.how_to_pair)

    def explain(self, error: str) -> str:
        return tr(error) + "\n" + tr(INTENT_PLACE) if error == tr(discord.INTENT_REFUSED) else tr(error)

    def port(self, env: Env, combo: str, chat_id: str, token_file: Path, state_dir: Path) -> MessengerPort:
        return discord.DiscordPort(
            combo_id=combo, state_dir=state_dir, token_file=token_file, chat_id=chat_id, api_base=env.discord_api,
            files_base=env.discord_files, connect=env.connect
        )

    @staticmethod
    def _get(env: Env, path: str, token: str) -> Optional[_Answer]:
        return _ask(env.discord_api.rstrip("/") + path, "Bot " + token, User_Agent=discord.USER_AGENT)


ACCOUNTS: Dict[str, Account] = {"telegram": _Telegram(), "slack": _Slack(), "discord": _Discord()}


class _Answer(NamedTuple):
    status: int
    body: Dict[str, Any]  # JSON 이 아니면 비어 있다
    headers: Any


def _ask(url: str, authorization: str, data: Optional[bytes] = None, **headers: str) -> Optional[_Answer]:
    """연결하지 못했으면 None. 예외는 이 함수 밖으로 내보내지 않는다."""
    try:
        request = urllib.request.Request(url, data=data)
        for name, value in headers.items():
            request.add_header(name.replace("_", "-"), value)
        # 다른 주소로 돌려보내져도 토큰은 따라가지 않는다.
        request.add_unredirected_header("Authorization", authorization)
        try:
            response = urllib.request.urlopen(request, timeout=_TIMEOUT)
        except urllib.error.HTTPError as exc:
            response = exc  # 실패 응답도 읽는 법은 같다
        with response:
            raw = response.read()
            status, answered = response.code, response.headers
    except Exception:
        return None
    try:
        body = json.loads(raw)
    except ValueError:
        body = None
    return _Answer(status, body if isinstance(body, dict) else {}, answered)


def _slack_refusal(answer: _Answer, token_refused: str) -> Reply:
    code = answer.body.get("error")
    if answer.status == 429 or code == "ratelimited":
        return Reply(tr(slack.FLOODED), again=True)
    if answer.status >= 500 or not isinstance(code, str):
        return Reply(tr(slack.NO_ANSWER), again=True)
    if code in _SLACK_TOKEN_ERRORS:
        return Reply(tr(token_refused))
    if code == "missing_scope":
        return Reply(tr(slack.SCOPE_MISSING))
    # 서버가 준 글이다. 오류 이름의 모양일 때만 보인다.
    return Reply(tr("슬랙이 요청을 거절했어요. (%s)") % (code if re.fullmatch("[a-z_]{1,50}", code) else answer.status))


def _shown(name: Any) -> str:
    return printable(name).strip()[:_NAME_LENGTH] if isinstance(name, str) else ""


@contextmanager
def _nameless_file(tokens: Mapping[str, str]) -> Iterator[Any]:
    """부품은 토큰을 파일에서만 읽는다. 이름 없는 임시 파일(0600)이라 설치가 중간에 죽어도 남지 않는다.

    경로 대신 파일 번호를 준다. open 은 둘 다 받는다.
    """
    with tempfile.TemporaryFile("w+", encoding="utf-8") as handle:
        json.dump(dict(tokens), handle)
        handle.seek(0)
        yield os.dup(handle.fileno())
