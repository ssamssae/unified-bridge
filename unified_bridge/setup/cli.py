"""명령을 나눈다. 모르는 인자는 화면에 되풀이하지 않는다. 토큰을 잘못 붙였을 수 있다."""

from __future__ import annotations

import logging
import os
import sys
from typing import List, Optional, Sequence, Tuple

from .. import language
from ..feedback import link
from ..language import tr
from . import OLD_COMBOS, READY_COMBOS, Env, SetupError, confirm, say, service
from .accounts import ACCOUNTS
from .doctor import doctor
from .importer import import_old, offer
from .install import setup
from .runner import run
from .serve import serve
from .store import Store, messenger_of

USAGE = """통합 브릿지 — 내 컴퓨터의 AI 도구를 메신저에서 씁니다.

  {0} setup                       설치. 질문 3개에 답합니다
  {0} import [--dry-run]          옛 브릿지의 설정 가져오기. 토큰을 다시 붙이지 않습니다
  {0} run <조합>                  브릿지 켜기. Ctrl+C 로 끕니다
  {0} doctor [조합]               상태 확인
  {0} list                        설치한 조합 보기
  {0} feedback [조합]             안 되는 것을 알리는 글 칸의 주소
  {0} remove <조합>               조합이 만든 파일 지우기
  {0} service install <조합>      로그인할 때 저절로 켜기
  {0} service uninstall <조합>    저절로 켜기를 끄고 지우기
  {0} service status [조합]       저절로 켜기가 잘 되는지 보기
  {0} service [조합] --dry-run    등록할 파일의 내용만 보기

지금 되는 조합: {1}"""

FEEDBACK = """안 되는 것이나 바라는 것을 아래의 글 칸에 적어 주세요. 브라우저에서 열고, 로그인은 하지 않아요.
주소에는 브릿지의 판, AI, 메신저, 컴퓨터의 종류만 들어 있어요."""
BAD_COMMAND = "모르는 명령이거나 인자가 맞지 않아요."
NONE_INSTALLED = "설치한 조합이 없어요. unified-bridge setup 으로 먼저 설치해 주세요."
NOT_INSTALLED = "설치하지 않은 조합이에요. unified-bridge list 로 설치한 조합을 볼 수 있어요."


def main(argv: Optional[Sequence[str]] = None, env: Optional[Env] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    env = env or Env()
    store = Store(env.home)
    language.use(store.language() or env.language)
    first = language.current()
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")  # 한글이나 ✅ 를 못 다루는 터미널에서 죽지 않게
    try:
        return _dispatch(args, env, store)
    except SetupError as exc:
        print(exc, file=sys.stderr, flush=True)
    except (KeyboardInterrupt, EOFError):
        same = language.current() == first
        print(tr("\n그만뒀어요. 바꾼 것은 없어요." if same else "\n그만뒀어요. 언어 말고는 바꾼 것이 없어요."),
              file=sys.stderr, flush=True)
    except OSError as exc:
        print(tr("파일을 읽거나 쓰지 못했어요: %s (%s)") % (exc.filename, exc.strerror), file=sys.stderr, flush=True)
    return 1


def _dispatch(args: List[str], env: Env, store: Store) -> int:
    command, rest = (args[0], args[1:]) if args else ("help", [])
    window: List[str] = []
    if command == "service":
        command, rest, window = _service_words(rest)
    dry_run = command in ("service", "service install", "import") and "--dry-run" in rest
    if dry_run:
        rest.remove("--dry-run")
        command = command.split()[0]
    if command in ("help", "-h", "--help"):
        say(tr(USAGE).format(_program(), ", ".join(READY_COMBOS)))
        return 0
    shape = {"setup": (0, 0), "import": (0, 0), "list": (0, 0), "run": (1, 1), "remove": (1, 1), "doctor": (0, 1),
             "feedback": (0, 1),
             "service": (0, 1) if dry_run else (1, 0), "service install": (1, 1), "service uninstall": (1, 1),
             "service status": (0, 1), "service run": (1, 1)}
    least, most = shape.get(command, (1, 0))
    if not least <= len(rest) <= most:
        print(tr(BAD_COMMAND) + "\n", file=sys.stderr)
        print(tr(USAGE).format(_program(), ", ".join(READY_COMBOS)), file=sys.stderr, flush=True)
        return 2
    if rest and rest[0] not in READY_COMBOS and rest[0] not in OLD_COMBOS:
        raise SetupError(tr("그 조합은 없거나 아직 준비 중이에요. 지금 되는 조합: ") + ", ".join(READY_COMBOS))

    if command == "service run":  # 사람이 아니라 launchd 나 systemd 가 부른다
        return serve(env, store, rest[0], window)
    if command == "run":
        logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(message)s")
    else:
        # 부품의 기록은 영어 코드다. 설치 화면에 섞이지 않게 한다.
        logging.getLogger("unified_bridge").addHandler(logging.NullHandler())
    if command == "setup":
        imported = offer(env, store, _program())
        return setup(env, store, _program()) if imported is None else imported
    if command == "import":
        return import_old(env, store, _program(), dry_run)
    if command == "remove":
        return _remove(env, store, rest[0])
    if command == "service uninstall":  # 설정을 먼저 지웠어도 할 수 있어야 한다
        return service.uninstall(env, store, rest[0])
    combos = rest or store.combos()
    if command == "feedback":  # 설치를 못 한 사람도 쓴다
        say(tr(FEEDBACK))
        say(link(combos[0] if len(combos) == 1 else "", env.platform, env.proc_dir))
        return 0
    if not combos:
        say(tr(NONE_INSTALLED))
        return 0 if command == "list" else 1
    if not all(store.exists(combo) for combo in combos):
        raise SetupError(tr(NOT_INSTALLED))
    if command == "run":
        return run(env, store, combos[0])
    if command == "doctor":
        return 0 if all([doctor(env, store, combo) for combo in combos]) else 1
    if command == "service":
        return service.dry_run(env, combos)
    if command == "service install":
        return service.install(env, store, combos[0], _program())
    if command == "service status":
        return service.status(env, store, combos)
    for combo in combos:
        say("%s  %s" % (combo, tr("켜져 있어요") if store.running(combo) else tr("꺼져 있어요")))
    return 0


def _service_words(rest: List[str]) -> Tuple[str, List[str], List[str]]:
    """(명령, 나머지 인자, 같이 켤 창의 명령). 창의 명령은 등록 파일에만 있고 -- 뒤에 온다."""
    window: List[str] = []
    if rest[:1] == ["run"] and "--" in rest:
        cut = rest.index("--")
        rest, window = rest[:cut], rest[cut + 1:]
    if rest and rest[0] in ("install", "uninstall", "status", "run"):
        return "service " + rest[0], rest[1:], window
    return "service", rest, window


def _remove(env: Env, store: Store, combo: str) -> int:
    folders = store.owned(combo)
    registered = service.registered(env, combo)
    if registered is not None:
        folders.insert(0, registered)
    if not folders:
        raise SetupError(tr(NOT_INSTALLED))
    say(tr("%s 조합이 만든 파일을 지워요. 되돌릴 수 없어요.") % combo)
    for folder in folders:
        say("  " + str(folder))
    if not confirm(tr("지울까요?")):
        say(tr("그대로 뒀어요."))
        return 0
    if registered is not None:
        service.withdraw(env, combo)
    kept = store.remove(combo)
    say(tr("지웠어요. %s의 봇은 그대로 있어요.") % tr(ACCOUNTS[messenger_of(combo)].name))
    for folder in kept:
        say(tr("다른 파일이 들어 있어서 이 폴더는 남겼어요: %s") % folder)
    return 0


def _program() -> str:
    """사용자가 방금 부른 그대로 안내한다."""
    if os.path.basename(sys.argv[0]) == "__main__.py":
        return "python3 -m unified_bridge"
    return "unified-bridge"
