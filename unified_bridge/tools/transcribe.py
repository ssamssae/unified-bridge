"""음성을 글로 바꾼다. 이 컴퓨터에 깔린 받아쓰기 도구를 부르고, 아무 데도 보내지 않는다.

whisper-cli(whisper.cpp)를 먼저 찾고, 없으면 파이썬으로 깐 whisper 를 쓴다. 도구나 모델을 대신
깔지 않는다. 없는 것이 있으면 칠 명령 한 줄을 알려 준다. 소리와 받아쓴 글은 로그에 넣지 않는다.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Callable, List, Optional, Tuple

from ..language import tr
from ..ports import ToolRefused

MODEL_PLACE = "~/.local/share/whisper"
MODEL_COMMAND = (
    "curl -L --create-dirs -o %s/ggml-small.bin "
    "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small.bin" % MODEL_PLACE
)
NO_TOOL_TEXT = "음성을 글로 바꾸는 도구가 컴퓨터에 없어요. 컴퓨터에서 이 줄을 쳐 주세요: %s"
NO_MODEL_TEXT = "whisper-cli 는 있는데 받아쓰기 모델이 없어요. 컴퓨터에서 이 줄을 쳐 주세요(약 490MB): %s"
NO_FFMPEG_TEXT = "소리 파일을 바꾸는 ffmpeg 가 컴퓨터에 없어요. 컴퓨터에서 이 줄을 쳐 주세요: sudo apt install ffmpeg"
BAD_SOUND_TEXT = "음성 파일을 읽지 못했어요. 다시 녹음해서 보내 주세요."
NOTHING_TEXT = "음성에서 말소리를 찾지 못했어요. 다시 녹음하거나 글로 보내 주세요."
LONG_SOUND_TEXT = "1시간이 넘는 음성은 글로 바꾸지 못해요. 나눠서 보내 주세요."
SLOW_TEXT = "음성을 글로 바꾸는 데 너무 오래 걸려서 멈췄어요. 더 짧게 나눠서 보내 주세요."
FAILED_TEXT = "음성을 글로 바꾸지 못했어요. 글로 보내 주세요."

_INSTALL = {"darwin": "brew install whisper-cpp"}
_INSTALL_ELSEWHERE = "sudo apt install ffmpeg pipx && pipx install openai-whisper"
MAX_SECONDS = 3600
_WAV_SECOND = 16000 * 2  # 16kHz, 16비트, 한 줄
_SMALLEST_MODEL = 10 << 20  # 같은 폴더에 둘 수 있는 말소리 찾기 모델(silero)은 1MB 쯤이다
_NOT_WORDS = re.compile(r"\[[A-Z_ ]+\]")  # [BLANK_AUDIO] 같은 표시


def _too_long(sound: str) -> bool:
    try:
        return os.path.getsize(sound) > MAX_SECONDS * _WAV_SECOND + 1024  # 파일 앞의 머리글은 100바이트가 안 된다
    except OSError:
        return False


class Transcriber:
    def __init__(self, home: Path, platform: str = sys.platform) -> None:
        self._models = home / ".local" / "share" / "whisper"
        self._platform = platform

    def ready(self) -> Tuple[str, str]:
        """(쓸 도구의 이름, 없으면 할 일). 둘 가운데 하나는 비어 있다."""
        cli, ffmpeg = shutil.which("whisper-cli"), shutil.which("ffmpeg")
        if cli and self._model() and (ffmpeg or self._afconvert()):
            return "whisper-cli", ""
        if ffmpeg and shutil.which("whisper"):
            return "whisper", ""
        if not cli:
            return "", tr(NO_TOOL_TEXT) % _INSTALL.get(self._platform, _INSTALL_ELSEWHERE)
        return "", tr(NO_FFMPEG_TEXT) if self._model() else tr(NO_MODEL_TEXT) % MODEL_COMMAND

    def write_down(self, path: str, timeout: float, stopping: Callable[[], bool] = lambda: False) -> str:
        """받아쓴 글. 못 하면 까닭이나 할 일을 담은 ToolRefused. stopping 이 참이 되면 도구를 끝낸다."""
        tool, missing = self.ready()
        if missing:
            raise ToolRefused("no_transcriber", missing)
        with tempfile.TemporaryDirectory(prefix="unified-bridge-") as folder:
            # whisper-cli 는 메신저의 음성(Opus)을 못 읽는다. 파이썬 whisper 는 얼마든지 긴 소리를 한 번에 다 풀어 놓는다.
            sound = str(Path(folder) / "voice.wav")
            self._call(self._convert(path, sound), timeout, tr(BAD_SOUND_TEXT), stopping, sound)
            if _too_long(sound):
                raise ToolRefused("sound_too_long", tr(LONG_SOUND_TEXT))
            if tool == "whisper-cli":
                command = [tool, "-m", str(self._model()), "-f", sound, "-l", "auto", "-nt", "-np"]
                text = self._call(command, timeout, tr(FAILED_TEXT), stopping).decode("utf-8", "replace")
            else:
                command = [tool, sound, "--model", "small", "--task", "transcribe", "--output_format", "txt",
                           "--output_dir", folder, "--fp16", "False", "--verbose", "False"]
                self._call(command, timeout, tr(FAILED_TEXT), stopping)
                text = self._written(Path(folder))
        text = " ".join(_NOT_WORDS.sub(" ", text).split())
        if not text:
            raise ToolRefused("nothing_heard", tr(NOTHING_TEXT))
        return text

    def _model(self) -> Optional[Path]:
        """여러 개면 여러 나라 말을 아는 것 가운데 가장 큰 것."""
        try:
            sizes = {path: path.stat().st_size for path in self._models.glob("ggml-*.bin")}
        except OSError:
            return None
        found = [path for path, size in sizes.items() if size >= _SMALLEST_MODEL]
        return max(found, key=lambda path: (".en" not in path.name, sizes[path]), default=None)

    def _afconvert(self) -> Optional[str]:
        """맥에 처음부터 있는 소리 변환 도구."""
        return shutil.which("afconvert") if self._platform == "darwin" else None

    def _convert(self, path: str, target: str) -> List[str]:
        if shutil.which("ffmpeg"):
            # 소리 파일인 척하는 목록 파일이 다른 주소를 열지 못하게 이 컴퓨터의 파일만 읽게 한다.
            return ["ffmpeg", "-nostdin", "-v", "error", "-y", "-protocol_whitelist", "file", "-i", path,
                    "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", "-t", str(MAX_SECONDS + 1), target]
        return ["afconvert", "-f", "WAVE", "-d", "LEI16@16000", "-c", "1", path, target]

    @staticmethod
    def _call(command: List[str], timeout: float, failed: str, stopping: Callable[[], bool], sound: str = "") -> bytes:
        """sound 는 이 명령이 쓰는 소리 파일. 너무 커지면 끝낸다. 맥의 afconvert 에는 길이를 정하는 칸이 없다."""
        deadline = time.monotonic() + timeout
        try:
            process = subprocess.Popen(
                command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except (OSError, ValueError):
            raise ToolRefused("transcribe_failed", failed) from None
        with process:
            while True:
                try:
                    output = process.communicate(timeout=0.2)[0]
                    break
                except subprocess.TimeoutExpired:
                    if sound and _too_long(sound):
                        process.kill()
                        raise ToolRefused("sound_too_long", tr(LONG_SOUND_TEXT)) from None
                    if stopping() or time.monotonic() >= deadline:
                        process.kill()
                        raise ToolRefused("transcribe_slow", tr(SLOW_TEXT)) from None
        if process.returncode != 0:
            raise ToolRefused("transcribe_failed", failed)
        return output

    @staticmethod
    def _written(folder: Path) -> str:
        """파이썬 whisper 가 쓴 글. 읽지 못한 소리에도 0 으로 끝나고 파일만 쓰지 않는다."""
        for path in folder.glob("*.txt"):
            return path.read_text(encoding="utf-8", errors="replace")
        raise ToolRefused("transcribe_failed", tr(BAD_SOUND_TEXT))
