"""상태 폴더(0700)와 상태 파일(0600)."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path


def ensure_private_dir(path: Path) -> Path:
    """폴더를 만들고 0700 으로 맞춘다. 윈도에서는 권한 비트가 먹지 않는다."""
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(path, 0o700)
    return path


class SeenNonces:
    """처리한 업데이트 id. 재시작 뒤에도 같은 id 를 다시 처리하지 않게 파일에 남긴다.

    깨진 파일은 ValueError 다. 빈 기록으로 시작하면 옛 글을 도구에 또 넣을 수 있다.
    """

    def __init__(self, path: Path, limit: int = 2000) -> None:
        self._path = path
        self._limit = limit
        self._nonces: dict[str, None] = {}
        if path.exists():
            self._nonces = dict.fromkeys(json.loads(path.read_text(encoding="utf-8")))

    def add(self, nonce: str) -> bool:
        """처음 보는 id 면 파일에 적고 True, 이미 본 id 면 False."""
        if nonce in self._nonces:
            return False
        self._nonces[nonce] = None
        while len(self._nonces) > self._limit:
            del self._nonces[next(iter(self._nonces))]
        self._write()
        return True

    def __contains__(self, nonce: str) -> bool:
        return nonce in self._nonces

    def _write(self) -> None:
        # mkstemp 는 umask 와 상관없이 0600 으로 만든다.
        fd, temp = tempfile.mkstemp(dir=str(self._path.parent), prefix=".seen-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(list(self._nonces), handle)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp, self._path)
        except BaseException:
            os.unlink(temp)
            raise
