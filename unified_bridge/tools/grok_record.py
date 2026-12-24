"""그록이 남기는 대화 기록에서 이번 글의 진행을 읽는다.

그록 홈(~/.grok) 아래에 판마다 다른 모양으로 적는다(실제 기록에서 구조만 확인했다).

옛 판(1.0.x)  sessions/<폴더>/<대화>/chat_history.jsonl  줄마다 type 이 있다. 도구를 부르지 않은
              답 줄이 그 글의 마지막 답이다. 옆의 events.jsonl 에 턴의 시작과 끝을 적는다.
새 판(2.0.x)  agent-host/sessions/<대화>/session.sqlite  모든 대화가 여기에 담긴다(grok_store).
              agent-host/projects/<폴더>/agent-transcripts/<대화>/<대화>.jsonl  줄마다 role 이 있다.
              훅을 쓰는 사람에게만 생기고 훅이 돌 때만 적힌다. 앞의 파일이 없을 때만 본다.
              둘 다 끝 표시가 없다. 일하는 중간에도 글만 있는 줄이 나오고, 넣은 글이 한 번 더
              적히기도 한다.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, NamedTuple, Optional, Tuple, Union

from .grok_store import StoredMessages
from .terminal_text import compact

_SESSION_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}")
_IMAGE_CHIP = re.compile(r"\[Image#\d+\]")  # 빈칸을 뺀 글에서 찾는다
_ASK_TOOLS = ("ask_user_question", "AskUserQuestion", "AskQuestion")
_QUERY_OPEN, _QUERY_CLOSE = "<user_query>", "</user_query>"
_USER_STOPS = ("ctrl_c", "esc", "mouse", "dashboard_stop", "send_now")  # 사람이 멈췄다
_MARK_BYTES = 256
_TAIL_BYTES = 262144

Record = Dict[str, Any]


class RecordedQuestion(NamedTuple):
    title: str
    options: Tuple[Tuple[str, str], ...]  # (이름, 설명)
    multi: bool


class Row(NamedTuple):
    """기록 한 줄에서 쓰는 것만. kind 는 prompt | answer | final | work | result."""

    kind: str
    text: str = ""
    asked: Tuple[Tuple[str, Tuple[RecordedQuestion, ...]], ...] = ()  # (도구 호출 번호, 질문들)
    result_of: str = ""
    fresh: bool = False  # 기록을 새로 썼을 때, 전에 없던 줄이라는 것을 안다


def read_session(grok_dir: Path, pid: int) -> str:
    """그 그록 프로세스가 지금 쓰는 대화. 모르면 빈 문자열.

    폴더에서 가장 새 기록을 고르지 않는다. 그래야 다른 창의 기록을 집지 않는다.
    """
    try:
        data = json.loads((grok_dir / "active_sessions.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    found = {
        entry.get("session_id")
        for entry in (data if isinstance(data, list) else [])
        if isinstance(entry, dict) and entry.get("pid") == pid
    }
    if len(found) != 1:
        return ""  # 한 창에 대화를 여러 개 열어 두면 어느 것이 앞에 있는지 알 수 없다
    session_id = found.pop()
    return session_id if isinstance(session_id, str) and _SESSION_ID.fullmatch(session_id) else ""


class Conversation:
    """우리가 넣은 글 하나를 기록에서 따라간다. 글을 넣기 바로 전에 만든다."""

    def __init__(self, grok_dir: Path, session_id: str, prompt: str, photos: Tuple[str, ...] = ()) -> None:
        """photos 는 prompt 에 적은 사진 경로다."""
        self.log = TurnLog(prompt, photos)
        self.turns = TurnEvents(grok_dir, session_id)
        self._grok_dir = grok_dir
        self.session_id = session_id
        self._file = _open(_history_path(grok_dir, session_id))
        prompts = [row.text for row in _rows(self._file.read()[0]) if row.kind == "prompt"]
        self._repeated = bool(prompts) and self.log.is_ours(prompts[-1])

    def follow(self, session_id: str) -> None:
        """새로 쓰인 줄을 읽는다. 그 그록이 다른 대화로 넘어갔으면 따라간다."""
        records, rewritten = self._file.read()
        rows = _rows(records)
        self._feed(self._after_rewrite(rows) if rewritten else rows)
        self.turns.follow()
        session_id = session_id or self.session_id
        path = _history_path(self._grok_dir, session_id)
        if path is None or path == self._file.path:
            return
        moved, known = session_id != self.session_id, self._file.path is not None
        self.session_id = session_id
        self._file = _open(path)
        rows = _rows(self._file.read()[0])
        if moved:
            rows = self._after_move(rows)
        elif known:
            rows = self._after_rewrite(rows)
        self._feed(rows)

    def _feed(self, rows: List[Row]) -> None:
        for row in rows:
            self.log.feed(row)

    def _after_rewrite(self, rows: List[Row]) -> List[Row]:
        """그록이 대화를 줄여 기록을 새로 썼다. 지난 글의 답을 읽지 않게 우리 글 뒤만 본다."""
        places = [index for index, row in enumerate(rows) if row.kind == "prompt"]
        if self.log.started:
            ours = [index for index in places if self.log.is_ours(rows[index].text)]
            return rows[ours[-1] + 1:] if ours else []
        # 바로 앞에 넣은 글도 같은 글이었으면 이번 글이 들어간 것인지 글만 보고는 모른다. 보내자마자 멈춘 글을
        # 다시 보내면 새 판은 앞의 것을 빼고 새로 적는다.
        last = rows[places[-1]] if places else Row("")
        return rows[places[-1]:] if self.log.is_ours(last.text) and (last.fresh or not self._repeated) else []

    def _after_move(self, rows: List[Row]) -> List[Row]:
        """새 대화의 첫 글이 우리 글일 때만 우리 대화다. 옛 대화를 다시 연 것이면 지난 줄은 버린다."""
        first = next((index for index, row in enumerate(rows) if row.kind == "prompt"), None)
        if first is None or not self.log.is_ours(rows[first].text):
            return []
        return rows[first + 1:] if self.log.started else rows[first:]


class TurnLog:
    """우리가 넣은 글 하나의 진행. 기록 줄을 차례로 받는다."""

    def __init__(self, prompt: str, photos: Tuple[str, ...] = ()) -> None:
        self.started = False  # 우리 글이 기록에 들어갔다
        self.first = True  # 우리 글보다 먼저 들어간 다른 글이 없다
        self.closed = False  # 답이 끝났다고 기록이 말한다
        self.replaced = False  # 답이 나오기 전에 다른 글이 들어왔다
        self.answer = ""  # 마지막 답 글. 새 판에서는 중간 글일 수도 있다
        self._photos = tuple(compact(path) for path in photos)
        self._prompt = self._key(prompt)
        self._asked: Dict[str, Tuple[RecordedQuestion, ...]] = {}

    def is_ours(self, text: str) -> bool:
        return self._key(text) == self._prompt

    def _key(self, text: str) -> str:
        """그록은 붙여 넣은 사진 경로를 [Image #1] 로 바꿔 적을 수 있다. 사진이 있으면 그 자리를 뺀다."""
        text = compact(text)
        if self._photos:
            for path in self._photos:
                text = text.replace(path, "")
            text = _IMAGE_CHIP.sub("", text).replace('"', "")
        return text

    @property
    def questions(self) -> Tuple[RecordedQuestion, ...]:
        """아직 답이 없는 질문 카드 하나의 질문들."""
        return next(iter(self._asked.values()), ())

    def feed(self, row: Row) -> None:
        if self.closed or self.replaced:
            return
        if not self.started:
            if row.kind == "prompt":
                self.started = self.is_ours(row.text)
                self.first = self.first and self.started
            return
        if row.kind == "prompt":
            # 새 판은 일하는 중간에 같은 글을 한 번 더 적는 일이 있다. 그때는 아직 우리 턴이다.
            self.closed = bool(self.answer)
            self.replaced = not (self.answer or self.is_ours(row.text))
        elif row.kind == "result":
            self._asked.pop(row.result_of, None)
        else:
            # 새 판은 도구 결과를 적지 않는다. 다음 줄이 나왔으면 앞의 질문은 끝난 것이다.
            self._asked = dict(row.asked)
            self.answer = row.text if row.kind != "work" else ""
            self.closed = row.kind == "final"


class TurnEvents:
    """옛 판의 events.jsonl. 글을 넣을 때 이미 열린 턴이 있으면 어느 턴인지 몰라서 읽지 않는다."""

    def __init__(self, grok_dir: Path, session_id: str) -> None:
        self.outcome = ""  # 마지막 턴이 끝난 까닭. 도는 중이면 빈 문자열
        self.stopped = False  # 사람이 멈췄다
        self._waiting: Optional[float] = None
        self._pending = 0
        self._grok_dir = grok_dir
        self.session_id = session_id
        self._file = self._find()
        self._off = self._file.path is not None and _turn_open(self._file.path)
        self._file.skip_to_end()

    def _find(self) -> _JsonLines:
        return _JsonLines(_newest(self._grok_dir.glob("sessions/*/%s/events.jsonl" % self.session_id)))

    def waited(self) -> float:
        """도구를 써도 되는지 사람에게 묻고 기다린 초. 묻고 있지 않으면 0."""
        return 0.0 if self._waiting is None else time.monotonic() - self._waiting

    def follow(self) -> None:
        if self._off:
            return
        if self._file.path is None:
            self._file = self._find()  # 새 대화의 파일은 늦게 생긴다
        for record in self._file.read()[0]:
            kind = record.get("type")
            if kind == "turn_started":
                self.outcome, self.stopped, self._pending = "", False, 0
            elif kind == "turn_ended":
                self.outcome, self._pending = str(record.get("outcome") or "unknown"), 0
                context = record.get("cancellation_context")
                trigger = context.get("trigger") if isinstance(context, dict) else None
                self.stopped = self.outcome == "cancelled" and trigger in _USER_STOPS
            elif kind == "permission_requested":
                self._pending += 1
            elif kind == "permission_resolved":
                self._pending = max(0, self._pending - 1)
        if not self._pending:
            self._waiting = None
        elif self._waiting is None:
            self._waiting = time.monotonic()


class _JsonLines:
    """줄마다 JSON 하나인 파일을 이어 읽는다."""

    def __init__(self, path: Optional[Path]) -> None:
        self.path = path
        self._offset = 0
        self._mark = b""  # 읽은 자리 바로 앞의 글자들. 달라졌으면 파일을 새로 쓴 것이다

    def skip_to_end(self) -> None:
        try:
            with self.path.open("rb") as handle:  # type: ignore[union-attr]
                size = handle.seek(0, 2)
                start = max(0, size - _TAIL_BYTES)
                handle.seek(start)
                self._advance(start, handle.read(size - start))
        except (OSError, AttributeError):
            pass

    def read(self) -> Tuple[List[Record], bool]:
        """(새로 쓰인 줄, 파일을 새로 썼는가). 덜 쓰인 마지막 줄은 다음에 다시 읽는다."""
        if self.path is None:
            return [], False
        try:
            with self.path.open("rb") as handle:
                handle.seek(self._offset - len(self._mark))
                rewritten = handle.read(len(self._mark)) != self._mark
                if rewritten:
                    self._offset, self._mark = 0, b""
                    handle.seek(0)
                data = handle.read()
        except OSError:
            return [], False
        records = []
        for line in data[:self._advance(self._offset, data)].split(b"\n"):
            try:
                record = json.loads(line.decode("utf-8"))
            except ValueError:
                continue
            if isinstance(record, dict):
                records.append(record)
        return records, rewritten

    def _advance(self, start: int, data: bytes) -> int:
        """start 에서 읽은 data 가운데 다 쓰인 줄까지 읽은 것으로 친다. 그 길이를 돌려준다."""
        done = data.rfind(b"\n") + 1
        if done:
            self._offset = start + done
            self._mark = (self._mark + data[:done])[-_MARK_BYTES:]
        return done


def _open(path: Optional[Path]) -> Union[_JsonLines, StoredMessages]:
    return StoredMessages(path) if path is not None and path.suffix == ".sqlite" else _JsonLines(path)


def _history_path(grok_dir: Path, session_id: str) -> Optional[Path]:
    """옛 판에서 만든 대화는 새 판에서 이어 열어도 옛 파일에 적는다. 그래서 두 곳을 다 본다."""
    old = grok_dir.glob("sessions/*/%s/chat_history.jsonl" % session_id)
    new = [grok_dir / "agent-host" / "sessions" / session_id / "session.sqlite"]
    if not new[0].is_file():
        pattern = "agent-host/projects/*/agent-transcripts/%s/%s.jsonl" % (session_id, session_id)
        new = list(grok_dir.glob(pattern))
    return _newest([*old, *new])


def _newest(paths: Iterable[Path]) -> Optional[Path]:
    """같은 대화의 기록이 두 곳에 있을 때 지금 쓰는 쪽. 빈 파일은 아직 쓰지 않은 것이다."""
    found = []
    for path in paths:
        try:
            state = path.stat()
        except OSError:
            continue
        if state.st_size:
            found.append((max(state.st_mtime, _wal_time(path)), str(path), path))
    return max(found)[2] if found else None


def _wal_time(path: Path) -> float:
    """SQLite 는 새로 쓴 것을 옆의 -wal 파일에 먼저 담는다."""
    try:
        return path.with_name(path.name + "-wal").stat().st_mtime if path.suffix == ".sqlite" else 0.0
    except OSError:
        return 0.0


def _turn_open(path: Path) -> bool:
    """마지막으로 적힌 턴이 끝나지 않았는가."""
    try:
        with path.open("rb") as handle:
            handle.seek(max(0, handle.seek(0, 2) - _TAIL_BYTES))
            data = handle.read()
    except OSError:
        return False
    return data.rfind(b'"turn_started"') > data.rfind(b'"turn_ended"')


def _rows(records: List[Record]) -> List[Row]:
    return [row for row in map(_row, records) if row is not None]


def _row(record: Record) -> Optional[Row]:
    old = "type" in record
    kind = record.get("type") if old else record.get("role")
    if kind == "tool_result":
        return Row("result", result_of=str(record.get("tool_call_id") or ""))
    message = record if old else record.get("message")
    if not isinstance(message, dict) or kind not in ("user", "assistant"):
        return None
    content = message.get("content")
    blocks = [block for block in content if isinstance(block, dict)] if isinstance(content, list) else []
    text = content if isinstance(content, str) else "\n\n".join(
        block["text"] for block in blocks if block.get("type") == "text" and isinstance(block.get("text"), str)
    )
    if kind == "user":
        # 사람이 넣은 글만 이 꼬리표를 쓴다. 그록이 끼워 넣은 줄은 꼬리표가 없거나 까닭이 적혀 있다.
        start, end = text.find(_QUERY_OPEN), text.rfind(_QUERY_CLOSE)
        if record.get("synthetic_reason") or not 0 <= start < end:
            return None
        return Row("prompt", text[start + len(_QUERY_OPEN):end], fresh=record.get("fresh") is True)
    calls = record.get("tool_calls") if old else [block for block in blocks if block.get("type") == "tool_use"]
    calls = [call for call in calls if isinstance(call, dict)] if isinstance(calls, list) else []
    if calls:
        asked = tuple(
            (str(call.get("id") or ""), _questions(call.get("arguments", call.get("input"))))
            for call in calls if call.get("name") in _ASK_TOOLS
        )
        return Row("work", asked=tuple(pair for pair in asked if pair[1]))
    if not text.strip():
        return None
    return Row("final" if old else "answer", text.strip())


def _questions(payload: Any) -> Tuple[RecordedQuestion, ...]:
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except ValueError:
            return ()
    raw = payload.get("questions") if isinstance(payload, dict) else None
    questions = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        title = item.get("question") or item.get("prompt")
        if not isinstance(title, str):
            continue
        choices = item.get("options")
        options = tuple(
            (option["label"], str(option.get("description") or ""))
            for option in (choices if isinstance(choices, list) else [])
            if isinstance(option, dict) and isinstance(option.get("label"), str)
        )
        multi = any(item.get(name) is True for name in ("multi_select", "multiSelect", "allow_multiple"))
        questions.append(RecordedQuestion(title, options, multi))
    return tuple(questions)
