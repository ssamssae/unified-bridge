"""질문 3개짜리 설치 화면.

물어볼 것을 다 묻고 확인한 뒤에 파일을 쓴다. 그 전에 그만두면 아무것도 남지 않는다.
"""

from __future__ import annotations

import getpass
import warnings
from typing import Mapping, Optional, Sequence, Tuple

from .. import language
from ..language import tr
from ..types import Capabilities
from . import MESSENGERS, TOOLS, Env, Part, SetupError, ask, confirm, printable, say
from .accounts import ACCOUNTS, Account, Slot
from .gemini_folder import choose_folder
from .local_server import (
    ADDRESS,
    LINK,
    ONLY_OUTSIDE,
    PARTS,
    ask_outside,
    default_address,
    models,
    senses,
    this_computer,
)
from .pairing import Person, new_code, pretty
from .store import RUNNING, Config, Store
from .tool_windows import find_windows, how_to_start, words_of

WINDOWS_NOT_READY = "윈도에서는 아직 준비 중이에요. 윈도라면 WSL 안에서 해 주세요."
NO_REAL_WINDOW = "연결할 수 있는 %s 창이 없어서 멈췄어요. 저장한 것은 없어요. 창을 켠 뒤 setup 을 다시 해 주세요."
ASKS_LESS = "AI 가 스스로 검토하는 모드면 허가 카드가 오지 않아요. 나에게 묻게 바꾸는 법은 여기 있어요: https://github.com/ssamssae/unified-bridge/blob/main/docs/permit.md"
NO_HIDDEN_INPUT = "여기서는 토큰을 숨겨서 받을 수 없어요. 터미널을 열고 직접 실행해 주세요."

_TOKEN_TRIES = 3  # 칸마다
_REVIEWERS = ("claude", "codex", "grok")  # 켤 때의 모드에 따라 허가를 묻지 않는다


def setup(env: Env, store: Store, program: str) -> int:
    if env.windows:
        raise SetupError(tr(WINDOWS_NOT_READY))
    tool = None
    while tool is None:
        say(tr("통합 브릿지 설치 (그만두려면 Ctrl+C)"))
        say(language.HOW_TO_SWITCH[language.current()] + "\n")
        tool = _choose(tr("1/3  어떤 AI를 연결할까요?"), TOOLS, or_word=language.other())
        if tool is None:
            language.use(language.other())
            store.save_language(language.current())
            say(tr("\n이제 화면이 한국어로 나와요. 저장했어요.\n"))
    messenger = _choose(tr("2/3  어느 메신저로 연결할까요?"), MESSENGERS)
    assert messenger is not None
    combo = "%s-%s" % (tool.id, messenger.id)
    if store.running(combo):
        raise SetupError(tr(RUNNING))
    if not may_replace(store, combo):
        return 0
    # 창이나 모델, 로그인이 없으면 어차피 끝까지 갈 수 없다. 토큰과 짝짓기보다 먼저 본다.
    folder = ""
    if tool.id == "local":
        target, capabilities = _choose_model(env)
    elif tool.id == "gemini":
        target, capabilities = choose_folder(env)
    else:
        target, folder, capabilities = choose_window(env, tool.id)
    account = ACCOUNTS[messenger.id]
    if tool.id == "local" and account.receives_files:
        say(senses(env, target) + "\n")
    tell_limits(tool.id, capabilities, account)
    tokens = {slot.key: _ask_token(env, store, combo, account, slot) for slot in account.slots}
    code = new_code()
    person = _pair(env, combo, account, tokens, code)
    config = Config(
        tool=tool.id,
        messenger=messenger.id,
        agent_session=target,
        chat_id=person.chat_id,
        sender_id=person.sender_id,
        pairing_code=code,
        folder=folder,
    )
    save(store, combo, config, tokens, tr("\n설치를 마쳤어요."))
    say(tr("\n켜기       %s run %s") % (program, combo))
    say(tr("상태 확인  %s doctor") % program)
    if tool.id in _REVIEWERS:
        say("\n" + tr(ASKS_LESS))
    return 0


def may_replace(store: Store, combo: str) -> bool:
    """이미 설치한 조합이면 덮어쓸지 묻는다."""
    if not store.exists(combo):
        return True
    say(tr("%s 조합은 이미 설치돼 있어요. 덮어쓰면 옛 설정은 따로 보관해요.") % combo)
    if not confirm(tr("덮어쓸까요?")):
        say(tr("그대로 뒀어요."))
        return False
    say()
    return True


def save(store: Store, combo: str, config: Config, tokens: Mapping[str, str], done: str) -> None:
    backup = store.save(combo, config, tokens)
    store.save_language(language.current())  # 서비스나 다른 터미널에서 켜도 같은 언어로 말하게
    say(done)
    say(tr("  설정 폴더  %s") % store.folder(combo))
    if backup is not None:
        say(tr("  이전 설정  %s") % backup)


def _choose(title: str, parts: Sequence[Part], or_word: str = "") -> Optional[Part]:
    """고른 것. 번호 대신 or_word 를 적었으면 None."""
    say(title)
    for number, part in enumerate(parts, 1):
        say("  %d) %s%s" % (number, tr(part.label), "" if part.ready else tr(" (아직 준비 중)")))
    while True:
        number = pick(len(parts), or_word)
        if number < 0:
            return None
        part = parts[number]
        if part.ready:
            say()
            return part
        say(tr("%s: 아직 준비 중이에요. 다른 번호를 골라 주세요.") % tr(part.label))


def pick(count: int, or_word: str = "") -> int:
    """고른 번호. 0부터 센다. 번호 대신 or_word 를 적었으면 -1."""
    while True:
        answer = ask(tr("번호: "))
        if or_word and answer.lower() == or_word:
            return -1
        if answer.isdecimal() and 1 <= int(answer) <= count:
            return int(answer) - 1
        say(tr("1부터 %d 사이의 번호를 적어 주세요.") % count)


def tell_limits(tool: str, capabilities: Capabilities, account: Account) -> None:
    """이 조합에서 안 되는 것 한 줄. 다 되면 말하지 않는다."""
    notes = []
    media = [
        label for kind, label in (("photo", tr("사진")), ("file", tr("파일")), ("voice", tr("음성")))
        if not (getattr(capabilities, kind) and account.receives_files)
    ]
    if media:
        notes.append(tr("글만 보낼 수 있고 %s은 못 보내요.") % tr("·").join(media))
    if not capabilities.approval and tool != "local":  # 로컬 모델은 질문을 하지 않는다
        notes.append(tr("%s 물어보는 것에는 컴퓨터에서 답해야 해요.") % words_of(tool).subject)
    if not (capabilities.typing and account.shows_typing):
        notes.append(tr("「입력 중」 표시는 나오지 않아요."))
    if notes:
        say(tr("미리 알려 드려요: %s\n") % " ".join(notes))


def choose_window(env: Env, tool: str, session: str = "") -> Tuple[str, str, Capabilities]:
    """(창의 자리, 그 AI 의 폴더, 할 수 있는 일). session 은 먼저 볼 tmux 세션이다. 거기에 창이 하나면 묻지 않고 고른다."""
    name = words_of(tool).name
    found = find_windows(env, tool)
    windows = [window for window in found if window.capabilities]
    refused = [window for window in found if window.reason]
    if refused:
        say(tr("붙지 않는 창이 있어요."))
        for window in refused:
            say("  %s\n    → %s" % (window.label, window.reason))
        say()
    if not windows:
        raise SetupError(tr(NO_REAL_WINDOW) % name if refused else how_to_start(tool))
    known = [window for window in windows if window.target.startswith("=%s:" % session)]
    if len(known) == 1:
        windows = known
    if len(windows) == 1:
        window = windows[0]
        say(tr("%s 창을 찾았어요: %s\n") % (name, window.label))
        return window.target, window.folder, window.capabilities
    say(tr("%s 창이 %d개 있어요. 어느 창에 연결할까요?") % (name, len(windows)))
    for number, window in enumerate(windows, 1):
        say("  %d) %s" % (number, window.label))
    window = windows[pick(len(windows))]
    say()
    return window.target, window.folder, window.capabilities


def _choose_model(env: Env) -> Tuple[str, Capabilities]:
    """로컬 모델은 창이 없다. 서버와 모델을 고른다."""
    server = _choose(tr("로컬 모델을 어느 프로그램으로 돌리나요?"), PARTS)
    assert server is not None
    address = _ask_address(default_address(env, server.id))
    if server.id == "lmstudio":
        say(tr(LINK) + "\n")
    outside = models(server.id, address)
    names, target = list(outside), ""
    while not target:
        if len(names) == 1:
            model = names[0]
            say(tr("모델을 찾았어요: %s\n") % printable(model))
        else:
            say(tr("모델이 %d개 있어요. 어느 모델을 쓸까요?") % len(names))
            for number, name in enumerate(names, 1):
                say("  %d) %s%s" % (number, printable(name), tr("  (이 컴퓨터 밖에서 돌아요)") if outside[name] else ""))
            model = names[pick(len(names))]
            say()
        target = ask_outside(" ".join((server.id, address, model)))
        if not target and len(names) == 1:
            raise SetupError(tr(ONLY_OUTSIDE))
    return target, env.tool("local", target).capabilities()


def _ask_address(default: str) -> str:
    while True:
        try:
            return this_computer(ask(tr("서버 주소 (그냥 엔터면 %s): ") % default, ADDRESS) or default)
        except SetupError as exc:
            say(str(exc))


def _ask_token(env: Env, store: Store, combo: str, account: Account, slot: Slot) -> str:
    say(tr(slot.guide))
    for _ in range(_TOKEN_TRIES):
        token = _hidden(tr(slot.prompt)).strip()
        if not slot.shape.fullmatch(token):
            say(tr(slot.mismatch))
            continue
        taken = store.combo_using_bot(combo, slot, token)
        if taken:
            say(tr(account.taken) % taken)
            continue
        reply = account.check(env, slot.key, token)
        if not reply.error:
            say(tr("토큰을 확인했어요") + (": " + reply.result if reply.result else "."))
            if reply.missing:
                say(reply.missing)
            return token
        if reply.again:
            raise SetupError(reply.error)
        say(reply.error)
    raise SetupError(tr(account.give_up))


def _hidden(prompt: str) -> str:
    with warnings.catch_warnings():
        # 화면을 숨길 수 없으면 getpass 는 경고만 하고 보이는 채로 받는다. 그때는 받지 않는다.
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            return getpass.getpass(prompt)
        except getpass.GetPassWarning:
            raise SetupError(tr(NO_HIDDEN_INPUT)) from None


def _pair(env: Env, combo: str, account: Account, tokens: Mapping[str, str], code: str) -> Person:
    # 디스코드는 연결하기 전에 온 글을 나중에 주지 않는다. 받을 준비가 된 뒤에 코드를 보인다.
    wait = account.listen(env, combo, tokens)
    say("\n%s\n" % account.pair_guide(env, tokens))
    say("     %s\n" % pretty(code))
    say(tr("코드를 보낸 사람만 이 브릿지를 쓸 수 있어요. 10분 안에 한 번만 쓸 수 있어요."))
    say(tr("기다리는 중이에요…"))
    person = wait(code)
    say(tr("연결했어요: %s (번호 %s)") % (person.name or tr("이름 없음"), person.sender_id))
    if account.after_pairing:
        say(tr(account.after_pairing))
    return person
