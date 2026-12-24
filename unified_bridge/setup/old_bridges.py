"""우리 옛 공개 브릿지의 설정을 읽는다. 옛 파일과 옛 프로그램은 읽기만 하고 고치지 않는다.

옛 파일에는 토큰과 대화 번호가 있다. 그래서 오류 글에는 파일의 자리와 칸 이름만 적고, 파일에서
읽은 값은 적지 않는다. 자리를 적는 칸에 토큰을 잘못 넣은 사람도 있을 수 있다.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import stat
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

from ..language import tr
from . import Env, SetupError
from .accounts import ACCOUNTS
from .local_server import SERVERS, this_computer
from .store import messenger_of
from .tool_windows import PS_FAILED

NO_FILE = "%s 파일이 없어요."
UNREADABLE = "%s 파일을 읽지 못했어요."
NOT_MINE = "%s 파일의 주인이 다른 사용자라서 읽지 않았어요."
TOO_OPEN = "%s 파일을 다른 사용자도 볼 수 있어서 읽지 않았어요. 고치기: chmod 600 %s"
BAD_SHAPE = "%s 파일이 깨졌거나 모르는 모양이에요."
BAD_VALUE = "%s 의 %s 칸이 비었거나 모르는 모양이에요."
EXAMPLE = "%s 의 %s 칸이 예시 그대로예요."
GROUP = "단체방에 연결한 브릿지예요. 통합 브릿지는 봇과의 1:1 대화만 받아요."
MANY_NODES = "여러 노드(컴퓨터나 봇 여러 개)를 묶은 설정이에요. 아직 가져오지 못해요."
MANY_PEOPLE = "여러 사람이 쓰는 설정이에요. 통합 브릿지는 한 사람만 받아요."
NOT_TMUX = "tmux 가 아닌 방법으로 연결한 브릿지예요. 통합 브릿지는 tmux 창에만 연결해요."
NO_SLACK_CHAT = "슬랙 1:1 대화의 번호가 아직 없어요. 옛 브릿지를 켜고 슬랙에서 봇에게 글을 하나 보내면 생겨요."
NO_TOKEN_FILE = (
    "토큰을 적은 파일이 없어요. 토큰만 적은 파일을 권한 0600 으로 만들고, %s 의 token_file 칸에 그 자리를 적어 주세요."
)
STILL_ON = "옛 브릿지(%s)가 켜져 있어서 켜지 않았어요. 같은 봇을 둘이 받으면 글을 나눠 받아요. 옛 브릿지를 먼저 꺼 주세요."
MAYBE_SAME = "옛 설정을 읽지 못해서 같은 봇인지 알 수 없어요: "
NO_CODEX = "코덱스 옛 브릿지의 설정은 아직 가져오지 못해요. 옛 브릿지를 끄고 setup 에서 코덱스를 골라 새로 설치해 주세요."
NO_GROKBOT = "통합 브릿지가 그록봇을 아직 지원하지 않아요. 옛 브릿지를 그대로 쓰세요."

_EXAMPLE_CHAT = "123456789"  # 옛 브릿지의 예시 파일에 적힌 번호
_TIMEOUT = 5.0


@dataclass(frozen=True)
class Old:
    """옛 설정에서 옮길 것. 토큰과 번호는 repr 에도 나오지 않는다."""

    tokens: Mapping[str, str] = field(repr=False)  # 새 token.json 의 칸 이름 -> 토큰
    chat_id: str = field(repr=False)
    sender_id: str = field(repr=False)
    session: str = ""  # AI 도구가 떠 있던 tmux 세션
    tmux_server: str = "default"  # tmux -L 의 이름
    models: Tuple[str, ...] = ()  # 로컬 모델. config.json 의 agent_session 꼴이고, 맨 앞이 기본 모델이다


@dataclass(frozen=True)
class Source:
    """옛 브릿지 하나."""

    combo: str
    label: str
    place: str  # 홈 폴더 아래의 자리. 폴더나 파일
    files: Tuple[str, ...] = ()  # 폴더일 때, 하나라도 있으면 설정이 있는 것으로 본다
    tokens: Optional[Callable[["Folder"], Dict[str, str]]] = None
    read: Optional[Callable[["Folder"], Old]] = None  # None 이면 아직 못 가져온다
    why_not: str = ""
    program: str = ""  # 켜져 있을 때 python 뒤에 오는 것. 정규식
    agents: Tuple[str, ...] = ()  # 맥 launchd 이름. 끄는 차례대로
    units: Tuple[str, ...] = ()  # 리눅스 systemd 이름. 끄는 차례대로

    def path(self, env: Env) -> Path:
        return env.home / self.place


@dataclass(frozen=True)
class Found:
    source: Source
    old: Optional[Old] = None
    reason: str = ""  # 가져올 수 없는 까닭


def find(env: Env) -> List[Found]:
    """이 컴퓨터에 있는 옛 설정. 가져올 수 없는 것도 까닭과 함께 준다."""
    found = []
    for source in SOURCES:
        if not _exists(env, source):
            continue
        if source.read is None:
            found.append(Found(source, reason=tr(source.why_not)))
            continue
        try:
            found.append(Found(source, old=source.read(Folder(env, source.path(env)))))
        except SetupError as exc:
            found.append(Found(source, reason=str(exc)))
    return found


def _exists(env: Env, source: Source) -> bool:
    return any(os.path.lexists(source.path(env) / name) for name in source.files or ("",))


def shown(env: Env, path: Path) -> str:
    """화면에 적을 자리. 홈 폴더는 ~ 로 줄인다."""
    text, home = str(path), str(env.home)
    return "~" + text[len(home):] if text.startswith(home + "/") else text


class Folder:
    """옛 설정 폴더 하나. private 이면 나만 볼 수 있는 파일만 읽는다."""

    def __init__(self, env: Env, path: Path, private: bool = True) -> None:
        self.env = env
        self.path = path
        self._private = private

    def name(self, file: str) -> str:
        return shown(self.env, self.path / file)

    def text(self, path: Path, name: str) -> str:
        """name 은 오류 글에 적을 이름이다."""
        try:
            if not path.is_file():
                raise SetupError(tr(NO_FILE) % name)
            with open(path, encoding="utf-8") as handle:
                info = os.fstat(handle.fileno())
                if self._private and info.st_uid != os.getuid():
                    raise SetupError(tr(NOT_MINE) % name)
                if self._private and stat.S_IMODE(info.st_mode) & 0o077:
                    raise SetupError(tr(TOO_OPEN) % (name, shlex.quote(str(path))))
                return handle.read()
        except (OSError, ValueError):
            raise SetupError(tr(UNREADABLE) % name) from None

    def json(self, file: str) -> Dict[str, Any]:
        return _object(self.text(self.path / file, self.name(file)), self.name(file))

    def telegram_token(
        self, place: Any, key: str, file: str, keys: Tuple[str, ...], bare: bool = False
    ) -> Dict[str, str]:
        """file 의 key 칸이 가리키는 토큰 파일을 읽는다. bare 면 토큰만 적힌 파일도 받는다."""
        name = tr("%s 의 %s 칸이 가리키는 토큰") % (self.name(file), key)
        raw = self.text(self._place(place, key, file), name).strip()
        if bare and not raw.startswith("{"):
            token: Any = raw
        else:
            data = _object(raw, name)
            token = next((data[key] for key in keys if data.get(key)), None)
        [slot] = ACCOUNTS["telegram"].slots
        if not isinstance(token, str) or not slot.shape.fullmatch(token.strip()):
            raise SetupError(tr(BAD_SHAPE) % name)
        return {slot.key: token.strip()}

    def _place(self, value: Any, key: str, file: str) -> Path:
        """칸에 적힌 자리. 셸이 풀어 줄 것은 홈 폴더만 푼다."""
        if isinstance(value, str):
            found = re.fullmatch(r"(?:~|\$HOME|\$\{HOME\})(/.+)", value)
            place = str(self.env.home) + found.group(1) if found else value
            if place.startswith("/") and not re.search(r"[$`\0]", place):
                return Path(place)
        raise SetupError(tr(BAD_VALUE) % (self.name(file), key))

    def person(self, value: str, key: str, file: str) -> str:
        """텔레그램 1:1 대화의 번호. 상대의 번호와 같다."""
        if value == _EXAMPLE_CHAT:
            raise SetupError(tr(EXAMPLE) % (self.name(file), key))
        if re.fullmatch(r"-[0-9]+", value):
            raise SetupError(tr(GROUP))
        if not re.fullmatch(r"[1-9][0-9]*", value):
            raise SetupError(tr(BAD_VALUE) % (self.name(file), key))
        return value


def _object(text: str, name: str) -> Dict[str, Any]:
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise SetupError(tr(BAD_SHAPE) % name)
    return data


class _BridgeEnv:
    """클로드·그록·커서 텔레그램 브릿지의 bridge.env.

    클로드와 그록은 셸이 읽는 파일이고, 커서는 줄마다 = 뒤를 통째로 값으로 읽는 파일(plain)이다.
    """

    FILE = "bridge.env"

    def __init__(
        self, prefix: str, session: str, token_keys: Tuple[str, ...], bare: bool = False, plain: bool = False
    ) -> None:
        self._prefix = prefix
        self._session = session
        self._token_keys = token_keys
        self._bare = bare  # 토큰만 적힌 토큰 파일도 받는지
        self._plain = plain

    def tokens(self, folder: Folder) -> Dict[str, str]:
        place = self._settings(folder).get(self._prefix + "TOKEN_FILE")
        return folder.telegram_token(place, self._prefix + "TOKEN_FILE", self.FILE, self._token_keys, self._bare)

    def read(self, folder: Folder) -> Old:
        settings = self._settings(folder)

        def value(key: str, default: str = "") -> str:
            return settings.get(self._prefix + key) or default

        if value("EXPECTED_HOST") or value("EXPECTED_CONSUMER"):
            raise SetupError(tr(MANY_NODES))
        if value("REPL_TRANSPORT", "tmux") != "tmux":
            raise SetupError(tr(NOT_TMUX))
        chat = folder.person(value("CHAT_ID"), self._prefix + "CHAT_ID", self.FILE)
        return Old(
            tokens=self.tokens(folder),
            chat_id=chat,
            sender_id=chat,
            session=value("TMUX_SESSION", self._session),
            tmux_server=value("TMUX_SOCKET", "default"),
        )

    def _settings(self, folder: Folder) -> Dict[str, str]:
        """줄마다 「이름=값」 하나여야 한다. 다른 셸 명령이 있으면 값이 무엇이 될지 알 수 없다."""
        values = {}
        for line in folder.text(folder.path / self.FILE, folder.name(self.FILE)).split("\n"):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            found = re.fullmatch(r"(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)=(.*)", line)
            words = self._words(found.group(2)) if found else ["", ""]
            if found is None or len(words) > 1:
                raise SetupError(tr(BAD_SHAPE) % folder.name(self.FILE))
            values[found.group(1)] = words[0] if words else ""
        return values

    def _words(self, value: str) -> List[str]:
        """값이 하나면 하나를 준다. ; 나 | 같은 셸 기호도 하나로 센다."""
        if self._plain:
            value = value.strip()
            quoted = re.fullmatch(r"([\"'])(.*)\1", value)
            return [quoted.group(2) if quoted else value]
        lexer = shlex.shlex(value, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        try:
            return list(lexer)
        except ValueError:  # 따옴표가 닫히지 않았다
            return ["", ""]


def _slack_tokens(folder: Folder) -> Dict[str, str]:
    data, tokens = folder.json("tokens.json"), {}
    for slot in ACCOUNTS["slack"].slots:
        token = data.get(slot.key)
        if not isinstance(token, str) or not slot.shape.fullmatch(token):
            raise SetupError(tr(BAD_VALUE) % (folder.name("tokens.json"), slot.key))
        tokens[slot.key] = token
    return tokens


def _read_slack(folder: Folder) -> Old:
    config = folder.json("config.json")
    people, bots = config.get("allowed_user_ids"), config.get("bots")
    if not isinstance(people, list) or not people or not isinstance(bots, dict) or not bots:
        raise SetupError(tr(BAD_SHAPE) % folder.name("config.json"))
    if len(bots) > 1:
        raise SetupError(tr(MANY_NODES))
    if len(people) > 1:
        raise SetupError(tr(MANY_PEOPLE))
    if not isinstance(people[0], str) or not re.fullmatch(r"[UW][A-Z0-9]+", people[0]):
        raise SetupError(tr(BAD_VALUE) % (folder.name("config.json"), "allowed_user_ids"))
    tokens = _slack_tokens(folder)
    # 설정에는 사람만 있다. 1:1 대화의 번호는 옛 브릿지가 첫 글을 받을 때 따로 적어 둔다.
    file = "state/owner_dm.json"
    if not os.path.lexists(folder.path / file):
        raise SetupError(tr(NO_SLACK_CHAT))
    chat = folder.json(file).get("channel")
    if not isinstance(chat, str) or not re.fullmatch(r"D[A-Z0-9]+", chat):
        raise SetupError(tr(BAD_VALUE) % (folder.name(file), "channel"))
    return Old(tokens=tokens, chat_id=chat, sender_id=people[0], session="claude")


def _local_tokens(folder: Folder) -> Dict[str, str]:
    place = folder.json("config.json").get("token_file")
    if not place:
        raise SetupError(tr(NO_TOKEN_FILE) % folder.name("config.json"))
    return folder.telegram_token(place, "token_file", "config.json", ("token", "api_key"), bare=True)


def _read_local(folder: Folder) -> Old:
    file = "config.json"
    config = folder.json(file)
    owner, profiles = config.get("owner_id"), config.get("profiles")
    if type(owner) is not int:
        raise SetupError(tr(BAD_VALUE) % (folder.name(file), "owner_id"))
    chat = folder.person(str(owner), "owner_id", file)
    first = config.get("fixed_profile", config.get("default_profile"))
    if not isinstance(profiles, dict) or not isinstance(first, str) or first not in profiles:
        raise SetupError(tr(BAD_VALUE) % (folder.name(file), "profiles"))
    names = [first] if "fixed_profile" in config else [first] + [name for name in profiles if name != first]
    models = []
    for name in names:
        profile = profiles[name] if isinstance(profiles[name], dict) else {}
        server, address, model = (profile.get(key) for key in ("provider", "base_url", "model"))
        if not all(isinstance(value, str) and value.strip() for value in (server, address, model)) \
                or server not in SERVERS:
            raise SetupError(tr(BAD_VALUE) % (folder.name(file), "profiles"))
        models.append("%s %s %s" % (server, this_computer(address), model))
    return Old(tokens=_local_tokens(folder), chat_id=chat, sender_id=chat, models=tuple(dict.fromkeys(models)))


_CLAUDE = _BridgeEnv("CLB_", "claude", ("token", "TELEGRAM_BOT_TOKEN"), bare=True)
_GROK = _BridgeEnv("GRB_", "grok", ("api_key",))
_CURSOR = _BridgeEnv("CUB_", "cursor", ("api_key",), plain=True)

SOURCES = (
    Source(
        "claude-telegram", "Claude Code · 텔레그램", ".config/claude-telegram-bridge", ("bridge.env", "token.json"),
        tokens=_CLAUDE.tokens, read=_CLAUDE.read,
        program=r"claude_telegram_bridge\.py",
        agents=("com.user.claude-telegram-bridge-watchdog", "com.user.claude-telegram-bridge"),
        units=("claude-telegram-bridge-watchdog.timer", "claude-telegram-bridge.service"),
    ),
    Source(
        "claude-slack", "Claude Code · 슬랙", ".config/claude-slack-bridge", ("config.json", "tokens.json"),
        tokens=_slack_tokens, read=_read_slack,
        program=r"claude[-_]slack[-_]bridge(?:\.cli|/cli\.py)?\s+start",
    ),
    Source(
        "grok-telegram", "Grok · 텔레그램", ".config/grok-telegram-bridge", ("bridge.env", "token.json"),
        tokens=_GROK.tokens, read=_GROK.read,
        program=r"grok_telegram_bridge\.py",
        agents=("com.user.grok-telegram-bridge",),
        units=("grok-telegram-bridge.service",),
    ),
    Source(
        "grok-telegram", "Cursor · 텔레그램", ".config/cursor-telegram-bridge", ("bridge.env", "token.json"),
        tokens=_CURSOR.tokens, read=_CURSOR.read,
        program=r"cursor_telegram_bridge\.py",
        agents=("com.user.cursor-telegram-bridge",),
        units=("cursor-telegram-bridge.service",),
    ),
    Source(
        "local-telegram", "로컬 모델 · 텔레그램", ".config/local-telegram-bridge", ("config.json",),
        tokens=_local_tokens, read=_read_local,
        program=r"local_bridge\.py",
        agents=("com.local-telegram-bridge",),
    ),
    Source("codex-telegram", "Codex · 텔레그램", ".config/telegram-agent-bridge.env", why_not=NO_CODEX),
    Source(
        "grokbot-telegram", "그록봇 · 텔레그램", ".config/grokbot-telegram-bridge",
        ("token.json", "webhook.json", ".env"), why_not=NO_GROKBOT,
    ),
)


# 켜져 있는지

def running(env: Env, source: Source) -> List[str]:
    """켜져 있는 옛 브릿지의 프로세스 번호. 프로그램 목록만 본다."""
    try:
        done = subprocess.run(
            env.ps + ("-axww", "-o", "uid=", "-o", "pid=", "-o", "args="),
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=_TIMEOUT, check=True,
        )
    except (OSError, subprocess.SubprocessError):
        raise SetupError(tr(PS_FAILED)) from None
    # 편집기나 tail 이 연 같은 이름의 파일은 세지 않는다. 옛 브릿지는 모두 파이썬으로 돈다.
    program = re.compile(r"\S*python[\w.]*\s(?:.*[/\s])?%s(?:\s.*)?" % source.program, re.IGNORECASE)
    pids = []
    for line in done.stdout.decode("utf-8", "replace").split("\n"):
        words = line.split(None, 2)
        if len(words) == 3 and words[0] == str(os.getuid()) and program.fullmatch(words[2].strip()):
            if not _other_config(words[2], source.path(env)):
                pids.append(words[1])
    return pids


def _other_config(command: str, folder: Path) -> bool:
    """로컬 모델 브릿지는 봇마다 설정 파일을 따로 두고 여러 개를 켤 수 있다. 다른 파일로 켠 것인지."""
    found = re.search(r"\s--config[=\s](/.+?)(?=\s--|\s*$)", command)
    return found is not None and os.path.realpath(found.group(1)) != os.path.realpath(folder / "config.json")


def registered(env: Env, source: Source) -> Tuple[str, ...]:
    """컴퓨터를 켤 때 옛 브릿지를 켜는 서비스. 파일이 있는 것만."""
    if env.platform == "darwin":
        folder = env.home / "Library" / "LaunchAgents"
        return tuple(name for name in source.agents if os.path.lexists(folder / (name + ".plist")))
    folder = env.home / ".config" / "systemd" / "user"
    return tuple(name for name in source.units if os.path.lexists(folder / name))


def how_to_stop(env: Env, source: Source, pids: List[str]) -> str:
    """무엇을 어떻게 끄는지. 끄는 일은 사용자가 한다."""
    lines = []
    services = registered(env, source)
    if services:
        lines.append(tr("터미널에서 이렇게 치면 꺼지고, 컴퓨터를 다시 켜도 켜지지 않아요. 옛 설정은 그대로 남아요."))
        if env.platform == "darwin":
            for name in services:
                lines.append("  launchctl disable gui/$(id -u)/%s" % name)
                lines.append("  launchctl bootout gui/$(id -u)/%s" % name)
        else:
            lines.append("  systemctl --user disable --now " + " ".join(services))
    if pids:
        lines.append(
            tr("%s옛 브릿지를 켠 터미널 창에서 Ctrl+C 를 누르세요. (프로세스 번호 %s)")
            % (tr("그래도 켜져 있으면 ") if services else "", ", ".join(pids))
        )
    return "\n".join(lines)


def refuse_if_running(env: Env, combo: str, tokens: Mapping[str, str]) -> None:
    """같은 봇을 받는 옛 브릿지가 켜져 있으면 SetupError."""
    for source in SOURCES:
        if source.tokens is None or messenger_of(source.combo) != messenger_of(combo) or not _exists(env, source):
            continue
        doubt = ""
        try:
            # 옛 설정이 가져올 수 없는 모양이어도 봇이 같은지는 봐야 한다. 권한도 따지지 않는다.
            used = source.tokens(Folder(env, source.path(env), private=False))
            slots = ACCOUNTS[messenger_of(combo)].slots
            if all(slot.owner_of(used[slot.key]) != slot.owner_of(tokens[slot.key]) for slot in slots):
                continue
        except SetupError as exc:
            doubt = "\n" + tr(MAYBE_SAME) + str(exc)
        pids = running(env, source)
        if pids:
            raise SetupError(tr(STILL_ON) % tr(source.label) + doubt + "\n" + how_to_stop(env, source, pids))
