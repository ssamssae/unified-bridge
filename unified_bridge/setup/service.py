"""컴퓨터에 로그인할 때 브릿지를 켜는 등록. 맥은 launchd, 리눅스는 systemd 의 사용자 서비스다.

등록 파일에는 켜는 명령만 적는다. 토큰은 설정 폴더에만 있고 브릿지가 켜진 뒤에 읽는다.
"""

from __future__ import annotations

import os
import plistlib
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from ..feedback import on_wsl
from ..language import tr
from . import WINDOWLESS, Env, SetupError, confirm, say
from .local_server import outside_note
from .old_bridges import refuse_if_running
from .serve import BY_HAND, STOPPED, read_note
from .store import Config, Store, tool_of
from .tool_windows import TMUX_MISSING, look, words_of

WINDOWS_NOT_READY = "윈도 자동 시작은 아직 준비 중이에요."
NO_DESKTOP = "맥 화면에 로그인한 사용자만 등록할 수 있어요. 맥에 로그인한 뒤 다시 해 주세요."
NO_SYSTEMD = "이 리눅스에서는 systemd 의 사용자 서비스가 켜져 있지 않아서 등록할 수 없어요. 바꾼 것은 없어요."
WSL_SYSTEMD = """WSL 에서는 이렇게 켜요.
  1. /etc/wsl.conf 파일에 이 두 줄을 넣어요. 관리자 권한(sudo)으로 고쳐요.
       [boot]
       systemd=true
  2. 윈도의 PowerShell 에서 wsl --shutdown 을 쳐요. 떠 있던 리눅스 창이 모두 닫혀요.
  3. 리눅스 창을 다시 열고 이 명령을 다시 쳐요."""
CANNOT_START = """지금 쓴 파이썬으로는 자동으로 켤 수 없어요. 내려받은 폴더에서 바로 실행하면 그래요. 바꾼 것은 없어요.
README 의 「브릿지 넣기」대로 설치하고, 그때 생긴 unified-bridge 명령으로 다시 해 주세요."""
LAUNCHD_REFUSED = """launchd 가 등록을 받아 주지 않았어요. (%d) 등록한 것은 없어요.
시스템 설정 → 일반 → 로그인 항목에서 꺼 두었으면 켜고 다시 해 주세요."""
SYSTEMD_REFUSED = "systemd 가 등록을 받아 주지 않았어요. (%s %d) 등록한 것은 없어요."
NOT_ONE_LINE = """등록 파일에 적을 수 없는 글자(줄바꿈 등)가 있어서 등록하지 않았어요. 바꾼 것은 없어요.
환경 변수 PATH, TMUX_TMPDIR, LANG, LC_ALL 과 홈 폴더, 프로그램을 넣은 폴더의 이름을 봐 주세요."""
NOT_REGISTERED = "자동 시작에 등록돼 있지 않아요."
NOT_STOPPED = "자동 시작이 꺼지지 않아서 지우지 않았어요. 잠시 뒤에 다시 해 주세요."

SETTLE = 15.0  # 등록한 뒤 켜졌는지 지켜보는 초
STOP_WAIT = 30.0
_TIMEOUT = 60.0
_SYSTEM_PATH = ("/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin")
# 터미널에만 있는 설정 가운데 창을 찾는 데 드는 것. 값에 비밀이 들 수 있는 다른 것은 옮기지 않는다
_KEPT = ("TMUX_TMPDIR", "LANG", "LC_ALL")
_SHELLS = ("zsh", "bash", "fish")  # -lic 를 아는 셸


# 명령

def install(env: Env, store: Store, combo: str, program: str) -> int:
    manager = _manager(env)
    manager.check()
    config = store.load(combo)
    refuse_if_running(env, combo, store.tokens(combo))
    if config.tool not in WINDOWLESS and shutil.which(env.tmux[0]) is None:
        raise SetupError(tr(TMUX_MISSING))
    _check_program(env)
    window = _ask_window(env, config)
    content = manager.content(combo, _command(env, combo, window), _environment(env, config.tool))  # 적을 수 없으면 여기서 멈춘다

    if manager.registered(combo) or manager.active(combo):
        manager.stop(combo)
    by_hand = store.running(combo)
    if os.path.lexists(store.service_note(combo)):
        os.unlink(store.service_note(combo))
    path = manager.path(combo)
    _write(path, content)
    try:
        manager.start(combo)
    except BaseException:
        manager.forget(combo)
        raise
    say(tr("자동 시작에 등록했어요: %s") % path)
    say(tr(manager.about))
    say(tr("끄고 지우려면 %s service uninstall %s") % (program, combo))
    if by_hand:
        say("\n" + tr(BY_HAND))
        return 0
    until = time.monotonic() + SETTLE
    while not read_note(store, combo) and time.monotonic() < until:
        time.sleep(0.1)
    say("\n" + check(env, store, combo)[1])
    say(_window_line(env, config))
    return 0


def uninstall(env: Env, store: Store, combo: str) -> int:
    if not registered(env, combo) and not _manager(env).active(combo):
        say(tr(NOT_REGISTERED))
        return 0
    withdraw(env, combo)
    say(tr("자동 시작을 끄고 등록을 지웠어요. 설정은 그대로예요. 다시 켜려면 unified-bridge run %s") % combo)
    return 0


def status(env: Env, store: Store, combos: Sequence[str]) -> int:
    healthy = True
    for combo in combos:
        say(combo)
        path = registered(env, combo)
        if path is None:
            say("➖ " + tr(NOT_REGISTERED))
            continue
        ok, text = check(env, store, combo)
        healthy = healthy and ok
        say("%s %s" % ("✅" if ok else "❌", text))
        if ok:
            say("   " + _window_line(env, store.load(combo)))
        say(tr("   등록 파일  %s") % path)
        say(tr("   기록       %s") % store.service_log(combo))
        window = _manager(env).window_command(combo)
        if window:
            say(tr("   켤 때 같이 하는 명령  %s") % shlex.join(window))
    return 0 if healthy else 1


def dry_run(env: Env, combos: Sequence[str]) -> int:
    manager = _manager(env)
    for combo in combos:
        say(tr("# 보여 주기만 해요. 파일을 만들지도 등록하지도 않았어요."))
        say(tr("# 등록할 자리: %s\n") % manager.path(combo))
        say(manager.content(combo, _command(env, combo, ()), _environment(env, tool_of(combo))))
    return 0


# 다른 화면이 쓰는 것

def registered(env: Env, combo: str) -> Optional[Path]:
    """등록 파일의 자리. 등록하지 않았으면 None."""
    if env.windows:
        return None
    manager = _manager(env)
    return manager.path(combo) if manager.registered(combo) else None


def withdraw(env: Env, combo: str) -> None:
    manager = _manager(env)
    manager.stop(combo)
    manager.forget(combo)


def check(env: Env, store: Store, combo: str) -> Tuple[bool, str]:
    """등록한 조합의 상태."""
    note = read_note(store, combo)
    if not _manager(env).active(combo):
        if note.get("state") == "stopped":
            return False, tr("멈췄어요. %s\n   고친 뒤 unified-bridge service install %s 을 다시 치면 켜져요.") % (note["reason"], combo)
        return False, tr("등록했지만 켜져 있지 않아요. unified-bridge service install %s 을 다시 쳐 주세요.") % combo
    if note.get("state") == "waiting":
        return False, tr("기다려요. ") + note["reason"]
    if note.get("state") == "on" and store.running(combo):
        return True, tr("켜져 있어요.")
    return False, tr("켜는 중이에요. 잠시 뒤에 다시 봐 주세요.")


def _window_line(env: Env, config: Config) -> str:
    if config.tool == "local":
        note = outside_note(config.agent_session)
        return tr("로컬 모델 서버는 따로 켜 둬야 해요.") + ("\n   " + note if note else "")
    if config.tool == "gemini":
        return tr("제미나이는 글이 올 때마다 저절로 켜져요.")
    capabilities, reason = look(env, config.tool, config.agent_session, config.folder)
    words, place = words_of(config.tool), config.agent_session.lstrip("=")
    if capabilities:
        return tr("%s 창(%s)에 이어져 있어요.") % (words.name, place)
    return reason or tr("%s 창이 아직 없어요. tmux 의 %s 에서 %s 켜면 저절로 이어져요.") % (words.name, place, words.object)


# 등록 파일에 적을 것

def _program(env: Env) -> Tuple[str, ...]:
    return env.program or (sys.executable, "-m", "unified_bridge")


def _command(env: Env, combo: str, window: Sequence[str]) -> List[str]:
    return [*_program(env), "service", "run", combo, *(("--", *window) if window else ())]


def _environment(env: Env, tool: str = "") -> Dict[str, str]:
    """서비스는 터미널의 설정을 물려받지 않는다. 지금 찾은 tmux 의 폴더를 PATH 의 앞에 둔다.

    제미나이는 브릿지가 켜서 브릿지의 PATH 로 명령을 돌린다. 지금 터미널의 것을 같이 적는다.
    """
    import pwd  # 윈도에는 없다

    found = [shutil.which(command[0]) for command in (env.tmux, env.ps, env.lsof)]
    folders = [os.path.dirname(os.path.abspath(path)) for path in found if path]
    if tool == "gemini":
        folders += [folder for folder in os.environ.get("PATH", "").split(":") if os.path.isabs(folder)]
    environment = {"PATH": ":".join(dict.fromkeys((*folders, *_SYSTEM_PATH)))}
    environment.update((name, os.environ[name]) for name in _KEPT if os.environ.get(name))
    if str(env.home) != pwd.getpwuid(os.getuid()).pw_dir:
        environment["HOME"] = str(env.home)
    return environment


def _check_program(env: Env) -> None:
    """등록한 뒤에야 못 켜는 것을 알면 까닭을 볼 화면이 없다. 서비스처럼 켜 본다."""
    environment = dict(_environment(env), HOME=str(env.home))
    try:
        done = subprocess.run([*_program(env), "--help"], cwd="/", env=environment, stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=_TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        raise SetupError(tr(CANNOT_START)) from None
    if done.returncode != 0:
        raise SetupError(tr(CANNOT_START))


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=str(path.parent), prefix=".unified-bridge-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
        os.replace(temp, path)
    except BaseException:
        os.unlink(temp)
        raise


# AI 창도 같이 켜기

def _ask_window(env: Env, config: Config) -> Tuple[str, ...]:
    """고르면 창을 켜는 명령을 준다. 창이 지금 떠 있어야 어느 폴더에서 켤지 안다."""
    if config.tool in WINDOWLESS or not look(env, config.tool, config.agent_session, config.folder)[0]:
        return ()
    command = _window_command(env, config)
    if not command:
        return ()
    name = words_of(config.tool).name
    say(tr("컴퓨터를 다시 켜면 %s 창은 사라져요. 브릿지가 켜질 때 창이 없으면 이 명령으로 창도 켤 수 있어요.\n") % name)
    say("    %s\n" % shlex.join(command))
    say(tr("고르지 않으면 창은 직접 켜요. 켜면 브릿지가 저절로 이어져요."))
    chosen = confirm(tr("%s 창도 같이 켤까요?") % name)
    say()
    return command if chosen else ()


def _window_command(env: Env, config: Config) -> Tuple[str, ...]:
    """같은 자리에 창을 다시 만들 수 없으면 비어 있다."""
    place = _place(env, config.agent_session)
    if place is None or place[1] != place[3] or not all(text.isprintable() for text in place):
        return ()  # 새 세션의 첫 자리가 아니면 tmux 명령 하나로 같은 자리가 나오지 않는다
    if any("#[" in text or "\\" in text for text in place):
        # tmux 는 #[ 를 따로 다루고 역슬래시를 겹쳐 적는다. 3.4 는 $HOME 도 \$HOME 으로 말한다. 같은 이름으로 다시 켤 수 없다.
        return ()
    shell, words = os.environ.get("SHELL", ""), words_of(config.tool)
    program = next((name for name in (words.command, words.old_command) if name and shutil.which(name)), "")
    if not program or os.path.basename(shell) not in _SHELLS:
        return ()
    # tmux 는 -s 와 -c 의 값을 형식으로 읽는다. 폴더 이름의 #(명령) 은 셸에서 돌기까지 한다. ## 는 글자 # 이다.
    session, folder = (text.replace("#", "##") for text in (place[0], place[2]))
    # 로그인 셸을 거쳐야 터미널에서 켠 것과 같은 PATH 와 설정으로 켜진다.
    command = (*env.tmux, "new-session", "-d", "-s", session, "-x", "160", "-y", "50", "-c", folder,
               shell, "-lic", program)
    if env.platform == "darwin":
        return command
    # systemd 는 서비스를 끌 때 서비스가 켠 것도 모두 끈다. 창은 따로 떼어 둔다.
    return ("systemd-run", "--user", "--scope", "--collect", "--quiet", *command)


def _place(env: Env, target: str) -> Optional[Tuple[str, str, str, str]]:
    """(세션, 창.칸, 폴더, 새 세션의 첫 창.칸). 알 수 없으면 None."""
    lines = []
    for command in (
        ("display-message", "-p", "-t", target, "#{session_name}\n#{window_index}.#{pane_index}\n#{pane_current_path}"),
        ("show-options", "-gv", "base-index"),
        ("show-options", "-gwv", "pane-base-index"),
    ):
        try:
            done = subprocess.run([*env.tmux, "-u", *command], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, timeout=_TIMEOUT)
        except (OSError, subprocess.SubprocessError):
            return None
        lines += done.stdout.decode("utf-8", "replace").splitlines()
        if done.returncode != 0:
            return None
    if len(lines) != 5 or not lines[0]:
        return None
    return lines[0], lines[1], lines[2], "%s.%s" % (lines[3], lines[4])


# launchd 와 systemd

class _Manager:
    about: str

    def __init__(self, env: Env) -> None:
        self._env = env

    def path(self, combo: str) -> Path:
        raise NotImplementedError

    def content(self, combo: str, command: Sequence[str], environment: Dict[str, str]) -> str:
        raise NotImplementedError

    def window_command(self, combo: str) -> List[str]:
        """등록 파일에 적힌, 창을 켜는 명령."""
        raise NotImplementedError

    def check(self) -> None:
        """이 컴퓨터에서 등록할 수 없으면 SetupError."""
        raise NotImplementedError

    def start(self, combo: str) -> None:
        raise NotImplementedError

    def stop(self, combo: str) -> None:
        """끈다. 이미 꺼져 있어도 된다. 꺼지지 않으면 SetupError."""
        raise NotImplementedError

    def active(self, combo: str) -> bool:
        """지금 프로세스가 돌고 있는지."""
        raise NotImplementedError

    def registered(self, combo: str) -> bool:
        return os.path.lexists(self.path(combo))

    def forget(self, combo: str) -> None:
        if self.registered(combo):
            os.unlink(self.path(combo))

    @staticmethod
    def _call(command: Sequence[str], environment: Optional[Dict[str, str]] = None) -> Tuple[int, str]:
        """(끝난 값, 화면). 실행하지 못했으면 끝난 값이 -1 이다."""
        try:
            done = subprocess.run(command, env=environment, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, timeout=_TIMEOUT)
        except (OSError, subprocess.SubprocessError):
            return -1, ""
        return done.returncode, done.stdout.decode("utf-8", "replace")


class _Launchd(_Manager):
    about = "맥에 로그인하면 켜지고, 죽으면 다시 켜져요. 「백그라운드 항목이 추가됨」 알림이 뜨면 이 등록이에요."

    def _name(self, combo: str) -> str:
        return "com.user.unified-bridge.%s%s" % (combo, self._env.service_tag)

    @property
    def _domain(self) -> str:
        return "gui/%d" % os.getuid()

    def _launchctl(self, *args: str) -> Tuple[int, str]:
        return self._call((*self._env.launchctl, *args))

    def path(self, combo: str) -> Path:
        return self._env.home / "Library" / "LaunchAgents" / (self._name(combo) + ".plist")

    def content(self, combo: str, command: Sequence[str], environment: Dict[str, str]) -> str:
        return plistlib.dumps(
            {
                "Label": self._name(combo),
                "ProgramArguments": [_one_line(word) for word in command],
                "EnvironmentVariables": {name: _one_line(value) for name, value in environment.items()},
                "RunAtLoad": True,
                "KeepAlive": {"SuccessfulExit": False},  # serve.GAVE_UP 이 0 이라서 그때만 다시 켜지 않는다
                "ThrottleInterval": 30,
                # 기록은 브릿지가 크기를 재며 따로 남긴다. launchd 가 쓰는 파일은 끝없이 커진다
                "StandardOutPath": os.devnull,
                "StandardErrorPath": os.devnull,
            },
            sort_keys=False,
        ).decode("utf-8")

    def window_command(self, combo: str) -> List[str]:
        try:
            command = plistlib.loads(self.path(combo).read_bytes())["ProgramArguments"]
        except (OSError, ValueError, KeyError, plistlib.InvalidFileException):
            return []
        return command[command.index("--") + 1:] if "--" in command else []

    def check(self) -> None:
        if self._launchctl("print", self._domain)[0] != 0:
            raise SetupError(tr(NO_DESKTOP))

    def start(self, combo: str) -> None:
        for again in (False, True):
            code = self._launchctl("bootstrap", self._domain, str(self.path(combo)))[0]
            if code == 0:
                return
            if not again:  # 예전에 launchctl disable 로 꺼 둔 이름일 수 있다
                self._launchctl("enable", "%s/%s" % (self._domain, self._name(combo)))
        raise SetupError(tr(LAUNCHD_REFUSED) % code)

    def stop(self, combo: str) -> None:
        self._launchctl("bootout", "%s/%s" % (self._domain, self._name(combo)))
        until = time.monotonic() + STOP_WAIT
        while self._launchctl("print", "%s/%s" % (self._domain, self._name(combo)))[0] == 0:
            if time.monotonic() >= until:
                raise SetupError(tr(NOT_STOPPED))
            time.sleep(0.1)

    def active(self, combo: str) -> bool:
        screen = self._launchctl("print", "%s/%s" % (self._domain, self._name(combo)))[1]
        return "\tstate = running" in screen.split("\n")


class _Systemd(_Manager):
    about = """리눅스에 로그인하면 켜지고, 죽으면 다시 켜져요. 로그아웃하면 꺼져요.
로그아웃해도 켜 두려면 loginctl enable-linger 를 한 번 쳐요."""

    def __init__(self, env: Env) -> None:
        super().__init__(env)
        self._wsl = on_wsl(env.proc_dir)
        if self._wsl:
            self.about = tr("""WSL 은 윈도를 켠 뒤 리눅스 창을 한 번 열어야 켜져요. 창을 모두 닫으면 조금 뒤에 WSL 과 함께 꺼질 수 있어요.
켜져 있는 동안 브릿지가 죽으면 다시 켜져요.""")

    def _name(self, combo: str) -> str:
        return "unified-bridge-%s%s.service" % (combo, self._env.service_tag)

    def _systemctl(self, *args: str) -> int:
        environment = dict(os.environ)
        runtime = "/run/user/%d" % os.getuid()
        if "XDG_RUNTIME_DIR" not in environment and os.path.isdir(runtime):  # tmux 나 ssh 안에서는 없기도 하다
            environment["XDG_RUNTIME_DIR"] = runtime
        return self._call((*self._env.systemctl, "--user", *args), environment)[0]

    def path(self, combo: str) -> Path:
        return self._env.home / ".config" / "systemd" / "user" / self._name(combo)

    def content(self, combo: str, command: Sequence[str], environment: Dict[str, str]) -> str:
        return "\n".join([
            "[Unit]",
            "Description=Unified Bridge (%s)" % combo,
            "StartLimitIntervalSec=600",
            "StartLimitBurst=10",
            "",
            "[Service]",
            *("Environment=" + _quote("%s=%s" % pair) for pair in environment.items()),
            # 따로 적지 않으면 홈 폴더에서 켜지고, 파이썬은 거기 있는 .py 파일을 먼저 읽는다
            "WorkingDirectory=/",
            "ExecStart=" + " ".join(_quote(word).replace("$", "$$") for word in command),
            "Restart=on-failure",
            "RestartSec=10",
            "SuccessExitStatus=%d" % STOPPED,
            "RestartForceExitStatus=%d" % STOPPED,
            "StandardOutput=null",
            "",
            "[Install]",
            "WantedBy=default.target",
            "",
        ])

    def window_command(self, combo: str) -> List[str]:
        try:
            lines = self.path(combo).read_text(encoding="utf-8").split("\n")
            [line] = [line for line in lines if line.startswith("ExecStart=")]
            command = [word.replace("$$", "$").replace("%%", "%") for word in shlex.split(line[len("ExecStart="):])]
        except (OSError, ValueError):
            return []
        return command[command.index("--") + 1:] if "--" in command else []

    def check(self) -> None:
        if self._systemctl("show-environment") != 0:
            raise SetupError(tr(NO_SYSTEMD) + ("\n" + tr(WSL_SYSTEMD) if self._wsl else ""))

    def start(self, combo: str) -> None:
        # 이름 대신 자리를 준다. 계정의 홈과 다른 HOME 을 쓰면 systemd 가 이름으로는 찾지 못한다.
        for args in (("daemon-reload",), ("enable", str(self.path(combo))), ("restart", self._name(combo))):
            code = self._systemctl(*args)
            if code != 0:
                self.stop(combo)
                raise SetupError(tr(SYSTEMD_REFUSED) % (args[0], code))

    def stop(self, combo: str) -> None:
        self._systemctl("stop", self._name(combo))
        self._systemctl("disable", self._name(combo))
        if self.active(combo):
            raise SetupError(tr(NOT_STOPPED))

    def active(self, combo: str) -> bool:
        return self._systemctl("is-active", "--quiet", self._name(combo)) == 0

    def forget(self, combo: str) -> None:
        super().forget(combo)
        self._systemctl("daemon-reload")
        self._systemctl("reset-failed", self._name(combo))


def _manager(env: Env) -> _Manager:
    if env.windows:
        raise SetupError(tr(WINDOWS_NOT_READY))
    return _Launchd(env) if env.platform == "darwin" else _Systemd(env)


def _one_line(word: str) -> str:
    """줄바꿈이 있으면 그 뒤가 등록 파일의 새 명령이 된다. 다른 제어 문자도 등록 파일에 적을 수 없다."""
    if not word.isprintable():
        raise SetupError(tr(NOT_ONE_LINE))
    return word


def _quote(word: str) -> str:
    return '"%s"' % _one_line(word).replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%")
