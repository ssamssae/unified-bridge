"""이 컴퓨터의 로컬 모델 서버(Ollama·LM Studio). 모델 목록만 묻고 모델에게 말을 걸지 않는다."""

from __future__ import annotations

import re
import urllib.parse
from typing import NamedTuple, Tuple

from ..ports import ToolRefused
from ..tools.local_model import BAD_ADDRESS_TEXT, LocalModelTool
from . import Env, Part, SetupError, printable

# 주소는 길어서 토큰으로 오해할 수 있다. 이 모양이면 주소로 읽는다.
ADDRESS = re.compile(r"https?://\S+|[\w.\[\]:-]+:\d{1,5}(?:/\S*)?")
NOT_THIS_COMPUTER = BAD_ADDRESS_TEXT + " 예: http://127.0.0.1:11434"
_OFF = "%s 서버가 %s 에서 답하지 않아요. %s 그다음 다시 해 주세요."
_NO_MODEL = "%s 서버(%s)에 쓸 모델이 없어요. %s 그다음 다시 해 주세요."
_NOT_THE_SERVER = "%s 서버가 아닌 것이 %s 에서 답했어요. 서버 종류와 주소를 다시 봐 주세요."
_FAILED = "%s 서버(%s): %s 서버를 껐다 켠 뒤 다시 해 주세요."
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
        raise SetupError(NOT_THIS_COMPUTER) from None
    # LM Studio 주소는 흔히 /v1 까지 적는다. 뒤의 길은 부품이 붙인다.
    return "%s://%s" % (parts.scheme, parts.netloc)


def models(server: str, address: str) -> Tuple[str, ...]:
    """서버에 있는 모델 이름. 하나도 없거나 서버가 답하지 않으면 무엇을 할지 SetupError 로 말한다."""
    name, start, get = SERVERS[server]
    try:
        names = LocalModelTool(server, address, timeout=_TIMEOUT).list_models()
    except ToolRefused as exc:
        code = str(exc)
        if code == "server_off":
            raise SetupError(_OFF % (name, address, start)) from None
        if code in ("no_model", "bad_response"):  # 목록을 주는 길이 없거나 모양이 다르다
            raise SetupError(_NOT_THE_SERVER % (name, address)) from None
        raise SetupError(_FAILED % (name, address, exc.notice)) from None
    if not names:
        raise SetupError(_NO_MODEL % (name, address, get))
    return names


def check(env: Env, session: str) -> Tuple[bool, str]:
    """doctor 의 한 줄. session 은 config.json 의 agent_session 이다."""
    env.tool("local", session)  # 사람이 고쳐 적은 값이 맞지 않으면 여기서 멈춘다
    server, address, model = session.split(" ", 2)
    name, _, get = SERVERS[server]
    there = model in models(server, this_computer(address))
    model = printable(model)
    if there:
        return True, "%s 서버(%s)에 %s 모델이 있어요." % (name, address, model)
    return False, "%s 서버(%s)에 %s 모델이 없어요. %s 다른 모델을 쓰려면 setup 을 다시 해 주세요." % (
        name, address, model, get)
