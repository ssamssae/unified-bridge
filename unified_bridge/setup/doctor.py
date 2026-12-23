"""설치한 조합의 상태를 한 줄씩. 토큰 값은 보이지 않는다."""

from __future__ import annotations

import os
import shlex
import stat
from functools import partial
from pathlib import Path
from typing import List, Tuple

from . import Env, SetupError, say
from .accounts import ACCOUNTS, Slot
from .local_server import check as check_model
from .store import Store, messenger_of, tool_of
from .tool_windows import WORDS, look


def doctor(env: Env, store: Store, combo: str) -> bool:
    """모두 괜찮으면 True."""
    say(combo)
    healthy = True
    for title, check in (
        ("설정 파일 권한", _permissions),
        *((slot.name, partial(_token, slot)) for slot in ACCOUNTS[messenger_of(combo)].slots),
        ("로컬 모델", _model) if tool_of(combo) == "local" else (WORDS[tool_of(combo)].name + " 창", _window),
        ("브릿지", _running),
    ):
        try:
            ok, text = check(env, store, combo)
        except SetupError as exc:
            ok, text = False, str(exc)
        say("%s %s: %s" % ("✅" if ok else "❌", title, text))
        healthy = healthy and ok
    return healthy


def _permissions(env: Env, store: Store, combo: str) -> Tuple[bool, str]:
    if env.windows:
        return False, "윈도에서는 아직 확인하지 못해요."
    wanted = ((store.folder(combo), "700"), (store.token_file(combo), "600"), (store.config_file(combo), "600"))
    missing: List[str] = []
    fixes: List[str] = []
    for path, mode in wanted:
        if not path.exists():
            missing.append(path.name)
        elif _open_to_others(path):
            fixes.append("chmod %s %s" % (mode, shlex.quote(str(path))))
    if missing:
        return False, "없는 파일이 있어요: %s. setup 으로 다시 설치해 주세요." % ", ".join(missing)
    if fixes:
        return False, "다른 사용자도 볼 수 있어요. 고치기: " + " && ".join(fixes)
    return True, "나만 볼 수 있어요."


def _open_to_others(path: Path) -> bool:
    return bool(stat.S_IMODE(os.stat(path).st_mode) & 0o077)


def _token(slot: Slot, env: Env, store: Store, combo: str) -> Tuple[bool, str]:
    account = ACCOUNTS[messenger_of(combo)]
    reply = account.check(env, slot.key, store.tokens(combo)[slot.key])
    return not reply.error, reply.error or "%s 받아 줬어요." % account.subject


def _window(env: Env, store: Store, combo: str) -> Tuple[bool, str]:
    config = store.load(combo)
    words = WORDS[config.tool]
    place = config.agent_session.lstrip("=")
    capabilities, reason = look(env, config.tool, config.agent_session)
    if capabilities:
        return True, "%s 에 %s 떠 있어요." % (place, words.subject)
    if reason:
        return False, "%s — %s" % (place, reason)
    return False, "%s 에 %s 없어요. 그 창에서 %s 켜거나 setup 을 다시 해 주세요." % (
        place, words.subject, words.object)


def _model(env: Env, store: Store, combo: str) -> Tuple[bool, str]:
    return check_model(env, store.load(combo).agent_session)


def _running(env: Env, store: Store, combo: str) -> Tuple[bool, str]:
    if store.running(combo):
        return True, "켜져 있어요."
    return False, "꺼져 있어요. 켜려면 run %s" % combo
