# 저절로 켜기

컴퓨터에 로그인하면 브릿지가 켜지게 한다. 맥은 launchd, 리눅스는 systemd 의 사용자 서비스를 쓴다. 조합마다 따로 등록한다. 「」 안의 글은 화면이나 메신저에 나오는 말이다.

## 켜고 끄기

먼저 `unified-bridge setup` 으로 조합을 설치하고 한 번 켜서 되는지 본다. AI 창을 띄워 둔 채로 등록한다.

    unified-bridge service install claude-telegram
    unified-bridge service status
    unified-bridge service uninstall claude-telegram

파일만 먼저 보려면 `unified-bridge service --dry-run` 을 친다. 토큰은 등록 파일에 들어가지 않는다. 설정 폴더의 `token.json` 에만 있다.

프로그램을 새 판으로 바꾸거나 `unified-bridge setup` 을 다시 했으면 등록도 다시 한다.

## AI 창

브릿지는 AI 가 떠 있는 tmux 창에 글을 넣는다. 컴퓨터를 다시 켜면 그 창은 사라진다.

- 창이 없으면 브릿지는 켜진 채로 기다린다. 그때 글을 보내면 「창이 아직 없어서 글을 전달하지 않았어요.」라고 답한다. 창을 켠 뒤에 다시 보낸다.
- 설치할 때와 같은 이름의 tmux 세션에서 AI 를 켜면 저절로 이어진다. 브릿지를 다시 켜지 않아도 된다.
- 등록할 때 창도 같이 켤지 묻는다. 실행할 명령을 그대로 보여 주고, `y` 라고 답할 때만 등록 파일에 적는다. 창이 떠 있지 않거나 세션의 첫 창이 아니면 묻지 않는다.
- 로컬 모델은 창이 없어서 바로 된다. Ollama 나 LM Studio 의 서버는 따로 켜지게 해 둔다.
- 제미나이도 창이 없어서 바로 된다. 제미나이가 돌리는 명령은 등록할 때의 `PATH` 를 쓴다. 새 도구를 깔았으면 `service install` 을 다시 친다.

## 꺼졌을 때

- 브릿지가 죽으면 30초 안에 다시 켜진다.
- 인터넷이 없으면 될 때까지 기다린다. 길어도 1분마다 다시 해 본다.
- 터미널에서 켜 둔 같은 조합이 있으면 그것이 꺼질 때까지 기다렸다가 이어받는다.
- 토큰이 틀렸거나 설정 파일이 깨졌으면 되풀이하지 않고 멈춘다. `unified-bridge service status` 와 `unified-bridge doctor` 가 까닭을 보여 준다. 고친 뒤에 `unified-bridge service install <조합>` 을 다시 친다.

기록은 `~/.local/state/unified-bridge/combos/<조합>/service.log` 에 있다. 두 파일을 합쳐 1MB 를 넘지 않는다. 나눈 말과 토큰은 적지 않는다.

## 컴퓨터마다 다른 것

- **맥.** 등록하면 「백그라운드 항목이 추가됨」 알림이 뜰 수 있다. 시스템 설정의 로그인 항목에서 끄면 켜지지 않는다.
- **리눅스.** 로그아웃하면 꺼진다. 로그아웃해도 켜 두려면 `loginctl enable-linger` 를 한 번 친다.
- **WSL.** 윈도를 켠 뒤 리눅스 창을 한 번 열어야 켜진다. 창을 모두 닫으면 조금 뒤에 WSL 과 함께 꺼질 수 있다. systemd 가 꺼져 있으면 등록할 때 켜는 법을 알려 준다.
- **윈도에서 바로.** 아직 안 된다.
