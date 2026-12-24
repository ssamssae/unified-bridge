"""클로드의 도구 허가 창을 읽고, 메신저에 보일 글로 바꾼다. tmux 도 파일도 모른다.

클로드 2.1.357 의 실물 화면에 맞췄다. 허가를 기다리는 동안에는 도구 호출이 대개 기록에 없고, 답한 뒤에야
적힌다. 그래서 화면에서 읽되 무엇을 허락하는지 다 보일 때만 「허락」을 준다. 기록에 있으면 견준다. 클로드는
폭 없는 글자를 <U+200B> 처럼 적어 주지만 ESC 같은 제어 문자는 지우고 보여 준다. 그것은 허락한 뒤 기록에서 본다.

명령과 설명에는 무엇이든 들어갈 수 있다. 클로드는 여러 줄 글의 줄마다 │ 를 그리고 파일 내용에는 줄 번호를
붙인다. 그래서 첫 칸부터 그린 가로줄은 창의 것이다. 이 틀과 조금이라도 다르면 다 보이는 것으로 치지 않는다.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote, urlsplit

from ..invisible import has_invisible, has_odd_space, mark_odd_spaces
from ..language import tr
from ..types import QuestionResult
from .card_tool import _PERMIT_OPTIONS, _SUBJECT_MAX, _plain
from .terminal_text import compact

ALLOW, DENY = _PERMIT_OPTIONS

PERMIT_TEXT = "도구를 이번 한 번 써도 되는지 물어봐요."
PLAN_TEXT = "클로드가 세운 계획대로 시작해도 되는지 물어봐요. 허락하면 파일을 고칠 때마다 다시 물어봐요."
AGENT_TEXT = "클로드가 일을 맡긴 하위 에이전트가 도구를 이번 한 번 써도 되는지 물어봐요."
CLIPPED_TEXT = "무엇을 허락하는지 다 보이지 않아요. 컴퓨터에서 확인하고 허락해 주세요."
FOLDER_TEXT = "어느 폴더에서 실행하는지 읽지 못했어요. 컴퓨터에서 확인하고 허락해 주세요."
DIFFERS_TEXT = "화면의 내용이 클로드의 기록과 달라요. 컴퓨터에서 확인하고 허락해 주세요."

_RULE = re.compile(r"─{8,}")
_DASH = re.compile(r"╌{8,}")
_PLAN_DASH = re.compile(r"  ╌{8,}")
_HEADS = {
    "Bash command": "command", "Edit file": "edit", "Create file": "create", "Overwrite file": "overwrite",
    "Read file": "read", "Fetch": "fetch", "Tool use": "tool",
}
_HEAD = re.compile(r" (%s)( · from the \S.*?)?(?: {3,}\S.*)?" % "|".join(_HEADS))
_QUESTIONS = {
    "edit": "Do you want to make this edit to %s?", "create": "Do you want to create %s?",
    "overwrite": "Do you want to overwrite %s?", "fetch": "Do you want to allow Claude to fetch this content?",
}
_PROCEED = "Do you want to proceed?"
_PLAN_PROCEED = "Would you like to proceed?"
_ASKING = re.compile(r" {1,3}(?:Do you want to|Would you like to) ")
_OPTION = re.compile(r"(?: |   )(?:❯| ) (\d)\. (\S.*)")  # 바뀐 줄은 이보다 안쪽에서 시작한다
_MORE = re.compile(r" [↑↓] \d+ more lines?.*")
_PLAN_MORE = re.compile(r".* [↑↓]")
_CUT = re.compile(r"\s*…(?: \+?\d+ .*)?")
_MARKED_INVISIBLE = re.compile(r"<U\+[0-9A-Fa-f]{4,6}>")
_URL, _PROMPT = "url: ", "prompt:"  # 웹 읽기 허가의 두 칸
_SEARCH = "Claude wants to search the web for: "
_TRUST = " Trust this folder?"
_CANCEL = "esc to cancel"

# 이번 한 번만 허락하는 보기. 다음부터 묻지 않거나 자동으로 바꾸는 보기는 여기에 없다.
_ONCE, _PLAN_ONCE = "Yes", "Yes, manually approve edits"

_FILES = ("edit", "create", "overwrite")
_TOOLS = {
    "command": ("Bash", "command"), "edit": ("Edit", "file_path"), "create": ("Write", "file_path"),
    "overwrite": ("Write", "file_path"), "read": ("Read", "file_path"), "fetch": ("WebFetch", "url"),
    "search": ("WebSearch", "query"), "plan": ("ExitPlanMode", ""),
}
_LABELS = {
    "command": ("", "명령"), "edit": ("고칠 파일", "고칠 내용"), "create": ("새로 쓸 파일", "내용"),
    "overwrite": ("덮어쓸 파일", "바뀔 내용"), "read": ("", "읽을 파일"), "fetch": ("", "읽을 웹 주소"),
    "search": ("", "웹에서 찾을 말"), "mcp": ("MCP 도구", "넣는 값"), "plan": ("", "계획"), "": ("", "보이는 부분"),
}


@dataclass(frozen=True)
class Permit:
    """화면에 뜬 허가 창. esc 는 늘 거절이다."""

    kind: str  # _LABELS 의 이름. 제목이 화면 밖에 있으면 빈 문자열
    text: str  # 무엇을 하려는지. 화면에 보인 그대로
    allow: str  # 이번 한 번만 허락하는 숫자 키
    whole: bool  # 무엇을 허락하는지 화면에 다 보인다
    key: str  # 같은 창이면 같은 값
    name: str = ""  # 파일이나 도구의 이름
    notes: str = ""  # 클로드가 덧붙인 주의
    agent: bool = False  # 하위 에이전트가 물었다

    @property
    def runs_in_folder(self) -> bool:
        return self.kind == "command" or self.kind in _FILES

    def shows(self, tool: str, payload: Dict[str, Any]) -> Optional[bool]:
        """기록에 적힌 도구 호출이 이 창의 것인가. 견줄 수 없으면 None."""
        if self.kind == "mcp":
            return _shows_values(self.text, payload) if tool.startswith("mcp__") else None
        wanted, field = _TOOLS.get(self.kind, ("", ""))
        if tool != wanted:
            return None
        if not field:
            return True
        real = str(payload.get(field, ""))
        if has_invisible(real) or has_odd_space(real):
            return False
        if self.kind == "command":
            return compact(real) == compact(self.text)
        if self.kind in _FILES:  # 작업 폴더에서부터 짧게 적는다. 밖이면 ../ 로 시작한다
            name = re.sub(r"^(?:~/|(?:\.\./)+)", "", compact(self.name))
            return compact("/" + real).endswith("/" + name.lstrip("/"))
        if self.kind == "fetch":
            address, _, prompt = self.text.partition("\n")
            known, asked = _address(real), str(payload.get("prompt", ""))
            return (bool(known) and address in (_URL + known, _URL + real)
                    and not has_invisible(asked) and _letters(prompt) == _letters(_PROMPT + asked))
        return bool(real) and _letters(real) in _letters(self.text)


def read_permit(lines: List[str]) -> Optional[Permit]:
    """아는 모양의 허가 창이면 읽는다. lines 는 화면의 줄이고 오른쪽 빈칸과 맨 아래 대화 이름은 뺐다."""
    first = next((i for i in range(len(lines) - 1, -1, -1) if _number(lines[i]) == 1), None)
    if first is None or not lines[-1].endswith(_CANCEL):
        return None
    asking = next((i for i in range(first - 1, max(first - 6, -1), -1) if _ASKING.match(lines[i])), None)
    if asking is None:
        return None
    question, options = compact("".join(lines[asking:first])), _options(lines[first:])
    top = _top(lines, asking)
    key = compact("\n".join(lines[top or 0:]).replace("❯", " "))
    if question == compact(_PLAN_PROCEED):
        return _read_plan(lines, asking, options, key)
    allow = [str(number) for number, label in enumerate(options, 1) if label == _ONCE]
    if len(allow) != 1 or not options[-1].startswith("No"):
        return None
    clipped = any(_MORE.fullmatch(line) for line in lines[first:])
    if top is None:
        # 창이 화면보다 길어 제목이 안 보인다.
        text = "\n".join(_unmarked(line) for line in lines[:asking] if not _DASH.fullmatch(line)).strip("\n")
        return Permit("", text, allow[0], False, key) if clipped else None
    return _read_dialog(lines, top, asking, question, allow[0], clipped, key)


def _read_dialog(lines: List[str], top: int, asking: int, question: str, allow: str, clipped: bool, key: str
                 ) -> Optional[Permit]:
    head = _HEAD.fullmatch(lines[top + 1])
    dashes = [i for i in range(top + 2, asking) if _DASH.fullmatch(lines[i])]
    if head is None or len(dashes) < 2:
        return None
    start, end = dashes[-2:]
    kind = _HEADS[head.group(1)]
    names = [_unmarked(line) for line in lines[top + 2:dashes[0]] if line]
    name = "\n".join(names)
    if kind == "tool":
        kind = "mcp" if name.endswith("(MCP)") else "search" if name.startswith(_SEARCH) else ""
    base = compact("".join(names)).rsplit("/", 1)[-1]
    expected = _QUESTIONS.get(kind, _PROCEED)
    if not kind or question != compact(expected % base if "%s" in expected else expected):
        return None
    body = lines[start + 1:end]
    text = _command(body) if kind == "command" else "\n".join(line[1:] for line in body)
    text = _whole_address(text) if kind == "fetch" and text else text
    notes = [_unmarked(line) for line in lines[end + 1:asking] if line] if kind not in ("mcp", "search") else []
    return Permit(
        kind=kind,
        text=text if text is not None else "\n".join(body),
        allow=allow,
        whole=text is not None and bool(text.strip()) and len(dashes) == 2 and not clipped
        and not any(_CUT.fullmatch(line) for line in body) and not _MARKED_INVISIBLE.search(name + text),
        key=key,
        name=name if kind in _FILES + ("mcp",) else "",
        notes="\n".join(notes),
        agent=bool(head.group(2)),
    )


def _read_plan(lines: List[str], asking: int, options: List[str], key: str) -> Optional[Permit]:
    dashes = [i for i in range(asking) if _PLAN_DASH.fullmatch(lines[i])]
    ready = max((i for i in range(asking) if lines[i] == "   Ready to code?"), default=None)
    if ready is None or _PLAN_ONCE not in options:
        return None
    inside = [i for i in dashes if i > ready]
    whole = len(inside) == 2
    body = lines[inside[0] + 1:inside[1] if whole else asking - 1] if inside else []
    text = "\n".join(line[3:] for line in body)
    whole = whole and bool(text.strip()) and not any(_PLAN_MORE.fullmatch(line) for line in body[-1:])
    return Permit("plan", text, str(options.index(_PLAN_ONCE) + 1), whole and not _MARKED_INVISIBLE.search(text), key)


def asks_trust(lines: List[str]) -> bool:
    """처음 연 폴더를 믿을지 묻는 첫 화면."""
    return _TRUST in lines and lines[-1].endswith(_CANCEL)


def question(permit: Permit, folder: str, matched: Optional[bool]) -> QuestionResult:
    """메신저에 보일 질문. matched 는 기록의 도구 호출과 견준 결과이고, 기록에 없으면 None 이다."""
    name_label, label = _LABELS[permit.kind]
    text, name = permit.text.strip("\n"), mark_odd_spaces(permit.name)
    prose = permit.kind in _FILES + ("plan",)  # 파일에 들어갈 글과 계획에는 여러 나라의 빈칸이 흔하다
    odd = has_odd_space(permit.name if prose else permit.name + text)
    parts = [tr(label) + ":\n" + (text if prose else mark_odd_spaces(text))]
    parts.insert(0, tr(name_label) + ":\n" + name if name else "")
    parts.append(tr("폴더:\n") + folder if folder and permit.runs_in_folder else "")
    parts.append(tr("클로드의 주의:\n") + permit.notes if permit.notes else "")
    shown = "\n\n".join(part for part in parts if part)
    hidden = ""
    if not permit.whole or odd or not _plain(shown):
        hidden = tr(CLIPPED_TEXT)
    elif matched is False:
        hidden = tr(DIFFERS_TEXT)
    elif permit.runs_in_folder and not folder:
        hidden = tr(FOLDER_TEXT)
    if len(shown) > _SUBJECT_MAX:
        shown = shown[:_SUBJECT_MAX] + "…"
    opening = tr(PLAN_TEXT) if permit.kind == "plan" else tr(AGENT_TEXT) if permit.agent else tr(PERMIT_TEXT)
    prompt = "\n\n".join(part for part in (opening, shown, hidden) if part)
    return QuestionResult(prompt=prompt, options=(tr(DENY),) if hidden else (tr(ALLOW), tr(DENY)))


def _top(lines: List[str], asking: int) -> Optional[int]:
    """창의 첫 가로줄."""
    rules = (i for i in range(asking - 1, -1, -1) if _RULE.fullmatch(lines[i]))
    return next((i for i in rules if _HEAD.fullmatch(lines[i + 1])), None)


def _number(line: str) -> int:
    found = _OPTION.fullmatch(line)
    return int(found.group(1)) if found else 0


def _options(lines: List[str]) -> List[str]:
    """보기의 글. 좁은 창에서 바뀐 줄은 잇는다."""
    options: List[str] = []
    for line in lines:
        if _number(line) == len(options) + 1:
            options.append(_OPTION.fullmatch(line).group(2))  # type: ignore[union-attr]
        elif not line.startswith("      "):
            break
        else:
            options[-1] += " " + line.strip()
    return options


def _command(rows: List[str]) -> Optional[str]:
    """한 줄이면 그대로, 여러 줄이면 줄마다 │ 가 있다. 어긋나면 None."""
    marked = [row.startswith(" │") for row in rows]
    if len(rows) == 1 and not marked[0]:
        return rows[0][1:]
    return "\n".join(row[3:] for row in rows) if len(rows) > 1 and all(marked) else None


def _letters(text: str) -> str:
    """견주기 위한 글. 창보다 긴 글은 줄마다 │ 가 끼어 있다."""
    return compact(text.replace("│", ""))


def _whole_address(text: str) -> str:
    """창보다 긴 주소는 여러 줄로 나뉘고 줄마다 │ 가 붙는다. 한 줄로 잇는다. 표준 주소에는 빈칸이 없다."""
    rows = [re.sub(r"^│ ?", "", row) for row in text.split("\n")]
    end = next((number for number, row in enumerate(rows) if row.startswith(_PROMPT)), len(rows))
    if not rows[0].startswith(_URL) or any(" " in row for row in [rows[0][len(_URL):]] + rows[1:end]):
        return text
    return "\n".join(["".join(rows[:end])] + text.split("\n")[end:])


def _address(url: str) -> str:
    """기록의 주소를 클로드가 허가 창에 적는 표준 모양으로 바꾼다. 한글은 %EB 처럼, 도메인의 한글은 xn-- 로 적는다.

    똑같이 바꾸지 못하면 화면과 달라져서 「거절」만 나온다. 앞에 아이디나 암호가 붙은 주소(https://a@b)는 @ 앞을
    읽을 곳으로 잘못 보기 쉬워서 바꾸지 않는다. 빈 문자열이면 견줄 수 없는 주소다.
    """
    try:
        parts = urlsplit(url)
        host, port = (parts.hostname or "").encode("idna").decode("ascii"), parts.port
    except ValueError:
        return ""
    if not host or "@" in parts.netloc or parts.scheme not in ("http", "https"):
        return ""
    place = "" if port in (None, {"http": 80, "https": 443}[parts.scheme]) else ":%d" % port
    out = parts.scheme + "://" + host + place + quote(parts.path or "/", safe="!$%&'()*+,/:;=@[]|")
    out += "?" + quote(parts.query, safe="!$%&()*+,/:;=?@[\\]^`{|}") if parts.query else ""
    return out + ("#" + quote(parts.fragment, safe="!#$%&'()*+,/:;=?@[\\]^{|}") if parts.fragment else "")


def _unmarked(line: str) -> str:
    return re.sub(r"^ (?:│ ?)?", "", line)


def _shows_values(text: str, payload: Dict[str, Any]) -> Optional[bool]:
    """넣는 값이 모두 화면에 있으면 True. 보이는 모양이 값마다 달라서, 못 찾으면 모른다고 한다."""
    shown = compact(text.replace("│", ""))
    for value in payload.values():
        if not isinstance(value, (str, int, float, bool)):
            return None
        forms: Tuple[str, ...] = (compact(str(value).replace("│", "")), compact(json.dumps(value, ensure_ascii=False)))
        if has_invisible(str(value)) or not any(form in shown for form in forms):
            return None
    return True
