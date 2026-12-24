"""AI 가 보내겠다고 표시한 파일을 고르고 막는다. 메신저로 나가는 파일은 모두 여기를 지난다.

막으려는 것: 웹이나 문서에 숨은 글이 AI 를 속여 컴퓨터의 비밀 파일을 메신저로 내보내게 하는 일.
그래서 자리와 이름을 AI 의 말이 아니라 진짜 파일로 보고, 복사본을 만들어 그것만 보낸다. 사용자가
허락한 뒤에 원본이 바뀌어도 허락한 내용이 간다.

파일 이름과 자리는 로그에 남기지 않는다.
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import secrets
import shutil
import stat
import unicodedata
from pathlib import Path
from typing import List, NamedTuple, Optional, Sequence, Tuple

from .language import tr
from .state import SeenNonces, ensure_private_dir
from .types import clean_file_name

log = logging.getLogger("unified_bridge.outgoing")

MAX_FILES = 5  # 답 하나에

# 도구마다 똑같다. AI 가 답의 맨 끝에 이 줄만 따로 적었을 때만 보낸다. 알려 주는 것은 화면의 언어 하나지만,
# AI 가 섞어 쓸 수 있어서 읽을 때는 두 언어의 것을 늘 다 받는다.
MARK = '[보내기: "%s"]'
_MARK = re.compile(r'\[(?:보내기|send): ?["“]([^"“”]+)["”]\]', re.IGNORECASE)
_ASKS = re.compile(
    r"파일|사진|그림|이미지|문서|첨부|보내|전송|공유|올려|내려받|다운|엑셀|압축"
    r"|\b(?:files?|photos?|pictures?|images?|documents?|attach(?:ments?)?|send|share|upload|download"
    r"|pdf|excel|xlsx|csv|zip|png|jpg|jpeg)\b",
    re.IGNORECASE,
)

OUTSIDE = "AI 의 작업 폴더와 보내기 폴더 밖에 있는 파일이에요."
LINK_OUT = "작업 폴더 밖을 가리키는 링크예요."
FOLDER_MOVED = "작업 폴더나 보내기 폴더가 링크로 바뀌었거나 옮겨 갔어요. 원래대로 돌려놓고 다시 말해 주세요."
HOME_FOLDER = "AI 의 작업 폴더가 홈 폴더 전체라서 거기서는 보내지 않아요. 보내기 폴더에 넣어 달라고 해 주세요."
HIDDEN = "점으로 시작하는 숨은 파일이나 폴더예요."
KEY_NAME = "이름이 열쇠나 비밀번호 파일처럼 보여요."
KEY_INSIDE = "안에 비밀 열쇠가 들어 있어요."
LOCKED = "나만 읽을 수 있게 잠근 파일(0600)이에요."
TOO_BIG = "이 메신저로는 파일 하나에 %s까지만 보낼 수 있어요."
EMPTY = "빈 파일이에요."
NO_FILE = "그런 파일이 없거나 읽을 수 없어요."
NO_COPY = "보낼 준비를 하지 못했어요. 디스크에 빈 곳이 있는지 봐 주세요."
TOO_MANY = "한 번에 %d개까지만 보내요. 나머지는 다시 말해 주세요."

# 폴더 이름도 본다. _plain 으로 바꾸고 _SPARE 를 떼어 견준다.
_KEY_NAME = re.compile(
    r"id_(?:rsa|dsa|ecdsa|ed25519)\b.*|(?:.*[ ._-])?(?:known_hosts|authorized_keys)|wallet\.dat"
    r"|service[ _-]?account.*\.json|(?:.*[ ._-])?auth\.json|key[34]\.db|logins\.json|login data|[._]netrc|\.?htpasswd"
    r"|(?:.*[ ._-])?tokens?\.(?:json|txt|ya?ml)"
    r"|.*(?:credentials?|secrets?|passwords?|passwd|비밀번호|api[ _-]?keys?|private[ _-]?keys?|kube[ _-]?config)(?![a-z]).*"
    r"|.*\.(?:pem|key|p8|p12|pfx|ppk|jks|keystore|keychain|keychain-db|kdbx?|mobileprovision|tfstate|tfvars)"
    r"|.*\.env(?:\.[a-z0-9_-]+)?"
)
# 폴더 이름으로는 흔해서 파일만 본다.
_KEY_FILE = re.compile(
    r"(?:.*(?:[ ._-]|access|refresh|auth|bot|api))?tokens?"
    r"|(?:.*[ ._-])?cookies(?:\.(?:sqlite|db|txt|json|binarycookies)(?:-wal|-shm)?)?"
)
_SPARE = re.compile(r"(?:[._-](?:bak|backup|old|orig|save|copy|\d+)|~)+$")  # 옮겨 둔 것의 이름 끝
# PGP 는 뒤에 BLOCK 이 더 온다.
_PRIVATE_KEY = re.compile(rb"PRIVATE KEY(?: BLOCK)?-----")


class Item(NamedTuple):
    name: str
    shown: str  # 사용자에게 보일 자리. 작업 폴더나 보내기 폴더부터 적는다
    size: int
    copy: Path  # 보낼 복사본
    digest: str  # 어느 파일의 어느 내용인지


class _Refused(Exception):
    pass


def split_marks(answer: str) -> Tuple[str, List[str]]:
    """답의 맨 끝에 따로 적힌 표시를 떼어 낸다. (남은 글, 표시한 자리들)

    글 가운데나 코드 묶음 안의 것은 설명일 수 있어서 보지 않는다.
    """
    lines = answer.split("\n")
    paths: List[str] = []
    while lines:
        found = _MARK.fullmatch(lines[-1].strip())
        if found:
            paths.insert(0, found.group(1))
        elif lines[-1].strip():
            break
        lines.pop()
    if not paths:
        return answer, []
    return "\n".join(lines), list(dict.fromkeys(paths))


def wants_files(text: str) -> bool:
    """파일을 달라는 말일 수 있는 글. 이런 글에만 보내는 법을 붙인다."""
    return bool(_ASKS.search(text))


def hint(work_dir: str, outbox: str) -> str:
    """AI 에게 보내는 법을 알리는 한 줄. 안내문(docs/files.md)에 이 글을 그대로 적어 둔다."""
    places = tr("작업 폴더(%s)나 보내기 폴더(%s)") % (work_dir, outbox) if work_dir else tr("보내기 폴더(%s)") % outbox
    return (
        tr("[브릿지 안내] 파일을 메신저로 보내려면 답의 맨 끝 줄에 %s 라고만 적으세요. 파일마다 한 줄이에요. "
           "%s 안에 있는 파일만 보낼 수 있어요. 보낼 파일이 없으면 적지 마세요.") % (tr(MARK) % tr("파일 경로"), places)
    )


def size_text(size: int) -> str:
    if size < 1024:
        return tr("%d바이트") % size
    return "%dKB" % (size // 1024) if size < 1024 * 1024 else "%.4gMB" % (size / 1024 / 1024)


class OutgoingFiles:
    """조합 하나의 보내기 폴더(outbox)와, 보낼 복사본을 두는 폴더(outgoing)."""

    def __init__(self, combo_dir: Path, home: Optional[Path] = None, owner: str = "") -> None:
        """owner 는 허락하는 사람이다. 다른 사람이 전에 한 허락은 쓰지 않는다."""
        self.outbox = combo_dir / "outbox"
        self._copies = combo_dir / "outgoing"
        self._state_dir = combo_dir.parent.parent
        self._sent_file = combo_dir / "sent.json"
        self._home = home
        self._owner = "owner:" + hashlib.sha256(owner.encode("utf-8", "surrogatepass")).hexdigest()
        self._sent: Optional[SeenNonces] = None
        # 폴더의 진짜 자리. 보낼 때 풀면, 그사이에 링크로 바뀐 폴더의 건너편을 「안」으로 여기게 된다.
        self._real_outbox = ""
        self._work_dir = self._real_work = ""
        self._too_wide = False  # 작업 폴더가 홈 폴더거나 그 위다

    def prepare(self) -> None:
        """폴더를 만들고, 지난번에 꺼질 때 남은 복사본을 치운다."""
        shutil.rmtree(self._copies, ignore_errors=True)
        if not self.outbox.is_symlink():  # 링크면 건너편의 권한을 바꾸게 된다. 두면 보낼 때 막힌다
            ensure_private_dir(self.outbox)
        ensure_private_dir(self._copies)
        self._real_outbox = os.path.join(os.path.realpath(self.outbox.parent), self.outbox.name)
        try:
            self._sent = SeenNonces(self._sent_file)
        except (OSError, ValueError, TypeError):
            log.warning("sent_file_unreadable")  # 다시 물어보게 될 뿐이다
            self._sent = None
        if self._sent is None or self._owner not in self._sent:
            self._sent_file.unlink(missing_ok=True)
            self._sent = SeenNonces(self._sent_file)
            self._sent.add(self._owner)

    def begin(self, work_dir: str) -> str:
        """일을 맡길 때마다 부른다. 이때의 자리만 작업 폴더로 여긴다. 보내도 되는 폴더면 그대로, 아니면 빈 문자열."""
        self._work_dir = work_dir
        self._real_work = os.path.realpath(work_dir) if work_dir else ""
        self._too_wide = bool(work_dir) and _inside(os.path.realpath(self._home or Path.home()), self._real_work)
        return "" if self._too_wide else work_dir

    def take(self, paths: Sequence[str], work_dir: str, limit: int) -> Tuple[List[Item], List[str]]:
        """(보내도 되는 것의 복사본, 막은 것마다 이름과 까닭 한 줄)."""
        items: List[Item] = []
        refused: List[str] = []
        if work_dir != self._work_dir:
            self.begin(work_dir)
        for path in paths[:MAX_FILES]:
            try:
                items.append(self._take(path, work_dir, limit))
            except _Refused as exc:
                log.info("file_refused")
                refused.append("%s: %s" % (clean_file_name(os.path.basename(path)) or "?", exc))
        if len(paths) > MAX_FILES:
            refused.append(tr(TOO_MANY) % MAX_FILES)
        return items, refused

    def approved(self, item: Item) -> bool:
        """같은 자리의 같은 내용을 전에 허락했는지."""
        return self._sent is not None and item.digest in self._sent

    def approve(self, items: Sequence[Item]) -> None:
        for item in items:
            if self._sent is not None:
                self._sent.add(item.digest)

    def drop(self, items: Sequence[Item]) -> None:
        for item in items:
            shutil.rmtree(item.copy.parent, ignore_errors=True)

    def _take(self, marked: str, work_dir: str, limit: int) -> Item:
        real, shown = self._place(marked, work_dir)
        parts = [_plain(part) for part in shown.split("/")]
        if any(part.startswith(".") for part in parts):
            raise _Refused(tr(HIDDEN))
        bare = [_SPARE.sub("", part) for part in parts]
        if any(map(_KEY_NAME.fullmatch, parts + bare)) or _KEY_FILE.fullmatch(bare[-1]):
            raise _Refused(tr(KEY_NAME))
        data = _read(real, limit)
        # UTF-16 으로 적은 글은 영문자 사이에 0 이 하나씩 끼어 있다.
        if _PRIVATE_KEY.search(data) or _PRIVATE_KEY.search(data.replace(b"\0", b"")):
            raise _Refused(tr(KEY_INSIDE))
        name = clean_file_name(os.path.basename(shown)) or "file"
        copy = self._copies / secrets.token_hex(8) / name
        try:
            copy.parent.mkdir(mode=0o700)
            with open(os.open(copy, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as handle:
                handle.write(data)
        except OSError as exc:
            shutil.rmtree(copy.parent, ignore_errors=True)
            log.warning("copy_failed type=%s", type(exc).__name__)
            raise _Refused(tr(NO_COPY)) from None
        digest = hashlib.sha256(real.encode("utf-8", "surrogateescape") + b"\0" + data).hexdigest()
        return Item(name, "/".join(clean_file_name(part) for part in shown.split("/")), len(data), copy, digest)

    def _place(self, marked: str, work_dir: str) -> Tuple[str, str]:
        """(링크를 다 푼 진짜 자리, 폴더에서부터의 자리)."""
        path = os.path.join(work_dir or str(self.outbox), os.path.expanduser(marked))
        try:
            real = os.path.realpath(path)
        except (OSError, ValueError):
            raise _Refused(tr(NO_FILE)) from None
        outbox, work = self._real_outbox, "" if self._too_wide else self._real_work
        written = os.path.normpath(path)
        for folder, was in ((str(self.outbox), outbox), (work_dir, self._real_work)):
            if folder and _inside(written, folder) and os.path.realpath(folder) != was:
                raise _Refused(tr(FOLDER_MOVED))
        if _inside(real, outbox):
            root = outbox
        elif work and _inside(real, work) and not _inside(real, os.path.realpath(self._state_dir)):
            root = work
        elif self._too_wide and _inside(real, self._real_work):
            raise _Refused(tr(HOME_FOLDER))
        else:
            folders = [(str(self.outbox), outbox), (outbox, outbox)] + ([(work_dir, work), (work, work)] if work else [])
            escapes = any(_inside(written, folder) and not _inside(real, place) for folder, place in folders)
            raise _Refused(tr(LINK_OUT) if escapes else tr(OUTSIDE))
        shown = unicodedata.normalize("NFC", os.path.relpath(real, root).replace(os.sep, "/"))
        if shown == ".":
            raise _Refused(tr(NO_FILE))
        return real, shown


def _plain(name: str) -> str:
    """디스크가 같은 이름으로 보는 것을 하나로 모은다. 맥은 ſecrets 라고 적어도 secrets 를 연다."""
    return unicodedata.normalize("NFKC", unicodedata.normalize("NFKC", name).casefold())


def _inside(path: str, folder: str) -> bool:
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def _read(real: str, limit: int) -> bytes:
    """한 번 연 파일에서 종류와 권한과 크기를 본다. 보는 사이에 다른 파일로 바뀌지 않는다."""
    try:
        # 링크는 이미 다 풀었다. 그사이에 링크로 바뀌었으면 열리지 않는다.
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
        with open(os.open(real, flags), "rb") as handle:
            about = os.fstat(handle.fileno())
            # 검사한 뒤에 중간 폴더가 밖을 가리키는 링크로 바뀌었으면 자리를 다시 풀 때 달라진다.
            if os.path.realpath(real) != real or not os.path.samestat(about, os.stat(real)):
                raise _Refused(tr(NO_FILE))
            if not stat.S_ISREG(about.st_mode):
                raise _Refused(tr(NO_FILE))
            if os.name != "nt" and not about.st_mode & 0o077:
                raise _Refused(tr(LOCKED))
            data = handle.read(limit + 1)
    except (OSError, ValueError):
        raise _Refused(tr(NO_FILE)) from None
    if len(data) > limit:
        raise _Refused(tr(TOO_BIG) % size_text(limit))
    if not data:
        raise _Refused(tr(EMPTY))
    return data
