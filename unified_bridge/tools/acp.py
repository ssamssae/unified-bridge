"""Agent Client Protocol 로 말하는 프로그램을 켜고 JSON 줄을 주고받는다.

표준 입출력으로 한 줄에 JSON 하나씩 오간다. 받는 일과 보내는 일은 뒤 스레드가 하고, 받은 것은 줄에 세워 둔다.
부르는 쪽은 한 스레드에서 messages() 로 꺼내기만 하므로 기다리지 않는다. 로그에는 오간 글을 넣지 않는다.
"""

from __future__ import annotations

import json
import logging
import queue
import subprocess
import threading
from typing import Any, Dict, List, Optional, Sequence

log = logging.getLogger("unified_bridge.acp")

Message = Dict[str, Any]

LEAVE_SECONDS = 5.0  # 입력을 닫은 뒤 스스로 끝나기를 기다리는 시간


class AcpProcess:
    """우리가 켠 프로세스 하나. 끌 때도 이 프로세스만 끈다."""

    def __init__(self, command: Sequence[str], folder: str) -> None:
        """켜지 못하면 OSError."""
        self._process = subprocess.Popen(
            list(command), cwd=folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            start_new_session=True,  # 터미널의 Ctrl+C 는 브릿지만 받는다
        )
        self._received: "queue.Queue[Optional[Message]]" = queue.Queue()
        self._to_send: "queue.Queue[Optional[bytes]]" = queue.Queue()
        self._last_id = 0
        self._leaving = False
        for work in (self._read, self._write):
            threading.Thread(target=work, name="acp", daemon=True).start()

    def request(self, method: str, params: Message) -> int:
        """답을 알아볼 번호."""
        self._last_id += 1
        self._send({"jsonrpc": "2.0", "id": self._last_id, "method": method, "params": params})
        return self._last_id

    def notify(self, method: str, params: Message) -> None:
        self._send({"jsonrpc": "2.0", "method": method, "params": params})

    def reply(self, id_: Any, result: Message) -> None:
        self._send({"jsonrpc": "2.0", "id": id_, "result": result})

    def refuse(self, id_: Any) -> None:
        """모르는 부탁."""
        self._send({"jsonrpc": "2.0", "id": id_, "error": {"code": -32601, "message": "Method not found"}})

    def messages(self) -> List[Optional[Message]]:
        """그사이 받은 것. 기다리지 않는다. None 은 프로그램이 끝났다는 뜻이다."""
        found: List[Optional[Message]] = []
        while True:
            try:
                found.append(self._received.get_nowait())
            except queue.Empty:
                return found

    def leave(self) -> None:
        """입력을 닫아 스스로 끝나게 한다. 기다리지 않는다. 끝나지 않으면 뒤에서 끈다."""
        if not self._leaving:
            self._leaving = True
            self._to_send.put(None)
            threading.Thread(target=self._see_off, name="acp-end", daemon=True).start()

    def kill(self) -> bool:
        """바로 끈다. 꺼진 것을 봤으면 참."""
        self._leaving = True
        self._to_send.put(None)
        self._process.kill()
        try:
            self._process.wait(LEAVE_SECONDS)
        except subprocess.TimeoutExpired:
            return False
        return True

    def _see_off(self) -> None:
        for end in (lambda: None, self._process.terminate, self._process.kill):
            end()
            try:
                self._process.wait(LEAVE_SECONDS)
                return
            except subprocess.TimeoutExpired:
                continue

    def _send(self, message: Message) -> None:
        self._to_send.put(json.dumps(message, ensure_ascii=False).encode("utf-8", "replace") + b"\n")

    def _write(self) -> None:
        pipe = self._process.stdin
        assert pipe is not None
        try:
            for line in iter(self._to_send.get, None):
                pipe.write(line)
                pipe.flush()
        except (OSError, ValueError):
            pass  # 프로그램이 먼저 끝났다. 받는 쪽이 알린다
        try:
            pipe.close()
        except OSError:
            pass

    def _read(self) -> None:
        pipe = self._process.stdout
        assert pipe is not None
        for line in pipe:
            try:
                message = json.loads(line)
            except ValueError:
                log.warning("event=bad_line size=%d", len(line))
                continue
            if isinstance(message, dict):
                self._received.put(message)
        self._received.put(None)
        pipe.close()
