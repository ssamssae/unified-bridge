"""이 컴퓨터의 로컬 모델 서버(Ollama·LM Studio). 모델의 이름과 할 줄 아는 것만 묻고, 말을 걸지 않는다."""

from __future__ import annotations

import re
import urllib.parse
from typing import Dict, NamedTuple, Tuple

from ..language import tr
from ..ports import ToolRefused
from ..tools.local_model import BAD_ADDRESS_TEXT, NOT_ALLOWED_TEXT, OUTSIDE_TEXT, LocalModelTool
from ..tools.transcribe import Transcriber
from . import OUTSIDE_OK, Env, Part, SetupError, confirm, printable, say

# 주소는 길어서 토큰으로 오해할 수 있다. 이 모양이면 주소로 읽는다.
ADDRESS = re.compile(r"https?://\S+|[\w.\[\]:-]+:\d{1,5}(?:/\S*)?")
ADDRESS_EXAMPLE = " 예: http://127.0.0.1:11434"  # BAD_ADDRESS_TEXT 뒤에 온다
_OFF = "%s 서버가 %s 에서 답하지 않아요. %s 그다음 다시 해 주세요."
_NO_MODEL = "%s 서버(%s)에 쓸 모델이 없어요. %s 그다음 다시 해 주세요."
_NOT_THE_SERVER = "%s 서버가 아닌 것이 %s 에서 답했어요. 서버 종류와 주소를 다시 봐 주세요."
_FAILED = "%s 서버(%s): %s 서버를 껐다 켠 뒤 다시 해 주세요."
LINK = """LM Studio 의 LM Link 를 켜 두면, 이어 둔 다른 기기에서 모델이 돌 수 있어요. 그때는 보낸 글과 사진이 그 기기로 가요.
브릿지는 어느 기기에서 도는지 알 수 없어요. 이 컴퓨터에서만 돌리려면 LM Studio 설정에서 LM Link 를 꺼 주세요."""
ONLY_OUTSIDE = "멈췄어요. 저장한 것은 없어요. 이 컴퓨터에서 도는 모델을 받은 뒤 다시 해 주세요."
_TIMEOUT = 10.0


class Server(NamedTuple):
    name: str
    start: str  # 켜는 법
    get: str  # 모델을 준비하는 법


SERVERS = {
    "ollama": Server(
        "Ollama",
        start="Ollama 앱을 켜거나, 다른 터미널에서 ollama serve 를 쳐 주세요.",
        get="터미널에서 「ollama pull 모델이름」 으로 모델을 받아 주세요.",
    ),
    "lmstudio": Server(
        "LM Studio",
        start="LM Studio 앱의 Developer 화면에서 서버를 켜거나, 터미널에서 lms server start 를 쳐 주세요.",
        get="LM Studio 앱에서 모델을 내려받아 불러와 주세요.",
    ),
}
PARTS = tuple(Part(id_, server.name, True) for id_, server in SERVERS.items())


def default_address(env: Env, server: str) -> str:
    return {"ollama": env.ollama, "lmstudio": env.lmstudio}[server]


def this_computer(address: str) -> str:
    """다듬은 주소. 이 컴퓨터의 주소가 아니면 SetupError. 아직 아무 데도 묻지 않는다."""
    if "://" not in address:
        address = "http://" + address
    try:
        LocalModelTool(base_url=address)  # 이 컴퓨터인지는 부품이 가린다
        parts = urllib.parse.urlsplit(address)
        parts.port  # 포트가 번호가 아니면 ValueError
    except (ToolRefused, ValueError):
        raise SetupError(tr(BAD_ADDRESS_TEXT) + tr(ADDRESS_EXAMPLE)) from None
    # LM Studio 주소는 흔히 /v1 까지 적는다. 뒤의 길은 부품이 붙인다.
    return "%s://%s" % (parts.scheme, parts.netloc)


def split(session: str) -> Tuple[str, str, str, bool]:
    """config.json 의 agent_session. (서버, 주소, 모델, 이 컴퓨터 밖에서 돌아도 된다고 허락했는지)"""
    server, address, model = session.split(" ", 2)
    return ("ollama" if server == OUTSIDE_OK else server), address, model, server == OUTSIDE_OK


def outside_note(session: str) -> str:
    """이 컴퓨터 밖에서 도는 모델이면 그 말. 아니거나, 서버에 물어볼 수 없으면 빈 글."""
    try:
        server, address, model, allowed = split(session)
        outside = LocalModelTool(server, address, model, timeout=_TIMEOUT).runs_outside()
    except ToolRefused:
        return ""  # 켜져 있지 않은 서버다. 글을 보낼 때 다시 본다
    except ValueError:
        return ""  # 사람이 잘못 고친 설정이다. 무엇이 틀렸는지는 Env.tool 이 말한다
    return tr(OUTSIDE_TEXT if allowed else NOT_ALLOWED_TEXT) if outside else ""


def ask_outside(session: str) -> str:
    """이 컴퓨터 밖에서 도는 모델이면 알리고 묻는다. 써도 되면 저장할 agent_session, 아니면 빈 글."""
    server, address, model, _ = split(session)
    if not outside_note(" ".join((server, address, model))):
        return session
    say(tr(OUTSIDE_TEXT))
    return " ".join((OUTSIDE_OK, address, model)) if confirm(tr("그래도 이 모델을 쓸까요?")) else ""


def models(server: str, address: str) -> Dict[str, bool]:
    """서버에 있는 모델 이름마다, 이 컴퓨터 밖에서 도는지. 하나도 없거나 서버가 답하지 않으면 무엇을 할지 SetupError 로 말한다."""
    name, start, get = SERVERS[server]
    try:
        names = LocalModelTool(server, address, timeout=_TIMEOUT).list_models()
    except ToolRefused as exc:
        code = str(exc)
        if code == "server_off":
            raise SetupError(tr(_OFF) % (name, address, tr(start))) from None
        if code in ("no_model", "bad_response"):  # 목록을 주는 길이 없거나 모양이 다르다
            raise SetupError(tr(_NOT_THE_SERVER) % (name, address)) from None
        raise SetupError(tr(_FAILED) % (name, address, tr(exc.notice))) from None
    if not names:
        raise SetupError(tr(_NO_MODEL) % (name, address, tr(get)))
    return names


def check(env: Env, session: str) -> Tuple[bool, str]:
    """doctor 의 한 줄. session 은 config.json 의 agent_session 이다."""
    env.tool("local", session)  # 사람이 고쳐 적은 값이 맞지 않으면 여기서 멈춘다
    server, address, model, allowed = split(session)
    name, _, get = SERVERS[server]
    there = model in models(server, this_computer(address))
    note = outside_note(session) if there else ""
    model = printable(model)
    if there:
        text = tr("%s 서버(%s)에 %s 모델이 있어요.") % (name, address, model)
        return allowed or not note, text + ("\n   " + note if note else "")
    return False, tr("%s 서버(%s)에 %s 모델이 없어요. %s 다른 모델을 쓰려면 setup 을 다시 해 주세요.") % (
        name, address, model, tr(get))


def senses(env: Env, session: str) -> str:
    """고른 모델이 사진을 보는지와, 이 컴퓨터가 음성을 글로 바꿀 수 있는지. 두 줄."""
    server, address, model, _ = split(session)
    try:
        sees = LocalModelTool(server, address, model, timeout=_TIMEOUT).sees_photos()
        photo = tr("이 모델은 사진을 봐요.") if sees else tr("이 모델은 사진을 못 봐요. 보내려면 사진을 보는 모델로 바꿔 주세요.")
    except ToolRefused:
        photo = tr("이 모델이 사진을 보는지 서버가 알려 주지 않아요.")
    tool, missing = Transcriber(env.home, env.platform).ready()
    voice = tr("%s 로 글로 바꿔서 보내요.") % tool if tool else tr(missing)
    return tr("   사진: %s\n   음성: %s") % (photo, voice)
