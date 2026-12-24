# 디스코드 봇 준비

필요한 것은 **봇 토큰** 하나와, 내가 봇을 넣을 수 있는 서버 하나다. 5분쯤 걸린다.

2026-12-23 에 이대로 봇을 만들어 `claude-discord` 와 `local-discord` 를 끝까지 써 봤다. 화면의 이름은 그때 본 것이다. 화면은 계정의 언어로 나온다.

1. <https://discord.com/developers/applications> 를 열고 **New Application**(신규 애플리케이션)을 누른다. 이름을 적는다. 개발자 이용약관과 개발자 정책에 동의하는 칸이 있다. 읽고 체크한 뒤 **Create**(만들기)를 누른다. 사람인지 확인하는 창이 나오면 직접 답한다.
2. **Bot** → **Token** → **Reset Token**(토큰 초기화)을 누른다. 계정에 2단계 인증이 있으면 여기서 한 번 더 묻는다. 나온 **봇 토큰**을 바로 복사한다. 다시 볼 수 없다.
3. 남이 내 봇을 설치하지 못하게 한다. **차례가 바뀌면 저장되지 않는다.** 먼저 **Installation** → **Install Link**(설치 링크)를 **None**(없음)으로 바꾸고 저장한다. 그다음 **Bot** → **Public Bot**(공개 봇)을 끄고 저장한다.
4. **OAuth2** → **OAuth2 URL Generator** 의 **Scopes**(스코프)에서 `bot` 하나만 고른다. 권한은 고르지 않는다. 맨 아래에 나온 주소를 브라우저로 열어 내 서버에 넣는다. 끝까지 내려야 **Authorize**(승인)를 누를 수 있고, 사람인지 확인하는 창이 또 나올 수 있다. 나와 봇이 같은 서버에 있어야 1:1 대화를 열 수 있다. 서버가 없으면 디스코드 왼쪽의 **+** 로 하나 만든다.
5. **General Information** 의 **Interactions Endpoint URL** 은 비워 둔다. 채우면 질문 카드의 단추를 눌러도 브릿지에 오지 않는다.
6. 컴퓨터에서 `unified-bridge setup` 을 치고, 토큰을 묻는 칸에 붙여 넣는다.
7. 디스코드의 그 서버에서 봇의 이름을 누르면 작은 창이 뜬다. 거기의 글 쓰는 칸이 1:1 대화(DM)다. 그 칸으로 화면에 나온 코드를 보낸다.

## 알아 둘 것

- 사진·파일·음성은 하나에 20MB 까지 받는다. 한 글에 여럿을 같이 보내도 된다. 하나라도 못 받으면 그 글은 통째로 전달하지 않고 알려 준다. 권한을 더 줄 필요는 없다.
- 글 읽기 허가(Message Content Intent)는 켜지 않아도 된다. 끈 채로 써 봤다. 코드를 보냈는데 아무 일이 없으면 **Bot** → **Privileged Gateway Intents** 에서 켜고 `unified-bridge setup` 을 다시 한다.
- 브릿지를 끈 동안 보낸 글은 다시 켜도 오지 않는다.

## 봇을 만든 사람이 지킬 것

디스코드의 개발자 이용약관과 개발자 정책에서 이 브릿지와 닿는 것만 적는다. 법률 조언이 아니다. 원문을 읽는다.

- 봇마다 개인정보 처리방침을 만들고 그 주소를 개발자 화면에 적는다(약관 5조 a).
- 받은 메시지로 AI 를 학습시키지 않는다(정책 21). 쓰는 AI 의 설정에 「내 대화를 학습에 쓰기」가 있으면 끈다.
- 받은 데이터가 새어 나가면 디스코드와 사용자에게 신속하게 알린다(약관 5조 c).
- 토큰을 공개된 코드에 넣지 않는다(약관 2조 d). 브릿지의 토큰 파일은 나만 읽을 수 있지만 암호로 잠겨 있지 않다. 컴퓨터의 디스크 암호화를 켠다.
- 그만둘 때는 봇을 지우고 받은 데이터를 지운다(약관 9조 b).

## 토큰을 잃어버렸거나 남이 봤을 때

**Bot** → **Reset Token** 을 누르면 옛 토큰은 못 쓴다. 새 토큰으로 `unified-bridge setup` 을 다시 한다.

## 봇 지우기

<https://discord.com/developers/applications> 에서 내 앱을 열고, **General Information** 맨 아래에서 **Delete App**(앱 삭제)을 누른다.

## 확인한 곳

만들기, 서버에 넣기, 연결하기는 2026-12-23 에 진짜 화면에서 했다. 사진·파일·음성은 2026-12-24 에 `claude-discord` 로 써 봤다. 디스코드에서 녹음한 음성 메시지는 보내 보지 못했고, 음성 파일을 올려서 봤다. 한국어로 본 것이라, 영어 이름 가운데 None, Scopes, OAuth2 URL Generator, Authorize, Delete App 은 화면에서 확인하지 못했다. 아래는 공식 문서로 확인했다.

- 이용약관과 정책(2024-07-08 시행): <https://support-dev.discord.com/hc/articles/8562894815383> · <https://support-dev.discord.com/hc/articles/8563934450327>
- Interactions Endpoint URL: <https://docs.discord.com/developers/interactions/overview>
- 1:1 글은 허가가 없어도 되는 것: <https://docs.discord.com/developers/events/gateway>
- 같은 서버에 없으면 보내지 못하는 것(오류 50278): <https://docs.discord.com/developers/topics/opcodes-and-status-codes>

확인 못 함:

- 내가 먼저 말을 걸 때도 같은 서버에 있어야 하는지. 공식 문서에는 봇이 보낼 때의 오류만 있다.
- **Delete App** 은 단추가 있는 것만 보고 눌러 보지 않았다.
