"""메신저의 파일 서버와 주고받는다. 온 파일은 그 조합의 폴더에 저장한다. 세 메신저가 같이 쓴다.

파일의 주소에는 서명이 들어 있을 수 있다. 주소·파일 이름·예외 글은 이 파일 밖으로도 로그로도
내보내지 않는다.
"""

from __future__ import annotations

import http.client
import logging
import os
import re
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, NamedTuple, Optional, Sequence, Tuple

from ..state import ensure_private_dir
from ..types import Attachment

log = logging.getLogger("unified_bridge.files")

MAX_DOWNLOAD = 20 * 1024 * 1024  # 파일 하나. 텔레그램 봇의 한도에 맞춰 세 메신저가 같다
RETRIES = 3  # 처음 한 번 말고 더 해 보는 횟수
RETRY_WAIT = 2.0
MAX_FLOOD_WAIT = 60.0
UPLOAD_TIMEOUT = 120.0

# 화면을 보는 AI 가 사진으로 읽는 것. svg 나 heic 는 파일로 넘긴다.
_PHOTO_TYPES = ("image/png", "image/jpeg", "image/gif", "image/webp")
_PHOTO_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".webp")
_VOICE_SUFFIXES = (".aac", ".amr", ".flac", ".m4a", ".mp3", ".oga", ".ogg", ".opus", ".wav")
_SUFFIX = re.compile(r"\.[a-z0-9]{1,8}")
_NOT_IN_NUMBER = re.compile(r"[^A-Za-z0-9]")

LOST = "lost"  # 받지 못했다. 다시 보내면 될 수 있다
TOO_BIG = "too_big"
REFUSED = "refused"  # 파일 서버가 우리에게는 주지 않는다
ELSEWHERE = "elsewhere"  # 그 메신저가 갖고 있는 파일이 아니다
NOTHING = (Attachment("file", ""),)  # 경로가 비면 뼈대가 받지 못했다고 사용자에게 알린다


class FileNotReceived(Exception):
    """why 는 위의 넷 가운데 하나다."""

    def __init__(self, why: str) -> None:
        super().__init__(why)
        self.why = why


class TooBig(Exception):
    pass


class Remote(NamedTuple):
    """메신저가 알려 준 파일 하나."""

    kind: str  # photo | file | voice
    name: str
    size: int  # 메신저가 말한 크기. 모르면 0
    url: str


class Inbox:
    """조합 하나가 받은 파일의 폴더. 조합을 지우면 같이 지워진다."""

    def __init__(
        self, state_dir: Path, combo_id: str, messenger: str, base: str, timeout: float,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        """base 는 그 메신저의 공식 파일 주소다. 다른 곳에는 요청도 토큰도 보내지 않는다."""
        combo_dir = state_dir / "combos" / combo_id
        self._dirs = [state_dir, combo_dir.parent, combo_dir, combo_dir / messenger, combo_dir / messenger / "files"]
        self._origin = _origin(base)
        self._timeout = timeout
        self._sleep = sleep
        self._opener = urllib.request.build_opener(NoRedirect)

    def receive(self, number: str, remotes: Sequence[Remote], headers: Mapping[str, str]) -> Tuple[Attachment, ...]:
        """한 글에 같이 온 파일을 모두 저장한다. 하나라도 못 받으면 하나도 남기지 않고 FileNotReceived.

        number 는 그 글의 번호다. 저장하는 이름은 번호로 새로 짓고, 보낸 이름에서는 확장자만 가려 쓴다.
        """
        if any(remote.size > MAX_DOWNLOAD for remote in remotes):
            raise FileNotReceived(TOO_BIG)
        for remote in remotes:
            self._check(remote.url)
        saved: List[Attachment] = []
        try:
            for path in self._dirs:
                ensure_private_dir(path)
            for order, remote in enumerate(remotes, 1):
                name = "%s-%d%s" % (_NOT_IN_NUMBER.sub("", number)[:40], order, safe_suffix(remote.name))
                target = self._dirs[-1] / name
                self._download(remote.url, target, headers)
                saved.append(Attachment(remote.kind, str(target), file_name=remote.name))
        except BaseException as exc:  # 브릿지를 끄는 중이어도 받다 만 묶음을 남기지 않는다
            for item in saved:
                os.unlink(item.local_path)
            if isinstance(exc, OSError):
                log.warning("file_not_received why=folder type=%s", type(exc).__name__)
                raise FileNotReceived(LOST) from None
            raise
        return tuple(saved)

    def upload(self, url: str, data: bytes) -> None:
        """메신저가 알려 준 자리에 올린다. 그 주소가 곧 허가라서 토큰은 보내지 않는다. 못 올리면 FileNotReceived."""
        self._check(url)
        request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/octet-stream"})
        self._fetch(request, lambda response: None, UPLOAD_TIMEOUT)

    def _check(self, url: str) -> None:
        if not url:
            raise FileNotReceived(LOST)
        if self._origin is None or _origin(url) != self._origin:
            log.warning("file_not_received why=%s", ELSEWHERE)
            raise FileNotReceived(ELSEWHERE)

    def _download(self, url: str, target: Path, headers: Mapping[str, str]) -> None:
        request = urllib.request.Request(url, headers=dict(headers))
        self._fetch(request, lambda response: save(response, target, MAX_DOWNLOAD), self._timeout)

    def _fetch(self, request: urllib.request.Request, read: Callable[[Any], None], timeout: float) -> None:
        retries = RETRIES
        while True:
            why, wait = self._fetch_once(request, read, timeout)
            if not why:
                return
            if wait is None or retries <= 0:
                raise FileNotReceived(why)
            retries -= 1
            self._sleep(wait)

    def _fetch_once(
        self, request: urllib.request.Request, read: Callable[[Any], None], timeout: float
    ) -> Tuple[str, Optional[float]]:
        """(못 한 까닭, 다시 하기 전에 쉴 시간). 했으면 까닭이 비어 있고, 다시 해도 소용없으면 시간이 None 이다."""
        code, kind, why = 0, "", LOST
        wait: Optional[float] = RETRY_WAIT
        try:
            with self._opener.open(request, timeout=timeout) as response:
                read(response)
                return "", None
        except TooBig:
            why, wait = TOO_BIG, None
        except urllib.error.HTTPError as exc:
            code = exc.code
            if code in (301, 302, 303, 307, 308, 401, 403):  # 권한이 없으면 로그인 화면으로 돌려보내기도 한다
                why, wait = REFUSED, None
            elif code == 429:
                wait = _flood_wait(exc.headers.get("Retry-After"))
            elif code < 500:
                wait = None
            exc.close()
        except Exception as exc:
            kind = type(exc).__name__
        log.warning("file_not_received why=%s code=%d type=%s", why, code, kind)
        return why, wait


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """urllib 은 다른 곳으로 옮겨 갈 때 토큰이 든 머리글도 넘긴다. 따라가지 않는다."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def inbound_fields(files: Sequence[Attachment]) -> Dict[str, Any]:
    """한 글에 같이 온 파일을 Inbound 의 칸에 나눠 담는다."""
    first, *more = files
    return dict(kind=first.kind, local_path=first.local_path, file_name=first.file_name, more=tuple(more))


def kind_of(mime: str, name: str) -> str:
    """photo | voice | file. 메신저가 형식을 말하지 않으면 확장자로 가린다."""
    mime, suffix = mime.split(";")[0].strip().lower(), safe_suffix(name)
    if mime in _PHOTO_TYPES or (not mime and suffix in _PHOTO_SUFFIXES):
        return "photo"
    # 디스코드는 m4a 를 video/mp4 라고 한다(2026-12-24). 음성은 확장자도 본다.
    return "voice" if mime.startswith("audio/") or suffix in _VOICE_SUFFIXES else "file"


def safe_suffix(name: str) -> str:
    """이름의 확장자. 짧은 영문자와 숫자가 아니면 빈 문자열."""
    suffix = os.path.splitext(name)[1].lower()
    return suffix if _SUFFIX.fullmatch(suffix) else ""


@contextmanager
def private_file(path: Path):
    """0600 임시 파일에 다 쓴 뒤 제자리에 놓는다. 쓰다 실패하면 남기지 않는다."""
    fd, temp = tempfile.mkstemp(dir=str(path.parent), prefix=".part-")
    try:
        with os.fdopen(fd, "wb") as handle:
            yield handle
        os.replace(temp, path)
    except BaseException:
        os.unlink(temp)
        raise


def save(response: Any, target: Path, limit: int) -> None:
    expected = response.headers["Content-Length"]
    size = 0
    with private_file(target) as handle:
        for chunk in iter(lambda: response.read(65536), b""):
            size += len(chunk)
            if size > limit:
                raise TooBig
            handle.write(chunk)
        # 나눠 읽으면 http.client 는 중간에 끊긴 것을 알려 주지 않는다.
        if expected is not None and size != int(expected):
            raise http.client.IncompleteRead(b"")


def _origin(url: str) -> Optional[Tuple[str, str, Optional[int]]]:
    """어느 서버인지. 계정이 붙은 주소와 읽을 수 없는 주소는 None 이라 어느 서버와도 같지 않다."""
    try:
        parts = urllib.parse.urlsplit(url)
        port = parts.port
    except ValueError:
        return None
    if parts.scheme not in ("https", "http") or not parts.hostname or "@" in parts.netloc:
        return None
    return parts.scheme, parts.hostname, port


def is_socket_of(url: Any, domain: str) -> bool:
    """wss 로 그 메신저의 공식 도메인에 가는 주소인지. 웹소켓의 첫 인사에는 토큰이나 입장표가 실린다."""
    try:
        parts = urllib.parse.urlsplit(url)
        port, host = parts.port, parts.hostname or ""
    except (ValueError, TypeError, AttributeError):
        return False
    return parts.scheme == "wss" and "@" not in parts.netloc and port in (None, 443) and (
        host == domain or host.endswith("." + domain))


def _flood_wait(value: Optional[str]) -> Optional[float]:
    try:
        wait = float(value or RETRY_WAIT)
    except ValueError:
        return RETRY_WAIT
    return max(wait, 0.0) if wait <= MAX_FLOOD_WAIT else None
