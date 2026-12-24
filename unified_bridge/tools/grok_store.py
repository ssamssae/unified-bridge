"""새 판 그록(2.0.x)이 대화를 담는 SQLite 파일을 읽는다. 2.0.25 의 실제 파일에서 구조를 확인했다.

agent-host/sessions/<대화>/session.sqlite
  ItemTable      agentHost:sessionManifest 에 지금 상태의 이름이 JSON 으로 있다.
  cursorDiskKV   agentKv:blob:<이름> 마다 상태나 말이 하나씩 있다.

상태는 protobuf 다. 1번 칸이 되풀이되며 주고받은 말의 이름을 차례로 담는다. 4번 칸은 아직 말 목록에 넣지
않은 모델의 말이다. 답을 기다리는 질문 카드가 여기에 있다. 말은 role 과 content 가 있는 JSON 이다.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any, Dict, Iterator, List, Tuple

MESSAGES, WAITING = 1, 4
_BYTES = 2  # 길이가 앞에 붙는 칸
_FIXED = {1: 8, 5: 4}


class StoredMessages:
    """대화 파일을 읽는 _JsonLines 와 같은 모양으로 준다."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._names: List[bytes] = []
        self._waiting: List[bytes] = []

    def read(self) -> Tuple[List[Dict[str, Any]], bool]:
        """(새로 담긴 말, 앞의 말이 바뀌었는가). 읽지 못하면 다음에 다시 읽는다.

        fresh 는 전에 없던 말이라는 표시다. 넣은 글마다 번호가 달라서 글이 같아도 이름은 다르다.
        """
        try:
            with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
                db.execute("BEGIN")  # 읽는 사이에 그록이 써도 한 시점의 것만 본다
                names, waiting = _state(db)
                rewritten = names[:len(self._names)] != self._names
                new = names[0 if rewritten else len(self._names):]
                records = [
                    dict(record, fresh=name not in self._names)
                    for name in new for record in _records(json.loads(_blob(db, name.hex())))
                ]
            if waiting != self._waiting:
                records += [record for text in waiting for record in _records(json.loads(text))]
        except (sqlite3.Error, ValueError, LookupError, TypeError):
            return [], False
        self._names, self._waiting = names, waiting
        return records, rewritten


def _state(db: sqlite3.Connection) -> Tuple[List[bytes], List[bytes]]:
    row = db.execute("SELECT value FROM ItemTable WHERE key = 'agentHost:sessionManifest'").fetchone()
    name = json.loads(row[0]).get("latestRootBlobIdHex") if row else None
    found = list(fields(_blob(db, name))) if name else []  # 첫 글을 넣기 전에는 상태가 없다
    return [value for number, value in found if number == MESSAGES], [
        value for number, value in found if number == WAITING
    ]


def _blob(db: sqlite3.Connection, name: str) -> bytes:
    row = db.execute("SELECT value FROM cursorDiskKV WHERE key = ?", ("agentKv:blob:" + name,)).fetchone()
    if row is None:
        raise LookupError
    return row[0]


def fields(data: bytes) -> Iterator[Tuple[int, bytes]]:
    """protobuf 한 덩이의 칸 번호와 값. 글자가 든 칸만 준다."""
    at = 0
    while at < len(data):
        tag, at = _number(data, at)
        kind = tag & 7
        if kind == 0:
            _, at = _number(data, at)
            continue
        size, at = _number(data, at) if kind == _BYTES else (_FIXED[kind], at)
        if at + size > len(data):
            raise ValueError
        if kind == _BYTES:
            yield tag >> 3, data[at:at + size]
        at += size


def _number(data: bytes, at: int) -> Tuple[int, int]:
    value = shift = 0
    while True:
        byte = data[at]
        value |= (byte & 127) << shift
        at, shift = at + 1, shift + 7
        if byte < 128:
            return value, at


def _records(message: Dict[str, Any]) -> List[Dict[str, Any]]:
    """대화 파일의 줄 모양으로 바꾼다. 도구 결과는 새 판의 대화 파일에 없어서 옛 판의 모양을 쓴다."""
    role, content = message.get("role"), message.get("content")
    blocks = [block for block in content if isinstance(block, dict)] if isinstance(content, list) else []
    if role == "tool":
        return [{"type": "tool_result", "tool_call_id": block.get("toolCallId")} for block in blocks]
    calls = [
        {"type": "tool_use", "id": block.get("toolCallId"), "name": block.get("toolName"), "input": block.get("args")}
        if block.get("type") == "tool-call" else block
        for block in blocks
    ]
    return [{"role": role, "message": {"content": calls or content}}]
