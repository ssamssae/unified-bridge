"""프로세스가 죽으면 저절로 풀리는 파일 잠금.

잠금 파일은 지우지 않는다. 지우면 두 프로세스가 서로 다른 파일을 잠글 수 있다.
"""

from __future__ import annotations

import errno
import hashlib
import os
from pathlib import Path
from typing import Optional

from .state import ensure_private_dir

if os.name == "nt":  # 미검증: 윈도에서 돌려 보지 못했다.
    import msvcrt

    def _lock(fd: int) -> None:
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)

else:
    import fcntl

    def _lock(fd: int) -> None:
        # flock 은 연 파일마다 따로 센다. 한 프로세스 안의 두 조합도 서로 막는다.
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)


class FileLock:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._fd: Optional[int] = None

    @property
    def held(self) -> bool:
        return self._fd is not None

    def acquire(self) -> bool:
        """기다리지 않는다. 다른 곳이 쥐고 있으면 False."""
        if self.held:
            return True
        fd = os.open(str(self.path), os.O_RDWR | os.O_CREAT, 0o600)
        try:
            _lock(fd)
        except OSError as exc:
            os.close(fd)
            if exc.errno in (errno.EACCES, errno.EAGAIN):
                return False
            raise
        self._fd = fd
        return True

    def release(self) -> None:
        if self._fd is not None:
            # 파일을 닫으면 운영체제가 잠금을 푼다.
            os.close(self._fd)
            self._fd = None


def session_lock(state_dir: Path, agent_session: str) -> FileLock:
    """같은 AI 세션을 쓰는 조합이 나눠 쓰는 잠금.

    조합들은 state_dir 하나를 같이 써야 한다. agent_session 은 그 컴퓨터에서 하나뿐인
    이름(예: tmux 대상)이어야 한다.
    """
    if not agent_session.strip():
        raise ValueError("agent_session is empty")
    digest = hashlib.sha256(agent_session.encode("utf-8", "surrogatepass")).hexdigest()[:32]
    ensure_private_dir(state_dir)
    return FileLock(ensure_private_dir(state_dir / "locks") / f"{digest}.lock")
