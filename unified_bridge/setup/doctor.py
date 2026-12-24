"""설치한 조합의 상태를 한 줄씩. 토큰 값은 보이지 않는다."""

from __future__ import annotations

import os
import shlex
import stat
from functools import partial
from pathlib import Path
from typing import Callable, List, Tuple

from ..language import tr
from . import Env, SetupError, say, service
from .accounts import ACCOUNTS, Slot
from .gemini_folder import check as check_gemini
from .local_server import check as check_model, senses
from .store import Store, messenger_of, tool_of
from .tool_windows import look, words_of


def doctor(env: Env, store: Store, combo: str) -> bool:
    """모두 괜찮으면 True."""
    say(combo)
    healthy = True
    for title, check in (
        (tr("설정 파일 권한"), _permissions),
        *((tr(slot.name), partial(_token, slot)) for slot in ACCOUNTS[messenger_of(combo)].slots),
        _tool_check(tool_of(combo)),
        (tr("브릿지"), _running),
        *(((tr("자동 시작"), service.check),) if service.registered(env, combo) else ()),
    ):
        try:
            ok, text = check(env, store, combo)
        except SetupError as exc:
            ok, text = False, str(exc)
        say("%s %s: %s" % ("✅" if ok else "❌", title, text))
        healthy = healthy and ok
    return healthy


def _tool_check(tool: str) -> Tuple[str, Callable[[Env, Store, str], Tuple[bool, str]]]:
    name = words_of(tool).name
    return {"local": (name, _model), "gemini": (name, _gemini)}.get(tool, (name + tr(" 창"), _window))


def _permissions(env: Env, store: Store, combo: str) -> Tuple[bool, str]:
    if env.windows:
        return False, tr("윈도에서는 아직 확인하지 못해요.")
    wanted = ((store.folder(combo), "700"), (store.token_file(combo), "600"), (store.config_file(combo), "600"))
    missing: List[str] = []
    fixes: List[str] = []
    for path, mode in wanted:
        if not path.exists():
            missing.append(path.name)
        elif _open_to_others(path):
            fixes.append("chmod %s %s" % (mode, shlex.quote(str(path))))
    if missing:
        return False, tr("없는 파일이 있어요: %s. setup 으로 다시 설치해 주세요.") % ", ".join(missing)
    if fixes:
        return False, tr("다른 사용자도 볼 수 있어요. 고치기: ") + " && ".join(fixes)
    return True, tr("나만 볼 수 있어요.")


def _open_to_others(path: Path) -> bool:
    return bool(stat.S_IMODE(os.stat(path).st_mode) & 0o077)


def _token(slot: Slot, env: Env, store: Store, combo: str) -> Tuple[bool, str]:
    account = ACCOUNTS[messenger_of(combo)]
    reply = account.check(env, slot.key, store.tokens(combo)[slot.key])
    trouble = reply.error or reply.missing
    return not trouble, trouble or tr("%s 받아 줬어요.") % tr(account.subject)


def _window(env: Env, store: Store, combo: str) -> Tuple[bool, str]:
    config = store.load(combo)
    words = words_of(config.tool)
    place = config.agent_session.lstrip("=")
    capabilities, reason = look(env, config.tool, config.agent_session, config.folder)
    if capabilities:
        return True, tr("%s 에 %s 떠 있어요.") % (place, words.subject)
    if reason:
        return False, "%s — %s" % (place, reason)
    return False, tr("%s 에 %s 없어요. 그 창에서 %s 켜거나 setup 을 다시 해 주세요.") % (
        place, words.subject, words.object)


def _model(env: Env, store: Store, combo: str) -> Tuple[bool, str]:
    session = store.load(combo).agent_session
    ok, text = check_model(env, session)
    if ok and ACCOUNTS[messenger_of(combo)].receives_files:
        text += "\n" + senses(env, session)
    return ok, text


def _gemini(env: Env, store: Store, combo: str) -> Tuple[bool, str]:
    return check_gemini(env, store.load(combo).agent_session)


def _running(env: Env, store: Store, combo: str) -> Tuple[bool, str]:
    if store.running(combo):
        return True, tr("켜져 있어요.")
    return False, tr("꺼져 있어요. 켜려면 unified-bridge run %s") % combo
