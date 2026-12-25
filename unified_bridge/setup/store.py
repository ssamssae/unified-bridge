"""조합마다 따로 두는 설정 폴더.

~/.config/unified-bridge/<조합>/token.json, config.json   폴더 0700, 파일 0600
~/.config/unified-bridge/backups/<조합>-<때>/             덮어쓸 때 옮겨 둔 옛 폴더
~/.config/unified-bridge/settings.json                    화면의 언어, 답을 꾸밀지. 조합들이 같이 쓴다
~/.local/state/unified-bridge/                            Bridge 의 state_dir. 조합들이 같이 쓴다
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
import tempfile
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any, Dict, Iterator, List, Mapping, Optional

from ..language import LANGUAGES, tr
from ..locks import FileLock
from ..state import ensure_private_dir
from . import OLD_COMBOS, READY_COMBOS, SetupError
from .accounts import ACCOUNTS, Slot

RUNNING = "이 조합의 브릿지가 켜져 있어요. 먼저 끄고 다시 해 주세요. 자동 시작으로 켠 것은 unified-bridge service uninstall <조합> 으로 꺼요."
CONFIG_BAD = "설정 파일(config.json)이 없거나 깨졌어요. setup 으로 다시 설치해 주세요."
TOKEN_BAD = "토큰 파일(token.json)이 없거나 깨졌어요. setup 으로 다시 설치해 주세요."

_TOKEN_FILE = "token.json"
_CONFIG_FILE = "config.json"


@dataclass(frozen=True)
class Config:
    tool: str
    messenger: str
    # tmux 대상 창. 로컬 모델은 창이 없어서 「서버 주소 모델」을 적는다. 값이 같은 조합들은 한 번에 하나만 글을 넣는다
    agent_session: str
    chat_id: str
    sender_id: str
    pairing_code: str  # 이미 쓴 코드. 늦게 또 온 코드 글을 AI 에게 넘기지 않으려고 적어 둔다
    folder: str = ""  # 설치할 때 AI 가 켜져 있던 폴더. 로컬 모델과 제미나이, 이것을 적기 전에 설치한 조합은 비어 있다


class Store:
    def __init__(self, home: Path) -> None:
        self._base = home / ".config" / "unified-bridge"
        self._backups = self._base / "backups"
        self._settings = self._base / "settings.json"
        self.state_dir = home / ".local" / "state" / "unified-bridge"

    def folder(self, combo: str) -> Path:
        return self._base / combo

    def token_file(self, combo: str) -> Path:
        return self.folder(combo) / _TOKEN_FILE

    def config_file(self, combo: str) -> Path:
        return self.folder(combo) / _CONFIG_FILE

    def exists(self, combo: str) -> bool:
        return os.path.lexists(self.folder(combo))

    def combos(self) -> List[str]:
        return [combo for combo in (*READY_COMBOS, *OLD_COMBOS) if self.exists(combo)]

    def language(self) -> str:
        """저장한 언어. 저장한 적이 없으면 빈 문자열."""
        try:
            chosen = json.loads(self._settings.read_text(encoding="utf-8"))["language"]
        except (OSError, ValueError, KeyError, TypeError):
            chosen = ""
        if chosen in LANGUAGES:
            return chosen
        return "ko" if self.combos() else ""  # 언어를 고르는 기능이 없을 때 설치한 사람의 화면은 그대로 둔다

    def save_language(self, language: str) -> None:
        ensure_private_dir(self._base)
        fresh = self._base / (".new-" + secrets.token_hex(4))
        _write(fresh, {**self._other_settings(), "language": language})
        os.replace(fresh, self._settings)

    def format_answers(self) -> bool:
        """AI 의 답에서 굵은 글씨, 코드, 링크를 꾸며 보일까. settings.json 에 "format_answers": false 를 적으면 끈다."""
        return self._other_settings().get("format_answers") is not False

    def _other_settings(self) -> Dict[str, Any]:
        """사람이 손으로 적은 다른 칸. 언어를 저장할 때 지우지 않는다."""
        try:
            saved = json.loads(self._settings.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return {name: value for name, value in saved.items() if name != "language"} if isinstance(saved, dict) else {}

    def load(self, combo: str) -> Config:
        data = _read(self.config_file(combo), tr(CONFIG_BAD))
        try:
            config = Config(**data)
        except TypeError:
            raise SetupError(tr(CONFIG_BAD)) from None
        values = asdict(config)
        if not all(isinstance(value, str) and (value.strip() or name == "folder") for name, value in values.items()):
            raise SetupError(tr(CONFIG_BAD))
        if "%s-%s" % (config.tool, config.messenger) != combo:
            raise SetupError(tr(CONFIG_BAD))
        return config

    def save_folder(self, combo: str, folder: str) -> None:
        """AI 의 폴더만 바꾼다. 켜져 있는 브릿지는 다음 글을 받을 때 읽는다."""
        fresh = self.folder(combo) / (".new-" + secrets.token_hex(4))
        _write(fresh, asdict(replace(self.load(combo), folder=folder)))
        os.replace(fresh, self.config_file(combo))

    def tokens(self, combo: str) -> Dict[str, str]:
        """칸 이름 -> 토큰. 텔레그램과 디스코드는 하나, 슬랙은 둘이다."""
        data = _read(self.token_file(combo), tr(TOKEN_BAD))
        tokens = {}
        for slot in ACCOUNTS[messenger_of(combo)].slots:
            token = data.get(slot.key)
            if not isinstance(token, str) or not slot.shape.fullmatch(token):
                raise SetupError(tr(TOKEN_BAD))
            tokens[slot.key] = token
        return tokens

    def combo_using_bot(self, combo: str, slot: Slot, token: str) -> str:
        """combo 말고 그 봇을 쓰는 조합. 없으면 빈 문자열. 토큰을 다시 받았어도 같은 봇이면 찾는다."""
        for other in self.combos():
            if other == combo or messenger_of(other) != messenger_of(combo):
                continue
            try:
                used = self.tokens(other)[slot.key]
            except SetupError:
                continue  # 토큰이 깨진 조합은 켜지지 않아서 부딪치지 않는다
            if slot.owner_of(used) == slot.owner_of(token):
                return other
        return ""

    def save(self, combo: str, config: Config, tokens: Mapping[str, str]) -> Optional[Path]:
        """옛 폴더를 옮겨 둔 곳을 돌려준다. 처음 설치면 None.

        옆 폴더에 다 쓴 뒤 이름만 바꾼다. 중간에 멈춰도 반쯤 쓴 설정이 제자리에 오지 않는다.
        """
        with self._stopped(combo):
            return self._replace(combo, config, tokens)

    def _replace(self, combo: str, config: Config, tokens: Mapping[str, str]) -> Optional[Path]:
        target = self.folder(combo)
        ensure_private_dir(self._base)
        fresh = Path(tempfile.mkdtemp(prefix=".new-", dir=str(self._base)))
        backup: Optional[Path] = None
        try:
            _write(fresh / _TOKEN_FILE, dict(tokens))
            _write(fresh / _CONFIG_FILE, asdict(config))
            if self.exists(combo):
                name = "%s-%s-%s" % (combo, time.strftime("%Y%m%d-%H%M%S"), secrets.token_hex(2))
                backup = ensure_private_dir(self._backups) / name
                os.rename(target, backup)
            os.rename(fresh, target)
        except BaseException:
            shutil.rmtree(fresh, ignore_errors=True)
            if backup is not None and backup.exists() and not self.exists(combo):
                os.rename(backup, target)
            raise
        return backup

    # 켜져 있는지. 잠금 파일의 자리는 Bridge 가 정한 것이다.

    def running(self, combo: str) -> bool:
        try:
            with self._stopped(combo):
                return False
        except SetupError:
            return True

    @contextmanager
    def _stopped(self, combo: str) -> Iterator[None]:
        """그동안 브릿지가 켜지지 못하게 잠근다. 이미 켜져 있으면 SetupError."""
        lock = FileLock(self._combo_state(combo) / "bridge.lock")
        if lock.path.exists() and not lock.acquire():
            raise SetupError(tr(RUNNING))
        try:
            yield
        finally:
            lock.release()

    def _combo_state(self, combo: str) -> Path:
        return self.state_dir / "combos" / combo

    # 자동 시작이 남기는 것. 조합의 폴더에 있어서 조합을 지우면 같이 지워진다.

    def service_note(self, combo: str) -> Path:
        return self._combo_state(combo) / "service.json"

    def service_log(self, combo: str) -> Path:
        return self._combo_state(combo) / "service.log"

    # 지우기

    def owned(self, combo: str) -> List[Path]:
        """이 조합이 만든 폴더. 없는 것은 뺀다. 다른 조합과 나눠 쓰는 잠금은 넣지 않는다."""
        folders = [self.folder(combo)]
        folders += sorted(self._backups.glob(combo + "-*"))
        folders.append(self._combo_state(combo))
        return [folder for folder in folders if os.path.lexists(folder)]

    def remove(self, combo: str) -> List[Path]:
        """이 조합이 만든 파일을 지운다. 남이 넣은 파일이 있어서 남긴 폴더를 돌려준다."""
        kept = []
        with self._stopped(combo):
            # 설정부터 지운다. 잠금을 놓는 순간에 켜지던 브릿지도 토큰 파일이 없어서 멈춘다.
            for folder in self.owned(combo):
                if folder == self._combo_state(combo):
                    shutil.rmtree(folder)  # 브릿지만 쓰는 폴더다. 받은 파일도 여기 있다
                    continue
                for name in (_TOKEN_FILE, _CONFIG_FILE):
                    if os.path.lexists(folder / name):
                        os.unlink(folder / name)
                if not _remove_if_empty(folder):
                    kept.append(folder)
            _remove_if_empty(self._backups)
            if not self.combos() and os.path.lexists(self._settings):
                os.unlink(self._settings)
            _remove_if_empty(self._base)
        if not self.combos():  # 다른 조합은 나눠 쓰는 폴더가 비어 있어도 곧 쓸 수 있다
            for folder in (self.state_dir / "combos", self.state_dir / "locks", self.state_dir):
                _remove_if_empty(folder)
        return kept


def tool_of(combo: str) -> str:
    return combo.split("-")[0]


def messenger_of(combo: str) -> str:
    return combo.split("-")[1]


def _remove_if_empty(folder: Path) -> bool:
    try:
        os.rmdir(folder)
    except OSError:
        return False
    return True


def _read(path: Path, message: str) -> Dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        # 깨진 파일의 내용이 예외에 실려 나가지 않게 한다.
        raise SetupError(message) from None
    if not isinstance(data, dict):
        raise SetupError(message)
    return data


def _write(path: Path, data: Dict[str, Any]) -> None:
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
