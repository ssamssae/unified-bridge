"""AI 의 답에서 굵은 글씨, 코드, 링크를 찾아 토막으로 나눈다.

메신저 부품이 토막을 제 꾸밈(텔레그램 entities, 슬랙 rich_text)으로 바꾼다. 확실한 꼴만 꾸민다.
짝이 안 맞는 별표, 2 ** 3, **kwargs, 별표가 든 파일 이름, 표, 닫지 않은 코드 묶음은 글자 그대로 둔다.
카드와 안내문은 여기로 오지 않는다. 명령에서 글자 하나가 사라지면 다른 명령으로 보인다.
"""

from __future__ import annotations

import re
import unicodedata
import urllib.parse
from typing import List, NamedTuple, Tuple

from .splitting import code_blocks

_LINK = re.compile(r"\[([^\[\]\n]{1,1000})\]\((https?://[^\s()<>]+(?:\([^\s()<>]*\)[^\s()<>]*)*)\)", re.IGNORECASE)
# 글 속의 주소처럼 생긴 것. 점으로 이은 이름이나 숫자 네 묶음이다
_ADDRESS = re.compile(
    r"\w[\w-]*(?:\.[\w-]+)*\.(?:[^\W\d_]{2,}|xn--[\w-]+)(?![\w-])|(?<![\d.])\d{1,3}(?:\.\d{1,3}){3}(?![\d.])"
)
_HOST = re.compile(r"(?:[\w-]+\.)+(?:[^\W\d_]{2,}|xn--[\w-]+)|\d{1,3}(?:\.\d{1,3}){3}")
_LANGUAGE = re.compile(r"[A-Za-z0-9_+#.-]{1,32}")
_MAX_URL = 2000


class Run(NamedTuple):
    """같은 꾸밈이 이어지는 글 한 토막. text 에는 별표, 백틱, 괄호가 없다."""

    text: str
    bold: bool = False
    code: bool = False  # 짧은 코드
    block: bool = False  # 코드 묶음. 여닫는 줄은 text 에 없다
    url: str = ""
    link: int = 0  # 몇 번째 링크인가. 같은 주소가 나란히 있어도 서로 다른 링크다
    language: str = ""  # 코드 묶음을 여는 줄에 적힌 이름

    @property
    def styled(self) -> bool:
        return self.bold or self.code or self.block or bool(self.url)


def runs_of(text: str) -> List[Run]:
    """꾸밈이 없는 글은 토막 하나로 돌아온다. 꾸미지 않은 토막을 이으면 그 자리의 원문이다."""
    runs: List[Run] = []
    links = [0]
    position = 0
    for block in code_blocks(text):
        runs += _lines(text[position:block.start], links)
        end = min(block.end, len(text))
        inner = text.find("\n", block.start) + 1
        closing = text.rfind("\n", block.start, end) + 1
        code = text[inner:closing].rstrip("\n") if 0 < inner < closing else ""
        if block.end > len(text) or not code.strip():  # 닫지 않았거나 비었다
            runs.append(Run(text[block.start:end]))
        else:
            named = block.opening[len(block.ticks):].strip()
            runs.append(Run(code, block=True, language=named if _LANGUAGE.fullmatch(named) else ""))
        position = end
    runs += _lines(text[position:], links)
    return _joined(runs)


def _lines(text: str, links: List[int]) -> List[Run]:
    """꾸밈은 줄을 넘어 짝짓지 않는다. 표의 줄은 칸이 흐트러지지 않게 그대로 둔다."""
    runs: List[Run] = []
    for line in text.splitlines(keepends=True):
        runs += [Run(line)] if line.lstrip().startswith("|") else _inline(line, links)
    return runs


def _joined(runs: List[Run]) -> List[Run]:
    """나란히 있는 꾸미지 않은 토막을 하나로 잇는다."""
    joined: List[Run] = []
    for run in runs:
        if joined and not run.styled and not joined[-1].styled:
            joined[-1] = Run(joined[-1].text + run.text)
        elif run.text:
            joined.append(run)
    return joined


def _inline(text: str, links: List[int], bold: bool = False, url: str = "", link: int = 0) -> List[Run]:
    runs: List[Run] = []
    literal: List[str] = []

    def flush() -> None:
        if literal:
            runs.append(Run("".join(literal), bold=bold, url=url, link=link))
            literal.clear()

    index = 0
    while index < len(text):
        char = text[index]
        if char == "\\" and text[index + 1:index + 2] in ("*", "`", "["):
            literal.append(text[index:index + 2])
            index += 2
        elif char == "`":
            size, end = _code_end(text, index)
            inner = text[index + size:end - size] if end else ""
            if size == 1 and inner.strip():
                flush()
                # 텔레그램은 코드와 다른 꾸밈을 겹치지 못한다. 링크 안에서는 링크를 남긴다.
                runs.append(Run(inner, bold=bold and bool(url), code=not url, url=url, link=link))
            else:
                end = end or index + size
                literal.append(text[index:end])
            index = end
        elif char == "[" and not url and text[index - 1:index] != "!" and _LINK.match(text, index):
            found = _LINK.match(text, index)
            if _link_allowed(found.group(1), found.group(2)):
                flush()
                links[0] += 1
                runs += _inline(found.group(1), links, bold=bold, url=found.group(2), link=links[0])
            else:
                literal.append(found.group(0))
            index = found.end()
        elif char == "*":
            size = len(text) - index - len(text[index:].lstrip("*"))
            end = index + size
            close = 0
            if not bold and size in (2, 3) and _bold_opens(text, index, end):
                close = _bold_close(text, end, size)
            if close:
                flush()
                runs += _inline(text[end:close], links, bold=True, url=url, link=link)
                index = close + size
            else:
                literal.append(text[index:end])
                index = end
        else:
            literal.append(char)
            index += 1
    flush()
    return runs


def _code_end(text: str, start: int) -> Tuple[int, int]:
    """(백틱 수, 닫는 백틱의 바로 뒤). 닫지 않았으면 뒤의 값이 0 이다."""
    size = len(text) - start - len(text[start:].lstrip("`"))
    closing = re.compile(r"(?<!`)`{%d}(?!`)" % size).search(text, start + size)
    return size, closing.end() if closing else 0


def _bold_opens(text: str, start: int, end: int) -> bool:
    before, after = text[start - 1:start] if start else "", text[end:end + 1]
    if not after or after.isspace() or after == "/":
        return False
    # 2**10 과 foo**.py 는 굵은 글씨가 아니다. 총**3건** 처럼 한글에 붙은 것은 굵은 글씨다.
    return not (before and before.isascii() and (before.isalnum() or before == "_") and after.isascii())


def _bold_closes(text: str, start: int, end: int) -> bool:
    before, after = text[start - 1:start], text[end:end + 1]
    if before.isspace() or before in "([{=,|/\\":
        return False  # f(**kwargs) … g(**kwargs), lib/**
    if after == "." and re.match(r"\.[A-Za-z0-9]", text[end:]):
        return False
    return not (before.isascii() and before.isalnum() and after.isascii() and after.isalnum())


def _bold_close(text: str, start: int, size: int) -> int:
    """닫는 별표의 자리. 바로 다음 짝별표만 본다. 건너뛰면 사이의 다른 별표를 먹는다. 없으면 0."""
    index = start
    while index < len(text):
        if text[index] == "\\":
            index += 2
        elif text[index] == "`":
            ticks, end = _code_end(text, index)
            index = end or index + ticks
        elif text[index] == "*":
            run = len(text) - index - len(text[index:].lstrip("*"))
            if run >= 2:
                return index if run == size and index > start and _bold_closes(text, index, index + run) else 0
            index += run
        else:
            index += 1
    return 0


def _link_allowed(label: str, url: str) -> bool:
    """가는 곳을 숨기는 링크는 바꾸지 않는다. 보이는 글이 다른 주소처럼 생겼거나, 주소가 이상한 것이다."""
    try:
        parts = urllib.parse.urlsplit(url)
        host = (parts.hostname or "").lower()
        parts.port  # 틀린 포트면 ValueError
    except ValueError:
        return False
    if len(url) > _MAX_URL or "@" in parts.netloc or not _HOST.fullmatch(host):
        return False
    shown = unicodedata.normalize("NFKC", label).replace("。", ".")
    shown = "".join(char for char in shown if unicodedata.category(char) != "Cf")
    shown = shown.replace("**", "").replace("`", "").strip()
    if not shown:
        return False
    named = [_bare(found.group(0).lower()) for found in _ADDRESS.finditer(shown)]
    if "://" not in shown and not named:
        return True
    if "://" not in shown and "/" not in shown and " " in shown:
        # 「새 소식 (사이트 이름)」처럼 글에 곁들인 이름은 가는 곳과 같을 때만 믿는다.
        return all(name == _bare(host) for name in named)

    def plain(address: str) -> str:
        scheme, mark, rest = address.partition("://")
        rest = rest if mark else scheme
        head, slash, tail = rest.partition("/")
        return (scheme.lower() + "://" if mark and "://" in shown else "") + (head.lower() + slash + tail).rstrip("/")

    return plain(shown) == plain(url)


def _bare(host: str) -> str:
    return host[4:] if host.startswith("www.") else host
