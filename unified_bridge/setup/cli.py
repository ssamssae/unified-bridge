"""명령을 나눈다. 모르는 인자는 화면에 되풀이하지 않는다. 토큰을 잘못 붙였을 수 있다."""

from __future__ import annotations

import logging
import os
import sys
from typing import List, Optional, Sequence

from . import READY_COMBOS, Env, SetupError, confirm, say
from .accounts import ACCOUNTS
from .doctor import doctor
from .importer import import_old, offer
from .install import setup
from .runner import run
from .service import unit
from .store import Store, messenger_of

USAGE = """통합 브릿지 — 내 컴퓨터의 AI 도구를 메신저에서 씁니다.

  {0} setup                       설치. 질문 3개에 답합니다
  {0} import [--dry-run]          옛 브릿지의 설정 가져오기. 토큰을 다시 붙이지 않습니다
  {0} run <조합>                  브릿지 켜기. Ctrl+C 로 끕니다
  {0} doctor [조합]               상태 확인
  {0} list                        설치한 조합 보기
  {0} remove <조합>               조합이 만든 파일 지우기
  {0} service [조합] --dry-run    자동 시작 파일 내용 보기 (등록은 아직 준비 중)

지금 되는 조합: {1}"""

BAD_COMMAND = "모르는 명령이거나 인자가 맞지 않아요."
NONE_INSTALLED = "설치한 조합이 없어요. setup 으로 먼저 설치해 주세요."
NOT_INSTALLED = "설치하지 않은 조합이에요. list 로 설치한 조합을 볼 수 있어요."
SERVICE_NOT_READY = "자동 시작 등록은 아직 준비 중이에요. --dry-run 을 붙이면 내용만 볼 수 있어요."


def main(argv: Optional[Sequence[str]] = None, env: Optional[Env] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    env = env or Env()
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")  # 한글이나 ✅ 를 못 다루는 터미널에서 죽지 않게
    try:
        return _dispatch(args, env, Store(env.home))
    except SetupError as exc:
        print(exc, file=sys.stderr, flush=True)
    except (KeyboardInterrupt, EOFError):
        print("\n그만뒀어요. 바꾼 것은 없어요.", file=sys.stderr, flush=True)
    except OSError as exc:
        print("파일을 읽거나 쓰지 못했어요: %s (%s)" % (exc.filename, exc.strerror), file=sys.stderr, flush=True)
    return 1


def _dispatch(args: List[str], env: Env, store: Store) -> int:
    command, rest = (args[0], args[1:]) if args else ("help", [])
    dry_run = command in ("service", "import") and "--dry-run" in rest
    if dry_run:
        rest.remove("--dry-run")
    if command in ("help", "-h", "--help"):
        say(USAGE.format(_program(), ", ".join(READY_COMBOS)))
        return 0
    shape = {"setup": (0, 0), "import": (0, 0), "list": (0, 0), "run": (1, 1), "remove": (1, 1), "doctor": (0, 1),
             "service": (0, 1)}
    least, most = shape.get(command, (1, 0))
    if not least <= len(rest) <= most:
        print(BAD_COMMAND + "\n", file=sys.stderr)
        print(USAGE.format(_program(), ", ".join(READY_COMBOS)), file=sys.stderr, flush=True)
        return 2
    if rest and rest[0] not in READY_COMBOS:
        raise SetupError("그 조합은 없거나 아직 준비 중이에요. 지금 되는 조합: " + ", ".join(READY_COMBOS))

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
        return _remove(store, rest[0])
    combos = rest or store.combos()
    if not combos:
        say(NONE_INSTALLED)
        return 0 if command == "list" else 1
    if not all(store.exists(combo) for combo in combos):
        raise SetupError(NOT_INSTALLED)
    if command == "run":
        return run(env, store, combos[0])
    if command == "doctor":
        return 0 if all([doctor(env, store, combo) for combo in combos]) else 1
    if command == "service":
        return _service(env, combos, dry_run)
    for combo in combos:
        say("%s  %s" % (combo, "켜져 있어요" if store.running(combo) else "꺼져 있어요"))
    return 0


def _service(env: Env, combos: Sequence[str], dry_run: bool) -> int:
    if not dry_run:
        raise SetupError(SERVICE_NOT_READY)
    for combo in combos:
        path, content = unit(env, combo)
        say("# 보여 주기만 해요. 파일을 만들지도 등록하지도 않았어요.")
        say("# 등록할 자리: %s\n" % path)
        say(content)
    return 0


def _remove(store: Store, combo: str) -> int:
    folders = store.owned(combo)
    if not folders:
        raise SetupError(NOT_INSTALLED)
    say("%s 조합이 만든 파일을 지워요. 되돌릴 수 없어요." % combo)
    for folder in folders:
        say("  " + str(folder))
    if not confirm("지울까요?"):
        say("그대로 뒀어요.")
        return 0
    kept = store.remove(combo)
    say("지웠어요. %s의 봇은 그대로 있어요." % ACCOUNTS[messenger_of(combo)].name)
    for folder in kept:
        say("다른 파일이 들어 있어서 이 폴더는 남겼어요: %s" % folder)
    return 0


def _program() -> str:
    """사용자가 방금 부른 그대로 안내한다."""
    if os.path.basename(sys.argv[0]) == "__main__.py":
        return "python3 -m unified_bridge"
    return "unified-bridge"
