"""제미나이(Antigravity CLI)를 고르고 확인하는 화면. 창이 없어서 창 대신 일할 폴더를 고른다.

로그인은 agy 가 한다. 여기서는 되어 있는지만 묻는다. agy 는 그때 계정의 주소를 찍는데, 받아서 버린다.
"""

from __future__ import annotations

import os
import re
import subprocess
from typing import Tuple

from ..language import tr
from ..ports import ToolRefused
from ..tools.gemini import LOGIN_TEXT, find_agy
from ..types import Capabilities
from . import Env, SetupError, ask, say

HOW_TO_INSTALL = """제미나이(Antigravity CLI)를 찾지 못했어요. 이렇게 한 뒤 setup 을 다시 해 주세요.

  1. curl -fsSL https://antigravity.google/cli/install.sh | bash
  2. agy login 을 치고 브라우저에서 구글 계정으로 로그인"""
DATA_NOTE = """무료 계정은 처음에 대화를 구글의 제품과 AI 개선에 쓰게 되어 있고, 구글의 직원이 볼 수 있어요.
끄려면 터미널에서 agy 를 켜고 /config 를 친 뒤 Enable Telemetry 를 off 로 바꿔요."""
FOLDER_NOTE = "제미나이는 고른 폴더 안의 파일을 묻지 않고 읽어요. 믿는 폴더만 골라 주세요."
READY = "로그인돼 있어요. 일할 폴더: %s"

_TIMEOUT = 30.0
_PATH = re.compile(r"[~/].*")  # 폴더 이름은 길어도 토큰이 아니다


def choose_folder(env: Env) -> Tuple[str, Capabilities]:
    if not (env.agy or find_agy(env.home)):
        raise SetupError(tr(HOW_TO_INSTALL))
    if not signed_in(env):
        raise SetupError(tr(LOGIN_TEXT))
    say(tr(DATA_NOTE) + "\n")
    say(tr(FOLDER_NOTE))
    here = os.getcwd()
    while True:
        answer = ask(tr("일할 폴더 (그냥 엔터면 %s): ") % here, _PATH) or here
        if answer == "~" or answer.startswith("~/"):
            answer = str(env.home) + answer[1:]
        folder = os.path.realpath(answer)
        try:
            capabilities = env.tool("gemini", folder).capabilities()
        except ToolRefused as exc:
            say(tr("그 폴더는 없어요. 다시 적어 주세요.") if str(exc) == "folder_missing" else exc.notice)
            continue
        say()
        return folder, capabilities


def signed_in(env: Env) -> bool:
    program = env.agy or (find_agy(env.home),)
    try:
        done = subprocess.run([*program, "login", "--status"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=_TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        return False
    return done.returncode == 0


def check(env: Env, folder: str) -> Tuple[bool, str]:
    """doctor 의 한 줄."""
    trouble = why_not(env, folder)
    if trouble:
        return False, trouble
    return (True, tr(READY) % folder) if signed_in(env) else (False, tr(LOGIN_TEXT))


def why_not(env: Env, folder: str) -> str:
    """켤 수 없는 까닭. 켤 수 있으면 빈 글."""
    try:
        env.tool("gemini", folder).capabilities()
    except ToolRefused as exc:
        return exc.notice
    return ""
