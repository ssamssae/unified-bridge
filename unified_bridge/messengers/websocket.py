"""슬랙·디스코드가 같이 쓰는 웹소켓 클라이언트. 표준 라이브러리만 쓴다(RFC 6455).

주소의 물음표 뒤, 계정 정보, # 뒤에는 토큰이 들어 있을 수 있다. 예외 글에는 넣지 않는다.
한 스레드에서만 쓴다. wss 는 인증서와 호스트 이름을 검사한다.
"""

from __future__ import annotations

import base64
import hashlib
import os
import socket
import ssl
import struct
import time
from typing import List, Optional, Tuple
from urllib.parse import urlparse

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
MAX_MESSAGE = 16 * 1024 * 1024
MAX_HEADER = 64 * 1024
OPCODE_CONT = 0x0
OPCODE_TEXT = 0x1
OPCODE_BINARY = 0x2
OPCODE_CLOSE = 0x8
OPCODE_PING = 0x9
OPCODE_PONG = 0xA
CLOSE_NORMAL = 1000
CLOSE_NO_STATUS = 1005
CLOSE_ABNORMAL = 1006
# 마감이 지난 뒤에도 이미 와 있는 바이트는 읽는다. ping 이 쏟아져도 여기서 끊는다.
MAX_READS_AFTER_DEADLINE = 32
_ZERO_MASK = b"\x00\x00\x00\x00"


class WebSocketError(Exception):
    """연결·악수·규약이 실패했다. 글에 주소의 물음표 뒤·계정·# 뒤는 없다."""


class WebSocketClosed(Exception):
    """상대가 닫기 칸을 보냈거나, 연결이 이미 닫혔다."""

    def __init__(self, code: int):
        self.code = int(code)
        super().__init__("웹소켓이 닫혔어요 (%d)" % self.code)


class _Timeout(Exception):
    pass


def _shown_url(url: str) -> str:
    """오류 글에 실을 주소. 물음표·계정·# 뒤는 뺀다.

    호스트·포트를 온전히 읽지 못했거나 ws/wss 가 아니면 빈 글을 돌려
    주소를 오류 글에 싣지 않는다. 이 함수는 예외를 내지 않는다.
    """
    if not isinstance(url, str) or not url:
        return ""
    try:
        parsed = urlparse(url)
        scheme = parsed.scheme.lower() if parsed.scheme else ""
        if scheme not in ("ws", "wss"):
            return ""
        host = parsed.hostname
        if not host:
            return ""
        port = parsed.port
        shown_host = "[%s]" % host if ":" in host else host
        if port is not None:
            netloc = "%s:%d" % (shown_host, port)
        else:
            netloc = shown_host
        path = parsed.path or ""
        return "%s://%s%s" % (scheme, netloc, path)
    except Exception:
        return ""


def _fail(url: str, reason: str) -> WebSocketError:
    shown = _shown_url(url)
    if shown:
        return WebSocketError("%s (%s)" % (reason, shown))
    return WebSocketError(reason)


def _accept_for(key: str) -> str:
    digest = hashlib.sha1((key + GUID).encode("ascii")).digest()
    return base64.b64encode(digest).decode("ascii")


def _parse_url(url: str) -> Tuple[str, str, int, str]:
    try:
        parsed = urlparse(url)
        scheme = parsed.scheme.lower()
        if scheme not in ("ws", "wss"):
            raise _fail(url, "웹소켓 주소가 아니에요")
        if parsed.username is not None or parsed.password is not None:
            raise _fail(url, "웹소켓 주소에 계정 정보를 넣을 수 없어요")
        host = parsed.hostname
        if not host:
            raise _fail(url, "웹소켓 주소에 호스트가 없어요")
        default = 443 if scheme == "wss" else 80
        port = parsed.port if parsed.port is not None else default
        path = parsed.path or "/"
        if parsed.query:
            path += "?" + parsed.query
        return scheme, host, port, path
    except WebSocketError:
        raise
    except Exception:
        raise _fail(url, "웹소켓 주소가 올바르지 않아요") from None


def _host_header(host: str, port: int, scheme: str) -> str:
    default = 443 if scheme == "wss" else 80
    name = host if ":" not in host else "[%s]" % host
    if port == default:
        return name
    return "%s:%d" % (name, port)


def _mask(payload: bytes, key: bytes) -> bytes:
    return bytes(b ^ key[i % 4] for i, b in enumerate(payload))


def _mask_key() -> bytes:
    for _ in range(8):
        key = os.urandom(4)
        if key != _ZERO_MASK:
            return key
    return b"\x01\x02\x03\x04"


def _build_frame(opcode: int, payload: bytes, fin: bool = True) -> bytes:
    first = (0x80 if fin else 0) | (opcode & 0x0F)
    length = len(payload)
    mask_key = _mask_key()
    if length < 126:
        header = bytes([first, 0x80 | length])
    elif length < 65536:
        header = bytes([first, 0x80 | 126]) + struct.pack("!H", length)
    else:
        header = bytes([first, 0x80 | 127]) + struct.pack("!Q", length)
    return header + mask_key + _mask(payload, mask_key)


def _is_wait_error(exc: BaseException) -> bool:
    if isinstance(exc, (BlockingIOError, ssl.SSLWantReadError, socket.timeout, TimeoutError)):
        return True
    return False


class _Reader:
    """소켓에서 읽은 조각을 모아 둔다. 시간이 끝나도 이미 받은 바이트는 남긴다."""

    def __init__(self, sock: socket.socket, leftover: bytes = b""):
        self.sock = sock
        self.buf = bytearray(leftover)
        self._reads_after_deadline = 0

    def begin_recv(self) -> None:
        self._reads_after_deadline = 0

    def fill(self, deadline: float) -> None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            self._reads_after_deadline += 1
            if self._reads_after_deadline > MAX_READS_AFTER_DEADLINE:
                raise _Timeout()
            wait = 0.0
        else:
            wait = remaining
        self.sock.settimeout(wait)
        try:
            chunk = self.sock.recv(4096)
        except Exception as exc:
            if _is_wait_error(exc):
                raise _Timeout()
            if isinstance(exc, OSError):
                raise WebSocketError("웹소켓 연결이 끊겼어요") from exc
            raise
        if not chunk:
            raise WebSocketError("웹소켓 연결이 끊겼어요")
        self.buf.extend(chunk)

    def read_until(self, marker: bytes, deadline: float, limit: int) -> bytes:
        while True:
            found = self.buf.find(marker)
            if found >= 0:
                end = found + len(marker)
                data = bytes(self.buf[:end])
                del self.buf[:end]
                return data
            if len(self.buf) >= limit:
                raise WebSocketError("웹소켓 악수 응답이 너무 길어요")
            self.fill(deadline)

    def take(self, n: int) -> bytes:
        data = bytes(self.buf[:n])
        del self.buf[:n]
        return data

    def leftover(self) -> bytes:
        data = bytes(self.buf)
        self.buf.clear()
        return data


def _read_headers(reader: _Reader, deadline: float) -> Tuple[str, dict]:
    raw = reader.read_until(b"\r\n\r\n", deadline, MAX_HEADER)
    text = raw.decode("iso-8859-1")
    lines = text.split("\r\n")
    status = lines[0]
    headers = {}
    for line in lines[1:]:
        if not line:
            continue
        name, sep, value = line.partition(":")
        if not sep:
            raise WebSocketError("웹소켓 악수 응답이 올바르지 않아요")
        headers[name.strip().lower()] = value.strip()
    return status, headers


def _header_has_token(value: str, token: str) -> bool:
    return token in [part.strip().lower() for part in value.split(",")]


def _handshake(
    sock: socket.socket,
    url: str,
    host: str,
    port: int,
    scheme: str,
    path: str,
    timeout: float,
) -> bytes:
    deadline = time.monotonic() + timeout
    key = base64.b64encode(os.urandom(16)).decode("ascii")
    request = (
        "GET %s HTTP/1.1\r\n"
        "Host: %s\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        "Sec-WebSocket-Key: %s\r\n"
        "Sec-WebSocket-Version: 13\r\n"
        "\r\n" % (path, _host_header(host, port, scheme), key)
    )
    sock.settimeout(timeout)
    try:
        sock.sendall(request.encode("ascii"))
    except OSError:
        raise _fail(url, "웹소켓 악수를 보내지 못했어요") from None
    reader = _Reader(sock)
    try:
        status, headers = _read_headers(reader, deadline)
    except _Timeout:
        raise _fail(url, "웹소켓 악수 시간이 끝났어요") from None
    except WebSocketError as exc:
        raise _fail(url, str(exc)) from None
    parts = status.split()
    if len(parts) < 2 or parts[1] != "101":
        raise _fail(url, "웹소켓 악수가 거절됐어요")
    if headers.get("upgrade", "").lower() != "websocket":
        raise _fail(url, "웹소켓 악수 응답이 올바르지 않아요")
    if not _header_has_token(headers.get("connection", ""), "upgrade"):
        raise _fail(url, "웹소켓 악수 응답이 올바르지 않아요")
    accept = headers.get("sec-websocket-accept", "")
    if accept != _accept_for(key):
        raise _fail(url, "웹소켓 악수 확인 값이 맞지 않아요")
    return reader.leftover()


def connect(url: str, timeout: float = 30.0) -> "WebSocket":
    """웹소켓에 연결한다. 실패하면 WebSocketError. 주소의 물음표 뒤·계정·# 뒤는 글에 넣지 않는다."""
    sock = None
    try:
        scheme, host, port, path = _parse_url(url)
        sock = socket.create_connection((host, port), timeout=timeout)
        if scheme == "wss":
            context = ssl.create_default_context()
            sock = context.wrap_socket(sock, server_hostname=host)
        leftover = _handshake(sock, url, host, port, scheme, path, timeout)
        ws = WebSocket(sock, leftover)
        sock = None
        return ws
    except WebSocketError:
        raise
    except Exception:
        raise _fail(url, "웹소켓에 연결하지 못했어요") from None
    finally:
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass


class WebSocket:
    """텍스트 칸만 주고받는 웹소켓. ping 에는 스스로 pong 한다."""

    def __init__(self, sock: socket.socket, leftover: bytes = b""):
        self._sock = sock
        self._reader = _Reader(sock, leftover)
        self._closed = False
        self._close_code = CLOSE_ABNORMAL
        self._fragments: List[bytes] = []
        self._fragment_size = 0
        self._assembling = False

    @property
    def closed(self) -> bool:
        return self._closed

    def send_text(self, text: str) -> None:
        if self._closed:
            raise WebSocketClosed(self._close_code)
        if not isinstance(text, str):
            raise WebSocketError("웹소켓으로는 글만 보낼 수 있어요")
        self._send_frame(OPCODE_TEXT, text.encode("utf-8"))

    def recv(self, timeout: float) -> Optional[str]:
        """시간 안에 글이 없으면 None. 상대가 닫으면 WebSocketClosed.

        닫기 칸 없이 끊기면 WebSocketError, 그 뒤 호출은 WebSocketClosed(1006).
        마감이 지나도 이미 도착한 바이트는 기다리지 않고 읽는다.
        """
        if self._closed:
            raise WebSocketClosed(self._close_code)
        deadline = time.monotonic() + float(timeout)
        self._reader.begin_recv()
        while True:
            try:
                frame = self._read_frame(deadline)
            except _Timeout:
                return None
            except WebSocketError:
                self._drop()
                raise
            opcode, payload, fin = frame
            if opcode == OPCODE_PING:
                self._reply_control(OPCODE_PONG, payload)
                continue
            if opcode == OPCODE_PONG:
                continue
            if opcode == OPCODE_CLOSE:
                code = self._close_code_of(payload)
                self._close_code = code
                try:
                    self._send_frame(OPCODE_CLOSE, payload[:2] if len(payload) >= 2 else b"")
                except (WebSocketError, OSError):
                    pass
                self._drop()
                raise WebSocketClosed(code)
            if opcode == OPCODE_BINARY:
                self._fail_protocol("웹소켓은 글만 받아요")
            if opcode == OPCODE_TEXT:
                if self._assembling:
                    self._fail_protocol("웹소켓 글 조각이 겹쳤어요")
                if not fin:
                    self._start_fragments(payload)
                    continue
                return self._decode_text(payload)
            if opcode == OPCODE_CONT:
                if not self._assembling:
                    self._fail_protocol("웹소켓 이어지는 조각이 없어요")
                self._add_fragment(payload)
                if not fin:
                    continue
                data = b"".join(self._fragments)
                self._fragments = []
                self._fragment_size = 0
                self._assembling = False
                return self._decode_text(data)
            self._fail_protocol("웹소켓 칸 종류를 몰라요")

    def close(self) -> None:
        if self._closed:
            return
        try:
            self._send_frame(OPCODE_CLOSE, struct.pack("!H", CLOSE_NORMAL))
        except (WebSocketError, OSError):
            pass
        self._close_code = CLOSE_NORMAL
        self._drop()

    def _start_fragments(self, payload: bytes) -> None:
        self._check_size(len(payload))
        self._fragments = [payload]
        self._fragment_size = len(payload)
        self._assembling = True

    def _add_fragment(self, payload: bytes) -> None:
        self._check_size(self._fragment_size + len(payload))
        self._fragments.append(payload)
        self._fragment_size += len(payload)

    def _check_size(self, size: int) -> None:
        if size > MAX_MESSAGE:
            self._fail_protocol("웹소켓 글이 너무 커요")

    def _decode_text(self, payload: bytes) -> str:
        self._check_size(len(payload))
        try:
            return payload.decode("utf-8")
        except UnicodeDecodeError:
            self._fail_protocol("웹소켓 글자가 깨졌어요")
            raise  # pragma: no cover

    def _close_code_of(self, payload: bytes) -> int:
        if len(payload) == 0:
            return CLOSE_NO_STATUS
        if len(payload) == 1:
            self._fail_protocol("웹소켓 닫기 칸이 짧아요")
        return struct.unpack("!H", payload[:2])[0]

    def _reply_control(self, opcode: int, payload: bytes) -> None:
        try:
            self._send_frame(opcode, payload)
        except (WebSocketError, OSError):
            self._drop()
            raise WebSocketError("웹소켓에 답하지 못했어요") from None

    def _send_frame(self, opcode: int, payload: bytes) -> None:
        frame = _build_frame(opcode, payload, fin=True)
        try:
            self._sock.settimeout(30.0)
            self._sock.sendall(frame)
        except OSError as exc:
            self._drop()
            raise WebSocketError("웹소켓에 글을 보내지 못했어요") from exc

    def _read_frame(self, deadline: float) -> Tuple[int, bytes, bool]:
        while True:
            parsed = self._try_parse_frame()
            if parsed is not None:
                return parsed
            self._reader.fill(deadline)

    def _try_parse_frame(self) -> Optional[Tuple[int, bytes, bool]]:
        buf = self._reader.buf
        if len(buf) < 2:
            return None
        first, second = buf[0], buf[1]
        fin = bool(first & 0x80)
        rsv = first & 0x70
        opcode = first & 0x0F
        masked = bool(second & 0x80)
        length = second & 0x7F
        header_len = 2
        if rsv:
            self._fail_protocol("웹소켓 예약 칸이 켜져 있어요")
        if masked:
            self._fail_protocol("서버가 가린 글을 보냈어요")
        if length == 126:
            if len(buf) < 4:
                return None
            length = struct.unpack("!H", bytes(buf[2:4]))[0]
            header_len = 4
            if length < 126:
                self._fail_protocol("웹소켓 길이 칸이 너무 짧아요")
        elif length == 127:
            if len(buf) < 10:
                return None
            length = struct.unpack("!Q", bytes(buf[2:10]))[0]
            header_len = 10
            if length < 65536 or length & (1 << 63):
                self._fail_protocol("웹소켓 길이 칸이 올바르지 않아요")
        control = opcode >= 0x8
        if control:
            if not fin:
                self._fail_protocol("웹소켓 제어 칸이 나뉘었어요")
            if length > 125:
                self._fail_protocol("웹소켓 제어 칸이 너무 길어요")
        elif length > MAX_MESSAGE:
            self._fail_protocol("웹소켓 글이 너무 커요")
        total = header_len + length
        if len(buf) < total:
            return None
        payload = bytes(buf[header_len:total])
        del buf[:total]
        return opcode, payload, fin

    def _fail_protocol(self, reason: str) -> None:
        self._drop()
        raise WebSocketError(reason)

    def _drop(self) -> None:
        self._closed = True
        try:
            self._sock.close()
        except OSError:
            pass
