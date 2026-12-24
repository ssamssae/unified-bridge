"""클로드 코드가 남기는 대화 기록(jsonl)에서 이번 글의 진행을 읽는다.

기록 줄의 모양은 2.1.35x 실제 기록에서 셌다. 답의 마지막 글 줄(stop_reason=end_turn) 뒤에
`system/stop_hook_summary` 와 `system/turn_duration` 이 온다. 생각 줄과 글 줄은 message.id 가
같고 stop_reason 도 같아서, 생각 줄만 보고 끝났다고 하면 빈 답이 나간다.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, NamedTuple, Optional, Set, Tuple

from .claude_screen import Option, compact

_SESSION_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}")
_INTERRUPTED = "[Request interrupted by user"
_ASK = "AskUserQuestion"
# 여러 줄을 붙여 넣으면 클로드가 기록에 이 꼬리표를 씌운다(2.1.330~2.1.353 실제 기록에서 확인).
_PASTE_TAG = re.compile(r'</?pasted_content id="[A-Za-z0-9_-]+">')


class RecordedQuestion(NamedTuple):
    title: str
    options: Tuple[Option, ...]
    multi: bool


class Call(NamedTuple):
    """도구 호출 하나."""

    tool: str
    payload: Dict[str, Any]
    folder: str  # 그때 클로드의 셸이 있던 폴더


class Session(NamedTuple):
    id: str
    status: str  # idle | busy | … 옛 판은 적지 않아서 빈 문자열


def read_session(projects_dir: Path, pid: int) -> Optional[Session]:
    """그 클로드 프로세스가 지금 쓰는 대화.

    클로드는 프로세스마다 `~/.claude/sessions/<pid>.json` 을 쓴다. 폴더에서 가장 새 기록을
    고르지 않고 이 파일만 믿는다. 그래야 다른 창의 기록을 집지 않는다.
    """
    path = projects_dir.parent / "sessions" / ("%d.json" % pid)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("pid") != pid:
        return None
    session_id = data.get("sessionId")
    if not isinstance(session_id, str) or not _SESSION_ID.fullmatch(session_id):
        return None
    status = data.get("status")
    return Session(session_id, status if isinstance(status, str) else "")


class Transcript:
    """기록 파일 하나를 앞에서부터 이어 읽는다. 파일은 첫 글이 들어간 뒤에야 생길 수 있다."""

    def __init__(self, projects_dir: Path, session_id: str) -> None:
        self.session_id = session_id
        self._projects_dir = projects_dir
        self._path: Optional[Path] = None
        self._offset = 0

    def skip_to_end(self) -> None:
        path = self._find()
        self._offset = path.stat().st_size if path is not None else 0

    def read(self) -> List[Dict[str, Any]]:
        """새로 쓰인 줄. 덜 쓰인 마지막 줄과 깨진 마지막 줄은 남겨 두고 다음에 다시 읽는다."""
        path = self._find()
        if path is None:
            return []
        try:
            with path.open("rb") as handle:
                if handle.seek(0, 2) < self._offset:
                    self._offset = 0
                handle.seek(self._offset)
                data = handle.read()
        except OSError:
            return []
        records = []
        done = position = 0
        while True:
            end = data.find(b"\n", position)
            if end < 0:
                break
            try:
                record = json.loads(data[position:end].decode("utf-8"))
            except ValueError:
                record = None  # 뒤에 멀쩡한 줄이 있으면 영영 깨진 줄이라 건너뛴다
            position = end + 1
            if record is not None:
                done = position
                if isinstance(record, dict):
                    records.append(record)
        self._offset += done
        return records

    def agent_calls(self) -> Tuple[List[Call], bool]:
        """하위 에이전트들이 부르고 아직 결과가 없는 도구와, 답을 받는 중이라 아직 적지 않은 에이전트가 있는가.

        에이전트마다 기록 파일이 따로 있다. 클로드는 답을 끝까지 받은 뒤에야 그 안의 도구 호출을 적는다.
        """
        path = self._find()
        calls: List[Call] = []
        writing = False
        for log in sorted(path.with_suffix("").glob("subagents/**/*.jsonl")) if path is not None else ():
            waiting: Dict[Any, Call] = {}
            last = ""
            try:
                lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                continue
            for line in lines:
                try:
                    record = json.loads(line)
                except ValueError:
                    continue
                message = record.get("message") if isinstance(record, dict) else None
                last = str(record.get("type")) if isinstance(message, dict) else last
                for block in _blocks(message) if isinstance(message, dict) else ():
                    if block.get("type") == "tool_use":
                        waiting[block.get("id")] = _call(block, record)
                    elif block.get("type") == "tool_result":
                        waiting.pop(block.get("tool_use_id"), None)
            calls += waiting.values()
            writing = writing or last == "user" and not waiting
        return calls, writing

    def _find(self) -> Optional[Path]:
        """작업 폴더가 바뀌면 클로드가 기록을 다른 프로젝트 폴더로 옮긴다."""
        if self._path is None or not self._path.exists():
            found = list(self._projects_dir.glob("*/%s.jsonl" % self.session_id))
            self._path = max(found, key=lambda path: path.stat().st_mtime) if found else None
        return self._path


class TurnLog:
    """우리가 넣은 글 하나의 진행. 기록 줄을 차례로 받는다."""

    def __init__(self, prompt: str, since: float) -> None:
        self.started = False  # 우리 글이 기록에 들어갔다
        self.closed = False  # 이 글의 답이 끝났다고 기록이 말한다
        self.failed = False  # 클로드가 답 대신 오류를 남겼다
        self.interrupted = False  # 컴퓨터에서 멈췄다
        self.replaced = False  # 새 대화에 다른 글이 들어왔다
        self.answered = 0  # 답이 들어간 질문 수
        self.refused = 0  # 취소되거나 거절된 질문 수
        self.folder = ""  # 클로드의 셸이 지금 있는 폴더. 모르면 빈 문자열
        self.finished = 0  # 결과가 온 도구 호출의 수. 똑같은 허가 창이 다시 떴는지 가릴 때 쓴다
        self.calls: Dict[str, Call] = {}  # 적힌 도구 호출 전부
        self._done: Set[str] = set()
        self._prompt = _typed(prompt)
        self._since = since
        self._seen: Set[str] = set()
        self._asked: Dict[str, Tuple[RecordedQuestion, ...]] = {}
        self._message = ""
        self._texts: List[str] = []
        self._stop = ""

    @property
    def ended(self) -> bool:
        """마지막 답이 도구 호출이 아니라 끝맺음이다. 뒤에 글 줄이 더 올 수 있다."""
        return self._stop not in ("", "tool_use", "pause_turn")

    @property
    def unmarked(self) -> bool:
        """답 글은 있는데 끝맺음 표시(stop_reason)가 비어 있다. 옛 판이 그렇게 적었다."""
        return bool(self._texts) and not self._stop

    @property
    def text(self) -> str:
        return "\n\n".join(self._texts)

    @property
    def questions(self) -> Tuple[RecordedQuestion, ...]:
        """기록에 있고 아직 답이 없는 질문."""
        for questions in self._asked.values():
            return questions
        return ()

    @property
    def waiting(self) -> List[Call]:
        """적혀 있고 아직 결과가 없는 도구 호출. 허가를 기다리는 동안에는 대개 적혀 있지 않다."""
        return [call for id_, call in self.calls.items() if id_ not in self._done]

    def feed(self, record: Dict[str, Any], new_session: bool = False) -> None:
        if self.closed or self.failed or self.interrupted or self.replaced or record.get("isSidechain"):
            return
        # 새 대화의 기록은 옛 줄을 베껴 시작할 수 있다. 이미 본 줄과 지난 줄을 거른다.
        uuid = record.get("uuid")
        if isinstance(uuid, str):
            if uuid in self._seen:
                return
            self._seen.add(uuid)
        if new_session and _written_at(record) < self._since:
            return
        if isinstance(record.get("cwd"), str):
            self.folder = record["cwd"]
        kind = record.get("type")
        message = record.get("message")
        if kind == "system":
            if record.get("subtype") == "turn_duration" and self.ended:
                self.closed = True
        elif isinstance(message, dict) and kind == "user":
            self._on_user(record, message, new_session)
        elif isinstance(message, dict) and kind == "assistant" and self.started:
            self._on_assistant(record, message)

    def _on_user(self, record: Dict[str, Any], message: Dict[str, Any], new_session: bool) -> None:
        blocks = _blocks(message)
        for block in blocks:
            if block.get("type") == "tool_result":
                self.finished += 1
                self._done.add(str(block.get("tool_use_id")))
            if block.get("type") == "tool_result" and self._asked.pop(block.get("tool_use_id"), None):
                if block.get("is_error"):
                    self.refused += 1
                else:
                    self.answered += 1
        text = "".join(block["text"] for block in blocks
                       if block.get("type") == "text" and isinstance(block.get("text"), str))
        if not text:
            return
        if record.get("isMeta") or record.get("isCompactSummary"):
            self._stop = ""  # 멈춤 훅이 일을 더 시켰다. 앞의 끝맺음은 답이 아니다
        elif _typed(text) == self._prompt:
            self.started = True
        elif not self.started:
            return
        elif text.startswith(_INTERRUPTED):
            self.interrupted = True
        elif self.ended:
            self.closed = True
        elif new_session:
            self.replaced = True

    def _on_assistant(self, record: Dict[str, Any], message: Dict[str, Any]) -> None:
        if record.get("isApiErrorMessage"):
            self.failed = True
            return
        message_id = message.get("id")
        if message_id != self._message:
            self._message = message_id if isinstance(message_id, str) else ""
            self._texts = []
        stop = message.get("stop_reason")
        self._stop = stop if isinstance(stop, str) else ""
        for block in _blocks(message):
            if block.get("type") == "tool_use":
                self.calls[str(block.get("id"))] = _call(block, record)
            if block.get("type") == "text" and isinstance(block.get("text"), str):
                if block["text"].strip():
                    self._texts.append(block["text"].strip())
            elif block.get("type") == "tool_use" and block.get("name") == _ASK:
                questions = _questions(block.get("input"))
                if questions and isinstance(block.get("id"), str):
                    self._asked[block["id"]] = questions


def _typed(text: str) -> str:
    return compact(_PASTE_TAG.sub("", text))


def _blocks(message: Dict[str, Any]) -> List[Dict[str, Any]]:
    content = message.get("content")
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return [block for block in content if isinstance(block, dict)] if isinstance(content, list) else []


def _call(block: Dict[str, Any], record: Dict[str, Any]) -> Call:
    payload, folder = block.get("input"), record.get("cwd")
    return Call(str(block.get("name")), payload if isinstance(payload, dict) else {}, folder if isinstance(folder, str) else "")


def _questions(payload: Any) -> Tuple[RecordedQuestion, ...]:
    raw = payload.get("questions") if isinstance(payload, dict) else None
    questions = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict) or not isinstance(item.get("question"), str):
            continue
        options = tuple(
            Option(option["label"], str(option.get("description") or ""))
            for option in item.get("options") or []
            if isinstance(option, dict) and isinstance(option.get("label"), str)
        )
        questions.append(RecordedQuestion(item["question"], options, item.get("multiSelect") is True))
    return tuple(questions)


def _written_at(record: Dict[str, Any]) -> float:
    raw = record.get("timestamp")
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).timestamp()
    except (AttributeError, ValueError):
        return 0.0
