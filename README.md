# 통합 브릿지

[English](README.en.md)

휴대폰 메신저에서 내 컴퓨터의 AI 도구에 말을 걸고 답을 받는 프로그램이다. AI 하나와 메신저 하나를 골라 잇고, 등록한 한 사람의 1:1 대화만 받는다.

## 되는 조합

**열다섯 조합을 모두 진짜 계정과 진짜 AI 로 끝까지 써 봤다**(2026-12-23). 표의 「써 본 곳」이 아닌 컴퓨터에서는 안 될 수도 있다. 우분투는 24.04(WSL)다. 쓴 판은 코덱스 0.180.0(ChatGPT 무료 계정), 그록 2.0.25, 커서 2026.12.04, Ollama 의 exaone3.5:7.8b 다. LM Studio 는 가짜 서버로만 시험했다.

글을 보내고 답을 받는 것은 모든 조합에 들어 있다. 나머지는 조합마다 다르다.

| 조합 | 사진·파일·음성 보내기 | AI 의 질문에 메신저에서 답하기 | 「입력 중」 표시 | 써 본 곳 |
| --- | --- | --- | --- | --- |
| `claude-telegram` | ✅ | ✅ | ✅ | 맥 |
| `claude-slack` | ❌ | ✅ | ❌ | 맥 |
| `claude-discord` | ❌ | ✅ | ✅ | 맥 |
| `codex-telegram` | ✅ | ❌ | ✅ | 맥 |
| `codex-slack` | ❌ | ❌ | ❌ | 맥 |
| `codex-discord` | ❌ | ❌ | ✅ | 맥 |
| `cursor-telegram` | ✅ | ❌ | ✅ | 우분투 |
| `cursor-slack` | ❌ | ❌ | ❌ | 우분투 |
| `cursor-discord` | ❌ | ❌ | ✅ | 우분투 |
| `grok-telegram` | ✅ | ❌ | ✅ | 맥 |
| `grok-slack` | ❌ | ❌ | ❌ | 맥 |
| `grok-discord` | ❌ | ❌ | ✅ | 맥 |
| `local-telegram` | ❌ | 질문 없음 | ✅ | 맥 |
| `local-slack` | ❌ | 질문 없음 | ❌ | 맥 |
| `local-discord` | ❌ | 질문 없음 | ✅ | 맥 |

`claude` 는 클로드 코드, `codex` 는 코덱스 CLI, `cursor` 는 커서 CLI, `grok` 은 그록 CLI, `local` 은 이 컴퓨터의 Ollama 나 LM Studio 다. 코덱스와 커서와 그록이 묻거나 도구 허가를 기다리면 메신저에 글로 알려 주기만 한다. 코덱스와 그록의 질문은 보기까지 보이고, 커서는 물어본다는 것만 알린다. 답은 컴퓨터에서 고른다.

커서 CLI 는 그록으로 바뀌고 있다. 커서를 켜면 뒤에서 그록을 내려받고, 그다음부터 `cursor-agent` 가 그록을 켤 수 있다. 그때는 `grok` 으로 켜고, 설치할 때 그록을 고른다.

## 5분 설치

### 1. 준비

- 맥, 리눅스, 윈도의 WSL 가운데 하나. 파이썬 3.9 이상.
- 설치할 때 인터넷. `pip` 가 설치에 쓰는 도구(setuptools)를 내려받는다. 브릿지가 따로 쓰는 파이썬 패키지는 없다.
- `tmux`. 로컬 모델만 쓰면 없어도 된다.
- 우분투와 데비안은 `sudo apt install python3-venv tmux` 로 둘 다 갖춘다. 맥의 Homebrew 는 `brew install tmux` 다.
- 쓸 AI 도구. 컴퓨터에 설치하고, 한 번 켜서 로그인까지 마쳐 둔다. 브릿지는 로그인을 대신하지 않는다.
- 메신저의 봇 하나. 만드는 법: [텔레그램](docs/telegram.md) · [슬랙](docs/slack.md) · [디스코드](docs/discord.md). 처음이면 텔레그램이 가장 짧다.

### 2. AI 켜기

클로드 코드는 이렇게 켠다. 코덱스는 `codex`, 커서는 `cursor-agent`, 그록은 `grok` 을 친다.

    tmux new-session -s claude
    claude

처음 켜면 이 폴더를 믿을지 묻는다. 답하고 나서 글 쓰는 칸이 보이면 된다. 창은 켜 둔 채로 Ctrl+B 를 누르고 D 를 눌러 나온다. 로컬 모델은 Ollama 나 LM Studio 의 서버를 켜고 모델을 하나 받아 둔다.

### 3. 브릿지 넣기

이 저장소를 컴퓨터에 내려받는다. GitHub 화면의 **Code** → **Download ZIP** 으로 받아 압축을 풀거나 `git clone` 으로 받는다. 터미널에서 `cd` 로 그 폴더(`pyproject.toml` 이 있는 곳)에 들어가 차례로 친다.

    python3 -m venv ~/.local/share/unified-bridge
    ~/.local/share/unified-bridge/bin/pip install --no-cache-dir .
    export PATH="$PATH:$HOME/.local/share/unified-bridge/bin"

셋째 줄은 지금 연 터미널에만 먹는다. 새 터미널에서는 다시 친다.

### 4. 연결하기

    unified-bridge setup

어떤 AI, 어느 메신저, 봇 토큰을 차례로 묻는다. 토큰은 붙여 넣어도 화면에 보이지 않는다. 그다음 나오는 코드를 휴대폰에서 봇에게 보내면 그 사람이 등록된다. 코드는 10분 동안 한 번만 쓸 수 있다.

### 5. 켜기

    unified-bridge run claude-telegram

휴대폰에서 봇에게 글을 보내면 AI 의 답이 온다. 터미널을 닫으면 브릿지도 꺼진다. 계속 켜 두려면 `tmux new-session -s bridge` 로 연 창에서 켠다.

막히면 [막혔을 때](docs/troubleshooting.md)를 본다.

## 매일 쓰는 명령

`claude-telegram` 자리에는 내가 설치한 조합의 이름을 넣는다.

| 명령 | 하는 일 |
| --- | --- |
| `unified-bridge run claude-telegram` | 브릿지를 켠다. Ctrl+C 로 끈다 |
| `unified-bridge doctor` | 파일 권한, 토큰, AI, 켜져 있는지를 ✅ 와 ❌ 로 보여 준다 |
| `unified-bridge list` | 설치한 조합을 보여 준다 |
| `unified-bridge setup` | 조합을 더 설치하거나 다시 설치한다. 조합마다 봇이 하나씩 필요하다 |
| `unified-bridge import --dry-run` | 우리의 옛 브릿지에서 가져올 설정이 있는지 보기만 한다. [옮기는 법](docs/import.md) |
| `unified-bridge service --dry-run` | 자동 시작 파일의 내용을 보기만 한다. 등록은 아직 안 된다 |
| `unified-bridge remove claude-telegram` | 그 조합이 만든 파일을 물어본 뒤 지운다 |

## 지우는 방법

1. 켜 둔 브릿지를 Ctrl+C 로 끈다.
2. `unified-bridge list` 에 나온 조합마다 `unified-bridge remove <조합>` 을 친다. 설정, 토큰, 받은 파일이 지워진다.
3. 프로그램 폴더를 지운다: `rm -r ~/.local/share/unified-bridge`
4. 브릿지를 켠 적이 있으면 빈 잠금 파일이 남는다. 그 폴더도 지운다: `rm -r ~/.local/state/unified-bridge`
5. 메신저에 만든 봇은 남아 있다. 지우는 법은 메신저별 안내의 끝에 있다.

2번보다 3번을 먼저 했으면 토큰이 `~/.config/unified-bridge` 에 남는다. 다시 넣고 2번부터 한다.

## 안전

**누가 말을 걸 수 있나.** 설치할 때 코드를 보낸 한 사람뿐이다. 그 사람의 1:1 대화만 받고, 다른 사람과 단체방의 글은 버린다. 틀린 코드를 5번 보낸 사람은 그 뒤에 맞혀도 등록되지 않는다.

**등록한 사람은 무엇을 할 수 있나.** 컴퓨터 앞에 앉아 그 AI 에게 시키는 것과 같다. 내 메신저 계정을 남이 쓰면 내 컴퓨터의 AI 도 쓸 수 있다. 메신저의 2단계 인증을 켜 둔다.

**토큰은 어디에 있나.** `~/.config/unified-bridge/<조합>/token.json` 이다. 나만 읽을 수 있는 파일(`0600`)이지만 암호로 잠그지는 않는다. 덮어쓸 때 옮겨 둔 옛 토큰은 `~/.config/unified-bridge/backups/` 에 있다. `remove` 가 둘 다 지운다.

**글은 어디를 지나가나.** 내 글과 AI 의 답은 고른 메신저의 서버를 지난다. 로컬 모델을 써도 그렇다. 메신저에 남기면 안 되는 내용은 보내지 않는다.

**파일은 어디에 남나.** 받은 글의 번호와 받은 파일은 `~/.local/state/unified-bridge/` 에 있다. 조합을 지우면 그 조합의 것도 지워진다. 나눈 말은 브릿지가 저장하지 않지만, AI 도구는 자기 대화 기록에 남긴다.

**메신저의 규칙은 봇을 만든 사람이 지킨다.** 슬랙과 디스코드에는 개발자 약관이 있다. 디스코드는 받은 메시지로 AI 를 학습시키는 것을 금지한다. 쓰는 AI 의 설정에 「내 대화를 학습에 쓰기」가 있으면 끈다. 자세한 것은 [디스코드](docs/discord.md)에 있다.

## 안 되는 것

- **AI 가 하던 일을 메신저에서 멈출 수 없다.** 「멈춰」라고 보내면 하던 일이 끝난 뒤의 다음 글로 들어간다. 컴퓨터의 AI 창에서 Esc 를 누른다.
- **브릿지를 끈 동안 슬랙과 디스코드로 보낸 글은 다시 켜도 오지 않는다.** 다시 보내야 한다. 텔레그램은 24시간까지 쌓아 두었다가 준다.
- 코덱스의 질문과 도구 허가에 메신저에서 답하기. 알림만 온다.
- `CODEX_HOME` 을 바꿔 쓰는 코덱스. 0.178.0 보다 옛 코덱스는 시험하지 않았고, 글이 안 들어갈 수 있다.
- AI 가 만든 파일을 메신저로 받기.
- 슬랙과 디스코드에서 사진과 파일 보내기.
- 커서와 그록의 질문과 도구 허가에 메신저에서 답하기.
- 단체방, 서버 채널, 두 사람 이상.
- 컴퓨터를 켤 때 자동으로 켜기.
- 윈도에서 바로 쓰기. WSL 안에서 쓴다.
- 영어 화면.
- 로컬 모델이 컴퓨터의 파일을 읽거나 고치기. 글로 묻고 답하기만 한다. 앞에서 나눈 말은 브릿지가 켜져 있는 동안 8,000자까지 기억한다.
- 다른 컴퓨터에 있는 로컬 모델 서버. 이 컴퓨터의 주소만 받는다.
- 브릿지를 끌 때 차례를 기다리던 글 되살리기. 끄면 사라진다.
- `GROK_HOME` 을 바꿔 쓰는 그록, 한 창에 대화를 여러 개 열어 둔 그록, 이름이 `$` 로 시작하는 tmux 세션.
- AI 창을 옮긴 뒤에 저절로 찾기. tmux 창의 순서를 바꿨으면 `unified-bridge setup` 을 다시 한다.

## 라이선스

[MIT](LICENSE)
