"""「피드백」 글 칸의 주소. 브릿지는 아무것도 보내지 않는다. 사람이 주소를 눌러 직접 적는다.

주소에는 브릿지의 판, AI, 메신저, 컴퓨터의 종류만 넣는다. 아래에 정해 둔 값이 아니면 빼고 만든다. 조합의
이름이나 설정에 다른 글이 들어 있어도 주소로 나가지 않는다.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict
from urllib.parse import urlencode

from .language import tr

VERSION = "0.1.2"  # pyproject.toml 의 version 과 같다. 시험이 견준다. 공개할 때마다 둘 다 올린다
ADDRESS = "https://kangdaejong.com/bridge/feedback/"
AIS = ("claude", "codex", "grok", "cursor", "local", "gemini")
MESSENGERS = ("telegram", "slack", "discord")
COMPUTERS = ("macos", "linux", "wsl")

_stuck: Dict[str, None] = {}  # 적힌 차례대로


def link(combo_id: str = "", platform: str = sys.platform, proc_dir: Path = Path("/proc")) -> str:
    """combo_id 는 「도구-메신저」다. 모르면 비워 둔다."""
    ai, _, messenger = combo_id.partition("-")
    values = {
        "v": VERSION,
        "ai": ai if ai in AIS else "",
        "m": messenger if messenger in MESSENGERS else "",
        "os": _computer(platform, proc_dir),
    }
    return ADDRESS + "?" + urlencode({name: value for name, value in values.items() if value})


def _computer(platform: str, proc_dir: Path) -> str:
    if platform == "darwin":
        return "macos"
    if platform.startswith("linux"):
        return "wsl" if on_wsl(proc_dir) else "linux"
    return ""


def on_wsl(proc_dir: Path) -> bool:
    """윈도 안의 리눅스인가."""
    try:
        version = (proc_dir / "version").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return "microsoft" in version.lower()


def stuck(text: str) -> str:
    """사용자가 스스로 풀기 어려운 오류의 문구라고 표시한다. 뼈대가 그 안내의 끝에 글 칸의 주소를 붙인다.

    브릿지가 AI 창이나 기록을 읽지 못했거나, 까닭을 모르는 것만 표시한다. 할 일이 적혀 있는 안내, 흔한 안내,
    AI 회사 쪽의 오류에는 하지 않는다.
    """
    _stuck[text] = None
    return text


def stuck_in(text: str) -> str:
    """보낼 글에 들어 있는, 표시한 문구. 없으면 빈 글. text 는 이미 화면의 언어로 옮긴 글이다."""
    return next((words for words in _stuck if tr(words) in text), "")
