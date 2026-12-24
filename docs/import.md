# 옛 브릿지에서 옮기기

우리가 따로따로 공개한 브릿지를 이미 쓰고 있으면, 토큰을 다시 붙이지 않고 옮길 수 있다. 옛 설정을 새 폴더로 **복사만** 한다. 옛 파일과 옛 서비스를 고치거나 지우지 않고, 켜져 있는 옛 브릿지를 끄지도 않는다.

1. `unified-bridge import --dry-run` 으로 무엇이 있는지 본다. 아무것도 쓰지 않는다. 토큰과 대화 번호는 보여 주지 않는다.
2. 그 AI 를 그냥 `tmux` 로 켠 창에 띄운다. 로컬 모델은 창이 없어도 된다. 그록 옛 브릿지의 창은 따로 켠 tmux(`tmux -L grok`)라서 새로 띄워야 한다.
3. `unified-bridge import` 를 치고 하나를 고른다. 여러 개면 한 번에 하나씩 되풀이한다.
4. 옛 브릿지를 끈다. 봇 하나를 둘이 받으면 글을 나눠 받는다. 그래서 옛 브릿지가 켜져 있으면 새 브릿지는 켜지지 않고, 끄는 명령을 알려 준다. 끄는 일은 직접 한다.
5. `unified-bridge run <조합>` 으로 켜고, 메신저에서 글을 하나 보내 답이 오는지 본다.

| 옛 브릿지 | 읽는 자리 | 새 조합 |
| --- | --- | --- |
| claude-telegram-bridge | `~/.config/claude-telegram-bridge/` | `claude-telegram` |
| claude-slack-bridge | `~/.config/claude-slack-bridge/` | `claude-slack` |
| grok-telegram-bridge | `~/.config/grok-telegram-bridge/` | `grok-telegram` |
| cursor-telegram-bridge | `~/.config/cursor-telegram-bridge/` | `grok-telegram` |
| local-telegram-bridge | `~/.config/local-telegram-bridge/config.json` | `local-telegram` |

커서는 그록 빌드로 이름이 바뀌었다. 그록과 커서의 옛 브릿지는 새 조합이 같아서 둘 가운데 하나만 옮길 수 있다.

## 되돌리기

새 브릿지를 끄고 `unified-bridge remove <조합>` 을 친다. 새로 만든 것만 지워지고 옛 설정은 처음 그대로다. 4번에서 끈 옛 서비스는 이렇게 다시 켠다.

- 리눅스와 WSL: 끌 때 친 명령에서 `disable` 을 `enable` 로 바꿔 친다.
- 맥: `launchctl enable gui/$(id -u)/<이름>` 다음에 `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/<이름>.plist`

## 옮기지 않는 것

- 토큰, 대화 상대, 연결할 창(로컬 모델은 서버와 모델 하나)만 옮긴다. 음성 받아쓰기 같은 다른 설정과 나눈 말은 옮기지 않는다.
- 코덱스와 그록봇 브릿지, 여러 컴퓨터나 여러 사람을 묶은 설정, 단체방에 연결한 설정은 아직 못 가져온다. 까닭을 말하고 넘어간다.
- 깨진 파일, 모르는 모양, 다른 사용자도 볼 수 있는 파일은 짐작해서 읽지 않는다. 무엇을 고치면 되는지 알려 준다.
- 슬랙은 1:1 대화의 번호가 있어야 한다. 옛 브릿지를 켠 채로 봇에게 글을 한 번이라도 보냈으면 있다.
