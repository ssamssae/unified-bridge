"""내 컴퓨터의 Ollama·LM Studio 와 말을 주고받는 부품.

받은 사진은 그대로, 파일은 글로 읽어서, 음성은 받아써서 모델에 넣는다. 모델이 이 컴퓨터의 다른
파일을 읽거나 고치지 못하고, 셸을 돌리지 못한다. 주소는 이 컴퓨터(127.0.0.1·localhost·::1)만
받는다. http.client 로 직접 붙어서 시스템 프록시를 타지 않고, 다른 곳으로 넘기는 응답은
따라가지 않는다. 로그에는 대화 본문을 넣지 않는다.
"""

from __future__ import annotations

import base64
import http.client
import json
import logging
import re
import secrets
import socket
import ssl
import threading
import time
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from ..feedback import stuck
from ..language import tr
from ..ports import ALREADY_ENDED, ToolBusy, ToolRefused
from ..types import MEDIA_KINDS, OK, Capabilities, Choice, ErrorResult, FinalResult, PendingResult, Result, ToolResult, Turn
from . import local_files
from .transcribe import Transcriber

log = logging.getLogger("unified_bridge.local_model")

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_LMSTUDIO_URL = "http://127.0.0.1:1234"
DEFAULT_HISTORY_CHARS = 8000
DEFAULT_TIMEOUT = 300.0
STOP_SECONDS = 5.0  # 멈추라고 한 뒤 멈춘 것을 볼 때까지
FILE_CHARS = 12000  # 한 번에 모델에 넣는 파일과 받아쓴 글의 글자 수

SERVER_OFF_TEXT = "로컬 모델 서버가 꺼져 있어요. 이 컴퓨터에서 켜 주세요."
NO_MODEL_TEXT = "서버에 그 모델이 없어요."
NO_MODEL_LIST_TEXT = "서버에 쓸 로컬 모델이 없어요."
MODEL_UNSET_TEXT = "로컬 모델 이름을 정하지 않았어요."
TIMEOUT_TEXT = "로컬 모델이 시간 안에 답하지 않았어요."
EMPTY_TEXT = "로컬 모델이 빈 답을 냈어요."
DISCONNECT_TEXT = "로컬 모델 서버와 연결이 끊겼어요."
REDIRECT_TEXT = "로컬 모델 서버가 다른 주소로 넘겨서 받지 않았어요."
BAD_ADDRESS_TEXT = "로컬 모델 주소는 이 컴퓨터만 쓸 수 있어요."
OUTSIDE_TEXT = "이 모델은 이 컴퓨터 밖(Ollama 의 서버)에서 돌아요. 보낸 글과 사진이 그리로 가요."
NOT_ALLOWED_TEXT = (
    "이 모델은 이제 이 컴퓨터 밖(Ollama 의 서버)에서 돌아요. 허락한 적이 없어서 아무것도 보내지 않아요. "
    "그래도 쓰려면 컴퓨터에서 unified-bridge setup 을 다시 해서 골라 주세요."
)
BLIND_TEXT = "이 모델은 사진을 못 봐요. 같이 쓴 글도 전달하지 않았어요. 컴퓨터에서 "
BLIND_FIX = {
    "ollama": "ollama pull qwen2.5vl:3b 처럼 사진을 보는 모델을 받은 뒤, unified-bridge setup 에서 그 모델을 골라 주세요.",
    "lmstudio": "LM Studio 로 Vision 표시가 있는 모델을 받은 뒤, unified-bridge setup 에서 그 모델을 골라 주세요.",
}
EYES_UNKNOWN_TEXT = "이 모델이 사진을 보는지 서버가 알려 주지 않아서 보내지 않았어요. Ollama 나 LM Studio 를 새 판으로 올려 주세요."
PHOTO_FORMAT_TEXT = "이 사진 형식은 못 읽어요. JPG 나 PNG 로 보내 주세요."
BAD_KIND_TEXT = "이 종류는 로컬 모델에 보낼 수 없어요."
TOO_LONG_TEXT = "글이 길어서 이 모델이 한 번에 읽지 못해요. 나눠서 짧게 보내 주세요."
LONG_ANSWER_TEXT = "※ 답이 너무 길어서 여기까지만 받았어요."
FORGOT_TEXT = "※ 이 모델이 한 번에 읽을 수 있는 길이를 넘어서, 앞에서 나눈 말은 잊었어요."
CUT_TEXT = "%s파일이 길어서 앞의 %s자만 읽었어요. 전체는 %s자예요."
LEFT_OUT_TEXT = "%s파일은 앞의 파일들이 길어서 읽지 못했어요."
NONE_SENT_TEXT = "같이 보낸 것도 전달하지 않았어요."
HEARD_TEXT = "들은 말: 「%s」"
ANSWER_TEXT = "로컬 모델은 질문을 하지 않아서 여기서 답할 수 없어요."
EMPTY_PROMPT_TEXT = "보낼 글이 없어요."
PARSE_TEXT = stuck("로컬 모델 서버의 응답을 읽지 못했어요.")
SERVER_ERROR_TEXT = "로컬 모델 서버가 오류를 냈어요."
TLS_TEXT = "로컬 모델 서버와 보안 연결을 하지 못했어요."
GENERIC_TEXT = stuck("로컬 모델에 문제가 생겼어요.")
STOP_UNSEEN_TEXT = "로컬 모델이 멈췄는지 확인하지 못했어요. 컴퓨터를 확인해 주세요."
STOPPED_LATE_TEXT = "하던 일이 이제 멈췄어요."

_LOOPBACK = frozenset({"127.0.0.1", "localhost", "::1"})
_DEFAULT_URL = {"ollama": DEFAULT_OLLAMA_URL, "lmstudio": DEFAULT_LMSTUDIO_URL}
_CHAT_PATH = {"ollama": "/api/chat", "lmstudio": "/v1/chat/completions"}
_LIST_PATH = {"ollama": "/api/tags", "lmstudio": "/v1/models"}
# 글 없이 사진이나 파일만 왔을 때 대신 묻는 말
ASK_PHOTO = "이 사진에 무엇이 있는지 알려 주세요."
ASK_FILE = "이 파일의 내용을 짧게 정리해 주세요."
_PHOTO_MEMO = "[사진을 보냈다]"
_VOICE_MEMO = 1000  # 더 긴 음성은 이만큼만 기억에 남긴다
_HEARD_SHOWN = 300  # 메신저에 보여 주는 받아쓴 글
_ROOM = 8192  # Ollama 가 한 번에 읽는 길이(토큰)를 늘릴 때의 처음 크기
_MOST_ROOM = 32768  # 더 늘리면 메모리를 많이 쓴다
_MAX_BODY = 2_000_000
_MAX_STREAM = 20_000_000  # 조금씩 오는 답은 낱말마다 한 줄이라 길다
MAX_ANSWER = 200_000  # 답 하나의 글자 수. 같은 말을 끝없이 되풀이하는 모델이 있다. 생각한 글도 센다
_THINK = re.compile(r"<think\b|</think\s*>", re.IGNORECASE)
_DISCONNECT = (
    ConnectionResetError,
    ConnectionAbortedError,
    BrokenPipeError,
    http.client.RemoteDisconnected,
    http.client.BadStatusLine,
    http.client.IncompleteRead,
)


class LocalModelError(ToolRefused):
    """코드 한 낱말과, 사용자에게 보여 줄 고정 문구만 담는다."""

    def __init__(self, code: str, notice: str) -> None:
        super().__init__(code, notice)
        self.code = code


@dataclass(frozen=True)
class _Said:
    """사용자가 한 말 하나. 사진과 긴 글은 다음 것이 올 때까지만 통째로 들고 있는다."""

    text: str
    memo: str  # 기억에 남기는 짧은 글. 기억의 글자 수는 이것으로 센다
    images: Tuple[Tuple[str, str], ...] = ()  # (종류, base64)

    @property
    def heavy(self) -> bool:
        return bool(self.images) or self.text != self.memo


@dataclass
class _Job:
    id: str
    turn: Turn
    result: Optional[ToolResult] = None
    said: Optional[_Said] = None  # 모델에 넣은 것
    parts: List[str] = field(default_factory=list)  # 지금까지 온 답
    heard: str = ""  # 받아쓴 글
    notes: List[str] = field(default_factory=list)  # 답 뒤에 붙여 알리는 말
    stopping: threading.Event = field(default_factory=threading.Event)  # 멈추라고 했다
    late: bool = False  # 멈춘 것을 제때 보지 못해서, 못 봤다고 이미 말했다
    closed: bool = False  # 끝난 까닭이 정해졌다. 이제 멈출 수 없다
    done: threading.Event = field(default_factory=threading.Event)


def _parse_loopback(url: str) -> urllib.parse.SplitResult:
    """이 컴퓨터 주소가 아니면 까닭을 말하고 멈춘다. 요청은 보내지 않는다."""
    parts = urllib.parse.urlsplit(url.strip())
    host = (parts.hostname or "").lower()
    if (
        parts.scheme not in ("http", "https")
        or host not in _LOOPBACK
        or parts.username
        or parts.password
        or parts.fragment
        or parts.query
    ):
        raise LocalModelError("bad_address", tr(BAD_ADDRESS_TEXT))
    return parts


def _strip_think(text: str) -> str:
    """답에 섞인 생각 표시를 뺀다. 남는 글이 없으면 빈 답이다.

    여는 표시부터 닫는 표시까지 뺀다. 여는 표시 없이 닫혔으면 그 앞이 모두 생각이다. 열리고 닫히지
    않았으면 그 뒤가 모두 생각이다. 표시가 아무리 많아도 글을 한 번만 훑는다.
    """
    kept: List[str] = []
    start, opened = 0, -1
    for mark in _THINK.finditer(text):
        if not mark.group().startswith("</"):
            opened = mark.start() if opened < 0 else opened
            continue
        if opened < 0:
            kept.clear()
        else:
            kept.append(text[start:opened])
        start, opened = mark.end(), -1
    kept.append(text[start:opened] if opened >= 0 else text[start:])
    return "".join(kept).strip()


def _decode(raw: bytes) -> dict:
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError):
        raise LocalModelError("bad_response", tr(PARSE_TEXT))
    if not isinstance(data, dict):
        raise LocalModelError("bad_response", tr(PARSE_TEXT))
    return data


def _as_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    raise LocalModelError("bad_response", tr(PARSE_TEXT))


def _model_error(error: object) -> None:
    text = error.get("message") if isinstance(error, dict) else error if isinstance(error, str) else ""
    if isinstance(text, str) and "not found" in text.lower():
        raise LocalModelError("no_model", tr(NO_MODEL_TEXT))
    if isinstance(text, str) and _says_too_long(text):
        raise LocalModelError("too_long", tr(TOO_LONG_TEXT))
    raise LocalModelError("server_error", tr(SERVER_ERROR_TEXT))


def _says_too_long(text: str) -> bool:
    lowered = text.lower()
    return any(words in lowered for words in ("context length", "context size", "context window"))


def _body_says_no_model(raw: bytes) -> bool:
    """200 이 아닌 본문의 error 만 본다. 못 읽으면 거짓이고, 서버 글은 돌려주지 않는다."""
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError):
        return False
    if not isinstance(data, dict) or not isinstance(data.get("error"), dict):
        return False
    error = data["error"]
    code = error.get("code") if isinstance(error.get("code"), str) else ""
    message = error.get("message") if isinstance(error.get("message"), str) else ""
    if code == "model_not_found":
        return True
    lowered = message.lower()
    return "not found" in lowered or "no models loaded" in lowered


def _body_says_too_long(raw: bytes) -> bool:
    """Ollama 의 error 는 글이고 LM Studio 의 error 는 글이거나 묶음이다. 서버 글은 돌려주지 않는다."""
    try:
        error = json.loads(raw.decode("utf-8"))["error"]
    except (UnicodeError, ValueError, KeyError, TypeError):
        return False
    text = error.get("message") if isinstance(error, dict) else error
    return isinstance(text, str) and _says_too_long(text)


def _expect_ok(status: int, raw: bytes) -> None:
    """모델 하나에게 물은 답이 200 이 아니면 까닭을 말하고 멈춘다."""
    if status == 404 or status != 200 and _body_says_no_model(raw):
        raise LocalModelError("no_model", tr(NO_MODEL_TEXT))
    if status != 200 and _body_says_too_long(raw):
        raise LocalModelError("too_long", tr(TOO_LONG_TEXT))
    if status != 200:
        raise LocalModelError("server_error", tr(SERVER_ERROR_TEXT))


def _message(kind: str, said: _Said, whole: bool) -> Dict[str, Any]:
    """whole 이 거짓이면 기억에 남긴 짧은 글만 보낸다."""
    text = said.text if whole else said.memo
    if not (whole and said.images):
        return {"role": "user", "content": text}
    if kind == "ollama":
        return {"role": "user", "content": text, "images": [data for _, data in said.images]}
    pictures = [{"type": "image_url", "image_url": {"url": "data:%s;base64,%s" % image}} for image in said.images]
    return {"role": "user", "content": [{"type": "text", "text": text}, *pictures]}


def _lmstudio_eyes(data: dict, model: str) -> Optional[bool]:
    """LM Studio 의 두 가지 모델 목록에서 그 모델이 사진을 보는지 찾는다. 적혀 있지 않으면 None."""
    rows = data.get("models", data.get("data"))
    for row in rows if isinstance(rows, list) else ():
        if not isinstance(row, dict):
            continue
        loaded = row.get("loaded_instances")
        names = [item.get("id") for item in loaded if isinstance(item, dict)] if isinstance(loaded, list) else []
        if model not in (row.get("key"), row.get("id"), *names):
            continue
        able = row.get("capabilities")
        if isinstance(able, dict) and isinstance(able.get("vision"), bool):
            return able["vision"]
        if row.get("type") in ("vlm", "llm") and "key" not in row:
            return row["type"] == "vlm"
    return None


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def _parse_answer(kind: str, data: dict) -> str:
    if kind == "ollama":
        if "message" not in data and data.get("error"):
            _model_error(data.get("error"))
        message = data.get("message")
        if not isinstance(message, dict):
            raise LocalModelError("bad_response", tr(PARSE_TEXT))
        return _as_text(message.get("content"))
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        if data.get("error"):
            _model_error(data.get("error"))
        raise LocalModelError("bad_response", tr(PARSE_TEXT))
    message = choices[0].get("message")
    if not isinstance(message, dict):
        raise LocalModelError("bad_response", tr(PARSE_TEXT))
    return _as_text(message.get("content"))


def _is_outside(facts: Dict[str, Any]) -> bool:
    """Ollama 의 답에 이 칸이 있으면 이 컴퓨터가 아니라 거기 적힌 서버에서 도는 모델이다."""
    return bool(facts.get("remote_host") or facts.get("remote_model"))


def _parse_models(kind: str, data: dict) -> Dict[str, bool]:
    """모델 이름마다, 이 컴퓨터 밖에서 도는지."""
    key = "models" if kind == "ollama" else "data"
    rows = data.get(key)
    if not isinstance(rows, list):
        raise LocalModelError("bad_response", tr(PARSE_TEXT))
    names: Dict[str, bool] = {}
    name_key = "name" if kind == "ollama" else "id"
    for item in rows:
        if not isinstance(item, dict):
            continue
        name = item.get(name_key) or (item.get("model") if kind == "ollama" else "")
        if isinstance(name, str) and name:
            names[name] = kind == "ollama" and _is_outside(item)
    return names


class LocalModelTool:
    """Ollama(/api/chat) 또는 LM Studio(OpenAI 호환 /v1/chat/completions).

    submit 은 뒤 스레드에서 요청하고 바로 돌아온다. poll 은 기다리지 않는다.
    앞 대화는 user 와 assistant 한 쌍으로 기억한다. 글자 수가 history_limit 를 넘으면
    오래된 쌍부터 통째로 버린다. 마지막 한 쌍만으로 넘으면 그 쌍도 버린다.
    글 앞은 자르지 않는다. 실패한 턴은 기억에 넣지 않는다.

    사진과 파일은 글자 수에 넣지 않고, 마지막에 온 것만 통째로 들고 있는다. 그 앞의 것은
    「보냈다」는 글만 남는다. 그래서 방금 보낸 사진을 이어서 물을 수 있고, 긴 파일이 앞 대화를
    밀어내지 않는다.
    """

    def __init__(
        self,
        kind: str = "ollama",
        base_url: Optional[str] = None,
        model: str = "",
        history_limit: int = DEFAULT_HISTORY_CHARS,
        timeout: float = DEFAULT_TIMEOUT,
        transcriber: Optional[Transcriber] = None,
        outside_allowed: bool = False,  # 이 컴퓨터 밖에서 도는 모델이어도 된다고 사용자가 허락했다
    ) -> None:
        if kind not in _DEFAULT_URL:
            raise ValueError("kind must be ollama or lmstudio")
        if isinstance(history_limit, bool) or not isinstance(history_limit, int) or history_limit < 0:
            raise ValueError("history_limit")
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
            raise ValueError("timeout")
        self.kind = kind
        self.base_url = (base_url if base_url is not None else _DEFAULT_URL[kind]).strip().rstrip("/")
        self._model = model.strip()
        self._history_limit = history_limit
        self._timeout = float(timeout)
        self._outside_allowed = outside_allowed
        self._transcriber = transcriber or Transcriber(Path.home())
        self._history: List[Tuple[_Said, str]] = []  # (사용자가 한 말, 답)
        self._socket: Optional[socket.socket] = None  # 지금 서버와 이어진 줄
        self._room = 0  # Ollama 에 말할 num_ctx. 0 이면 서버가 정한 대로 둔다
        self._room_fixed = False  # 늘렸더니 이 컴퓨터가 못 버텼다
        self._lock = threading.Lock()
        self._job: Optional[_Job] = None
        _parse_loopback(self.base_url)

    def capabilities(self) -> Capabilities:
        """사진을 보는지는 모델마다, 음성은 컴퓨터마다 다르다. 받아 본 뒤에 안 되면 할 일을 알린다."""
        return Capabilities(queue=True, photo=True, file=True, voice=True, typing=True, windows_native=True, stop=True)

    def submit(self, turn: Turn) -> str:
        if any(item.kind not in MEDIA_KINDS for item in turn.attachments):
            raise LocalModelError("bad_attachment", tr(BAD_KIND_TEXT))
        if not turn.text.strip() and not turn.attachments:
            raise LocalModelError("empty_prompt", tr(EMPTY_PROMPT_TEXT))
        _parse_loopback(self.base_url)
        with self._lock:
            if self._job is not None:
                raise ToolBusy()
            job = _Job("local-" + secrets.token_hex(8), turn)
            self._job = job
        self._log("submit", chars=len(turn.text), files=len(turn.attachments))
        threading.Thread(target=self._run, args=(job,), name="local-model", daemon=True).start()
        return job.id

    def poll(self, turn_id: str) -> ToolResult:
        """기다리지 않는다. 답이 아직이면 pending 이다."""
        with self._lock:
            job = self._job
            if job is None or job.id != turn_id:
                raise LocalModelError("unknown_turn", "")
            if job.result is None:
                return PendingResult()
            self._job = None
            return ErrorResult(text=tr(STOPPED_LATE_TEXT)) if job.late else job.result

    def answer(self, turn_id: str, choice: Choice) -> Result:
        """질문이 없으므로 항상 거절한다. turn_id 는 쓰지 않는다."""
        return Result("answer_unsupported", notice=tr(ANSWER_TEXT))

    def stop(self, turn_id: str) -> Result:
        """서버와 이어진 줄을 끊는다. 서버는 줄이 끊기면 답 쓰기를 그만둔다."""
        with self._lock:
            job = self._job
            if job is None or job.id != turn_id:
                raise LocalModelError("unknown_turn", "")
            if job.closed:
                return Result(ALREADY_ENDED)
            job.stopping.set()
        deadline = time.monotonic() + STOP_SECONDS
        while not job.done.wait(0.05):
            self._cut()
            if time.monotonic() >= deadline:
                job.late = True
                return Result("stop_unconfirmed", notice=tr(STOP_UNSEEN_TEXT))
        self._log("stopped")
        return OK

    def _cut(self) -> None:
        line = self._socket
        if line is not None:
            try:
                line.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass  # 이미 끊겼다

    def list_models(self) -> Dict[str, bool]:
        """서버에 있는 모델 이름마다, 이 컴퓨터 밖에서 도는지. 서버가 꺼져 있으면 그 까닭으로 예외를 낸다."""
        status, raw = self._request("GET", _LIST_PATH[self.kind])
        if status == 404:
            raise LocalModelError("no_model", tr(NO_MODEL_LIST_TEXT))
        if status != 200:
            raise LocalModelError("server_error", tr(SERVER_ERROR_TEXT))
        return _parse_models(self.kind, _decode(raw))

    def sees_photos(self) -> bool:
        """이 모델이 사진을 보는지 서버에 묻는다. 서버가 말해 주지 않으면 예외를 낸다."""
        if self.kind == "ollama":
            able = self._show().get("capabilities")
            seen = "vision" in able if isinstance(able, list) else None
        else:
            seen = None
            for path in ("/api/v1/models", "/api/v0/models"):  # 새 판, 옛 판
                status, raw = self._request("GET", path)
                seen = _lmstudio_eyes(_decode(raw), self._model) if status == 200 else None
                if seen is not None:
                    break
        if seen is None:
            raise LocalModelError("eyes_unknown", tr(EYES_UNKNOWN_TEXT))
        return seen

    def runs_outside(self) -> bool:
        """이 모델이 이 컴퓨터 밖에서 도는가. LM Studio 는 알려 주지 않아서 언제나 거짓이다."""
        return self.kind == "ollama" and _is_outside(self._show())

    def _show(self) -> dict:
        """Ollama 가 아는 그 모델의 사정."""
        status, raw = self._request("POST", "/api/show", {"model": self._model})
        _expect_ok(status, raw)
        return _decode(raw)

    def _run(self, job: _Job) -> None:
        answer = ""
        try:
            self._select_model()
            job.said = self._read(job)
            # 같은 이름이 나중에 밖에서 도는 모델로 바뀔 수 있어서 보낼 때마다 본다. 물어볼 수 없으면 보내지 않는다.
            if not self._outside_allowed and self.runs_outside():
                raise LocalModelError("outside", tr(NOT_ALLOWED_TEXT))
            answer = self._ask(job.said, job)
            shown = [tr(HEARD_TEXT) % _clip(job.heard, _HEARD_SHOWN)] if job.heard else []
            result: ToolResult = FinalResult(text="\n\n".join((*shown, answer, *job.notes)))
        except ToolRefused as exc:
            self._log("failed", code=str(exc))
            notice = exc.notice or tr(GENERIC_TEXT)
            if len(job.turn.attachments) > 1:  # 여럿 가운데 하나라도 안 되면 아무것도 넣지 않는다
                notice += " " + tr(NONE_SENT_TEXT)
            result = ErrorResult(text=notice)
        except Exception as exc:
            log.warning("event=worker_failed kind=%s type=%s", self.kind, type(exc).__name__)
            result = ErrorResult(text=tr(GENERIC_TEXT))
        with self._lock:
            job.closed = True
        if job.stopping.is_set():
            answer = _strip_think("".join(job.parts)[:MAX_ANSWER])  # 이어서 써 달라고 할 수 있게 쓴 데까지 기억한다
            result = FinalResult(text=answer)
        if answer and job.said is not None:
            self._remember(job.said, answer)
            self._log("answered", chars=len(answer))
        with self._lock:
            job.result = result
        job.done.set()

    def _read(self, job: _Job) -> _Said:
        """붙어 온 것을 모델에 넣을 모양으로 바꾼다."""
        images: List[Tuple[str, str]] = []
        files: List[Tuple[str, str]] = []  # (이름표, 글)
        room = FILE_CHARS
        for item in job.turn.attachments:
            if item.kind == "voice":
                heard = self._transcriber.write_down(item.local_path, self._timeout, job.stopping.is_set)
                job.heard = "\n\n".join(part for part in (job.heard, heard) if part)
                continue
            data = local_files.read(item.local_path)
            type_ = local_files.image_type(data)
            if type_ or item.kind == "photo":  # 사진을 파일로 보내는 사람도 있다
                if type_ not in local_files.SHOWN:
                    raise LocalModelError("photo_format", tr(PHOTO_FORMAT_TEXT))
                if not self.sees_photos():
                    raise LocalModelError("blind", tr(BLIND_TEXT) + tr(BLIND_FIX[self.kind]))
                images.append((type_, base64.b64encode(data).decode("ascii")))
                continue
            text = local_files.text_of(data)
            name = tr("[파일: %s]") % item.file_name if item.file_name else tr("[파일]")
            whole = len(text)
            if whole > room:
                title = "「%s」 " % item.file_name if item.file_name else ""
                note = tr(CUT_TEXT) % (title, format(room, ","), format(whole, ",")) if room else tr(LEFT_OUT_TEXT) % title
                job.notes.append("※ " + note)
                text = ("%s\n(%s)" % (text[:room], note)).strip()
            room = max(0, room - whole)
            files.append((name, tr("%s\n%s\n[파일 끝]") % (name, text)))
        if not job.turn.attachments:
            return _Said(job.turn.text, job.turn.text)
        spoken = [part for part in (job.turn.text.strip(), job.heard) if part]
        words = "\n\n".join(spoken) or (tr(ASK_PHOTO) if images else tr(ASK_FILE))
        memo = _clip(words, _VOICE_MEMO) if job.heard else words
        return _Said(
            text="\n\n".join((words, *(text for _, text in files))),
            memo="\n\n".join((memo, *(tr(_PHOTO_MEMO) for _ in images), *(name for name, _ in files))),
            images=tuple(images),
        )

    def _ask(self, said: _Said, job: _Job) -> str:
        """모델이 한 번에 읽는 길이를 넘으면 늘려 보고, 안 되면 앞 대화를 놓고 다시 묻는다."""
        with self._lock:
            pairs = list(self._history)
        grew = False
        while True:
            try:
                job.parts.clear()
                answer = self._chat(pairs, said, job.parts, job.notes)
                break
            except LocalModelError as exc:
                if exc.code == "server_error" and grew:  # 늘린 만큼의 메모리가 이 컴퓨터에 없다
                    self._room, self._room_fixed, grew = 0, True, False
                elif exc.code != "too_long":
                    raise
                elif self._grow(pairs, said):
                    grew = True
                elif pairs:
                    pairs = []
                else:
                    raise
        if self._history and not pairs:
            job.notes.append(tr(FORGOT_TEXT))
            with self._lock:
                self._history.clear()
        return answer

    def _grow(self, pairs: List[Tuple[_Said, str]], said: _Said) -> bool:
        """Ollama 가 한 번에 읽는 길이를 늘렸으면 참. 바꿀 때마다 모델을 다시 올리므로, 늘린 뒤에는 그대로 둔다."""
        if self.kind != "ollama" or self._room_fixed:
            return False
        facts = self._show().get("model_info")
        facts = facts if isinstance(facts, dict) else {}
        limits = [value for key, value in facts.items() if key.endswith(".context_length") and isinstance(value, int)]
        needed = sum(len(old.text) + len(answer) for old, answer in pairs) + len(said.text)
        room = max(_ROOM, self._room * 2)
        while room < needed:  # 한글은 한 글자가 토큰 하나쯤이다
            room *= 2
        room = min(room, _MOST_ROOM, *limits)
        if room <= self._room:
            return False
        self._room = room
        self._log("room", tokens=room)
        return True

    def _chat(self, pairs: List[Tuple[_Said, str]], said: _Said, parts: List[str], notes: List[str]) -> str:
        """parts 에는 오는 대로 답을 쌓는다. LM Studio 의 답은 다 쓴 뒤에 한꺼번에 받는다."""
        messages: List[Dict[str, Any]] = []
        for old, answer in pairs:  # 새 사진이나 파일이 오면 앞의 것은 짧은 글로만 보낸다
            messages += [_message(self.kind, old, not said.heavy), {"role": "assistant", "content": answer}]
        messages.append(_message(self.kind, said, True))
        payload: Dict[str, Any] = {"model": self._model, "messages": messages, "stream": self.kind == "ollama"}
        ended = False

        size = 0

        def take(line: bytes) -> bool:
            """더 받을지."""
            nonlocal ended, size
            if line.strip():
                data = _decode(line)
                parts.append(_parse_answer(self.kind, data))
                size += len(parts[-1])
                ended = ended or data.get("done") is True
            return size <= MAX_ANSWER

        if self.kind == "ollama":
            payload["truncate"] = False  # 이 말이 없으면 길어서 넘친 글을 말없이 버리고 답한다
            if self._room:
                payload["options"] = {"num_ctx": self._room}
        status, raw = self._request("POST", _CHAT_PATH[self.kind], payload, take if self.kind == "ollama" else None)
        _expect_ok(status, raw)
        if self.kind != "ollama":
            parts.append(_parse_answer(self.kind, _decode(raw)))
        elif not ended and size <= MAX_ANSWER:
            raise LocalModelError("disconnected", tr(DISCONNECT_TEXT))
        whole = "".join(parts)
        answer = _strip_think(whole[:MAX_ANSWER])
        if not answer:
            raise LocalModelError("empty_answer", tr(EMPTY_TEXT))
        if len(whole) > MAX_ANSWER:
            notes.append(tr(LONG_ANSWER_TEXT))
        return answer

    def _select_model(self) -> None:
        if self._model:
            return
        if not self.list_models():
            raise LocalModelError("no_model", tr(NO_MODEL_LIST_TEXT))
        raise LocalModelError("model_unset", tr(MODEL_UNSET_TEXT))

    def _remember(self, said: _Said, answer: str) -> None:
        with self._lock:
            if said.heavy:  # 통째로 들고 있는 것은 하나뿐이다
                self._history = [(_Said(old.memo, old.memo), reply) for old, reply in self._history]
            self._history.append((said, answer))
            self._trim()

    def _trim(self) -> None:
        """상한을 넘으면 user+assistant 한 쌍을 오래된 것부터 통째로 버린다.

        마지막 한 쌍만으로 넘으면 그 쌍도 버린다. 글 앞은 자르지 않아서
        기억은 비거나, user 로 시작해 assistant 와 번갈아야 한다.
        """
        while self._history and self._chars() > self._history_limit:
            del self._history[0]

    def _chars(self) -> int:
        return sum(len(said.memo) + len(answer) for said, answer in self._history)

    def _request(
        self, method: str, path: str, payload: Optional[dict] = None, take: Optional[Callable[[bytes], bool]] = None
    ) -> Tuple[int, bytes]:
        """take 를 주면 200 의 본문은 돌려주지 않고 한 줄씩 넘긴다. 그만 받겠다고 하면 줄을 끊는다."""
        parts = _parse_loopback(self.base_url)
        target = parts.path.rstrip("/") + path
        body = None
        headers = {"Accept": "application/json", "Connection": "close"}
        if payload is not None:
            try:
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            except (UnicodeError, ValueError, TypeError):
                raise LocalModelError("bad_request", tr(GENERIC_TEXT))
            headers["Content-Type"] = "application/json; charset=utf-8"
        conn = self._connect(parts)
        try:
            conn.connect()
            self._socket = conn.sock
            if self._job is not None and self._job.stopping.is_set():
                raise LocalModelError("stopped", "")
            conn.request(method, target, body=body, headers=headers)
            response = conn.getresponse()
            status = response.status
            if take is not None and status == 200:
                size = 0
                for line in response:
                    size += len(line)
                    if size > _MAX_STREAM:
                        raise LocalModelError("bad_response", tr(PARSE_TEXT))
                    if not take(line):
                        break
                return status, b""
            raw = response.read(_MAX_BODY + 1)
            if len(raw) > _MAX_BODY:
                raise LocalModelError("bad_response", tr(PARSE_TEXT))
            if 300 <= status < 400:
                raise LocalModelError("redirect", tr(REDIRECT_TEXT))
            return status, raw
        except LocalModelError:
            raise
        except (socket.timeout, TimeoutError):
            raise LocalModelError("timeout", tr(TIMEOUT_TEXT))
        except ConnectionRefusedError:
            raise LocalModelError("server_off", tr(SERVER_OFF_TEXT))
        except _DISCONNECT:
            raise LocalModelError("disconnected", tr(DISCONNECT_TEXT))
        except ssl.SSLError:
            raise LocalModelError("tls", tr(TLS_TEXT))
        except OSError:
            raise LocalModelError("server_off", tr(SERVER_OFF_TEXT))
        finally:
            self._socket = None
            conn.close()

    def _connect(self, parts: urllib.parse.SplitResult) -> http.client.HTTPConnection:
        """프록시 환경 변수를 읽지 않는 직접 연결이다."""
        host = parts.hostname or ""
        if parts.scheme == "https":
            return http.client.HTTPSConnection(host, parts.port or 443, timeout=self._timeout)
        return http.client.HTTPConnection(host, parts.port or 80, timeout=self._timeout)

    def _log(self, event: str, **fields: object) -> None:
        detail = " ".join("%s=%s" % (key, value) for key, value in fields.items())
        log.info("event=%s kind=%s %s", event, self.kind, detail)
