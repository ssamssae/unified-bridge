"""커서 프로세스가 무엇을 열어 두었는지 보고, 그 대화의 기록에서 이번 글의 진행을 읽는다.

커서(2026.12.04 까지)가 남기는 것. 실제 파일에서 구조만 확인했다.

chats/<폴더>/<대화>/store.db   커서가 지금 대화의 파일을 열어 둔다. 첫 글을 넣기 전에는 없을 수 있다.
              주고받은 말을 답과 생각으로 나눠 담은 SQLite 파일이다.
projects/<폴더>/agent-transcripts/<대화>/<대화>.jsonl   줄마다 role 이 있다. 턴이 끝나면 마지막에
              {"type": "turn_ended", "status": ...} 를 붙인다.

다음 턴이 시작되면 커서는 끝 표시를 빼고 파일을 처음부터 다시 쓴다. 한 번에 바꿔치기하지 않아서 반만
쓰인 파일이 보일 수 있다. 그래서 늘어난 줄만 읽지 않고, 우리 글이 몇 번째로 나온 같은 글인지로 찾는다.

기록에는 모델의 생각이 답 뒤에 구분 없이 붙기도 한다. 말투로 짐작해 자르지 않고 store.db 와 맞춰 뗀다.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterator, List, Mapping, NamedTuple, Optional, Sequence, Tuple

# 새 판 그록과 줄 모양이 같다.
from .grok_record import RecordedQuestion, Row, _JsonLines, _newest, _row
from .terminal_text import compact

_STORE = re.compile(r"(.*/chats/[^/]+/([A-Za-z0-9][A-Za-z0-9_-]{0,127}))/store\.db")
_GROK_PROGRAM = re.compile(r"(?:agent-host|grok)(?:-[\w.-]+)?")
_IMAGE_CHIP = re.compile(r"\[Image(?:#\d+)?\]")  # 빈칸을 뺀 글에서 찾는다
_HIDDEN_THOUGHT = re.compile(r"(?:\s*\[REDACTED\])+\s*\Z")  # 가려진 생각을 답 뒤에 이렇게 적는다
_NEWEST_BLOBS = 300
_MAX_BLOB_BYTES = 4_000_000


# 프로세스


class Opened(NamedTuple):
    programs: Tuple[str, ...]  # 실행 파일. lsof 는 같이 불러온 라이브러리도 준다
    files: Tuple[str, ...]


def opened_by(
    pid: int, proc_dir: Path, lsof: Sequence[str], timeout: float, cursor_dir: Path
) -> Optional[Opened]:
    """그 프로세스가 열어 둔 것. 알 수 없으면 None. 리눅스는 /proc, 맥은 lsof 로 본다."""
    folder = proc_dir / str(pid)
    if folder.is_dir():
        return _from_proc(folder) or _from_locks(folder, cursor_dir)
    return _from_lsof(pid, lsof, timeout)


def _from_proc(folder: Path) -> Optional[Opened]:
    try:
        program = os.readlink(folder / "exe")
        names = os.listdir(folder / "fd")
    except OSError:
        return None
    files = []
    for name in names:
        try:
            files.append(os.readlink(folder / "fd" / name))
        except OSError:
            continue  # 보는 사이에 닫았다
    return Opened((program,), tuple(files))


def _from_locks(folder: Path, cursor_dir: Path) -> Optional[Opened]:
    """리눅스의 커서는 무엇을 열었는지 못 보게 막는다. 막지 않는 명령줄과 잠금 목록으로 대신 안다.

    SQLite 는 대화를 여는 동안 그 파일에 잠금을 걸어 둔다. /proc/locks 에는 잠근 프로세스와 파일의 번호가 있다.
    """
    try:
        words = (folder / "cmdline").read_bytes().decode("utf-8", "replace").split("\0")
        locks = (folder.parent / "locks").read_text(encoding="utf-8")
    except OSError:
        return None
    # 커서는 제 폴더의 node 에 같은 폴더의 index.js 를 준다.
    programs = tuple(os.path.join(os.path.dirname(word), "node") for word in words if word.endswith("/index.js"))[:1]
    locked = set()
    for line in locks.splitlines():
        parts = line.split()  # 1: POSIX ADVISORY READ 5151 08:30:5645623 128 128
        if len(parts) > 5 and parts[4] == folder.name:
            locked.add(parts[5].rpartition(":")[2])
    return Opened(programs, tuple(str(path) for path in cursor_dir.glob("chats/*/*/store.db") if _inode(path) in locked))


def _inode(path: Path) -> str:
    try:
        return str(path.stat().st_ino)
    except OSError:
        return ""


def _from_lsof(pid: int, lsof: Sequence[str], timeout: float) -> Optional[Opened]:
    try:
        done = subprocess.run(
            tuple(lsof) + ("-nP", "-w", "-p", str(pid), "-Ffn"),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    # 못 본 파일이 하나라도 있으면 다 보고도 1 로 끝난다. 끝난 값 대신 내용으로 가린다.
    programs, files, kind = [], [], ""
    for line in done.stdout.decode("utf-8", "replace").splitlines():
        if line.startswith("f"):
            kind = line[1:]
        elif line.startswith("n"):
            (programs if kind == "txt" else files).append(line[1:])
    return Opened(tuple(programs), tuple(files)) if programs else None


def program_of(programs: Sequence[str]) -> str:
    """cursor | grok | 빈 문자열(모른다).

    cursor-agent 라는 이름이 그록 실행 파일을 가리키는 컴퓨터가 있다. 커서가 설치를 그록과 합치면서
    링크를 바꾼다. 그래서 이름을 보지 않고 실제로 도는 파일을 본다. 커서는 제 폴더의 node 로 돈다.
    """
    for path in programs:
        folder, name = os.path.split(path)
        if name == "node" and all(os.path.isfile(os.path.join(folder, it)) for it in ("index.js", "cursor-agent")):
            return "cursor"
        if _GROK_PROGRAM.fullmatch(name):
            return "grok"
    return ""


def chats_in(files: Sequence[str]) -> Dict[str, str]:
    """열어 둔 대화와 그 store.db 의 경로. 커서가 일을 나눠 맡긴 하위 대화는 뺀다.

    폴더에서 가장 새 기록을 고르지 않는다. 그래야 다른 창의 기록을 집지 않는다.
    """
    found = (_STORE.fullmatch(path) for path in files)
    return {match.group(2): match.group(0) for match in found if match and not _is_helper(match.group(1))}


def _is_helper(folder: str) -> bool:
    try:
        with open(os.path.join(folder, "meta.json"), encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return False
    return isinstance(data, dict) and data.get("isSubagent") is True


# 기록


@dataclass(frozen=True)
class TurnLog:
    """우리가 넣은 글 하나의 진행."""

    started: bool = False  # 우리 글이 기록에 들어갔다
    answer: str = ""
    questions: Tuple[RecordedQuestion, ...] = ()  # 아직 답이 없는 질문 카드
    ended: str = ""  # 끝났다고 기록이 말한다. success | error | aborted | 모르는 값
    replaced: bool = False  # 답이 나오기 전에 다른 글이 들어왔다


class Conversation:
    """우리가 넣은 글 하나를 기록에서 따라간다. 글을 넣기 바로 전에 만든다."""

    def __init__(
        self, cursor_dir: Path, chats: Mapping[str, str], prompt: str, photos: Tuple[str, ...] = ()
    ) -> None:
        """chats 는 하나거나 비어 있다. 비어 있으면 아직 대화를 열지 않은 새 창이다.

        photos 는 prompt 에 적은 사진 경로다.
        """
        self.log = TurnLog()
        self.left = False  # 우리 글을 넣은 뒤에 그 창이 다른 대화로 넘어갔다
        self._cursor_dir = cursor_dir
        self._photos = tuple(compact(path) for path in photos)
        self._prompt = self._key(prompt)
        self._chat, self.store = next(iter(chats.items()), ("", ""))
        self._joined = not chats  # 글을 넣은 뒤에 열린 대화다
        self._file = _JsonLines(None)
        self._rows: List[Row] = []
        self._read()
        self._before = len(self._ours())  # 우리가 넣기 전부터 있던 같은 글의 수

    def aborted_at(self) -> int:
        """기록이 「중단」으로 끝나 있으면 그렇게 적은 때, 아니면 0.

        멈출 때마다 새로 적는다. 앞의 턴도 중단으로 끝났으면 내용은 그대로이고 때만 바뀐다.
        """
        if not (self._rows and self._rows[-1].kind == "end" and self._rows[-1].text == "aborted"):
            return 0
        try:
            return self._file.path.stat().st_mtime_ns if self._file.path else 0
        except OSError:
            return 0

    def answer(self) -> str:
        """받아 둔 답. 뒤에 붙은 생각은 뺀다. 저장 파일을 읽으므로 턴을 끝낼 때만 부른다."""
        return _without_thought(self.log.answer, self.store) if self.log.answer else ""

    def follow(self, chats: Optional[Mapping[str, str]]) -> None:
        """새로 쓰인 줄을 읽는다. chats 는 그 창이 지금 열어 둔 대화이고, 모르면 None 이다."""
        if chats and self._chat not in chats:
            if self.log.started:
                self.left = True
            elif len(chats) == 1:
                [(self._chat, self.store)] = chats.items()
                self._joined, self._before = True, 0
                self._file, self._rows = _JsonLines(None), []
        if self._read():
            self._replay()

    def _read(self) -> bool:
        if self._file.path is None and self._chat:
            pattern = "projects/*/agent-transcripts/%s/%s.jsonl" % (self._chat, self._chat)
            self._file = _JsonLines(_newest(self._cursor_dir.glob(pattern)))  # 새 대화의 파일은 늦게 생긴다
        records, rewritten = self._file.read()
        if rewritten:
            self._rows = []
        self._rows += [row for row in map(_cursor_row, records) if row is not None]
        return bool(records)

    def _replay(self) -> None:
        """우리 글 뒤를 처음부터 다시 본다. 반만 쓰여 우리 글이 안 보이는 동안에는 전에 본 것을 지킨다."""
        ours = self._ours()
        if len(ours) <= self._before:
            return
        start = ours[self._before]
        if self._joined and any(row.kind == "prompt" for row in self._rows[:start]):
            return  # 옛 대화를 다시 연 것이다. 우리 글로 시작하는 대화만 우리 것이다
        self.log = self._progress(self._rows[start + 1:])

    def _progress(self, rows: List[Row]) -> TurnLog:
        answer = ""
        questions: Tuple[RecordedQuestion, ...] = ()
        for row in rows:
            if row.kind == "end":
                return TurnLog(True, answer, ended=row.text)
            if row.kind == "prompt":
                if answer:
                    return TurnLog(True, answer, ended="success")  # 다시 쓰면서 끝 표시가 빠졌다
                if not self._is_ours(row):
                    return TurnLog(True, replaced=True)
                continue
            answer = _HIDDEN_THOUGHT.sub("", row.text) if row.kind == "answer" else ""
            # 도구 결과는 적지 않는다. 다음 줄이 나왔으면 앞의 질문은 끝난 것이다.
            questions = row.asked[0][1] if row.asked else ()
        return TurnLog(True, answer, questions)

    def _ours(self) -> List[int]:
        return [index for index, row in enumerate(self._rows) if self._is_ours(row)]

    def _is_ours(self, row: Row) -> bool:
        return row.kind == "prompt" and self._key(row.text) == self._prompt

    def _key(self, text: str) -> str:
        """커서는 붙여 넣은 사진 경로를 [Image #1] 로 바꾼다. 사진이 있으면 그 자리를 뺀다."""
        text = compact(text)
        if self._photos:
            for path in self._photos:
                text = text.replace(path, "")
            text = _IMAGE_CHIP.sub("", text).replace('"', "")
        return text


def _without_thought(answer: str, store: str) -> str:
    """같은 답을 저장 파일에서 찾아 생각만 뗀다. 못 찾으면 적힌 그대로 둔다."""
    for texts, thoughts in _recent_messages(store):
        thought = _HIDDEN_THOUGHT.sub("", "\n".join(thoughts)).strip()
        if thought and answer.endswith(thought):
            spoken = answer[:-len(thought)]
            if compact(spoken) == compact("".join(texts)):
                return spoken.rstrip()
    return answer


def _recent_messages(store: str) -> Iterator[Tuple[List[str], List[str]]]:
    """최근에 저장한 모델의 말. (답 글들, 생각들)"""
    query = "SELECT data FROM blobs WHERE length(data) < ? ORDER BY rowid DESC LIMIT ?"
    try:
        with closing(sqlite3.connect(Path(store).as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
            blobs = [row[0] for row in db.execute(query, (_MAX_BLOB_BYTES, _NEWEST_BLOBS))]
    except (sqlite3.Error, ValueError):
        return
    for blob in blobs:
        try:
            message = json.loads(blob)
        except (TypeError, ValueError):
            continue  # 말이 아닌 것도 같이 담겨 있다
        content = message.get("content") if isinstance(message, dict) and message.get("role") == "assistant" else None
        parts: Dict[str, List[str]] = {"text": [], "reasoning": []}
        for block in content if isinstance(content, list) else []:
            if isinstance(block, dict) and block.get("type") in parts and isinstance(block.get("text"), str):
                parts[block["type"]].append(block["text"])
        yield parts["text"], parts["reasoning"]


def _cursor_row(record: Dict[str, Any]) -> Optional[Row]:
    if record.get("type") == "turn_ended":
        return Row("end", str(record.get("status") or "unknown"))  # error 칸의 글은 읽지 않는다
    return _row(record)
