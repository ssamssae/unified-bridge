# 슬랙 앱 준비

토큰이 두 개 필요하다. **앱 토큰**(`xapp-`)과 **봇 토큰**(`xoxb-`)이다. 10분쯤 걸린다. 회사 워크스페이스는 앱을 설치할 때 관리자의 허락이 필요할 수 있다.

2026-12-23 에 이대로 앱을 만들어 `claude-slack` 과 `local-slack` 을 끝까지 써 봤다. 화면의 이름은 그때 본 것이다.

## 앱 만들기

1. <https://api.slack.com/apps> 를 열고 **Create New App** 을 누른다. **Pick features** 를 고르고 **Continue** 를 누른다.
2. **App name** 에 이름을 적고 **Workspace** 를 고른 뒤 **Continue** 를 누른다. 워크스페이스는 나중에 바꿀 수 없다.
3. **What it can do in Slack?** 화면의 찾는 칸에 `chat:write` 를 적고, 결과에서 **Bot scopes** 아래의 것을 고른다. `im:history`, `files:read`, `files:write` 도 똑같이 넣는다. **User scopes** 아래의 것이 아니다. `files:read` 는 내가 보낸 사진·파일·음성을 받을 때, `files:write` 는 AI 가 만든 파일을 보내 줄 때 쓴다. **Continue** 를 누른다.
4. **What it can respond to in Slack?** 화면에서 `message.im` 을 찾아 **Bot events** 에 넣고 **Continue** 를 누른다.
5. **Create and Install** 을 누르고, 새로 열린 창에서 **허용**(Allow)을 누른다.
6. **Go to App Settings** 를 눌러 앱 설정을 연다.
7. **OAuth & Permissions** → **Bot User OAuth Token** 이 **봇 토큰**(`xoxb-`)이다.
8. **Basic Information** → **App-Level Tokens** 에 **Default (앱 이름) App Token** 이 이미 있다. 이름을 누르면 **앱 토큰**(`xapp-`)이 나온다. 없으면 **Generate Token and Scopes** 를 눌러 `connections:write` 를 넣고 만든다.

## 이미 만든 앱에 파일 권한 더하기

`files:read` 가 없으면 사진·파일·음성을 보내지 못하고, `files:write` 가 없으면 AI 가 만든 파일을 받지 못한다. 글은 된다. `unified-bridge doctor` 가 알려 준다. 둘을 한 번에 넣는다. 토큰은 그대로라서 `setup` 은 다시 하지 않아도 된다. 켜 둔 브릿지도 그대로 두면 된다.

1. <https://api.slack.com/apps> 에서 내 앱을 열고 **OAuth & Permissions** 로 간다.
2. **Bot Token Scopes**(봇 토큰 범위)의 **Add an OAuth Scope**(OAuth 범위 추가)를 누르고 `files:read` 를 고른다. `files:write` 도 똑같이 넣는다.
3. 같은 화면 위쪽의 **Reinstall to (워크스페이스)** 를 누르고 **허용**(Allow)을 누른다. 회사 워크스페이스는 관리자의 허락이 필요할 수 있다.
4. 슬랙에서 파일을 다시 보내거나, AI 에게 파일을 다시 달라고 한다.

## 켜져 있어야 하는 것

위대로 만들면 모두 켜진 채로 나왔다. 옛날에 만든 앱이거나 브릿지가 글을 못 받으면 왼쪽 메뉴에서 하나씩 본다.

- **Socket Mode**: **Enable Socket Mode**.
- **Event Subscriptions**: **Enable Events**. **Subscribe to bot events** 에 `message.im`. Request URL 은 적지 않는다.
- **Interactivity & Shortcuts**: **Interactivity**. 질문 카드의 단추를 누를 때 쓴다.
- **App Home**: **Messages Tab** 과 그 아래의 **Allow users to send Slash commands and messages from the messages tab**.

권한이나 이벤트를 바꾸면 **OAuth & Permissions** 의 **Reinstall to (워크스페이스)** 로 다시 설치한다.

## 연결하기

1. 컴퓨터에서 `unified-bridge setup` 을 친다. 봇 토큰을 먼저 묻고 앱 토큰을 나중에 묻는다.
2. 슬랙 왼쪽 목록의 **앱**(Apps) 아래에서 내 앱을 눌러 1:1 대화를 열고, 화면에 나온 코드를 보낸다.

## 알아 둘 것

- 사진·파일·음성은 하나에 20MB 까지 받는다. 한 글에 여럿을 같이 보내도 된다. 하나라도 못 받으면 그 글은 통째로 전달하지 않고 알려 준다.
- 슬랙에 직접 올린 파일만 받는다. 구글 드라이브처럼 밖에 있는 파일은 내려받아서 올린다.
- AI 가 일하는 동안 내 글 밑에 「(앱 이름) 앱이 작업 중」이 보인다. 새 글이 아니라서 알림은 답이 올 때만 온다. 일하는 중에 브릿지를 끄면 조금 뒤에 저절로 사라진다.
- 앱 하나는 한 프로그램만 쓴다. 둘이 같이 쓰면 슬랙이 글을 나눠 준다.
- 브릿지를 끈 동안 보낸 글은 다시 켜도 오지 않았다.
- AI 의 답에 있는 굵은 글씨(`**글**`), 짧은 코드, 코드 묶음, 링크(`[글](https://…)`)는 슬랙의 꾸밈으로 바꿔 보낸다. 표, 기울임, 제목 같은 다른 꾸밈은 AI 가 쓴 글자 그대로 보인다. 허가를 묻는 카드와 브릿지의 안내문은 바꾸지 않는다. 꾸민 답은 2026-12-25 에 `claude-slack` 으로 진짜 슬랙 화면에서 봤다. 끄는 법은 [README](../README.md#매일-쓰는-명령)에 있다.

## 토큰을 남이 봤을 때

<https://api.slack.com/apps> 에서 내 앱을 연다.

- 앱 토큰: **Basic Information** → **App-Level Tokens** 에서 그 토큰을 눌러 **Revoke** 를 누르고, **Generate Token and Scopes** 로 새로 만든다.
- 봇 토큰: **OAuth & Permissions** 의 **Revoke Tokens** 를 누르고 앱을 다시 설치한다.

그다음 `unified-bridge setup` 을 다시 한다.

## 앱 지우기

내 앱의 **Basic Information** 맨 아래에서 **Delete App** 을 누른다.

## 확인한 곳

만들기, 연결하기, 켜져 있어야 하는 것은 2026-12-23 에 진짜 화면에서 했다. 이때는 `files:read` 와 `files:write` 를 넣지 않았고, 「이미 만든 앱에 파일 권한 더하기」의 차례로 나중에 넣었다. 사진·파일·음성과 「작업 중」은 2026-12-24 에 `claude-slack` 으로 써 봤다. 아래는 2026-12-22 에 슬랙 공식 문서로 확인했다.

- Request URL 이 필요 없는 것: <https://docs.slack.dev/apis/events-api/using-socket-mode/>
- 다시 설치하기: <https://docs.slack.dev/app-management/quickstart-app-settings/>
- 토큰의 앞 글자: <https://docs.slack.dev/authentication/tokens/>
- 관리자의 허락: <https://docs.slack.dev/app-management/distribution>
- 파일을 내려받을 때 필요한 권한(2026-12-23 에 읽었다): <https://docs.slack.dev/messaging/working-with-files/>
- 파일을 올릴 때 필요한 권한(2026-12-24 에 읽었다): <https://docs.slack.dev/reference/methods/files.getUploadURLExternal/>
- 「작업 중」을 켜는 법과, 2분 뒤에 저절로 사라지는 것(2026-12-23 에 읽었다): <https://docs.slack.dev/reference/methods/assistant.threads.setStatus/>

확인 못 함: 「작업 중」은 유료 기능을 시험하는 워크스페이스의 웹 화면에서만 봤다. 무료 워크스페이스와 휴대폰 앱에서도 보이는지는 모른다. 안 보여도 글과 파일은 된다. **Revoke**, **Revoke Tokens**, **Delete App** 은 단추가 있는 것만 보고 눌러 보지 않았다.
