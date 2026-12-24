"""화면에 나오는 말의 언어. 한국어와 영어 둘이다.

코드에는 한국어 문구를 적고 tr 로 싼다. 영어를 쓸 때는 english.py 의 표에서 같은 문구를 찾아 바꾼다.
값을 넣기 전에 싸야 표에서 찾을 수 있다: tr("%s 파일이 없어요.") % name
"""

from __future__ import annotations

import os
from typing import Mapping, Optional

from .english import ENGLISH

LANGUAGES = ("ko", "en")
# 다른 언어로 바꾸는 법. 그 언어를 읽는 사람이 볼 글이라서 그 언어로 적는다.
HOW_TO_SWITCH = {
    "ko": "For English, type en and press Enter.",
    "en": "한국어로 보려면 ko 를 치고 엔터를 누르세요.",
}

_language = "ko"


def use(language: str) -> None:
    global _language
    if language not in LANGUAGES:
        raise ValueError("unknown language")
    _language = language


def current() -> str:
    return _language


def other() -> str:
    return "en" if _language == "ko" else "ko"


def tr(text: str) -> str:
    """지금 언어의 문구. 표에 없으면 한국어 그대로다."""
    return ENGLISH.get(text, text) if _language == "en" else text


def of_computer(environ: Optional[Mapping[str, str]] = None) -> str:
    """이 컴퓨터의 언어가 한국어면 ko, 아니면 en."""
    environ = os.environ if environ is None else environ
    names = ("LC_ALL", "LC_MESSAGES", "LANG")  # 앞의 것이 이긴다
    first = next((environ[name] for name in names if environ.get(name)), "")
    return "ko" if first.lower().startswith("ko") else "en"
