# 텔레그램 봇 준비

필요한 것은 **봇 토큰** 하나다. 1분쯤 걸린다.

1. 텔레그램에서 `@BotFather` 를 찾아 대화를 연다.
2. `/newbot` 을 보낸다.
3. 봇의 이름을 적는다. 아무 이름이나 된다.
4. 봇의 주소가 될 username 을 적는다. 5자에서 32자이고 `bot` 으로 끝나야 한다. 나중에 바꿀 수 없다.
5. BotFather 가 준 토큰을 복사한다. 숫자, 쌍점(`:`), 긴 글자가 이어진 한 줄이다.
6. 컴퓨터에서 `unified-bridge setup` 을 치고, 토큰을 묻는 칸에 붙여 넣는다.
7. 휴대폰에서 내 봇을 열어 **Start**(시작)를 누르고, 화면에 나온 코드를 보낸다.

토큰은 비밀번호와 같다. 남에게 보내지 않는다.

## 알아 둘 것

- 봇 하나는 한 프로그램만 쓴다. 다른 브릿지가 쓰는 봇이면 새로 만든다.
- 휴대폰에서 보내는 파일은 20MB 까지 받는다.
- 브릿지를 끈 동안 보낸 글은 텔레그램이 24시간까지 갖고 있다가, 다시 켜면 준다.
- AI 의 답에 있는 굵은 글씨(`**글**`), 짧은 코드, 코드 묶음, 링크(`[글](https://…)`)는 텔레그램의 꾸밈으로 바꿔 보낸다. 표, 기울임, 제목 같은 다른 꾸밈은 AI 가 쓴 글자 그대로 보인다. 허가를 묻는 카드와 브릿지의 안내문은 바꾸지 않는다. 텔레그램이 꾸밈을 받지 않으면 글자 그대로 한 번 다시 보낸다. 꾸민 답은 2026-12-25 에 `claude-telegram` 으로 진짜 텔레그램 화면에서 봤다. 끄는 법은 [README](../README.md#매일-쓰는-명령)에 있다.

## 토큰을 잃어버렸거나 남이 봤을 때

BotFather 에게 `/token` 을 보내 새 토큰을 받고 `unified-bridge setup` 을 다시 한다.

## 봇 지우기

BotFather 에게 `/deletebot` 을 보낸다. 되돌릴 수 없다.

## 확인한 곳

2026-12-22 에 텔레그램 공식 문서로 확인했다.

- 봇 만들기, 이름 규칙, `/token`, `/deletebot`, Start 단추: <https://core.telegram.org/bots/features>
- 토큰을 비밀번호처럼 다루기: <https://core.telegram.org/bots/tutorial>
- 글을 24시간까지 쌓아 두기: <https://core.telegram.org/bots/api#getting-updates>
- 20MB: <https://core.telegram.org/bots/faq>

확인 못 함: BotFather 가 이름과 username 을 묻는 글의 정확한 말.
