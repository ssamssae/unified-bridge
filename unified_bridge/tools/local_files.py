"""로컬 모델에 보낼 파일을 읽는다. 표준 라이브러리만 쓴다.

종류는 이름이 아니라 내용으로 가린다. 읽지 못하는 파일은 무엇을 하면 되는지 알리고 멈춘다.
파일의 내용과 경로는 예외에도 로그에도 넣지 않는다.
"""

from __future__ import annotations

import codecs
import io
import re
import zipfile
import zlib
from typing import Any, Dict, List
from xml.parsers import expat

from ..language import tr
from ..ports import ToolRefused

MAX_BYTES = 20 * 1024 * 1024
MAX_XML = 10 * 1024 * 1024  # 워드 파일에서 푼 글. 적힌 크기를 믿지 않고 푼 만큼 센다
_MAX_DEPTH = 500  # 워드 파일이 이보다 깊게 겹치는 일은 없다
_PIECE = 64 * 1024
SHOWN = ("image/jpeg", "image/png", "image/webp")  # 로컬 모델 서버가 읽는 그림

UNREADABLE_TEXT = "받은 파일을 열지 못했어요. 다시 보내 주세요."
TOO_BIG_TEXT = "20MB 가 넘는 파일은 로컬 모델에 보낼 수 없어요. 줄이거나 나눠서 보내 주세요."
EMPTY_FILE_TEXT = "파일이 비어 있어요."
PDF_TEXT = "PDF 는 읽지 못해요. 글을 복사해서 붙여 넣거나, 워드(docx)나 txt 로 저장해서 보내 주세요."
NOT_TEXT_TEXT = (
    "글로 된 파일(txt·md·csv·json·코드)과 워드(docx)만 읽을 수 있어요. "
    "엑셀은 csv 로, 한글 문서는 docx 나 txt 로 저장해서 보내 주세요."
)
LONG_DOCX_TEXT = "워드 파일이 너무 길어요. 나눠서 보내거나, 필요한 곳만 복사해서 보내 주세요."
BAD_DOCX_TEXT = "워드 파일을 읽지 못했어요. 암호를 풀거나 txt 로 저장해서 보내 주세요."

_WORD = "word/document.xml"
_BOMS = (
    (codecs.BOM_UTF8, "utf-8-sig"),
    (codecs.BOM_UTF16_LE, "utf-16"),
    (codecs.BOM_UTF16_BE, "utf-16"),
)
# 글에는 나오지 않는 제어 문자. 탭·줄바꿈·쪽 나눔과 색깔 표시(ESC)는 글에도 있다.
_CONTROL = re.compile(r"[\x00-\x08\x0e-\x1a\x1c-\x1f]")
# 같은 글이 두 번 들어 있는 자리, 모양 설정, 지운 글, 차례를 만드는 명령
_NOT_WORDS = frozenset({"Fallback", "pPr", "rPr", "trPr", "tcPr", "delText", "instrText"})
_BROKEN = (
    zipfile.BadZipFile, zlib.error, expat.ExpatError,
    KeyError, ValueError, EOFError, OSError, RuntimeError,  # RuntimeError: 암호가 걸렸다
)


def read(path: str) -> bytes:
    try:
        with open(path, "rb") as handle:
            data = handle.read(MAX_BYTES + 1)
    except (OSError, ValueError):
        raise ToolRefused("unreadable", tr(UNREADABLE_TEXT)) from None
    if len(data) > MAX_BYTES:
        raise ToolRefused("too_big", tr(TOO_BIG_TEXT))
    if not data:
        raise ToolRefused("empty_file", tr(EMPTY_FILE_TEXT))
    return data


def image_type(data: bytes) -> str:
    """그림이면 그 종류, 아니면 빈 글. 서버가 읽는 것은 SHOWN 에 있는 것뿐이다."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"GIF8"):
        return "image/gif"
    if data[4:8] == b"ftyp" and data[8:12] in (b"heic", b"heix", b"mif1", b"msf1"):
        return "image/heic"
    return ""


def text_of(data: bytes) -> str:
    """글로 된 파일이나 워드 파일의 글. 다른 파일이면 할 일을 알리고 멈춘다."""
    if data.startswith(b"%PDF"):
        raise ToolRefused("pdf", tr(PDF_TEXT))
    text = _docx(data) if data.startswith(b"PK\x03\x04") else _decode(data)
    text = text.replace("\r\n", "\n").strip()
    if not text:
        raise ToolRefused("empty_file", tr(EMPTY_FILE_TEXT))
    return text


def _decode(data: bytes) -> str:
    """UTF-8 을 먼저 본다. CP949 로 쓴 한글은 UTF-8 로 읽히지 않는다."""
    marked = [name for bom, name in _BOMS if data.startswith(bom)]
    for name in marked or ("utf-8", "cp949"):
        try:
            text = data.decode(name)
        except UnicodeDecodeError:
            continue
        if not _CONTROL.search(text):
            return text
    raise ToolRefused("not_text", tr(NOT_TEXT_TEXT))


def _docx(data: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as package:
            if _WORD not in package.namelist():
                raise ToolRefused("not_text", tr(NOT_TEXT_TEXT))
            if package.getinfo(_WORD).compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                # 워드는 이 둘만 쓴다. 다른 방식은 조금만 읽어도 한꺼번에 다 풀려서 메모리를 가득 채울 수 있다.
                raise ToolRefused("bad_docx", tr(BAD_DOCX_TEXT))
            words, size = _Words(), 0
            with package.open(_WORD) as handle:
                for piece in iter(lambda: handle.read(_PIECE), b""):
                    size += len(piece)
                    if size > MAX_XML:
                        raise ToolRefused("docx_too_long", tr(LONG_DOCX_TEXT))
                    words.feed(piece)
            return words.close()
    except _BROKEN:
        raise ToolRefused("bad_docx", tr(BAD_DOCX_TEXT)) from None


class _Words:
    """문단은 한 줄, 표의 한 줄은 칸 사이를 탭으로 띄운 한 줄. 모은 글 말고는 들고 있지 않는다."""

    def __init__(self) -> None:
        self._parser = expat.ParserCreate(namespace_separator="}")
        self._parser.buffer_text = True
        self._parser.StartElementHandler = self._open
        self._parser.EndElementHandler = self._shut
        self._parser.CharacterDataHandler = self._text
        self._parser.StartDoctypeDeclHandler = self._refuse  # 워드는 쓰지 않는다. 글을 끝없이 불리는 데 쓰인다
        self._depth = 0
        self._ignored = 0  # 읽지 않는 자리를 연 깊이. 0 이면 읽는 중이다
        self._saying = False  # <t> 안이다
        self._rows: List[List[str]] = []  # 열려 있는 표의 줄마다 칸의 글
        self._pages: List[List[str]] = [[]]  # 맨 아래가 문서, 그 위는 열려 있는 칸

    def feed(self, piece: bytes) -> None:
        self._parser.Parse(piece, False)

    def close(self) -> str:
        self._parser.Parse(b"", True)
        return "".join(self._pages[0])

    def _refuse(self, *_: Any) -> None:
        raise ValueError("doctype")

    def _open(self, tag: str, _: Dict[str, str]) -> None:
        self._depth += 1
        if self._depth > _MAX_DEPTH:
            raise ValueError("depth")
        name = tag.rpartition("}")[2]
        if self._ignored:
            return
        if name in _NOT_WORDS:
            self._ignored = self._depth
        elif name == "t":
            self._saying = True
        elif name in ("tab", "br", "cr"):
            self._pages[-1].append("\t" if name == "tab" else "\n")
        elif name == "tr":
            self._rows.append([])
        elif name == "tc" and self._rows:
            self._pages.append([])

    def _shut(self, tag: str) -> None:
        name = tag.rpartition("}")[2]
        if self._ignored:
            self._ignored = 0 if self._ignored == self._depth else self._ignored
        elif name == "t":
            self._saying = False
        elif name == "p":
            self._pages[-1].append("\n")
        elif name == "tc" and self._rows:
            self._rows[-1].append(" ".join("".join(self._pages.pop()).split()))
        elif name == "tr":
            self._pages[-1].append("\t".join(self._rows.pop()) + "\n")
        self._depth -= 1

    def _text(self, words: str) -> None:
        if self._saying and not self._ignored:
            self._pages[-1].append(words)
