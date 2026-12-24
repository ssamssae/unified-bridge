"""제미나이(agy acp)가 보낸 허가 요청과 질문 양식을 메신저의 질문으로 바꾼다. 프로세스도 파일도 모른다.

agy 1.6.3 이 실제로 보낸 것에 맞췄다. 허가 요청의 rawInput 은 도구에 들어갈 값 그대로다. 그 값을 모두 보여
주고, 다 보여 줄 수 없으면 「거절」만 준다. 보기는 이번 한 번만 허락하는 것과 거절하는 것만 쓴다.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from ..invisible import has_invisible, has_odd_space, mark_invisible, mark_odd_spaces
from ..language import tr
from ..types import Choice, QuestionResult

SHOWN_MAX = 1500  # 이보다 길면 메신저에서 다 보기 어렵다
ALLOW, DENY = "허락", "거절"

PERMIT_TEXT = "도구를 이번 한 번 써도 되는지 물어봐요."
# 제미나이는 브릿지가 켜서 컴퓨터에 허락할 창이 없다. 거절한 뒤 컴퓨터에서 다시 시켜야 한다
CLIPPED_TEXT = "무엇을 허락하는지 다 보이지 않아서 여기서는 거절만 할 수 있어요. 꼭 필요하면 컴퓨터의 그 폴더에서 agy -c 를 켜서 시켜 주세요."
LACKING_TEXT = "꼭 있어야 할 값(명령, 파일 이름, 내용)이 오지 않았어요."
HIDDEN_TEXT = "보여 주지 않은 값이 있어요: %s."
UNKNOWN_TEXT = "무엇을 하려는지 읽지 못했어요."
NUMBER_TEXT = "숫자로 답해 주세요."

YES, NO = "예", "아니요"

# 허가 카드에서 값 앞에 적는 이름. 없는 이름은 agy 가 준 그대로 적는다.
_LABELS = {
    "run_command": {"CommandLine": "명령", "Cwd": "폴더"},
    "write_file": {"Path": "쓸 파일", "Content": "내용", "Overwrite": "덮어쓰기"},
    "edit_file": {"Path": "고칠 파일", "Target": "바꿀 글", "Replacement": "새 글"},
    "read_file": {"Path": "읽을 파일"},
}
# 이것이 글로 오지 않으면 무엇을 하려는지 모른다. 파일에 들어갈 글은 비어 있어도 된다
_NEEDED = {
    "run_command": ("CommandLine",), "write_file": ("Path", "Content"),
    "edit_file": ("Path", "Target", "Replacement"), "read_file": ("Path",),
}
# 하는 일을 바꾸지 않는 값. AI 가 붙인 설명과, 뒤로 넘기기 전에 기다리는 시간이다.
_NOT_SHOWN = frozenset({"toolSummary", "toolAction", "WaitMsBeforeAsync"})
# 파일에 들어갈 글. 보통 빈칸처럼 보이는 다른 글자가 흔하다. 명령과 이름에서는 그런 글자도 가린다.
_WRITING = frozenset({"Content", "Target", "Replacement"})
_COUNTING = re.compile(r"The agent has \d+ questions?\.?")

Json = Dict[str, Any]


@dataclass
class Permit:
    """허가 요청 하나. picks 는 보기의 차례대로 agy 에 돌려줄 번호다. 빈 글이면 취소로 답한다."""

    id: Any
    call: str
    question: QuestionResult
    picks: Tuple[str, ...]

    def reply(self, choice: Choice) -> Json:
        if len(choice.options) != 1:
            return cancelled()
        picked = self.picks[choice.options[0]]
        return {"outcome": {"outcome": "selected", "optionId": picked}} if picked else cancelled()

    def allows(self, choice: Choice) -> bool:
        return len(self.picks) == 2 and choice.options == (0,)


def cancelled() -> Json:
    return {"outcome": {"outcome": "cancelled"}}


def read_permit(id_: Any, params: Json, folder: str) -> Permit:
    """모르는 모양이어도 카드는 준다. 그때는 「거절」만 있다."""
    call = _dict(params.get("toolCall"))
    name, values = str(call.get("name") or ""), call.get("rawInput")
    allow, deny = _option(params, "allow_once"), _option(params, "reject_once")
    readable = bool(name) and isinstance(values, dict) and bool(values)
    parts, odd = _parts(name, values, folder) if readable else ([str(call.get("title") or "")], False)
    shown = "\n\n".join(part for part in parts if part)
    lacking = readable and _lacks(name, values)
    whole = readable and not lacking and bool(allow) and len(shown) <= SHOWN_MAX and not odd and not has_invisible(shown)
    if len(shown) > SHOWN_MAX:
        shown = shown[:SHOWN_MAX] + "…"
    trouble = [] if whole else [tr(CLIPPED_TEXT)]
    if lacking:
        hidden = [key for key in values if key in _NOT_SHOWN]
        trouble = [tr(LACKING_TEXT), *([tr(HIDDEN_TEXT) % ", ".join(hidden)] if hidden else []), *trouble]
    elif not readable:
        trouble.insert(0, tr(UNKNOWN_TEXT))
    prompt = "\n\n".join(part for part in (tr(PERMIT_TEXT), mark_invisible(shown), " ".join(trouble)) if part)
    options = (tr(ALLOW), tr(DENY)) if whole else (tr(DENY),)
    return Permit(id_, str(call.get("toolCallId") or ""), QuestionResult(prompt, options),
                  (allow, deny) if whole else (deny,))


def _lacks(name: str, values: Json) -> bool:
    """허락하기 전에 꼭 봐야 할 값이 없다. 모르는 도구는 보여 줄 값이 하나는 있어야 한다."""
    if name not in _NEEDED:
        return all(key in _NOT_SHOWN for key in values)
    needed = [(key, values.get(key)) for key in _NEEDED[name]]
    return any(not isinstance(value, str) or (key not in _WRITING and not value.strip()) for key, value in needed)


def _parts(name: str, values: Json, folder: str) -> Tuple[List[str], bool]:
    """(보여 줄 글, 명령이나 이름에 보통이 아닌 빈칸이 있는가)."""
    labels = _LABELS.get(name, {})
    parts, odd = [] if labels and not _lacks(name, values) else [tr("도구:\n") + name], False
    known = [key for key in labels if key in values]
    for key in known + [key for key in values if key not in labels and key not in _NOT_SHOWN]:
        value = values[key]
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        if key not in _WRITING:
            odd, text = odd or has_odd_space(text), mark_odd_spaces(text)
        parts.append("%s:\n%s" % (tr(labels[key]) if key in labels else key, text or tr("(없음)")))
    if name == "run_command" and "Cwd" not in values:
        parts.append("%s:\n%s" % (tr("폴더"), folder))
    return parts, odd


def _option(params: Json, kind: str) -> str:
    """그 종류의 보기가 하나뿐일 때만 그 번호. 「항상 허락」은 종류가 달라서 고르지 않는다."""
    options = params.get("options")
    found = [option.get("optionId") for option in options if isinstance(option, dict) and option.get("kind") == kind
             ] if isinstance(options, list) else []
    return found[0] if len(found) == 1 and isinstance(found[0], str) else ""


@dataclass(frozen=True)
class _Field:
    key: str
    kind: str  # one | many | yes | number | text
    question: QuestionResult
    values: Tuple[Any, ...] = ()  # 보기의 차례대로 돌려줄 값
    other: str = ""  # 직접 쓴 답을 넣을 칸
    whole_number: bool = False


@dataclass
class Form:
    """질문 양식 하나. 칸마다 한 번씩 묻고, 다 답하면 한꺼번에 돌려준다."""

    id: Any
    call: str
    fields: List[_Field]
    content: Json = field(default_factory=dict)
    place: int = 0

    @property
    def question(self) -> QuestionResult:
        return self.fields[self.place].question

    @property
    def done(self) -> bool:
        return self.place >= len(self.fields)

    def reply(self) -> Json:
        return {"action": "accept", "content": self.content}

    def take(self, choice: Choice) -> str:
        """답을 적고 다음 칸으로 간다. 받을 수 없으면 사용자에게 할 말."""
        one, text = self.fields[self.place], choice.text.strip()
        if one.kind in ("one", "yes") and choice.options:
            self.content[one.key] = one.values[choice.options[0]]
        elif one.kind == "many":  # 아무것도 안 고르고 끝냈으면 빈 목록이다
            self.content[one.key] = [one.values[index] for index in choice.options]
        elif one.kind == "text" and text:
            self.content[one.key] = choice.text
        elif one.kind == "number":
            try:
                self.content[one.key] = int(text) if one.whole_number else float(text)
            except ValueError:
                return tr(NUMBER_TEXT)
        if text and one.other:
            self.content[one.other] = choice.text
        self.place += 1
        return ""


def declined() -> Json:
    return {"action": "decline"}


def withdrawn() -> Json:
    return {"action": "cancel"}


def read_form(id_: Any, params: Json, asks_itself: bool) -> Optional[Form]:
    """모르는 모양의 칸이 하나라도 있으면 None. asks_itself 는 제미나이가 스스로 물은 것이다(MCP 서버가 아니다)."""
    if params.get("mode", "form") != "form":
        return None
    schema = _dict(params.get("requestedSchema"))
    properties, title = _dict(schema.get("properties")), str(params.get("message") or "")
    others = {key + "_other" for key in properties} & set(properties)
    keys = [key for key in properties if key not in others]
    fields: List[_Field] = []
    for number, key in enumerate(keys, 1):
        count = "(%d/%d) " % (number, len(keys)) if len(keys) > 1 else ""
        lead = "" if asks_itself or _COUNTING.fullmatch(title) else title + "\n\n"
        read = _read_field(key, _dict(properties[key]), key + "_other" if key + "_other" in others else "", lead + count)
        if read is None:
            return None
        fields.append(read)
    return Form(id_, str(params.get("toolCallId") or ""), fields) if fields else None


def _read_field(key: str, schema: Json, other: str, lead: str) -> Optional[_Field]:
    prompt = lead + str(schema.get("title") or schema.get("description") or key)
    kind = schema.get("type")
    if kind == "boolean":
        return _Field(key, "yes", _question(prompt, (tr(YES), tr(NO))), (True, False))
    if kind in ("number", "integer"):
        return _Field(key, "number", _question(prompt, free=True), whole_number=kind == "integer")
    many = kind == "array"
    if not many and kind != "string":
        return None
    choices = _choices(_dict(schema.get("items")) if many else schema)
    if not choices:
        return None if many else _Field(key, "text", _question(prompt, free=True))
    details = ["%d. %s\n   %s" % (number, name, detail) for number, (_, name, detail) in enumerate(choices, 1) if detail]
    if details:
        prompt += "\n\n" + "\n".join(details)
    question = _question(prompt, tuple(name for _, name, _ in choices), many, bool(other))
    return _Field(key, "many" if many else "one", question, tuple(value for value, _, _ in choices), other)


def _choices(schema: Json) -> List[Tuple[Any, str, str]]:
    """(돌려줄 값, 보일 이름, 설명)."""
    listed = schema.get("oneOf") or schema.get("anyOf")
    if isinstance(listed, list):
        return [(one["const"], str(one.get("title") or one["const"]), str(one.get("description") or ""))
                for one in listed if isinstance(one, dict) and "const" in one]
    plain = schema.get("enum")
    return [(value, str(value), "") for value in plain] if isinstance(plain, list) else []


def _question(prompt: str, options: Tuple[str, ...] = (), many: bool = False, free: bool = False) -> QuestionResult:
    return QuestionResult(mark_invisible(prompt), tuple(mark_invisible(option) for option in options), many, free)


def _dict(value: Any) -> Json:
    return value if isinstance(value, dict) else {}
