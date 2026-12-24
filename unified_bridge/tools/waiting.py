"""사람을 기다리는 도구 호출을 대화 저장 파일에서 읽는다. 커서와 새 판 그록이 같은 모양으로 담는다.

화면의 카드는 글이 잘리고 줄이 바뀌어 있다. 메신저에 보일 질문과 명령은 여기서 가져오고, 화면과 맞는지 견준다.
커서 2026.12.04 와 그록 2.0.25 의 실제 파일에서 구조를 확인했다. 기다리는 호출은 상태의 4번 칸에 있고,
답을 받으면 말 목록에 도구 결과로 담긴다. 저장 파일의 모양은 grok_store.py 에 적었다.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, NamedTuple, Optional, Tuple

from .grok_store import MESSAGES, WAITING, fields

_RECENT = 40  # 답은 방금 담긴 말에 있다

Answer = Tuple[Tuple[str, ...], str]  # (고른 보기들의 id, 직접 쓴 글)


class Question(NamedTuple):
    id: str
    title: str
    options: Tuple[Tuple[str, str], ...]  # (id, 이름)
    multi: bool

    @property
    def labels(self) -> Tuple[str, ...]:
        return tuple(label for _, label in self.options)


class Call(NamedTuple):
    id: str
    kind: str = ""  # command | edit | delete | fetch. 모르는 도구는 비어 있다
    subject: str = ""  # 명령, 파일 경로, 주소
    questions: Tuple[Question, ...] = ()
    folder: str = ""  # 명령을 돌릴 폴더. 따로 정했을 때만 있다
    change: Tuple[Tuple[str, str], ...] = ()  # 파일을 고칠 때 (이름표, 글). 모르면 비어 있다
    extras: Tuple[Tuple[str, str], ...] = ()  # 그 밖에 넘긴 값 (이름, 값). 샌드박스 밖에서 돌리기, 모두 바꾸기 따위


class Layout(NamedTuple):
    """그 도구의 저장 파일에서 지금 상태의 이름과 덩이를 꺼내는 법."""

    root: Callable[[sqlite3.Connection], str]
    blob: str


def _grok_root(db: sqlite3.Connection) -> str:
    row = db.execute("SELECT value FROM ItemTable WHERE key = 'agentHost:sessionManifest'").fetchone()
    return "agentKv:blob:" + json.loads(row[0])["latestRootBlobIdHex"]


def _cursor_root(db: sqlite3.Connection) -> str:
    row = db.execute("SELECT value FROM meta WHERE key = '0'").fetchone()
    return json.loads(bytes.fromhex(row[0]))["latestRootBlobId"]


GROK = Layout(_grok_root, "SELECT value FROM cursorDiskKV WHERE key = ?")
CURSOR = Layout(_cursor_root, "SELECT data FROM blobs WHERE id = ?")
_KINDS = {
    "Shell": ("command", "command"),
    "Write": ("edit", "path"),
    "StrReplace": ("edit", "path"),
    "Delete": ("delete", "path"),
    "WebFetch": ("fetch", "url"),
}
_CHANGES = {
    "Write": (("쓸 글", "contents"),),
    "StrReplace": (("지울 글", "old_string"), ("넣을 글", "new_string")),
}
# 무엇을 하는지는 바뀌지 않는 값. 설명과 기다리는 시간이다
_HARMLESS = frozenset({"description", "block_until_ms", "timeout", "working_directory"})


class ChatStore:
    """읽지 못하면 None 을 준다. 그때는 메신저에서 답하게 하지 않는다."""

    def __init__(self, path: Path, layout: Layout) -> None:
        self._path = path
        self._layout = layout

    def waiting(self) -> Optional[Tuple[Call, ...]]:
        """아직 결과가 없는 도구 호출들."""
        def read(db: sqlite3.Connection, state: List[Tuple[int, bytes]]) -> Tuple[Call, ...]:
            messages = [json.loads(value) for number, value in state if number == WAITING]
            return tuple(_call(block) for message in messages for block in _blocks(message, "tool-call"))

        return self._read(read)

    def answers(self, call_id: str) -> Optional[Dict[str, Answer]]:
        """그 질문 호출에 들어간 답. 질문 id 마다 하나. 아직 없으면 None."""
        def read(db: sqlite3.Connection, state: List[Tuple[int, bytes]]) -> Optional[Dict[str, Answer]]:
            names = [value.hex() for number, value in state if number == MESSAGES]
            for name in reversed(names[-_RECENT:]):
                message = json.loads(self._blob(db, name))
                if any(block.get("toolCallId") == call_id for block in _blocks(message, "tool-result")):
                    return dict(_answers(message))
            return None

        return self._read(read)

    def _read(self, read: Callable[[sqlite3.Connection, List[Tuple[int, bytes]]], Any]) -> Any:
        try:
            with closing(sqlite3.connect(self._path.as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
                db.execute("BEGIN")  # 읽는 사이에 도구가 써도 한 시점의 것만 본다
                root = db.execute(self._layout.blob, (self._layout.root(db),)).fetchone()[0]
                return read(db, list(fields(root)))
        except (sqlite3.Error, ValueError, LookupError, TypeError, AttributeError):
            return None

    def _blob(self, db: sqlite3.Connection, name: str) -> bytes:
        name = "agentKv:blob:" + name if self._layout is GROK else name
        return db.execute(self._layout.blob, (name,)).fetchone()[0]


def _blocks(message: Dict[str, Any], kind: str) -> List[Dict[str, Any]]:
    content = message.get("content")
    return [block for block in content if isinstance(block, dict) and block.get("type") == kind] \
        if isinstance(content, list) else []


def _call(block: Dict[str, Any]) -> Call:
    name, args = block.get("toolName"), block.get("args")
    if name == "CallDynamicTool" and isinstance(args, dict) and args.get("namespace") == "cursor":
        name, args = args.get("toolName"), args.get("arguments")  # 도구가 제 도구를 한 겹 싸서 부르기도 한다
    call_id = str(block["toolCallId"])
    if not isinstance(args, dict):
        return Call(call_id)
    if name == "AskQuestion":
        return Call(call_id, questions=tuple(_question(item) for item in args["questions"]))
    kind, field = _KINDS.get(str(name), ("", ""))
    subject = args.get(field)
    if not isinstance(subject, str) or not subject.strip():
        return Call(call_id)
    change = tuple((label, args.get(part)) for label, part in _CHANGES.get(str(name), ()))
    known = _HARMLESS | {field} | {part for _, part in _CHANGES.get(str(name), ())}
    extras = tuple((key, value if isinstance(value, str) else json.dumps(value, ensure_ascii=False))
                   for key, value in sorted(args.items()) if key not in known and value not in (None, False, "", [], {}))
    return Call(
        call_id, kind, subject, folder=str(args.get("working_directory") or ""),
        change=change if all(isinstance(text, str) for _, text in change) else (), extras=extras,
    )


def _question(item: Dict[str, Any]) -> Question:
    options = tuple((str(option["id"]), str(option["label"])) for option in item["options"])
    return Question(str(item["id"]), str(item["prompt"]), options, item.get("allow_multiple") is True)


def _answers(message: Dict[str, Any]) -> Iterator[Tuple[str, Answer]]:
    result = message.get("providerOptions", {}).get("cursor", {}).get("highLevelToolCallResult", {})
    output = result.get("output") or result.get("outputDigest") or {}
    for answer in output.get("success", {}).get("answers", []):
        yield str(answer["questionId"]), (
            tuple(str(option) for option in answer.get("selectedOptionIds") or ()), str(answer.get("freeformText") or "")
        )
