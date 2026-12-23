"""코덱스가 남기는 대화 기록에서 우리가 넣은 글의 턴을 찾아 따라간다.

sessions/<해>/<달>/<날>/rollout-<때>-<대화>.jsonl   줄마다 type 과 payload 가 있고, 끝에 덧붙이기만 한다.
코덱스 0.178.0 과 0.180.0 이 적는 것(진짜 프로그램을 돌려 확인했다):

- 넣은 글과 답은 item_completed 의 UserMessage 와 AgentMessage 다. 줄마다 turn_id 가 있다.
- 턴은 task_complete 나 turn_aborted 로 끝난다. 마지막 답은 task_complete 에 한 번 더 적힌다. 오류로 끝나면
  답 대신 error 가 있다.
- 기다리지 않는 질문은 AgentMessage 에 questions 를 붙여 적는다. 답이라는 표시(final_answer)가 있지만 답이 아니다.
- 허가를 기다리는 것은 적지 않는다.

코덱스 창 여러 개가 서버 하나를 같이 쓰고 그 서버가 기록을 쓴다. 그래서 창의 프로세스를 봐도 어느 기록인지
알 수 없다. 넣은 글이 어느 기록에 새로 적히는지를 보고 정한다.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

# 줄마다 JSON 인 기록을 읽는 법과 질문의 모양은 그록과 같다.
from .grok_record import Record, RecordedQuestion, _JsonLines, _questions
from .terminal_text import compact

_ASK_TOOL = "request_user_input"


@dataclass
class TurnLog:
    """우리가 넣은 글 하나의 진행. 기록 줄을 차례로 받는다."""

    turn_id: str
    answer: str = ""
    ended: str = ""  # success | error | usage_limit_exceeded | interrupted | 모르는 값
    _asked: Dict[str, Tuple[RecordedQuestion, ...]] = field(default_factory=dict)

    @property
    def questions(self) -> Tuple[RecordedQuestion, ...]:
        """아직 답이 없는 질문들."""
        return next(iter(self._asked.values()), ())

    def feed(self, record: Record) -> None:
        payload = _payload(record)
        if self.ended:
            return
        if record.get("type") == "response_item":
            self._on_tool(payload)
        elif record.get("type") != "event_msg" or payload.get("turn_id") != self.turn_id:
            return
        elif payload.get("type") == "item_completed":
            self._on_item(_dict(payload.get("item")))
        elif payload.get("type") == "turn_aborted":
            self.ended = str(payload.get("reason") or "unknown")
        elif payload.get("type") == "task_complete":
            last, error = payload.get("last_agent_message"), payload.get("error")
            if isinstance(last, str) and last.strip():
                self.answer, self.ended = last, "success"
            elif error:
                # 오류 글은 읽지 않는다. 까닭 코드만 본다.
                limited = _dict(error).get("codex_error_info") == "usage_limit_exceeded"
                self.ended = "usage_limit_exceeded" if limited else "error"
            else:
                self.ended = "success"

    def _on_item(self, item: Record) -> None:
        if item.get("type") == "UserMessage":
            self._asked.pop("", None)  # 기다리지 않는 질문의 답은 새 글로 들어온다
        elif item.get("type") == "AgentMessage":
            if item.get("questions"):
                self._ask("", _async_questions(item["questions"]))
            elif item.get("phase") != "commentary":
                self.answer = _text(item)

    def _on_tool(self, payload: Record) -> None:
        call = str(payload.get("call_id") or "")
        if payload.get("type") == "function_call" and payload.get("name") == _ASK_TOOL and call:
            self._ask(call, _questions(payload.get("arguments")))
        elif payload.get("type") == "function_call_output" and call:
            self._asked.pop(call, None)

    def _ask(self, call: str, questions: Tuple[RecordedQuestion, ...]) -> None:
        if questions:
            self._asked[call] = questions


class Conversation:
    """우리가 넣은 글 하나를 기록에서 찾는다. 글을 넣기 바로 전에 만든다."""

    def __init__(self, codex_dir: Path, prompt: str) -> None:
        self.log: Optional[TurnLog] = None  # 아직 못 찾았으면 None
        self._sessions = codex_dir / "sessions"
        self._prompt = compact(prompt)
        self._since = time.time()
        self._before = dict(self._sizes())
        self._files: Dict[str, _Grown] = {}  # 글을 넣은 뒤에 늘어난 기록
        self._file: Optional[_Grown] = None

    def follow(self) -> None:
        """새로 쓰인 줄을 읽는다."""
        if self.log is None:
            self._find()
        elif self._file is not None:
            self._feed(self._file.read()[0])

    def _feed(self, records: List[Record]) -> None:
        for record in records:
            self.log.feed(record)  # type: ignore[union-attr]

    def _find(self) -> None:
        found = []
        for path, size in self._sizes():
            before = self._before.get(path, 0)
            if size <= before:
                continue
            grown = self._files.setdefault(path, _Grown(Path(path), before))
            grown.rows += grown.read()[0]
            for index, record in enumerate(grown.rows):
                if self._is_ours(record) and not _is_helper(path):
                    found.append((grown, index, str(_payload(record).get("turn_id") or "")))
                    break
        if len(found) != 1:
            return  # 같은 글이 두 창에 한꺼번에 들어가면 어느 것이 우리 것인지 알 수 없다
        [(self._file, index, turn_id)] = found
        self.log = TurnLog(turn_id)
        self._feed(self._file.rows[index + 1:])
        self._files = {}

    def _is_ours(self, record: Record) -> bool:
        payload = _payload(record)
        item = _dict(payload.get("item"))
        return (
            payload.get("type") == "item_completed"
            and item.get("type") == "UserMessage"
            and compact(_text(item)) == self._prompt
            and _written_at(record) >= self._since - 0.001  # 기록은 1000분의 1초 아래를 버린다
        )

    def _sizes(self) -> Iterator[Tuple[str, int]]:
        """코덱스가 압축해 둔 옛 기록(.zst)은 다시 열 때 풀어서 쓰므로 보지 않는다."""
        for path in self._sessions.glob("*/*/*/rollout-*.jsonl"):
            try:
                yield str(path), path.stat().st_size
            except OSError:
                continue


class _Grown(_JsonLines):
    """앞의 offset 바이트는 이미 있던 줄이라 건너뛴다."""

    def __init__(self, path: Path, offset: int) -> None:
        super().__init__(path)
        self._offset = offset
        self.rows: List[Record] = []


def _is_helper(path: str) -> bool:
    """코덱스가 일을 나눠 맡긴 하위 대화나, 글 하나만 처리하는 codex exec 의 기록인가."""
    try:
        with open(path, encoding="utf-8") as handle:
            source = _payload(json.loads(handle.readline())).get("source")
    except (OSError, ValueError, AttributeError):
        return True
    return source == "exec" or isinstance(source, dict)


def _written_at(record: Record) -> float:
    try:
        return datetime.fromisoformat(str(record.get("timestamp")).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def _dict(value: Any) -> Record:
    return value if isinstance(value, dict) else {}


def _payload(record: Record) -> Record:
    return _dict(record.get("payload"))


def _text(item: Record) -> str:
    """UserMessage 는 text, AgentMessage 는 Text 라고 적는다."""
    content = item.get("content")
    return "\n\n".join(
        block["text"] for block in (content if isinstance(content, list) else [])
        if isinstance(block, dict) and str(block.get("type")).lower() == "text" and isinstance(block.get("text"), str)
    )


def _async_questions(raw: Any) -> Tuple[RecordedQuestion, ...]:
    questions = []
    for item in raw if isinstance(raw, list) else []:
        if isinstance(item, dict) and isinstance(item.get("title"), str):
            options = item.get("options")
            labels = [label for label in (options if isinstance(options, list) else []) if isinstance(label, str)]
            questions.append(RecordedQuestion(item["title"], tuple((label, "") for label in labels), False))
    return tuple(questions)
