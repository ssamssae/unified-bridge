"""코덱스가 남기는 대화 기록에서 우리가 넣은 글의 턴을 찾아 따라간다.

sessions/<해>/<달>/<날>/rollout-<때>-<대화>.jsonl   줄마다 type 과 payload 가 있고, 끝에 덧붙이기만 한다.
코덱스 0.178.0 과 0.180.0 이 적는 것(진짜 프로그램을 돌려 확인했다):

- 넣은 글과 답은 item_completed 의 UserMessage 와 AgentMessage 다. 줄마다 turn_id 가 있다.
- 턴은 task_complete 나 turn_aborted 로 끝난다. 마지막 답은 task_complete 에 한 번 더 적힌다. 오류로 끝나면
  답 대신 error 가 있다.
- 기다리지 않는 질문은 AgentMessage 에 questions 를 붙여 적는다. 답이라는 표시(final_answer)가 있지만 답이 아니다.
  그 질문의 답은 꼬리표를 단 새 글로 들어온다. 하던 일이 먼저 끝나면 그 글이 새 턴을 연다.
- 허가를 기다리는 것은 적지 않는다. 고칠 파일의 내용과 명령을 실행할 폴더는 도구 호출에 적혀 있다.

코덱스 창 여러 개가 서버 하나를 같이 쓰고 그 서버가 기록을 쓴다. 그래서 창의 프로세스를 봐도 어느 기록인지
알 수 없다. 넣은 글이 어느 기록에 새로 적히는지를 보고 정한다.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterator, List, NamedTuple, Optional, Set, Tuple

# 줄마다 JSON 인 기록을 읽는 법과 질문의 모양은 그록과 같다.
from .grok_record import Record, RecordedQuestion, _JsonLines, _questions
from .terminal_text import compact

_ASK_TOOL = "request_user_input"
_REPLY = re.compile(r"\s*<send_user_message_question_reply>(.*)</send_user_message_question_reply>\s*", re.DOTALL)
# 명령을 부르는 글의 한 칸. 값이 글자 그대로 적힌 것만 읽는다. 변수나 조립한 글은 맞지 않는다.
_FIELD = re.compile(
    r"""\s*["']?(\w+)["']?\s*:\s*"""
    r"""("(?:[^"\\\n]|\\.)*"|'[^'\\\n]*'|`[^`\\$]*`|\d+|true|false|\[[^][]*\])"""
    r"""\s*(,|\}\s*\))"""
)
_COMMAND_FIELDS = {"cmd", "workdir", "sandbox_permissions", "justification", "prefix_rule", "login", "tty",
                   "yield_time_ms", "max_output_tokens"}
_PATCH = re.compile(r"\*\*\* Begin Patch\n(.*?)\n\*\*\* End Patch", re.DOTALL)


class Asked(NamedTuple):
    """아직 답이 없는 질문 하나."""

    call: str
    place: int  # 같은 호출의 몇 번째 질문인가. 0부터 센다
    waits: bool  # 답을 기다리느라 일을 멈췄다
    question: RecordedQuestion


@dataclass
class TurnLog:
    """우리가 넣은 글 하나의 진행. 기록 줄을 차례로 받는다."""

    turn_id: str
    answer: str = ""
    ended: str = ""  # success | error | usage_limit_exceeded | interrupted | 모르는 값
    steps: int = 0  # 끝난 도구의 수. 똑같은 허가 창이 다시 떴는지 가릴 때 쓴다
    asked: List[Asked] = field(default_factory=list)
    sent: Set[Tuple[str, int]] = field(default_factory=set)  # 메신저에서 답했지만 아직 기록에 없는 질문
    _said: str = ""  # 답이 새 턴으로 들어가기 전에 끝난 턴의 답
    given: Dict[Tuple[str, int], str] = field(default_factory=dict)  # 답을 기다리던 질문이 받은 답
    _calls: Dict[str, Tuple[str, str]] = field(default_factory=dict)  # 아직 끝나지 않은 도구의 이름과 넣은 글

    def patches(self) -> List[str]:
        """허락을 기다릴 수 있는 파일 고치기. 코덱스에 준 그대로다."""
        return [found.group(1) for _, text in self._calls.values() for found in _PATCH.finditer(text)]

    def call_of(self, command: str) -> Optional[Tuple[str, str]]:
        """허락을 기다리는 그 명령의 (글자 그대로의 명령, 도는 폴더). command 는 허가 창에 보인 것이다.

        허가 창은 안 보이는 글자를 그리지 않고 폴더도 적지 않는다. 폴더를 따로 정하지 않았으면 빈 문자열이다.
        기록에 똑같은 명령이 없거나 하나로 정해지지 않으면 None 이다.
        """
        found: Set[Tuple[str, str]] = set()
        for name, text in self._calls.values():
            calls = _commands(name, text)
            if calls is None:
                return None
            found |= {call for call in calls if compact(call[0]) == compact(command)}
        return found.pop() if len(found) == 1 else None

    def mark_sent(self, asked: Asked) -> None:
        self.asked = [it for it in self.asked if it != asked]
        if not asked.waits:
            self.sent.add((asked.call, asked.place))

    def feed(self, record: Record) -> None:
        payload = _payload(record)
        if self.sent and payload.get("turn_id") != self.turn_id:
            self._follow_reply(payload)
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
                self.answer, self.ended = "\n\n".join(filter(None, (self._said, last))), "success"
            elif error:
                # 오류 글은 읽지 않는다. 까닭 코드만 본다.
                limited = _dict(error).get("codex_error_info") == "usage_limit_exceeded"
                self.ended = "usage_limit_exceeded" if limited else "error"
            else:
                self.ended = "success"

    def _on_item(self, item: Record) -> None:
        kind = item.get("type")
        if kind == "UserMessage":
            answered = _answered_by(_text(item))
            self.sent -= answered
            self.asked = [it for it in self.asked if (it.call, it.place) not in answered]
        elif kind == "AgentMessage" and item.get("questions"):
            self._ask(str(item.get("id") or ""), False, _async_questions(item["questions"]))
        elif kind == "AgentMessage" and item.get("phase") != "commentary":
            self.answer = _text(item)
        elif kind in ("CommandExecution", "FileChange"):
            self.steps += 1

    def _on_tool(self, payload: Record) -> None:
        kind, call = payload.get("type"), str(payload.get("call_id") or "")
        if kind in ("function_call", "custom_tool_call") and call:
            self._calls[call] = (str(payload.get("name")), str(payload.get("arguments") or payload.get("input") or ""))
            if payload.get("name") == _ASK_TOOL:
                self._ask(call, True, _questions(payload.get("arguments")))
        elif kind in ("function_call_output", "custom_tool_call_output"):
            self.steps += 1
            _, asked_with = self._calls.pop(call, ("", ""))
            self.given.update(_given(call, asked_with, payload.get("output")))
            self.asked = [it for it in self.asked if it.call != call or not it.waits]

    def _ask(self, call: str, waits: bool, questions: Tuple[RecordedQuestion, ...]) -> None:
        self.asked += [Asked(call, place, waits, question) for place, question in enumerate(questions)]

    def _follow_reply(self, payload: Record) -> None:
        """우리가 넣은 답이 새 턴을 열었으면 그 턴으로 옮긴다."""
        item = _dict(payload.get("item"))
        if item.get("type") == "UserMessage" and _answered_by(_text(item)) & self.sent:
            self._said = self.answer if self.ended == "success" else ""
            self.turn_id, self.answer, self.ended = str(payload.get("turn_id") or ""), "", ""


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


def _commands(name: str, text: str) -> Optional[List[Tuple[str, str]]]:
    """부른 명령과 그 폴더들. 글자 그대로 적혀 있지 않거나 모르는 칸이 있는 것이 하나라도 있으면 None."""
    try:
        calls = [json.loads(text)] if name == "exec_command" else [_fields(it) for it in text.split("exec_command")[1:]]
        if any(set(call) - _COMMAND_FIELDS for call in calls):
            return None
        return [(str(call["cmd"]), str(call.get("workdir") or "")) for call in calls]
    except (KeyError, TypeError, ValueError):
        return None


def _fields(text: str) -> Dict[str, str]:
    """「({cmd:"...", workdir:"..."})」로 시작하는 글의 칸들. 읽지 못하는 칸이 있으면 ValueError."""
    start = re.match(r"\s*\(\s*\{", text)
    fields, place, end = {}, start.end() if start else len(text), ","
    while end == ",":
        found = _FIELD.match(text, place)
        if not found:
            raise ValueError("not written out")
        key, value, end = found.groups()
        fields[key] = str(json.loads(value)) if value[0] == '"' else value[1:-1] if value[0] in "'`" else value
        place = found.end()
    return fields


def _given(call: str, asked_with: str, output: Any) -> Dict[Tuple[str, int], str]:
    """질문 카드가 받은 답. 직접 쓴 답은 끝에 붙은 글이다."""
    try:
        ids = [item["id"] for item in json.loads(asked_with)["questions"]]
        answers = json.loads(output)["answers"]
        return {(call, place): str(answers[it]["answers"][-1]).replace("user_note: ", "", 1) for place, it in enumerate(ids)}
    except (IndexError, KeyError, TypeError, ValueError):
        return {}


def _answered_by(text: str) -> Set[Tuple[str, int]]:
    """이 글이 답한 기다리지 않는 질문들. (도구 호출 번호, 몇 번째 질문)"""
    found, answered = _REPLY.fullmatch(text), set()
    try:
        for item in json.loads(found.group(1)) if found else ():
            _, call, place = json.loads(item["questionItemId"])
            answered.add((str(call), int(place)))
    except (KeyError, TypeError, ValueError):
        pass
    return answered


def _async_questions(raw: Any) -> Tuple[RecordedQuestion, ...]:
    questions = []
    for item in raw if isinstance(raw, list) else []:
        if isinstance(item, dict) and isinstance(item.get("title"), str):
            options = item.get("options")
            labels = [label for label in (options if isinstance(options, list) else []) if isinstance(label, str)]
            questions.append(RecordedQuestion(item["title"], tuple((label, "") for label in labels), False))
    return tuple(questions)
