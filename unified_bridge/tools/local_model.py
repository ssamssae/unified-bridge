"""내 컴퓨터의 Ollama·LM Studio 와 글만 주고받는 부품.

파일을 읽거나 고치지 않고, 셸을 돌리지 않는다. 주소는 이 컴퓨터(127.0.0.1·localhost·::1)만
받는다. http.client 로 직접 붙어서 시스템 프록시를 타지 않고, 다른 곳으로 넘기는 응답은
따라가지 않는다. 로그에는 대화 본문을 넣지 않는다.
"""

from __future__ import annotations

import http.client
import json
import logging
import re
import secrets
import socket
import ssl
import threading
import urllib.parse
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from ..ports import ToolBusy, ToolRefused
from ..types import Capabilities, Choice, ErrorResult, FinalResult, PendingResult, Result, ToolResult, Turn

log = logging.getLogger("unified_bridge.local_model")

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_LMSTUDIO_URL = "http://127.0.0.1:1234"
DEFAULT_HISTORY_CHARS = 8000
DEFAULT_TIMEOUT = 300.0

SERVER_OFF_TEXT = "로컬 모델 서버가 꺼져 있어요. 이 컴퓨터에서 켜 주세요."
NO_MODEL_TEXT = "서버에 그 모델이 없어요."
NO_MODEL_LIST_TEXT = "서버에 쓸 로컬 모델이 없어요."
MODEL_UNSET_TEXT = "로컬 모델 이름을 정하지 않았어요."
TIMEOUT_TEXT = "로컬 모델이 시간 안에 답하지 않았어요."
EMPTY_TEXT = "로컬 모델이 빈 답을 냈어요."
DISCONNECT_TEXT = "로컬 모델 서버와 연결이 끊겼어요."
REDIRECT_TEXT = "로컬 모델 서버가 다른 주소로 넘겨서 받지 않았어요."
BAD_ADDRESS_TEXT = "로컬 모델 주소는 이 컴퓨터만 쓸 수 있어요."
PHOTO_TEXT = "로컬 모델은 사진을 받지 않아요. 글만 보내 주세요."
FILE_TEXT = "로컬 모델은 파일을 받지 않아요. 글만 보내 주세요."
VOICE_TEXT = "로컬 모델은 음성을 받지 않아요. 글만 보내 주세요."
ANSWER_TEXT = "로컬 모델은 질문을 하지 않아서 여기서 답할 수 없어요."
EMPTY_PROMPT_TEXT = "보낼 글이 없어요."
PARSE_TEXT = "로컬 모델 서버의 응답을 읽지 못했어요."
SERVER_ERROR_TEXT = "로컬 모델 서버가 오류를 냈어요."
TLS_TEXT = "로컬 모델 서버와 보안 연결을 하지 못했어요."
GENERIC_TEXT = "로컬 모델에 문제가 생겼어요."

_LOOPBACK = frozenset({"127.0.0.1", "localhost", "::1"})
_DEFAULT_URL = {"ollama": DEFAULT_OLLAMA_URL, "lmstudio": DEFAULT_LMSTUDIO_URL}
_CHAT_PATH = {"ollama": "/api/chat", "lmstudio": "/v1/chat/completions"}
_LIST_PATH = {"ollama": "/api/tags", "lmstudio": "/v1/models"}
_MEDIA = {"photo": PHOTO_TEXT, "file": FILE_TEXT, "voice": VOICE_TEXT}
_MAX_BODY = 2_000_000
_CLOSED_THINK = re.compile(r"<think\b[^>]*>.*?</think\s*>", re.IGNORECASE | re.DOTALL)
_OPEN_THINK = re.compile(r"<think\b", re.IGNORECASE)
_CLOSE_THINK = re.compile(r"</think\s*>", re.IGNORECASE)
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


@dataclass
class _Job:
    id: str
    text: str
    result: Optional[ToolResult] = None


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
        raise LocalModelError("bad_address", BAD_ADDRESS_TEXT)
    return parts


def _strip_think(text: str) -> str:
    """답에 섞인 생각 표시를 뺀다. 남는 글이 없으면 빈 답이다.

    닫힌 쌍을 먼저 뺀다. 그 뒤에도 </think> 가 있으면 마지막 </think> 까지 앞을 버린다.
    여는 표시만 있고 닫히지 않았으면 그 표시부터 뒤를 버린다.
    """
    stripped = _CLOSED_THINK.sub("", text)
    closes = list(_CLOSE_THINK.finditer(stripped))
    if closes:
        stripped = stripped[closes[-1].end():]
    opened = _OPEN_THINK.search(stripped)
    if opened:
        stripped = stripped[: opened.start()]
    return stripped.strip()


def _decode(raw: bytes) -> dict:
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError):
        raise LocalModelError("bad_response", PARSE_TEXT)
    if not isinstance(data, dict):
        raise LocalModelError("bad_response", PARSE_TEXT)
    return data


def _as_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    raise LocalModelError("bad_response", PARSE_TEXT)


def _model_error(error: object) -> None:
    text = error.get("message") if isinstance(error, dict) else error if isinstance(error, str) else ""
    if isinstance(text, str) and "not found" in text.lower():
        raise LocalModelError("no_model", NO_MODEL_TEXT)
    raise LocalModelError("server_error", SERVER_ERROR_TEXT)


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


def _parse_answer(kind: str, data: dict) -> str:
    if kind == "ollama":
        if "message" not in data and data.get("error"):
            _model_error(data.get("error"))
        message = data.get("message")
        if not isinstance(message, dict):
            raise LocalModelError("bad_response", PARSE_TEXT)
        return _as_text(message.get("content"))
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        if data.get("error"):
            _model_error(data.get("error"))
        raise LocalModelError("bad_response", PARSE_TEXT)
    message = choices[0].get("message")
    if not isinstance(message, dict):
        raise LocalModelError("bad_response", PARSE_TEXT)
    return _as_text(message.get("content"))


def _parse_models(kind: str, data: dict) -> Tuple[str, ...]:
    key = "models" if kind == "ollama" else "data"
    rows = data.get(key)
    if not isinstance(rows, list):
        raise LocalModelError("bad_response", PARSE_TEXT)
    names: List[str] = []
    name_key = "name" if kind == "ollama" else "id"
    for item in rows:
        if not isinstance(item, dict):
            continue
        name = item.get(name_key) or (item.get("model") if kind == "ollama" else "")
        if isinstance(name, str) and name:
            names.append(name)
    return tuple(names)


class LocalModelTool:
    """Ollama(/api/chat) 또는 LM Studio(OpenAI 호환 /v1/chat/completions).

    submit 은 뒤 스레드에서 요청하고 바로 돌아온다. poll 은 기다리지 않는다.
    앞 대화는 user 와 assistant 한 쌍으로 기억한다. 글자 수가 history_limit 를 넘으면
    오래된 쌍부터 통째로 버린다. 마지막 한 쌍만으로 넘으면 그 쌍도 버린다.
    글 앞은 자르지 않는다. 실패한 턴은 기억에 넣지 않는다.
    """

    def __init__(
        self,
        kind: str = "ollama",
        base_url: Optional[str] = None,
        model: str = "",
        history_limit: int = DEFAULT_HISTORY_CHARS,
        timeout: float = DEFAULT_TIMEOUT,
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
        self._history: List[Dict[str, str]] = []
        self._lock = threading.Lock()
        self._job: Optional[_Job] = None
        _parse_loopback(self.base_url)

    def capabilities(self) -> Capabilities:
        return Capabilities(queue=True, typing=True, windows_native=True)

    def submit(self, turn: Turn) -> str:
        self._reject_attachments(turn)
        if not turn.text.strip():
            raise LocalModelError("empty_prompt", EMPTY_PROMPT_TEXT)
        _parse_loopback(self.base_url)
        with self._lock:
            if self._job is not None:
                raise ToolBusy()
            job = _Job("local-" + secrets.token_hex(8), turn.text)
            self._job = job
        self._log("submit", chars=len(turn.text))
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
            return job.result

    def answer(self, turn_id: str, choice: Choice) -> Result:
        """질문이 없으므로 항상 거절한다. turn_id 는 쓰지 않는다."""
        return Result("answer_unsupported", notice=ANSWER_TEXT)

    def list_models(self) -> Tuple[str, ...]:
        """서버에 올라와 있는 모델 이름. 서버가 꺼져 있으면 그 까닭으로 예외를 낸다."""
        status, raw = self._request("GET", _LIST_PATH[self.kind])
        if status == 404:
            raise LocalModelError("no_model", NO_MODEL_LIST_TEXT)
        if status != 200:
            raise LocalModelError("server_error", SERVER_ERROR_TEXT)
        return _parse_models(self.kind, _decode(raw))

    def _reject_attachments(self, turn: Turn) -> None:
        for item in turn.attachments:
            notice = _MEDIA.get(item.kind)
            if notice is None:
                raise LocalModelError("bad_attachment", FILE_TEXT)
            raise LocalModelError(item.kind, notice)

    def _run(self, job: _Job) -> None:
        try:
            result: ToolResult = self._chat(job.text)
        except LocalModelError as exc:
            self._log("failed", code=exc.code)
            result = ErrorResult(text=exc.notice or GENERIC_TEXT)
        except Exception as exc:
            log.warning("event=worker_failed kind=%s type=%s", self.kind, type(exc).__name__)
            result = ErrorResult(text=GENERIC_TEXT)
        with self._lock:
            job.result = result

    def _chat(self, text: str) -> FinalResult:
        model = self._select_model()
        with self._lock:
            messages = [{"role": item["role"], "content": item["content"]} for item in self._history]
        messages.append({"role": "user", "content": text})
        status, raw = self._request(
            "POST",
            _CHAT_PATH[self.kind],
            {"model": model, "messages": messages, "stream": False},
        )
        if status == 404:
            raise LocalModelError("no_model", NO_MODEL_TEXT)
        if status != 200:
            if _body_says_no_model(raw):
                raise LocalModelError("no_model", NO_MODEL_TEXT)
            raise LocalModelError("server_error", SERVER_ERROR_TEXT)
        answer = _strip_think(_parse_answer(self.kind, _decode(raw)))
        if not answer:
            raise LocalModelError("empty_answer", EMPTY_TEXT)
        self._remember(text, answer)
        self._log("answered", chars=len(answer))
        return FinalResult(text=answer)

    def _select_model(self) -> str:
        if self._model:
            return self._model
        if not self.list_models():
            raise LocalModelError("no_model", NO_MODEL_LIST_TEXT)
        raise LocalModelError("model_unset", MODEL_UNSET_TEXT)

    def _remember(self, user: str, assistant: str) -> None:
        with self._lock:
            self._history.append({"role": "user", "content": user})
            self._history.append({"role": "assistant", "content": assistant})
            self._trim()

    def _trim(self) -> None:
        """상한을 넘으면 user+assistant 한 쌍을 오래된 것부터 통째로 버린다.

        마지막 한 쌍만으로 넘으면 그 쌍도 버린다. 글 앞은 자르지 않아서
        기억은 비거나, user 로 시작해 assistant 와 번갈아야 한다.
        """
        while len(self._history) >= 2 and self._chars() > self._history_limit:
            del self._history[:2]

    def _chars(self) -> int:
        return sum(len(item["content"]) for item in self._history)

    def _request(self, method: str, path: str, payload: Optional[dict] = None) -> Tuple[int, bytes]:
        parts = _parse_loopback(self.base_url)
        target = parts.path.rstrip("/") + path
        body = None
        headers = {"Accept": "application/json", "Connection": "close"}
        if payload is not None:
            try:
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            except (UnicodeError, ValueError, TypeError):
                raise LocalModelError("bad_request", GENERIC_TEXT)
            headers["Content-Type"] = "application/json; charset=utf-8"
        conn = self._connect(parts)
        try:
            conn.request(method, target, body=body, headers=headers)
            response = conn.getresponse()
            status = response.status
            raw = response.read(_MAX_BODY + 1)
            if len(raw) > _MAX_BODY:
                raise LocalModelError("bad_response", PARSE_TEXT)
            if 300 <= status < 400:
                raise LocalModelError("redirect", REDIRECT_TEXT)
            return status, raw
        except LocalModelError:
            raise
        except (socket.timeout, TimeoutError):
            raise LocalModelError("timeout", TIMEOUT_TEXT)
        except ConnectionRefusedError:
            raise LocalModelError("server_off", SERVER_OFF_TEXT)
        except _DISCONNECT:
            raise LocalModelError("disconnected", DISCONNECT_TEXT)
        except ssl.SSLError:
            raise LocalModelError("tls", TLS_TEXT)
        except OSError:
            raise LocalModelError("server_off", SERVER_OFF_TEXT)
        finally:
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
