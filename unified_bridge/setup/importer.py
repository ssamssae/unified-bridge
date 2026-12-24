"""옛 브릿지의 설정을 가져오는 화면. 새 설정 폴더에 복사만 하고 옛것은 그대로 둔다.

메신저에는 아무것도 묻지 않는다. 옛 브릿지가 켜져 있어도 그 글을 가로채지 않는다.
"""

from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

from ..language import tr
from ..types import Capabilities
from . import OLD_COMBOS, Env, SetupError, confirm, printable, say
from .accounts import ACCOUNTS
from .install import WINDOWS_NOT_READY, choose_window, may_replace, pick, save, tell_limits
from .local_server import ONLY_OUTSIDE, SERVERS, ask_outside
from .old_bridges import Found, Old, find, how_to_stop, registered, running, shown
from .pairing import new_code
from .store import RUNNING, Config, Store, messenger_of, tool_of

NOTHING_FOUND = "이 컴퓨터에서 옛 브릿지의 설정을 찾지 못했어요. 처음이라면 unified-bridge setup 으로 설치해 주세요."
NOTHING_READY = "지금 가져올 수 있는 옛 설정이 없어요. 바꾼 것은 없어요."
DRY_RUN = "보여 주기만 했어요. 아무것도 쓰지 않았어요."
BOT_TAKEN = """이 봇은 %s 조합이 이미 쓰고 있어요. 봇 하나를 두 조합이 같이 쓰면 글을 서로 가로채요.
그 조합을 remove 로 지운 뒤 다시 해 주세요."""
OTHER_TMUX = """옛 브릿지는 따로 켠 tmux(tmux -L)의 창을 썼어요. 통합 브릿지는 그냥 tmux 로 켠 창에만 연결해요.
"""


def import_old(env: Env, store: Store, program: str, dry_run: bool) -> int:
    if env.windows:
        raise SetupError(tr(WINDOWS_NOT_READY))
    found = find(env)
    if not found:
        say(tr(NOTHING_FOUND))
        return 1
    ready = _show(env, store, found)
    if not ready:
        say(tr(NOTHING_READY))
        return 1
    if dry_run:
        say(tr("가져오면 고른 것만 이렇게 만들어요. 옛 파일은 그대로 둬요."))
        for each in ready:
            folder = shown(env, store.folder(each.source.combo))
            say(tr("  %s/  (폴더 0700)  token.json, config.json  (파일 0600)") % folder)
        say("\n" + tr(DRY_RUN))
        return 0
    if len(ready) == 1 and not confirm(tr("가져올까요?")):
        say(tr("그대로 뒀어요."))
        return 0
    return _import(env, store, program, _pick(ready))


def offer(env: Env, store: Store, program: str) -> Optional[int]:
    """setup 이 맨 먼저 부른다. 가져오지 않았으면 None 이고, 그러면 처음부터 설치한다."""
    if env.windows:
        return None
    found = [each for each in find(env) if not _imported(store, each)]
    if not found:
        return None
    ready = _show(env, store, found)
    if not ready or not confirm(tr("가져올까요? 토큰을 다시 붙이지 않아도 돼요. 아니요면 처음부터 설치해요.")):
        say()
        return None
    return _import(env, store, program, _pick(ready))


def _show(env: Env, store: Store, found: Sequence[Found]) -> List[Found]:
    """옛 설정의 목록. 번호를 붙인 것, 곧 가져올 수 있는 것을 돌려준다."""
    ready = [each for each in found if each.old is not None]
    say(tr("이 컴퓨터에 옛 브릿지의 설정이 있어요. 토큰과 대화 번호는 보여 주지 않아요."))
    for number, each in enumerate(ready, 1):
        say("  %d) %s%s" % (number, _line(env, each), tr("  (이미 가져왔어요)") if _imported(store, each) else ""))
    if len(ready) < len(found):
        say(tr("\n가져올 수 없는 것"))
        for each in found:
            if each.old is None:
                say("  %s\n    → %s" % (_line(env, each), each.reason))
    say()
    return ready


def _line(env: Env, each: Found) -> str:
    return "%s  %s" % (tr(each.source.label), shown(env, each.source.path(env)))


def _imported(store: Store, each: Found) -> bool:
    combo = each.source.combo
    for name in (combo, *(old for old, new in OLD_COMBOS.items() if new == combo)):
        try:
            if each.old is not None and store.exists(name) and store.tokens(name) == each.old.tokens:
                return True
        except SetupError:
            continue
    return False


def _pick(ready: Sequence[Found]) -> Found:
    if len(ready) == 1:
        return ready[0]
    say(tr("어느 것을 가져올까요? 한 번에 하나씩 가져와요."))
    return ready[pick(len(ready))]


def _import(env: Env, store: Store, program: str, each: Found) -> int:
    source, old = each.source, each.old
    assert old is not None
    combo, account = source.combo, ACCOUNTS[messenger_of(source.combo)]
    say()
    if store.running(combo):
        raise SetupError(tr(RUNNING))
    for slot in account.slots:
        taken = store.combo_using_bot(combo, slot, old.tokens[slot.key])
        if taken:
            raise SetupError(tr(BOT_TAKEN) % taken)
    if not may_replace(store, combo):
        return 0
    target, folder, capabilities = _choose_target(env, tool_of(combo), old)
    tell_limits(tool_of(combo), capabilities, account)
    pids = running(env, source)  # 목록을 못 읽으면 저장하기 전에 멈춘다
    config = Config(
        tool=tool_of(combo),
        messenger=messenger_of(combo),
        agent_session=target,
        chat_id=old.chat_id,
        sender_id=old.sender_id,
        pairing_code=new_code(),  # 짝짓기를 하지 않았다. 아무도 모르는 코드라서 걸러지는 글이 없다
        folder=folder,
    )
    save(store, combo, config, old.tokens, tr("가져왔어요. 옛 파일은 그대로 있어요."))
    say(tr("  토큰, 대화 상대, 연결할 곳만 옮겼어요. 옛 브릿지의 다른 설정은 옮기지 않았어요."))
    if pids or registered(env, source):
        say(tr("\n%s 같은 봇을 둘이 받으면 글을 나눠 받아요. 새 브릿지를 켜기 전에 옛 브릿지를 꺼 주세요.") % (
            tr("옛 브릿지가 아직 켜져 있어요.") if pids else tr("옛 브릿지가 컴퓨터를 켤 때 자동으로 켜지게 돼 있어요.")))
        say(how_to_stop(env, source, pids))
    say(tr("\n켜기       %s run %s") % (program, combo))
    say(tr("상태 확인  %s doctor %s") % (program, combo))
    say(tr("되돌리기   %s remove %s  (새로 만든 것만 지워요)") % (program, combo))
    return 0


def _choose_target(env: Env, tool: str, old: Old) -> Tuple[str, str, Capabilities]:
    if tool != "local":
        if old.tmux_server != "default":
            say(tr(OTHER_TMUX))
            return choose_window(env, tool)
        return choose_window(env, tool, old.session)
    target = old.models[0]
    if len(old.models) > 1:
        say(tr("옛 설정에 모델이 %d개 있어요. 통합 브릿지는 하나만 써요. 어느 모델을 쓸까요?") % len(old.models))
        for number, model in enumerate(old.models, 1):
            server, _, name = model.split(" ", 2)
            say("  %d) %s  (%s)" % (number, printable(name), SERVERS[server].name))
        target = old.models[pick(len(old.models))]
        say()
    target = ask_outside(target)
    if not target:
        raise SetupError(tr(ONLY_OUTSIDE))
    return target, "", env.tool("local", target).capabilities()
