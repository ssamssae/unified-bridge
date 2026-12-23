"""컴퓨터를 켤 때 브릿지를 같이 켜는 등록 파일의 내용. 만들기만 하고 등록하지 않는다."""

from __future__ import annotations

import os
import plistlib
import shutil
import sys
from pathlib import Path
from typing import List, Tuple

from . import Env, SetupError

WINDOWS_NOT_READY = "윈도 자동 시작은 아직 준비 중이에요."

_SYSTEM_PATH = ("/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin")


def unit(env: Env, combo: str) -> Tuple[Path, str]:
    """(등록할 자리, 파일 내용)."""
    if env.windows:
        raise SetupError(WINDOWS_NOT_READY)
    command = [sys.executable, "-m", "unified_bridge", "run", combo]
    if env.platform == "darwin":
        name = "com.user.unified-bridge.%s" % combo
        path = env.home / "Library" / "LaunchAgents" / (name + ".plist")
        return path, _launch_agent(name, command, _path(env), env.home / "Library" / "Logs" / (name + ".log"))
    path = env.home / ".config" / "systemd" / "user" / ("unified-bridge-%s.service" % combo)
    return path, _systemd(combo, command, _path(env))


def _path(env: Env) -> str:
    """서비스는 터미널의 PATH 를 물려받지 않는다. 지금 찾은 tmux 의 폴더를 앞에 둔다."""
    tmux = shutil.which(env.tmux[0])
    folders = (os.path.dirname(os.path.abspath(tmux)),) if tmux else ()
    return ":".join(dict.fromkeys(folders + _SYSTEM_PATH))


def _launch_agent(name: str, command: List[str], path: str, log: Path) -> str:
    return plistlib.dumps(
        {
            "Label": name,
            "ProgramArguments": command,
            "EnvironmentVariables": {"PATH": path},
            "RunAtLoad": True,
            "KeepAlive": {"SuccessfulExit": False},
            "StandardOutPath": str(log),
            "StandardErrorPath": str(log),
        },
        sort_keys=False,
    ).decode("utf-8")


def _systemd(combo: str, command: List[str], path: str) -> str:
    return "\n".join(
        [
            "[Unit]",
            "Description=Unified Bridge (%s)" % combo,
            "",
            "[Service]",
            "Environment=" + _quote("PATH=" + path),
            "ExecStart=" + " ".join(_quote(word) for word in command),
            "Restart=on-failure",
            "RestartSec=10",
            "",
            "[Install]",
            "WantedBy=default.target",
            "",
        ]
    )


def _quote(word: str) -> str:
    return '"%s"' % word.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%")
