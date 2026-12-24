"""한국어 문구 -> 영어 문구. 코드의 문구를 고치면 여기도 고친다. 빠지거나 남으면 시험이 알려 준다.

%s 와 {} 는 한국어와 같은 차례로 적는다. 단추와 메뉴의 이름은 그 서비스의 영어 화면에 나오는 글자다.
"""

from typing import Dict

ENGLISH: Dict[str, str] = {
    # setup/__init__.py
    "로컬 모델": "Local model",
    "텔레그램": "Telegram",
    "슬랙": "Slack",
    "디스코드": "Discord",
    "그록 빌드 (Grok Build)": "Grok Build",
    "토큰처럼 생긴 글이라 받지 않았어요. 여기는 토큰을 넣는 칸이 아니에요. 토큰은 「토큰」이라고 적힌 칸에서만 물어요.\n"
    "붙여 넣은 글이 이 화면에 남아 있을 수 있어요. 끝나면 화면을 지워 주세요.":
        "That looks like a token, so it was not accepted. Tokens do not go here. "
        "You are only asked for a token where it says \"token\".\n"
        "What you pasted may still be on this screen. Clear the screen when you are done.",
    "설정 파일에 적힌 로컬 모델 서버가 맞지 않아요. setup 으로 다시 설치해 주세요.":
        "The local model server in the settings file is not valid. Run setup again.",

    # setup/accounts.py
    "봇 토큰 모양이 아니에요. BotFather 가 준 토큰을 통째로 붙여 넣어 주세요.":
        "That does not look like a bot token. Paste the whole token that BotFather gave you.",
    "이 봇은 %s 조합이 이미 쓰고 있어요. 봇 하나를 두 조합이 같이 쓰면 글을 서로 가로채요.\n"
    "BotFather 에게 /newbot 을 보내 새 봇을 만들고, 그 토큰을 붙여 넣어 주세요.":
        "The combination %s already uses this bot. Two combinations on one bot take each other's messages.\n"
        "Send /newbot to BotFather to make a new bot, and paste its token.",
    "토큰을 확인하지 못했어요. BotFather 에게서 토큰을 다시 받아 setup 을 해 주세요.":
        "The token could not be checked. Get the token from BotFather again, then run setup again.",
    "여기에는 봇 토큰만 넣어요. 봇 토큰은 xoxb- 로 시작해요. 방금 넣은 것은 달라서 받지 않았어요.\n"
    "xapp- 로 시작하는 앱 토큰은 이다음에 따로 물어요.":
        "Only the bot token goes here. It starts with xoxb-. What you entered does not, so it was not accepted.\n"
        "You are asked for the app token, which starts with xapp-, after this.",
    "여기에는 앱 토큰만 넣어요. 앱 토큰은 xapp- 로 시작해요. 방금 넣은 것은 달라서 받지 않았어요.\n"
    "앱 토큰은 api.slack.com/apps → 내 앱 → Basic Information → App-Level Tokens 에 있어요.":
        "Only the app token goes here. It starts with xapp-. What you entered does not, so it was not accepted.\n"
        "Find it at api.slack.com/apps → your app → Basic Information → App-Level Tokens.",
    "이 슬랙 앱은 %s 조합이 이미 쓰고 있어요. 앱 하나를 두 조합이 같이 쓰면 글을 서로 가로채요.\n"
    "api.slack.com/apps 에서 새 앱을 만들고, 그 앱의 토큰을 붙여 넣어 주세요.":
        "The combination %s already uses this Slack app. Two combinations on one app take each other's messages.\n"
        "Make a new app at api.slack.com/apps and paste its token.",
    "이 앱에는 파일 권한(%s)이 없어요. 글은 돼요. files:read 가 없으면 사진·파일·음성을 보내지 못하고, "
    "files:write 가 없으면 AI 가 만든 파일을 받지 못해요. 고치려면 ":
        "This app is missing file scopes (%s). Text works. Without files:read you cannot send photos, files or voice "
        "messages. Without files:write you cannot get files the AI made. To fix it: ",
    "토큰을 확인하지 못했어요. api.slack.com/apps 에서 토큰을 다시 보고 setup 을 해 주세요.":
        "The token could not be checked. Look at the token at api.slack.com/apps, then run setup again.",
    "봇 토큰 모양이 아니에요. 봇 토큰은 점(.) 두 개로 나뉜 긴 글이에요.\n"
    "Application ID, Public Key, Client Secret 이 아니라 Bot 화면의 Token 을 넣어 주세요.":
        "That does not look like a bot token. A bot token is a long text with two dots (.) in it.\n"
        "Use the Token on the Bot page, not the Application ID, Public Key or Client Secret.",
    "이 봇은 %s 조합이 이미 쓰고 있어요. 봇 하나를 두 조합이 같이 쓰면 두 AI가 같은 글을 받아요.\n"
    "discord.com/developers/applications 에서 새 앱을 만들고, 그 봇의 토큰을 붙여 넣어 주세요.":
        "The combination %s already uses this bot. With two combinations on one bot, both AIs get every message.\n"
        "Make a new app at discord.com/developers/applications and paste its bot token.",
    "토큰을 확인하지 못했어요. 디스코드 개발자 화면에서 토큰을 다시 받아 setup 을 해 주세요.":
        "The token could not be checked. Get a new token on the Discord developer page, then run setup again.",
    "켜는 곳: discord.com/developers/applications → 내 앱 → Bot → Privileged Gateway Intents\n"
    "         → Message Content Intent 를 켜고 Save Changes":
        "Where: discord.com/developers/applications → your app → Bot → Privileged Gateway Intents\n"
        "       → turn on Message Content Intent, then Save Changes",
    "이 봇은 글 읽기 허가(Message Content Intent)가 꺼져 있어요. 1:1 대화는 꺼진 채로도 돼요.\n"
    "코드를 보냈는데 아무 일이 없으면 그때 켜고 setup 을 다시 해 주세요.\n":
        "Message Content Intent is off for this bot. 1:1 chats work without it.\n"
        "If nothing happens after you send the code, turn it on and run setup again.\n",
    "텔레그램이": "Telegram",
    "슬랙이": "Slack",
    "디스코드가": "Discord",
    "봇 토큰": "Bot token",
    "앱 토큰": "App token",
    "3/3  봇 토큰을 붙여 넣고 엔터를 누르세요. 입력은 화면에 보이지 않아요.\n"
    "     토큰은 텔레그램의 @BotFather 에게 /newbot 을 보내면 받을 수 있어요.":
        "3/3  Paste the bot token and press Enter. Nothing is shown while you paste.\n"
        "     To get a token, send /newbot to @BotFather in Telegram.",
    "토큰: ": "Token: ",
    "휴대폰 텔레그램에서 봇을 열고 시작을 누른 뒤, 이 코드를 보내 주세요.":
        "On your phone, open the bot in Telegram, press Start, and send it this code.",
    "지금까지 봇에 쌓인 글은 AI에게 넘기지 않고 비웠어요.":
        "Older messages waiting in the bot were cleared. The AI did not get them.",
    "봇": "your bot",
    " 사용자": " user",
    "3/3  슬랙은 토큰이 두 개예요. 하나씩 물어요. 입력은 화면에 보이지 않아요.\n\n"
    "첫째, 봇 토큰. xoxb- 로 시작해요.\n"
    "     api.slack.com/apps → 내 앱 → OAuth & Permissions → Bot User OAuth Token\n"
    "     그 화면의 Bot Token Scopes 에 chat:write, im:history, files:read, files:write 가 있어야 해요.":
        "3/3  Slack has two tokens. You are asked for one at a time. Nothing is shown while you paste.\n\n"
        "First, the bot token. It starts with xoxb-.\n"
        "     api.slack.com/apps → your app → OAuth & Permissions → Bot User OAuth Token\n"
        "     Bot Token Scopes on that page must have chat:write, im:history, files:read and files:write.",
    "봇 토큰(xoxb-): ": "Bot token (xoxb-): ",
    "\n둘째, 앱 토큰. xapp- 로 시작해요. 같은 앱의 것이어야 해요.\n"
    "     api.slack.com/apps → 내 앱 → Basic Information → App-Level Tokens":
        "\nSecond, the app token. It starts with xapp-. It must be from the same app.\n"
        "     api.slack.com/apps → your app → Basic Information → App-Level Tokens",
    "앱 토큰(xapp-): ": "App token (xapp-): ",
    "슬랙의 앱 목록에서 봇을 눌러 1:1 대화를 열고, 이 코드를 보내 주세요.\n"
    "글 쓰는 칸이 없으면 앱 설정의 App Home 에서 Messages Tab 을 켜 주세요.":
        "In Slack, open your bot under Apps in the left sidebar, and send it this code.\n"
        "If there is no message box, turn on Messages Tab under App Home in the app settings.",
    " 권한을 더한 뒤에는 앱을 워크스페이스에 다시 설치해 주세요.":
        " After you add them, install the app to your workspace again.",
    " (워크스페이스: %s)": " (workspace: %s)",
    "3/3  봇 토큰을 붙여 넣고 엔터를 누르세요. 입력은 화면에 보이지 않아요.\n"
    "     discord.com/developers/applications → 내 앱 → Bot → Reset Token":
        "3/3  Paste the bot token and press Enter. Nothing is shown while you paste.\n"
        "     discord.com/developers/applications → your app → Bot → Reset Token",
    "봇 토큰: ": "Bot token: ",
    "디스코드에서 봇을 눌러 1:1 대화(DM)를 열고, 이 코드를 보내 주세요. 봇과 같은 서버에 있어야 열려요.":
        "In Discord, open a direct message (DM) with your bot and send it this code. "
        "You and the bot must share a server.",
    "디스코드가 요청을 거절했어요. (%d)": "Discord refused the request. (%d)",
    "슬랙이 요청을 거절했어요. (%s)": "Slack refused the request. (%s)",

    # setup/cli.py
    "통합 브릿지 — 내 컴퓨터의 AI 도구를 메신저에서 씁니다.\n"
    "\n"
    "  {0} setup                       설치. 질문 3개에 답합니다\n"
    "  {0} import [--dry-run]          옛 브릿지의 설정 가져오기. 토큰을 다시 붙이지 않습니다\n"
    "  {0} run <조합>                  브릿지 켜기. Ctrl+C 로 끕니다\n"
    "  {0} doctor [조합]               상태 확인\n"
    "  {0} list                        설치한 조합 보기\n"
    "  {0} feedback [조합]             안 되는 것을 알리는 글 칸의 주소\n"
    "  {0} remove <조합>               조합이 만든 파일 지우기\n"
    "  {0} service install <조합>      로그인할 때 저절로 켜기\n"
    "  {0} service uninstall <조합>    저절로 켜기를 끄고 지우기\n"
    "  {0} service status [조합]       저절로 켜기가 잘 되는지 보기\n"
    "  {0} service [조합] --dry-run    등록할 파일의 내용만 보기\n"
    "\n"
    "지금 되는 조합: {1}":
        "Unified Bridge - use the AI tool on your computer from a messenger.\n"
        "\n"
        "  {0} setup                              Install. It asks 3 questions\n"
        "  {0} import [--dry-run]                 Copy settings from an older bridge. No need to paste tokens\n"
        "  {0} run <combination>                  Start the bridge. Ctrl+C stops it\n"
        "  {0} doctor [combination]               Check that everything works\n"
        "  {0} list                               Show the combinations you installed\n"
        "  {0} feedback [combination]             The address of the form for telling us what does not work\n"
        "  {0} remove <combination>               Delete the files a combination made\n"
        "  {0} service install <combination>      Start it whenever you log in\n"
        "  {0} service uninstall <combination>    Stop that and remove the registration\n"
        "  {0} service status [combination]       Check that it starts on its own\n"
        "  {0} service [combination] --dry-run    Only show the file it would register\n"
        "\n"
        "Combinations: {1}",
    "안 되는 것이나 바라는 것을 아래의 글 칸에 적어 주세요. 브라우저에서 열고, 로그인은 하지 않아요.\n"
    "주소에는 브릿지의 판, AI, 메신저, 컴퓨터의 종류만 들어 있어요.":
        "Tell us what does not work, or what you would like, in the form below. Open it in a browser. You do not sign in.\n"
        "The address only holds the version of the bridge and the kind of AI, messenger and computer.",
    "모르는 명령이거나 인자가 맞지 않아요.": "Unknown command, or the arguments do not fit.",
    "설치한 조합이 없어요. unified-bridge setup 으로 먼저 설치해 주세요.": "Nothing is installed yet. Run unified-bridge setup first.",
    "설치하지 않은 조합이에요. unified-bridge list 로 설치한 조합을 볼 수 있어요.":
        "That combination is not installed. Run unified-bridge list to see what is installed.",
    "\n그만뒀어요. 바꾼 것은 없어요.": "\nStopped. Nothing was changed.",
    "\n그만뒀어요. 언어 말고는 바꾼 것이 없어요.": "\nStopped. Nothing was changed except the language.",
    "파일을 읽거나 쓰지 못했어요: %s (%s)": "Could not read or write a file: %s (%s)",
    "그 조합은 없거나 아직 준비 중이에요. 지금 되는 조합: ":
        "That combination does not exist or is not ready yet. Combinations: ",
    "켜져 있어요": "running",
    "꺼져 있어요": "not running",
    "%s 조합이 만든 파일을 지워요. 되돌릴 수 없어요.":
        "This deletes the files that %s made. It cannot be undone.",
    "지울까요?": "Delete them?",
    "그대로 뒀어요.": "Nothing was changed.",
    "지웠어요. %s의 봇은 그대로 있어요.": "Deleted. The bot in %s still exists.",
    "다른 파일이 들어 있어서 이 폴더는 남겼어요: %s": "This folder was kept because it has other files in it: %s",

    # setup/doctor.py
    "설정 파일 권한": "Settings file permissions",
    " 창": " window",
    "브릿지": "Bridge",
    "자동 시작": "Autostart",
    "윈도에서는 아직 확인하지 못해요.": "This cannot be checked on Windows yet.",
    "없는 파일이 있어요: %s. setup 으로 다시 설치해 주세요.": "Missing files: %s. Run setup again.",
    "다른 사용자도 볼 수 있어요. 고치기: ": "Other users can read them. To fix it: ",
    "나만 볼 수 있어요.": "Only you can read them.",
    "%s 받아 줬어요.": "%s accepted it.",
    "%s 에 %s 떠 있어요.": "%s is running %s.",
    "%s 에 %s 없어요. 그 창에서 %s 켜거나 setup 을 다시 해 주세요.":
        "%s is not running %s. Start %s in that window, or run setup again.",
    "켜져 있어요.": "Running.",
    "꺼져 있어요. 켜려면 unified-bridge run %s": "Not running. To start it: unified-bridge run %s",

    # setup/importer.py
    "이 컴퓨터에서 옛 브릿지의 설정을 찾지 못했어요. 처음이라면 unified-bridge setup 으로 설치해 주세요.":
        "No settings from an older bridge were found on this computer. If this is your first time, run unified-bridge setup.",
    "지금 가져올 수 있는 옛 설정이 없어요. 바꾼 것은 없어요.":
        "None of the older settings can be copied right now. Nothing was changed.",
    "보여 주기만 했어요. 아무것도 쓰지 않았어요.": "This was only a preview. Nothing was written.",
    "이 봇은 %s 조합이 이미 쓰고 있어요. 봇 하나를 두 조합이 같이 쓰면 글을 서로 가로채요.\n"
    "그 조합을 remove 로 지운 뒤 다시 해 주세요.":
        "The combination %s already uses this bot. Two combinations on one bot take each other's messages.\n"
        "Delete that combination with remove, then try again.",
    "옛 브릿지는 따로 켠 tmux(tmux -L)의 창을 썼어요. 통합 브릿지는 그냥 tmux 로 켠 창에만 연결해요.\n":
        "The older bridge used a window in a separate tmux (tmux -L). "
        "This bridge only connects to windows in plain tmux.\n",
    "가져오면 고른 것만 이렇게 만들어요. 옛 파일은 그대로 둬요.":
        "Copying makes this folder for the one you pick. The old files stay as they are.",
    "  %s/  (폴더 0700)  token.json, config.json  (파일 0600)":
        "  %s/  (folder 0700)  token.json, config.json  (files 0600)",
    "가져올까요?": "Copy it?",
    "가져올까요? 토큰을 다시 붙이지 않아도 돼요. 아니요면 처음부터 설치해요.":
        "Copy it? You will not have to paste the token again. If you say no, setup starts from the beginning.",
    "이 컴퓨터에 옛 브릿지의 설정이 있어요. 토큰과 대화 번호는 보여 주지 않아요.":
        "This computer has settings from an older bridge. Tokens and chat numbers are not shown.",
    "  (이미 가져왔어요)": "  (already copied)",
    "\n가져올 수 없는 것": "\nCannot be copied",
    "어느 것을 가져올까요? 한 번에 하나씩 가져와요.": "Which one do you want to copy? You can copy one at a time.",
    "가져왔어요. 옛 파일은 그대로 있어요.": "Copied. The old files are still there.",
    "  토큰, 대화 상대, 연결할 곳만 옮겼어요. 옛 브릿지의 다른 설정은 옮기지 않았어요.":
        "  Only the token, the person and the connection were copied. Other settings of the older bridge were not.",
    "\n%s 같은 봇을 둘이 받으면 글을 나눠 받아요. 새 브릿지를 켜기 전에 옛 브릿지를 꺼 주세요.":
        "\n%s If both use the same bot, each one gets only some of the messages. "
        "Turn off the older bridge before you start the new one.",
    "옛 브릿지가 아직 켜져 있어요.": "The older bridge is still running.",
    "옛 브릿지가 컴퓨터를 켤 때 자동으로 켜지게 돼 있어요.":
        "The older bridge is set to start with the computer.",
    "\n켜기       %s run %s": "\nStart    %s run %s",
    "상태 확인  %s doctor %s": "Check    %s doctor %s",
    "되돌리기   %s remove %s  (새로 만든 것만 지워요)": "Undo     %s remove %s  (deletes only the new files)",
    "옛 설정에 모델이 %d개 있어요. 통합 브릿지는 하나만 써요. 어느 모델을 쓸까요?":
        "The older settings have %d models. This bridge uses one. Which model do you want?",

    # setup/install.py
    "윈도에서는 아직 준비 중이에요. 윈도라면 WSL 안에서 해 주세요.":
        "This does not work on Windows yet. On Windows, run it inside WSL.",
    "연결할 수 있는 %s 창이 없어서 멈췄어요. 저장한 것은 없어요. 창을 켠 뒤 setup 을 다시 해 주세요.":
        "Stopped, because there is no %s window to connect to. Nothing was saved. "
        "Open the window, then run setup again.",
    "여기서는 토큰을 숨겨서 받을 수 없어요. 터미널을 열고 직접 실행해 주세요.":
        "The token cannot be hidden here. Open a terminal and run this yourself.",
    "통합 브릿지 설치 (그만두려면 Ctrl+C)": "Unified Bridge setup (Ctrl+C to stop)",
    "\n이제 화면이 한국어로 나와요. 저장했어요.\n": "\nThe screens are in English from now on. Saved.\n",
    "1/3  어떤 AI를 연결할까요?": "1/3  Which AI do you want to connect?",
    "2/3  어느 메신저로 연결할까요?": "2/3  Which messenger do you want to use?",
    "\n설치를 마쳤어요.": "\nInstalled.",
    "상태 확인  %s doctor": "Check    %s doctor",
    "AI 가 스스로 검토하는 모드면 허가 카드가 오지 않아요. 나에게 묻게 바꾸는 법은 여기 있어요: https://github.com/ssamssae/unified-bridge/blob/main/docs/permit.md":
        "In a mode where the AI reviews commands by itself, no permission cards come. "
        "This page shows how to make it ask you: https://github.com/ssamssae/unified-bridge/blob/main/docs/permit.en.md",
    "%s 조합은 이미 설치돼 있어요. 덮어쓰면 옛 설정은 따로 보관해요.":
        "%s is already installed. If you overwrite it, the old settings are kept in a separate folder.",
    "덮어쓸까요?": "Overwrite it?",
    "  설정 폴더  %s": "  Settings folder  %s",
    "  이전 설정  %s": "  Old settings     %s",
    " (아직 준비 중)": " (not ready yet)",
    "%s: 아직 준비 중이에요. 다른 번호를 골라 주세요.": "%s is not ready yet. Pick another number.",
    "번호: ": "Number: ",
    "1부터 %d 사이의 번호를 적어 주세요.": "Type a number from 1 to %d.",
    "사진": "photos",
    "파일": "files",
    "음성": "voice messages",
    "·": ", ",
    "글만 보낼 수 있고 %s은 못 보내요.": "You can only send text. You cannot send %s.",
    "%s 물어보는 것에는 컴퓨터에서 답해야 해요.": "When %s asks something, you have to answer on the computer.",
    "「입력 중」 표시는 나오지 않아요.": "There is no typing indicator.",
    "미리 알려 드려요: %s\n": "Good to know: %s\n",
    "붙지 않는 창이 있어요.": "The bridge does not connect to these windows.",
    "%s 창을 찾았어요: %s\n": "Found the %s window: %s\n",
    "%s 창이 %d개 있어요. 어느 창에 연결할까요?": "%s is open in %d windows. Which one do you want to connect?",
    "로컬 모델을 어느 프로그램으로 돌리나요?": "Which program runs your local model?",
    "모델을 찾았어요: %s\n": "Found the model: %s\n",
    "모델이 %d개 있어요. 어느 모델을 쓸까요?": "There are %d models. Which one do you want to use?",
    "서버 주소 (그냥 엔터면 %s): ": "Server address (press Enter for %s): ",
    "토큰을 확인했어요": "The token works",
    "코드를 보낸 사람만 이 브릿지를 쓸 수 있어요. 10분 안에 한 번만 쓸 수 있어요.":
        "Only the person who sends the code can use this bridge. The code works once, for 10 minutes.",
    "기다리는 중이에요…": "Waiting…",
    "연결했어요: %s (번호 %s)": "Connected: %s (ID %s)",
    "이름 없음": "no name",

    # setup/local_server.py
    " 예: http://127.0.0.1:11434": " Example: http://127.0.0.1:11434",
    "%s 서버가 %s 에서 답하지 않아요. %s 그다음 다시 해 주세요.":
        "The %s server does not answer at %s. %s Then try again.",
    "%s 서버(%s)에 쓸 모델이 없어요. %s 그다음 다시 해 주세요.":
        "The %s server (%s) has no model to use. %s Then try again.",
    "%s 서버가 아닌 것이 %s 에서 답했어요. 서버 종류와 주소를 다시 봐 주세요.":
        "Something that is not a %s server answered at %s. Check the program and the address.",
    "%s 서버(%s): %s 서버를 껐다 켠 뒤 다시 해 주세요.": "%s server (%s): %s Restart the server, then try again.",
    "Ollama 앱을 켜거나, 다른 터미널에서 ollama serve 를 쳐 주세요.":
        "Open the Ollama app, or type ollama serve in another terminal.",
    "터미널에서 「ollama pull 모델이름」 으로 모델을 받아 주세요.":
        "Download a model in a terminal with \"ollama pull MODEL\".",
    "LM Studio 앱의 Developer 화면에서 서버를 켜거나, 터미널에서 lms server start 를 쳐 주세요.":
        "Start the server on the Developer page of the LM Studio app, or type lms server start in a terminal.",
    "LM Studio 앱에서 모델을 내려받아 불러와 주세요.": "Download a model in the LM Studio app and load it.",
    "%s 서버(%s)에 %s 모델이 있어요.": "The %s server (%s) has the model %s.",
    "%s 서버(%s)에 %s 모델이 없어요. %s 다른 모델을 쓰려면 setup 을 다시 해 주세요.":
        "The %s server (%s) does not have the model %s. %s To use another model, run setup again.",
    "이 모델은 사진을 봐요.": "This model can see photos.",
    "이 모델은 사진을 못 봐요. 보내려면 사진을 보는 모델로 바꿔 주세요.":
        "This model cannot see photos. To send photos, change to a model that can.",
    "이 모델이 사진을 보는지 서버가 알려 주지 않아요.": "The server does not say whether this model can see photos.",
    "%s 로 글로 바꿔서 보내요.": "Turned into text with %s.",
    "   사진: %s\n   음성: %s": "   Photos: %s\n   Voice: %s",

    # setup/old_bridges.py. 앞의 여섯 문구의 %s 에는 파일의 자리나 「가리키는 토큰」이 온다
    "%s 파일이 없어요.": "File not found: %s",
    "%s 파일을 읽지 못했어요.": "Could not read this file: %s",
    "%s 파일의 주인이 다른 사용자라서 읽지 않았어요.":
        "This file was not read, because it belongs to another user: %s",
    "%s 파일을 다른 사용자도 볼 수 있어서 읽지 않았어요. 고치기: chmod 600 %s":
        "This file was not read, because other users can read it: %s. To fix it: chmod 600 %s",
    "%s 파일이 깨졌거나 모르는 모양이에요.": "This file is broken or has an unknown format: %s",
    "%s 의 %s 칸이 가리키는 토큰": "the token from %s, field %s",
    "%s 의 %s 칸이 비었거나 모르는 모양이에요.": "In %s, the field %s is empty or has an unknown format.",
    "%s 의 %s 칸이 예시 그대로예요.": "In %s, the field %s still has the example value.",
    "단체방에 연결한 브릿지예요. 통합 브릿지는 봇과의 1:1 대화만 받아요.":
        "This bridge is connected to a group chat. Unified Bridge only accepts 1:1 chats with the bot.",
    "여러 노드(컴퓨터나 봇 여러 개)를 묶은 설정이에요. 아직 가져오지 못해요.":
        "These settings join several nodes (computers or bots). They cannot be copied yet.",
    "여러 사람이 쓰는 설정이에요. 통합 브릿지는 한 사람만 받아요.":
        "These settings are for several people. Unified Bridge only accepts one person.",
    "tmux 가 아닌 방법으로 연결한 브릿지예요. 통합 브릿지는 tmux 창에만 연결해요.":
        "This bridge is not connected through tmux. Unified Bridge only connects to tmux windows.",
    "슬랙 1:1 대화의 번호가 아직 없어요. 옛 브릿지를 켜고 슬랙에서 봇에게 글을 하나 보내면 생겨요.":
        "There is no number for the 1:1 Slack chat yet. "
        "Start the older bridge and send the bot one message in Slack to get it.",
    "토큰을 적은 파일이 없어요. 토큰만 적은 파일을 권한 0600 으로 만들고, %s 의 token_file 칸에 그 자리를 적어 주세요.":
        "There is no token file. Make a file with only the token in it (permission 0600), "
        "and write its path in the token_file field of %s.",
    "옛 브릿지(%s)가 켜져 있어서 켜지 않았어요. 같은 봇을 둘이 받으면 글을 나눠 받아요. 옛 브릿지를 먼저 꺼 주세요.":
        "Not started, because the older bridge (%s) is running. "
        "If both use the same bot, each one gets only some of the messages. Turn off the older bridge first.",
    "옛 설정을 읽지 못해서 같은 봇인지 알 수 없어요: ":
        "The older settings could not be read, so it is not clear whether it is the same bot: ",
    "코덱스 옛 브릿지의 설정은 아직 가져오지 못해요. 옛 브릿지를 끄고 setup 에서 코덱스를 골라 새로 설치해 주세요.":
        "Settings of the older Codex bridge cannot be copied yet. Turn it off, then pick Codex in setup.",
    "통합 브릿지가 그록봇을 아직 지원하지 않아요. 옛 브릿지를 그대로 쓰세요.":
        "Unified Bridge does not support Grokbot yet. Keep using the older bridge.",
    "Claude Code · 텔레그램": "Claude Code · Telegram",
    "Claude Code · 슬랙": "Claude Code · Slack",
    "Grok · 텔레그램": "Grok · Telegram",
    "Cursor · 텔레그램": "Cursor · Telegram",
    "로컬 모델 · 텔레그램": "Local model · Telegram",
    "Codex · 텔레그램": "Codex · Telegram",
    "그록봇 · 텔레그램": "Grokbot · Telegram",
    "터미널에서 이렇게 치면 꺼지고, 컴퓨터를 다시 켜도 켜지지 않아요. 옛 설정은 그대로 남아요.":
        "Type this in a terminal to turn it off for good. The old settings stay.",
    "%s옛 브릿지를 켠 터미널 창에서 Ctrl+C 를 누르세요. (프로세스 번호 %s)":
        "%sPress Ctrl+C in the terminal window where you started the older bridge. (process ID %s)",
    "그래도 켜져 있으면 ": "If it is still running: ",

    # setup/pairing.py
    "짝짓기 코드를 쓸 수 있는 10분이 지났어요. 저장한 것은 없어요. setup 을 다시 해 주세요.":
        "The 10 minutes for the code are over. Nothing was saved. Run setup again.",
    "틀린 코드를 %d번 보낸 사람이 있어서 그 사람의 글은 더 보지 않아요. "
    "본인이라면 Ctrl+C 로 그만두고 setup 을 다시 해 주세요.":
        "Someone sent %d wrong codes, so their messages are ignored now. "
        "If it was you, press Ctrl+C and run setup again.",
    "텔레그램이 요청을 거절했어요. (%d)": "Telegram refused the request. (%d)",

    # setup/runner.py
    "설치할 때는 %s 였는데 지금 이 창의 AI 는 %s 에서 켜졌어요.": "At setup it was %s, but the AI in this window was started in %s.",
    "%s 로 바꿀까요?": "Change it to %s?",
    "바꿨어요. 토큰과 짝짓기는 그대로예요.": "Changed. Your token and pairing stay the same.",
    "브릿지는 이미 켜져 있어요. 메신저에서 글을 다시 보내면 이 창으로 가요.":
        "The bridge is already running. Send your message again, and it goes to this window.",
    "이 조합은 이미 켜져 있어요. 두 번 켤 수 없어요. "
    "자동 시작을 등록했다면 그것이 켠 거예요. 끄려면 unified-bridge service uninstall <조합>":
        "This combination is already running. It cannot run twice. "
        "If you set up autostart, that started it. To stop it: unified-bridge service uninstall <combination>",
    "받은 글 기록이 깨져서 켤 수 없어요. remove 로 지우고 다시 설치해 주세요.":
        "Cannot start, because the record of received messages is broken. Delete the combination with remove, "
        "then install it again.",
    "브릿지를 켜지 못했어요. %s 창이 떠 있는지 봐 주세요. unified-bridge doctor 로 확인할 수 있어요.":
        "The bridge could not start. Check that the %s window is open. unified-bridge doctor shows what is wrong.",
    "브릿지를 켜지 못했어요. unified-bridge doctor 로 확인해 주세요.": "The bridge could not start. Run unified-bridge doctor to see what is wrong.",
    "%s 브릿지를 켰어요. 끄려면 Ctrl+C 를 누르세요.": "The bridge %s is running. Press Ctrl+C to stop it.",
    "브릿지를 껐어요.": "The bridge has stopped.",

    # setup/serve.py
    "터미널에서 켜 둔 브릿지가 있어요. 그쪽을 Ctrl+C 로 끄면 1분 안에 이어받아요.":
        "This bridge is already running in a terminal. Stop it there with Ctrl+C, "
        "and autostart takes over within a minute.",
    "브릿지가 오류로 멈췄어요. (%s)": "The bridge stopped with an error. (%s)",
    "컴퓨터에 %s 창이 아직 없어서 글을 전달하지 않았어요. 창을 켠 뒤 다시 보내 주세요.":
        "Your message was not delivered, because the %s window is not open on the computer yet. "
        "Open it, then send the message again.",
    "켰어요": "started",
    "기다려요": "waiting",
    "멈췄어요": "stopped",
    "껐어요": "turned off",
    "AI 창을 켜는 명령을 실행했어요. (끝난 값 %d)": "Ran the command that opens the AI window. (exit code %d)",
    "AI 창을 켜는 명령을 실행하지 못했어요. (%s)": "Could not run the command that opens the AI window. (%s)",

    # setup/service.py
    "윈도 자동 시작은 아직 준비 중이에요.": "Autostart does not work on Windows yet.",
    "맥 화면에 로그인한 사용자만 등록할 수 있어요. 맥에 로그인한 뒤 다시 해 주세요.":
        "Only a user who is logged in on the Mac's screen can do this. Log in to the Mac, then try again.",
    "이 리눅스에서는 systemd 의 사용자 서비스가 켜져 있지 않아서 등록할 수 없어요. 바꾼 것은 없어요.":
        "This Linux does not have systemd user services turned on, so autostart cannot be set up. "
        "Nothing was changed.",
    "WSL 에서는 이렇게 켜요.\n"
    "  1. /etc/wsl.conf 파일에 이 두 줄을 넣어요. 관리자 권한(sudo)으로 고쳐요.\n"
    "       [boot]\n"
    "       systemd=true\n"
    "  2. 윈도의 PowerShell 에서 wsl --shutdown 을 쳐요. 떠 있던 리눅스 창이 모두 닫혀요.\n"
    "  3. 리눅스 창을 다시 열고 이 명령을 다시 쳐요.":
        "On WSL, turn it on like this.\n"
        "  1. Add these two lines to the file /etc/wsl.conf. You need sudo to edit it.\n"
        "       [boot]\n"
        "       systemd=true\n"
        "  2. In PowerShell on Windows, type wsl --shutdown. This closes every open Linux window.\n"
        "  3. Open a Linux window and run this command again.",
    "지금 쓴 파이썬으로는 자동으로 켤 수 없어요. 내려받은 폴더에서 바로 실행하면 그래요. 바꾼 것은 없어요.\n"
    "README 의 「브릿지 넣기」대로 설치하고, 그때 생긴 unified-bridge 명령으로 다시 해 주세요.":
        "Autostart cannot use this Python. This happens when you run the bridge from the downloaded folder. "
        "Nothing was changed.\n"
        "Follow \"Install the bridge\" in the README, then use the unified-bridge command it gives you.",
    "launchd 가 등록을 받아 주지 않았어요. (%d) 등록한 것은 없어요.\n"
    "시스템 설정 → 일반 → 로그인 항목에서 꺼 두었으면 켜고 다시 해 주세요.":
        "launchd did not accept it. (%d) Nothing was registered.\n"
        "If you turned it off in System Settings → General → Login Items, turn it on and try again.",
    "systemd 가 등록을 받아 주지 않았어요. (%s %d) 등록한 것은 없어요.":
        "systemd did not accept it. (%s %d) Nothing was registered.",
    "자동 시작에 등록돼 있지 않아요.": "Autostart is not set up.",
    "자동 시작이 꺼지지 않아서 지우지 않았어요. 잠시 뒤에 다시 해 주세요.":
        "Autostart did not stop, so nothing was deleted. Try again in a moment.",
    "자동 시작에 등록했어요: %s": "Autostart is set up: %s",
    "끄고 지우려면 %s service uninstall %s": "To stop and remove it: %s service uninstall %s",
    "자동 시작을 끄고 등록을 지웠어요. 설정은 그대로예요. 다시 켜려면 unified-bridge run %s":
        "Autostart is stopped and removed. Your settings are still there. To start the bridge again: unified-bridge run %s",
    "   등록 파일  %s": "   File     %s",
    "   기록       %s": "   Log      %s",
    "   켤 때 같이 하는 명령  %s": "   Command that opens the AI window  %s",
    "# 보여 주기만 해요. 파일을 만들지도 등록하지도 않았어요.":
        "# This is only a preview. No file was made and nothing was registered.",
    "# 등록할 자리: %s\n": "# The file would be: %s\n",
    "멈췄어요. %s\n   고친 뒤 unified-bridge service install %s 을 다시 치면 켜져요.":
        "Stopped. %s\n   After you fix it, run unified-bridge service install %s again to start it.",
    "등록했지만 켜져 있지 않아요. unified-bridge service install %s 을 다시 쳐 주세요.":
        "Set up, but not running. Run unified-bridge service install %s again.",
    "기다려요. ": "Waiting. ",
    "켜는 중이에요. 잠시 뒤에 다시 봐 주세요.": "Starting. Look again in a moment.",
    "로컬 모델 서버는 따로 켜 둬야 해요.": "You have to start the local model server yourself.",
    "%s 창(%s)에 이어져 있어요.": "Connected to the %s window (%s).",
    "%s 창이 아직 없어요. tmux 의 %s 에서 %s 켜면 저절로 이어져요.":
        "The %s window is not open yet. In tmux, at %s, start %s and the bridge connects on its own.",
    "컴퓨터를 다시 켜면 %s 창은 사라져요. 브릿지가 켜질 때 창이 없으면 이 명령으로 창도 켤 수 있어요.\n":
        "The %s window goes away when the computer restarts. "
        "If it is missing when the bridge starts, this command can open it.\n",
    "고르지 않으면 창은 직접 켜요. 켜면 브릿지가 저절로 이어져요.":
        "If you say no, you open the window yourself, and the bridge connects on its own.",
    "%s 창도 같이 켤까요?": "Open the %s window too?",
    "맥에 로그인하면 켜지고, 죽으면 다시 켜져요. 「백그라운드 항목이 추가됨」 알림이 뜨면 이 등록이에요.":
        "It starts when you log in to the Mac, and starts again if it crashes. "
        "If you see \"Background Items Added\", it is about this.",
    "리눅스에 로그인하면 켜지고, 죽으면 다시 켜져요. 로그아웃하면 꺼져요.\n"
    "로그아웃해도 켜 두려면 loginctl enable-linger 를 한 번 쳐요.":
        "It starts when you log in to Linux, and starts again if it crashes. It stops when you log out.\n"
        "To keep it running after you log out, type loginctl enable-linger once.",
    "WSL 은 윈도를 켠 뒤 리눅스 창을 한 번 열어야 켜져요. 창을 모두 닫으면 조금 뒤에 WSL 과 함께 꺼질 수 있어요.\n"
    "켜져 있는 동안 브릿지가 죽으면 다시 켜져요.":
        "On WSL, it starts after you open a Linux window once. "
        "If you close every window, WSL may shut down soon after, and the bridge with it.\n"
        "While WSL is running, the bridge starts again if it crashes.",

    # setup/store.py
    "이 조합의 브릿지가 켜져 있어요. 먼저 끄고 다시 해 주세요. 자동 시작으로 켠 것은 unified-bridge service uninstall <조합> 으로 꺼요.":
        "This combination's bridge is running. Stop it first, then try again. "
        "If autostart started it, stop it with unified-bridge service uninstall <combination>.",
    "설정 파일(config.json)이 없거나 깨졌어요. setup 으로 다시 설치해 주세요.":
        "The settings file (config.json) is missing or broken. Run setup again.",
    "토큰 파일(token.json)이 없거나 깨졌어요. setup 으로 다시 설치해 주세요.":
        "The token file (token.json) is missing or broken. Run setup again.",

    # setup/tool_windows.py. 한국어는 조사 때문에 이름이 셋이다
    "클로드": "Claude",
    "클로드가": "Claude",
    "클로드를": "Claude",
    "코덱스": "Codex",
    "코덱스가": "Codex",
    "코덱스를": "Codex",
    "그록 빌드": "Grok Build",
    "그록 빌드가": "Grok Build",
    "그록 빌드를": "Grok Build",
    "로컬 모델이": "the local model",
    "로컬 모델을": "the local model",
    "{subject} 떠 있는 tmux 창을 찾지 못했어요. 이렇게 켠 뒤 setup 을 다시 해 주세요.\n"
    "\n"
    "  1. tmux new-session -s {session}\n"
    "  2. 열린 창에서 {command} 를 치고 엔터\n"
    "\n"
    "창은 그대로 두고 나오려면 Ctrl+B 를 누른 다음 D 를 누르세요.":
        "No tmux window with {subject} was found. Start it like this, then run setup again.\n"
        "\n"
        "  1. tmux new-session -s {session}\n"
        "  2. In the window that opens, type {command} and press Enter\n"
        "\n"
        "To leave the window running, press Ctrl+B, then D.",
    "tmux 가 없어요. tmux 를 설치한 뒤 다시 해 주세요.": "tmux is not installed. Install tmux, then try again.",
    "tmux 가 답하지 않아요. 잠시 뒤에 다시 해 주세요.": "tmux does not answer. Try again in a moment.",
    "떠 있는 프로그램 목록을 읽지 못했어요. ps 명령이 되는지 봐 주세요.":
        "Could not read the list of running programs. Check that the ps command works.",

    # core.py
    "지금 다른 일을 하고 있어요. 끝난 뒤에 다시 보내 주세요.": "Busy with something else. Send it again when that is done.",
    "이 도구가 받지 못하는 종류예요. 전달하지 않았어요.": "This AI tool cannot take that kind of message. It was not delivered.",
    "보낸 파일을 내려받지 못했어요. 다시 보내 주세요.": "Your file could not be downloaded. Send it again.",
    "이미 끝난 질문이에요.": "That question is already closed.",
    "답을 전달하지 못했어요. 다시 시도해 주세요.": "Your answer could not be delivered. Try again.",
    "메신저에서 답할 수 없는 질문이에요. 컴퓨터에서 답해 주세요.": "You cannot answer this one from the messenger. Answer it on the computer.",
    "도구에 문제가 생겨 멈췄어요. 컴퓨터 화면을 확인해 주세요.": "Something went wrong and the AI tool stopped. Check the computer screen.",
    "일이 끝났어요. 답 글은 비어 있어요.": "Done. The answer was empty.",
    "선택 완료": "Done choosing",
    "고른 항목: ": "Picked: ",
    "질문을 보내지 못했어요. 컴퓨터에서 답해 주세요.": "The question could not be sent. Answer it on the computer.",
    "질문이 갔는지 확인하지 못했어요. 안 보이면 컴퓨터에서 답해 주세요.":
        "It is not clear whether the question was sent. If you do not see it, answer it on the computer.",
    "여기에 글로 답해도 돼요.": "You can also type your answer here.",
    "단추로 골라 주세요. 이 글은 넣지 않았어요.": "Use the buttons to choose. This message was not given to the AI.",
    "컴퓨터에서 답할 질문이 떠 있어요. 이 글은 넣지 않았어요.":
        "There is a question to answer on the computer. This message was not given to the AI.",
    "고른 답: ": "Answer: ",
    "없음": "none",
    "이 파일을 보낼까요?": "Send this file?",
    "이 파일 %d개를 보낼까요?": "Send these %d files?",
    "보내기": "Send",
    "보내지 않기": "Do not send",
    "파일을 보낼지 묻지 못했어요. 파일을 보내 달라고 다시 말해 주세요.":
        "The bridge could not ask whether to send the file. Ask for the file again.",
    "보내지 않은 파일이 있어요.": "Some files were not sent.",
    "%s 파일을 보내지 못했어요. 다시 보내 달라고 말해 주세요.": "%s could not be sent. Ask for it again.",
    "%s 파일이 갔는지 확인하지 못했어요. 안 보이면 다시 보내 달라고 말해 주세요.":
        "%s may not have been sent. If you do not see it, ask for it again.",
    "멈췄어요.": "Stopped.",
    "여기까지 썼어요:": "This is how far it got:",
    "메신저에서 시킨 일 가운데 지금 하고 있는 것이 없어요.": "Nothing you asked for from the messenger is running right now.",
    "멈추기 전에 일이 끝났어요.": "It finished before it could be stopped.",
    "이 도구는 아직 메신저에서 멈출 수 없어요. 하던 일은 이어져요.": "This AI tool cannot be stopped from the messenger yet. It keeps working.",
    "멈추지 못했어요. 컴퓨터 화면을 확인해 주세요.": "It could not be stopped. Check the computer screen.",
    "기다리던 글 %d개를 아직 넣지 않았어요. 「이어서 하기」를 눌러야 넣어요. 새 글을 보내면 그 글만 넣어요.":
        "Waiting messages not given to the AI yet: %d. They go in only if you press \"Continue\". If you send a new one, "
        "only that one goes in.",
    "기다리던 글 %d개를 아직 넣지 않았어요. 고르는 단추가 안 보이면 「멈춰」라고 다시 보내 주세요.":
        "Waiting messages not given to the AI yet: %d. If you do not see the buttons, send \"stop\" again.",
    "이어서 하기": "Continue",
    "모두 지우기": "Clear all",
    "지금은 넣지 못해 기다려요.": "Your message is waiting. It cannot go in yet.",
    "앞에서 시킨 일이 끝나면 넣을게요.": "It goes in when the work you asked for before is done.",
    "떠 있는 질문에 답하면 이어져요.": "Answer the open question first.",
    "다른 메신저에서 시킨 일이 끝나면 넣을게요.": "It goes in when the work asked for from another messenger is done.",
    "AI 가 컴퓨터에서 다른 일을 하고 있거나, 글을 받을 수 없는 화면이에요. 오래 걸리면 컴퓨터를 봐 주세요.":
        "The AI is busy on the computer, or its screen cannot take text now. If it takes long, look at the computer.",
    "안 되는 것이나 바라는 것을 아래의 글 칸에 적어 주세요. 로그인은 하지 않아요.\n"
    "주소에는 브릿지의 판, AI, 메신저, 컴퓨터의 종류만 들어 있어요. 나눈 말과 파일은 들어 있지 않아요.":
        "Tell us what does not work, or what you would like, in the form below. You do not sign in.\n"
        "The address only holds the version of the bridge and the kind of AI, messenger and computer. "
        "Your messages and files are not in it.",
    "되풀이되면 여기에 알려 주세요:": "If this keeps happening, tell us here:",

    # outgoing.py
    "[보내기: \"%s\"]": "[send: \"%s\"]",
    "AI 의 작업 폴더와 보내기 폴더 밖에 있는 파일이에요.": "It is outside the AI's work folder and the outbox folder.",
    "작업 폴더 밖을 가리키는 링크예요.": "It is a link that points outside the work folder.",
    "AI 의 작업 폴더가 홈 폴더 전체라서 거기서는 보내지 않아요. 보내기 폴더에 넣어 달라고 해 주세요.":
        "The AI's work folder is your whole home folder, so nothing is sent from there. Ask the AI to put the file "
        "in the outbox folder.",
    "작업 폴더나 보내기 폴더가 링크로 바뀌었거나 옮겨 갔어요. 원래대로 돌려놓고 다시 말해 주세요.":
        "The work folder or the outbox folder was replaced by a link or moved. Put it back, then ask again.",
    "점으로 시작하는 숨은 파일이나 폴더예요.": "It is a hidden file or folder that starts with a dot.",
    "이름이 열쇠나 비밀번호 파일처럼 보여요.": "Its name looks like a key or password file.",
    "안에 비밀 열쇠가 들어 있어요.": "It has a private key in it.",
    "나만 읽을 수 있게 잠근 파일(0600)이에요.": "It is locked so that only you can read it (0600).",
    "이 메신저로는 파일 하나에 %s까지만 보낼 수 있어요.": "This messenger only allows files up to %s.",
    "빈 파일이에요.": "The file is empty.",
    "그런 파일이 없거나 읽을 수 없어요.": "There is no such file, or it cannot be read.",
    "보낼 준비를 하지 못했어요. 디스크에 빈 곳이 있는지 봐 주세요.": "It could not be prepared for sending. Check that the disk has free space.",
    "한 번에 %d개까지만 보내요. 나머지는 다시 말해 주세요.": "Only %d files are sent at a time. Ask for the rest again.",
    "보내기 폴더(%s)": "the outbox folder (%s)",
    "작업 폴더(%s)나 보내기 폴더(%s)": "the work folder (%s) or the outbox folder (%s)",
    "[브릿지 안내] 파일을 메신저로 보내려면 답의 맨 끝 줄에 %s 라고만 적으세요. 파일마다 한 줄이에요. %s 안에 있는 파일만 보낼 수 있어요. 보낼 파일이 없으면 적지 마세요.":
        "[Bridge note] To send a file to the messenger, write only %s on the last line of your answer, one line per "
        "file. Only files inside %s can be sent. If there is no file to send, do not write it.",
    "파일 경로": "file path",
    "%d바이트": "%d bytes",

    # messengers/telegram.py
    "하던 일 멈추기": "Stop the current work",
    "토큰 파일을 다른 사용자도 볼 수 있어요. 권한을 0600 으로 바꿔 주세요.":
        "Other users can read the token file. Change its permission to 0600.",
    "토큰 파일을 읽을 수 없거나 토큰 모양이 아니에요.": "The token file cannot be read, or it does not hold a token.",
    "텔레그램이 봇 토큰을 받아 주지 않았어요. 토큰을 다시 확인해 주세요.": "Telegram did not accept the bot token. Check the token.",
    "상태 폴더를 만들 수 없어요.": "The state folder cannot be created.",
    "이 봇에 웹훅이 걸려 있어서 글을 받을 수 없어요. 웹훅을 쓰는 곳에서 먼저 꺼 주세요.":
        "This bot has a webhook, so the bridge cannot get its messages. Turn off the webhook first.",
    "다른 프로그램이 같은 봇으로 글을 받고 있어요. 그 프로그램을 끄거나 봇을 따로 만들어 주세요.":
        "Another program is getting this bot's messages. Stop that program, or make another bot.",
    "봇이 이 대화에 글을 보낼 수 없어요. 텔레그램에서 봇을 시작했는지, 차단하지 않았는지 봐 주세요.":
        "The bot cannot send messages in this chat. Check that you pressed Start in Telegram and did not block the "
        "bot.",
    "텔레그램이 잠시 쉬라고 했어요. 조금 뒤에 다시 해 주세요.": "Telegram asked the bridge to slow down. Try again in a moment.",
    "텔레그램에 연결하지 못했어요.": "Could not connect to Telegram.",
    "텔레그램이 제대로 답하지 않았어요.": "Telegram did not answer properly.",
    "텔레그램이 답하지 않아서 보냈는지 알 수 없어요. 두 번 가지 않게 다시 보내지 않았어요.":
        "Telegram did not answer, so it is not clear whether this was sent. It was not sent again, so that you do "
        "not get it twice.",
    "20MB 가 넘는 파일은 텔레그램 봇이 받을 수 없어요. 줄이거나 나눠서 보내 주세요.":
        "Telegram bots cannot receive files over 20MB. Make it smaller or split it.",
    "파일이 50MB 를 넘어서 텔레그램으로 보낼 수 없어요. 컴퓨터에서 확인해 주세요.":
        "The file is over 50MB, so it cannot be sent on Telegram. Look at it on the computer.",
    "글, 사진, 문서 파일, 음성만 받을 수 있어요. 이 메시지는 전달하지 않았어요.":
        "Only text, photos, documents and voice messages work. This message was not delivered.",
    "보낼 수 없는 종류예요.": "That kind of message cannot be sent.",
    "이번에 받은 단추 누름이 아니에요.": "That button press is not from this session.",
    "보낼 글이 비어 있어요.": "The message is empty.",
    "단추 id 가 비었거나 64바이트를 넘어요.": "The button ID is empty or longer than 64 bytes.",
    "고칠 카드를 찾지 못했어요.": "The card to change was not found.",
    "보낼 파일이 없어요.": "There is no file to send.",
    "보낼 파일을 읽지 못했어요.": "The file to send could not be read.",

    # messengers/slack.py
    "작업 중": "Working",
    "토큰 파일을 읽을 수 없거나 토큰 모양이 아니에요. 봇 토큰은 xoxb-, 앱 토큰은 xapp- 로 시작해요.":
        "The token file cannot be read, or it does not hold tokens. A bot token starts with xoxb-, an app token "
        "with xapp-.",
    "슬랙이 봇 토큰(xoxb-)을 받아 주지 않았어요. 토큰을 다시 확인해 주세요.": "Slack did not accept the bot token (xoxb-). Check the token.",
    "슬랙이 앱 토큰(xapp-)을 받아 주지 않았어요. 토큰을 다시 확인해 주세요.": "Slack did not accept the app token (xapp-). Check the token.",
    "슬랙 앱의 권한이 모자라요. 봇에는 chat:write, im:history, files:read, files:write, 앱 토큰에는 connections:write 가 있어야 해요.":
        "The Slack app is missing scopes. The bot needs chat:write, im:history, files:read and files:write. The app "
        "token needs connections:write.",
    "api.slack.com/apps → 내 앱 → OAuth & Permissions → Bot Token Scopes(봇 토큰 범위)에 files:read 와 files:write 를 넣고, 같은 "
    "화면의 Reinstall to 를 눌러 주세요. 토큰은 그대로라서 setup 을 다시 하지 않아도 돼요.":
        "at api.slack.com/apps → your app → OAuth & Permissions → Bot Token Scopes, add files:read and files:write, "
        "then press Reinstall to on the same page. The token stays the same, so you do not need to run setup again.",
    "이 슬랙 앱에는 파일을 읽는 권한(files:read)이 없어서 받지 못했어요. 이 메시지는 전달하지 않았어요.\n컴퓨터에서 %s 그다음 파일을 다시 보내 주세요.":
        "This Slack app is not allowed to read files (files:read). This message was not delivered.\n"
        "On the computer, %s Then send the file again.",
    "봇이 이 대화에 글을 보낼 수 없어요. 슬랙에서 봇과의 1:1 대화가 열려 있는지 봐 주세요.":
        "The bot cannot send messages in this chat. Check that your 1:1 chat with the bot is open in Slack.",
    "슬랙이 잠시 쉬라고 했어요. 조금 뒤에 다시 해 주세요.": "Slack asked the bridge to slow down. Try again in a moment.",
    "슬랙에 연결하지 못했어요.": "Could not connect to Slack.",
    "슬랙이 알려 준 연결 주소가 slack.com 이 아니라서 연결하지 않았어요.":
        "The connection address Slack gave is not on slack.com, so the bridge did not connect.",
    "슬랙이 제대로 답하지 않았어요.": "Slack did not answer properly.",
    "슬랙이 제대로 답하지 않아서 보냈는지 알 수 없어요. 두 번 가지 않게 다시 보내지 않았어요.":
        "Slack did not answer properly, so it is not clear whether this was sent. It was not sent again, so that "
        "you do not get it twice.",
    "20MB 가 넘는 파일은 받을 수 없어요. 같이 보낸 것도 전달하지 않았어요. 줄이거나 나눠서 보내 주세요.":
        "Files over 20MB cannot be received. Nothing you sent with it was delivered. Make it smaller or split it.",
    "슬랙에 직접 올린 파일만 받을 수 있어요. 이 메시지는 전달하지 않았어요. 파일을 내려받아서 올려 주세요.":
        "Only files uploaded to Slack work. This message was not delivered. Download the file, then upload it here.",
    "이 슬랙 앱에는 파일을 올리는 권한(files:write)이 없어서 보내지 못했어요.\n컴퓨터에서 %s 그다음 파일을 다시 보내 달라고 말해 주세요.":
        "Not sent, because this Slack app is not allowed to upload files (files:write).\n"
        "On the computer, %s Then ask for the file again.",
    "파일이 50MB 를 넘어서 슬랙으로 보내지 않았어요. 컴퓨터에서 확인해 주세요.":
        "The file is over 50MB, so it was not sent on Slack. Look at it on the computer.",
    "단추 id 가 비었거나 255자를 넘어요.": "The button ID is empty or longer than 255 characters.",
    "슬랙에 파일을 올리지 못했어요. (%s)": "The file could not be uploaded to Slack. (%s)",

    # messengers/discord.py
    "디스코드가 봇 토큰을 받아 주지 않았어요. 토큰을 다시 확인해 주세요.": "Discord did not accept the bot token. Check the token.",
    "디스코드가 이 봇에 1:1 대화를 받을 권한을 주지 않았어요. 개발자 화면에서 봇 설정을 봐 주세요.":
        "Discord does not let this bot receive direct messages. Check the bot's settings on the developer page.",
    "디스코드가 연결을 받아 주지 않았어요. (%d)": "Discord did not accept the connection. (%d)",
    "오늘 디스코드에 새로 연결할 수 있는 횟수를 거의 다 썼어요. 더 하면 봇 토큰이 바뀌어서 멈췄어요. 몇 시간 뒤에 다시 켜 주세요.":
        "Today's limit for new Discord connections is almost used up. The bridge stopped, because going over it "
        "resets the bot token. Start it again in a few hours.",
    "봇이 이 대화에 글을 보낼 수 없어요. 봇을 차단하지 않았는지, 봇과 같은 서버에 있는지 봐 주세요.":
        "The bot cannot send messages in this chat. Check that you have not blocked it and that you share a server.",
    "디스코드에서 이 대화를 찾지 못했어요.": "This chat was not found on Discord.",
    "디스코드가 잠시 쉬라고 했어요. 조금 뒤에 다시 해 주세요.": "Discord asked the bridge to slow down. Try again in a moment.",
    "디스코드에 연결하지 못했어요.": "Could not connect to Discord.",
    "디스코드가 알려 준 연결 주소가 discord.gg 가 아니라서 연결하지 않았어요.":
        "The connection address Discord gave is not on discord.gg, so the bridge did not connect.",
    "디스코드가 제대로 답하지 않았어요.": "Discord did not answer properly.",
    "디스코드가 답하지 않아서 보냈는지 알 수 없어요. 두 번 가지 않게 다시 보내지 않았어요.":
        "Discord did not answer, so it is not clear whether this was sent. It was not sent again, so that you do "
        "not get it twice.",
    "파일이 20MB 를 넘어서 디스코드로 보낼 수 없어요. 컴퓨터에서 확인해 주세요.":
        "The file is over 20MB, so it cannot be sent on Discord. Look at it on the computer.",
    "글, 사진, 파일, 음성만 받을 수 있어요. 이 메시지는 전달하지 않았어요.":
        "Only text, photos, files and voice messages work. This message was not delivered.",
    "디스코드 카드에는 단추를 25개까지만 달 수 있어요.": "A Discord message can have at most 25 buttons.",
    "단추 id 가 비었거나 100자를 넘어요.": "The button ID is empty or longer than 100 characters.",

    # tools/tmux_tool.py
    "[사진: \"%s\"%s]": "[photo: \"%s\"%s]",
    "[음성: \"%s\"%s]": "[voice: \"%s\"%s]",
    "[파일: \"%s\"%s]": "[file: \"%s\"%s]",
    ", 이름: \"%s\"": ", name: \"%s\"",
    "컴퓨터의 AI 창에 모르는 화면이 떠 있어서 더 읽지 못하고 있어요. 무언가를 묻는 화면일 수 있어요.":
        "The AI window on the computer shows a screen the bridge does not know, so it cannot read on. It may be asking "
        "something.",
    "연결한 창의 자리에 다른 폴더의 AI 가 떠 있어서 붙지 않았어요. 연결할 때와 같은 폴더에서 AI 를 켜 주세요. "
    "지금 폴더에서 쓰려면 컴퓨터에서 unified-bridge run <조합> 을 한 번 쳐서 바꿀 수 있어요.":
        "Not connected, because an AI in another folder is in the place of the window you chose. Start the AI in the "
        "same folder as when you connected it. To use the folder it is in now, type unified-bridge run <combination> "
        "once on the computer and change it.",

    # tools/local_model.py
    "로컬 모델 서버가 꺼져 있어요. 이 컴퓨터에서 켜 주세요.": "The local model server is off. Start it on this computer.",
    "서버에 그 모델이 없어요.": "The server does not have that model.",
    "서버에 쓸 로컬 모델이 없어요.": "The server has no local model to use.",
    "로컬 모델 이름을 정하지 않았어요.": "No local model is chosen.",
    "로컬 모델이 시간 안에 답하지 않았어요.": "The local model did not answer in time.",
    "로컬 모델이 빈 답을 냈어요.": "The local model gave an empty answer.",
    "로컬 모델 서버와 연결이 끊겼어요.": "The connection to the local model server was lost.",
    "로컬 모델 서버가 다른 주소로 넘겨서 받지 않았어요.": "Not accepted, because the local model server sent the bridge to another address.",
    "로컬 모델 주소는 이 컴퓨터만 쓸 수 있어요.": "The local model must be on this computer.",
    "이 모델은 사진을 못 봐요. 같이 쓴 글도 전달하지 않았어요. 컴퓨터에서 ":
        "This model cannot see photos. The text you sent with it was not delivered either. On the computer, ",
    "ollama pull qwen2.5vl:3b 처럼 사진을 보는 모델을 받은 뒤, unified-bridge setup 에서 그 모델을 골라 주세요.":
        "download a model that sees photos, for example with ollama pull qwen2.5vl:3b, then pick it in "
        "unified-bridge setup.",
    "LM Studio 로 Vision 표시가 있는 모델을 받은 뒤, unified-bridge setup 에서 그 모델을 골라 주세요.":
        "download a model marked Vision in LM Studio, then pick it in unified-bridge setup.",
    "이 모델이 사진을 보는지 서버가 알려 주지 않아서 보내지 않았어요. Ollama 나 LM Studio 를 새 판으로 올려 주세요.":
        "Not sent, because the server does not say whether this model can see photos. Update Ollama or LM Studio.",
    "이 사진 형식은 못 읽어요. JPG 나 PNG 로 보내 주세요.": "This photo format cannot be read. Send a JPG or PNG.",
    "이 종류는 로컬 모델에 보낼 수 없어요.": "That kind of message cannot go to a local model.",
    "글이 길어서 이 모델이 한 번에 읽지 못해요. 나눠서 짧게 보내 주세요.":
        "The text is too long for this model to read at once. Send it in shorter parts.",
    "※ 이 모델이 한 번에 읽을 수 있는 길이를 넘어서, 앞에서 나눈 말은 잊었어요.":
        "Note: this went over what the model can read at once, so it forgot the earlier conversation.",
    "%s파일이 길어서 앞의 %s자만 읽었어요. 전체는 %s자예요.":
        "%sThe file is long, so only the first %s characters were read. The whole file has %s.",
    "%s파일은 앞의 파일들이 길어서 읽지 못했어요.": "%sThis file was not read, because the files before it were too long.",
    "같이 보낸 것도 전달하지 않았어요.": "Nothing you sent with it was delivered.",
    "들은 말: 「%s」": "Heard: \"%s\"",
    "로컬 모델은 질문을 하지 않아서 여기서 답할 수 없어요.": "A local model does not ask questions, so there is nothing to answer here.",
    "보낼 글이 없어요.": "There is no text to send.",
    "로컬 모델 서버의 응답을 읽지 못했어요.": "The answer from the local model server could not be read.",
    "로컬 모델 서버가 오류를 냈어요.": "The local model server returned an error.",
    "로컬 모델 서버와 보안 연결을 하지 못했어요.": "A secure connection to the local model server failed.",
    "로컬 모델에 문제가 생겼어요.": "Something went wrong with the local model.",
    "로컬 모델이 멈췄는지 확인하지 못했어요. 컴퓨터를 확인해 주세요.": "It is not clear whether the local model stopped. Check the computer.",
    "하던 일이 이제 멈췄어요.": "The work has stopped now.",
    "컴퓨터의 AI 창 입력칸에 보낸 글이 남아 있어요. 지워야 다음 글을 보낼 수 있어요.":
        "Your message is still in the input box of the AI window on the computer. Clear it before you send the next one.",
    "뒤에서 돌리던 명령은 컴퓨터에 남아 있을 수 있어요. 컴퓨터의 AI 창을 확인해 주세요.":
        "Commands running in the background may still be there. Check the AI window on the computer.",
    "컴퓨터에서 창을 위로 올려 둬서 멈추지 못했어요. 창을 맨 아래로 내린 뒤 다시 보내 주세요.":
        "It was not stopped, because the window is scrolled up on the computer. Scroll it to the bottom and send it again.",
    "{이} 일하는 중인지 확인하지 못해서 멈추지 않았어요. 컴퓨터 화면을 확인해 주세요.":
        "It was not stopped, because it is not clear whether {이} is working. Check the computer screen.",
    "이 사진에 무엇이 있는지 알려 주세요.": "Tell me what is in this photo.",
    "이 파일의 내용을 짧게 정리해 주세요.": "Summarize this file briefly.",
    "[사진을 보냈다]": "[sent a photo]",
    "[파일: %s]": "[file: %s]",
    "[파일]": "[file]",
    "%s\n%s\n[파일 끝]": "%s\n%s\n[end of file]",

    # tools/local_files.py
    "받은 파일을 열지 못했어요. 다시 보내 주세요.": "The file could not be opened. Send it again.",
    "20MB 가 넘는 파일은 로컬 모델에 보낼 수 없어요. 줄이거나 나눠서 보내 주세요.":
        "Files over 20MB cannot go to a local model. Make it smaller or split it.",
    "파일이 비어 있어요.": "The file is empty.",
    "PDF 는 읽지 못해요. 글을 복사해서 붙여 넣거나, 워드(docx)나 txt 로 저장해서 보내 주세요.":
        "PDF files cannot be read. Copy and paste the text, or save it as Word (docx) or txt and send that.",
    "글로 된 파일(txt·md·csv·json·코드)과 워드(docx)만 읽을 수 있어요. 엑셀은 csv 로, 한글 문서는 docx 나 txt 로 저장해서 보내 주세요.":
        "Only text files (txt, md, csv, json, code) and Word (docx) can be read. Save Excel as csv, and HWP "
        "documents as docx or txt.",
    "워드 파일을 읽지 못했어요. 암호를 풀거나 txt 로 저장해서 보내 주세요.":
        "The Word file could not be read. Remove its password, or save it as txt and send that.",

    # tools/transcribe.py
    "음성을 글로 바꾸는 도구가 컴퓨터에 없어요. 컴퓨터에서 이 줄을 쳐 주세요: %s":
        "The computer has no tool to turn voice into text. Type this on the computer: %s",
    "whisper-cli 는 있는데 받아쓰기 모델이 없어요. 컴퓨터에서 이 줄을 쳐 주세요(약 490MB): %s":
        "whisper-cli is installed, but its speech model is missing. Type this on the computer (about 490MB): %s",
    "소리 파일을 바꾸는 ffmpeg 가 컴퓨터에 없어요. 컴퓨터에서 이 줄을 쳐 주세요: sudo apt install ffmpeg":
        "The computer does not have ffmpeg, which converts sound files. Type this on the computer: sudo apt install "
        "ffmpeg",
    "음성 파일을 읽지 못했어요. 다시 녹음해서 보내 주세요.": "The voice message could not be read. Record it again.",
    "음성에서 말소리를 찾지 못했어요. 다시 녹음하거나 글로 보내 주세요.": "No speech was found. Record it again, or send text.",
    "음성을 글로 바꾸는 데 너무 오래 걸려서 멈췄어요. 더 짧게 나눠서 보내 주세요.":
        "Turning the voice message into text took too long, so it was stopped. Send shorter ones.",
    "음성을 글로 바꾸지 못했어요. 글로 보내 주세요.": "The voice message could not be turned into text. Send text.",

    # tools/card_tool.py
    "거절": "Deny",
    "허락": "Allow once",
    "고칠 파일": "File to change",
    "명령": "Command",
    "읽을 웹 주소": "Web address to read",
    "지울 파일": "File to delete",
    "무엇을 고치는지 읽지 못했어요. 컴퓨터에서 확인하고 허락해 주세요.":
        "What it changes could not be read. Check it and allow it on the computer.",
    "{이} 있던 창이 닫혔거나 꺼졌어요. 컴퓨터를 확인해 주세요.": "The window with {이} was closed, or it stopped. Check the computer.",
    "컴퓨터에서 창을 위로 올려 둬서 답을 넣지 못했어요. 창을 맨 아래로 내린 뒤 다시 답해 주세요.":
        "Your answer was not entered, because the window on the computer is scrolled up. Scroll it to the bottom, "
        "then answer again.",
    "지금 화면에 이 질문이 보이지 않아서 답을 넣지 않았어요. 컴퓨터 화면을 확인해 주세요.":
        "Your answer was not entered, because this question is not on the screen now. Check the computer screen.",
    "컴퓨터에서 질문 밖의 다른 곳을 고른 상태라 답을 넣지 않았어요. 컴퓨터에서 답해 주세요.":
        "Your answer was not entered, because something else is selected on the computer. Answer it there.",
    "컴퓨터에서 답을 적는 중이라 넣지 않았어요. 컴퓨터에서 답해 주세요.":
        "Your answer was not entered, because someone is typing an answer on the computer. Answer it there.",
    "답이 너무 길어요. 500자 안으로 줄여서 다시 보내 주세요.": "The answer is too long. Keep it under 500 characters and send it again.",
    "답이 들어갔는지 확인하지 못했어요. 다시 답하기 전에 컴퓨터 화면을 확인해 주세요.":
        "It is not clear whether your answer went in. Check the computer screen before you answer again.",
    "고른 것과 다른 답이 들어갔어요. 컴퓨터 화면을 확인해 주세요.":
        "A different answer from the one you picked went in. Check the computer screen.",
    "이 답은 메신저에서 넣을 수 없어요. 컴퓨터에서 답해 주세요.":
        "This answer cannot be entered from the messenger. Answer it on the computer.",
    "고른 항목이 없어요. 하나 이상 고른 뒤 다시 눌러 주세요.": "Nothing is picked. Pick at least one, then press it again.",
    "도구를 이번 한 번 써도 되는지 물어봐요.\n\n%s:\n%s": "The AI asks to use a tool this one time.\n\n%s:\n%s",
    "\n\n폴더:\n": "\n\nFolder:\n",
    "\n\n같이 넘긴 값:\n": "\n\nAlso passed:\n",
    "(없음)": "(none)",

    # tools/waiting.py
    "쓸 글": "Text to write",
    "넣을 글": "Text to add",
    "지울 글": "Text to remove",

    # tools/claude.py
    "클로드가 컴퓨터 화면에서 허가를 기다려요. 「멈춰」라고 보내면 거절하고 멈춰요.":
        "Claude is waiting for your permission on the computer screen. Send \"stop\" to deny it and stop.",
    "클로드 창이 닫혔거나 클로드가 꺼졌어요. 컴퓨터를 확인해 주세요.": "The Claude window was closed, or Claude stopped. Check the computer.",
    "클로드 창의 상태를 확인하지 못했어요. 컴퓨터를 확인해 주세요.": "The state of the Claude window is not clear. Check the computer.",
    "클로드가 답하다가 오류를 냈어요. 컴퓨터 화면을 확인해 주세요.": "Claude had an error while answering. Check the computer screen.",
    "컴퓨터에서 작업을 멈췄어요.": "The work was stopped on the computer.",
    "거절했어요. 클로드가 하던 일을 멈췄어요.": "Denied. Claude stopped what it was doing.",
    "컴퓨터의 클로드 입력칸에 보낸 글이 남아 있어요. 지워야 다음 글을 보낼 수 있어요.":
        "Your message is still in Claude's input box on the computer. Clear it before you send the next one.",
    "클로드가 뒤에서 돌리던 명령은 컴퓨터에서 아직 돌고 있어요. 끄려면 컴퓨터의 클로드 창에서 꺼 주세요.":
        "A command that Claude runs in the background is still running on the computer. To end it, use the Claude window "
        "there.",
    "컴퓨터에서 새 대화를 시작해서 답을 받지 못했어요.": "There is no answer, because a new chat was started on the computer.",
    "클로드가 답을 남기지 않고 멈췄어요. 컴퓨터 화면을 확인해 주세요.": "Claude stopped without an answer. Check the computer screen.",
    "클로드가 물어보고 있어요. 질문이 창보다 길어서 다 읽지 못했어요.":
        "Claude is asking something. The question is longer than the window, so it could not be read in full.",
    "「/」로 시작하는 명령은 메신저에서 쓸 수 없어요. 컴퓨터에서 직접 입력해 주세요.":
        "Commands that start with \"/\" do not work from the messenger. Type them on the computer.",
    "전달할 글자가 없어요. 글을 적어서 다시 보내 주세요.": "There is no text to deliver. Write something and send it again.",
    "파일을 저장한 곳의 이름 때문에 클로드에 전달하지 못했어요.":
        "The file could not be given to Claude, because of the name of the folder it is in.",
    "클로드의 대화 기록을 찾지 못해서 전달하지 않았어요. 컴퓨터를 확인해 주세요.":
        "Your message was not delivered, because Claude's chat record was not found. Check the computer.",
    "클로드가 이 폴더를 믿어도 되는지 물어보는 중이라 전달하지 않았어요. 한 번 고르면 계속 믿어요. 컴퓨터 화면에서 고른 뒤 다시 보내 주세요.":
        "Not delivered, because Claude is asking whether to trust this folder. Once you choose, it keeps trusting "
        "it. Choose on the computer screen, then send your message again.",
    "글이 클로드 입력칸에 제대로 들어갔는지 확인하지 못해서 보내지 않았어요. 컴퓨터의 클로드 입력칸에 글이 남아 있으면 지워 주세요. 그래야 다음 글이 들어가요.":
        "Not sent, because it is not clear whether your text went into the Claude input box correctly. If any text is "
        "left in the Claude input box on the computer, delete it. Your next message cannot go in until then.",
    "글이 클로드 입력칸에 제대로 들어갔는지 확인하지 못해서 보내지 않았어요. 입력칸은 비워 두었어요. 글을 짧게 나눠서 다시 보내 주세요.":
        "Not sent, because it is not clear whether your text went into the Claude input box correctly. The input box "
        "is empty now. Send your text again in shorter pieces.",
    "클로드가 글을 받았는지 확인하지 못했어요. 다시 보내기 전에 컴퓨터 화면을 확인해 주세요.":
        "It is not clear whether Claude got your message. Check the computer screen before you send it again.",
    "컴퓨터에서 클로드 창을 위로 올려 둬서 답을 넣지 못했어요. 창을 맨 아래로 내린 뒤 다시 답해 주세요.":
        "Your answer was not entered, because the Claude window on the computer is scrolled up. Scroll it to the "
        "bottom, then answer again.",
    "지금 클로드 화면에 이 질문이 보이지 않아서 답을 넣지 않았어요. 컴퓨터 화면을 확인해 주세요.":
        "Your answer was not entered, because this question is not on the Claude screen now. Check the computer "
        "screen.",
    "질문이 취소돼서 답이 전달되지 않았어요. 컴퓨터 화면을 확인해 주세요.":
        "Your answer was not delivered, because the question was cancelled. Check the computer screen.",
    "컴퓨터에서 답을 고르거나 적는 중이라 넣지 않았어요. 컴퓨터에서 답해 주세요.":
        "Your answer was not entered, because someone is answering on the computer. Answer it there.",
    "허락한 것과 다른 일이 기록됐어요. 바로 컴퓨터 화면을 확인해 주세요.":
        "What was recorded is not what you allowed. Check the computer screen right away.",
    "컴퓨터에서 클로드 창을 위로 올려 둬서 멈추지 못했어요. 창을 맨 아래로 내린 뒤 다시 보내 주세요.":
        "It could not be stopped, because the Claude window on the computer is scrolled up. Scroll it to the "
        "bottom, then send it again.",
    "클로드가 일하는 중인지 확인하지 못해서 멈추지 않았어요. 컴퓨터 화면을 확인해 주세요.":
        "Not stopped, because it is not clear whether Claude is working. Check the computer screen.",
    "멈췄는지 확인하지 못했어요. 컴퓨터 화면을 확인해 주세요.": "It is not clear whether it stopped. Check the computer screen.",

    # tools/claude_permit.py
    "도구를 이번 한 번 써도 되는지 물어봐요.": "The AI asks to use a tool this one time.",
    "클로드가 세운 계획대로 시작해도 되는지 물어봐요. 허락하면 파일을 고칠 때마다 다시 물어봐요.":
        "Claude asks to start with its plan. If you allow it, Claude still asks each time it changes a file.",
    "클로드가 일을 맡긴 하위 에이전트가 도구를 이번 한 번 써도 되는지 물어봐요.": "A subagent that Claude started asks to use a tool this one time.",
    "무엇을 허락하는지 다 보이지 않아요. 컴퓨터에서 확인하고 허락해 주세요.":
        "It is not fully clear what you would allow. Check it and allow it on the computer.",
    "어느 폴더에서 실행하는지 읽지 못했어요. 컴퓨터에서 확인하고 허락해 주세요.":
        "The folder it runs in could not be read. Check it and allow it on the computer.",
    "화면의 내용이 클로드의 기록과 달라요. 컴퓨터에서 확인하고 허락해 주세요.":
        "The screen does not match Claude's record. Check it and allow it on the computer.",
    "고칠 내용": "Changes",
    "내용": "Contents",
    "새로 쓸 파일": "New file",
    "덮어쓸 파일": "File to overwrite",
    "바뀔 내용": "Changes",
    "읽을 파일": "File to read",
    "MCP 도구": "MCP tool",
    "계획": "Plan",
    "넣는 값": "Values",
    "보이는 부분": "Visible part",
    "웹에서 찾을 말": "Web search",
    "폴더:\n": "Folder:\n",
    "클로드의 주의:\n": "Claude's warning:\n",

    # tools/codex.py
    "코덱스 창이 닫혔거나 코덱스가 꺼졌어요. 컴퓨터를 확인해 주세요.": "The Codex window was closed, or Codex stopped. Check the computer.",
    "코덱스 창의 상태를 확인하지 못했어요. 컴퓨터를 확인해 주세요.": "The state of the Codex window is not clear. Check the computer.",
    "코덱스가 답하다가 오류를 냈어요. 컴퓨터 화면을 확인해 주세요.": "Codex had an error while answering. Check the computer screen.",
    "코덱스의 사용 한도를 다 써서 답을 받지 못했어요. 한도가 풀린 뒤에 다시 보내 주세요.":
        "There is no answer, because your Codex usage limit is used up. Send it again after the limit resets.",
    "거절했어요. 코덱스가 하던 일을 멈췄어요.": "Denied. Codex stopped what it was doing.",
    "코덱스가 띄운 명령은 컴퓨터에서 아직 돌고 있어요. 끄려면 코덱스 창에 /stop 을 치세요.":
        "A command that Codex started is still running on the computer. To end it, type /stop in the Codex window.",
    "컴퓨터에서 다른 글을 넣어서 이 글의 답을 받지 못했어요. 컴퓨터 화면을 확인해 주세요.":
        "There is no answer to this message, because something else was typed on the computer. Check the computer "
        "screen.",
    "코덱스가 답을 남기지 않고 멈췄어요. 컴퓨터 화면을 확인해 주세요.": "Codex stopped without an answer. Check the computer screen.",
    "코덱스의 대화 기록을 찾지 못해서 답을 읽지 못했어요. 컴퓨터 화면을 확인해 주세요.":
        "The answer could not be read, because Codex's chat record was not found. Check the computer screen.",
    "코덱스가 물어보고 있어요. 질문을 읽지 못했어요.": "Codex is asking something. The question could not be read.",
    "명령이 길거나 안 보이는 글자가 있어서 다 보이지 않아요. 컴퓨터에서 확인하고 허락해 주세요.":
        "The command is too long, or has characters that do not show, so you cannot see all of it. Check it and allow it "
        "on the computer.",
    "고칠 내용이 다 보이지 않아요. 컴퓨터에서 확인하고 허락해 주세요.":
        "The changes cannot be shown in full. Check them and allow them on the computer.",
    "명령과 실행할 폴더를 기록에서 확인하지 못했어요. 컴퓨터에서 확인하고 허락해 주세요.":
        "The command and its folder were not found in the record. Check them and allow them on the computer.",
    "파일을 저장한 곳의 이름 때문에 코덱스에 전달하지 못했어요.":
        "The file could not be given to Codex, because of the name of the folder it is in.",
    "글이 코덱스 입력칸에 들어갔는지 확인하지 못해서 보내지 않았어요. 컴퓨터 화면을 확인해 주세요.":
        "Not sent, because it is not clear whether your text went into the Codex input box. Check the computer "
        "screen.",
    "코덱스가 글을 받았는지 확인하지 못했어요. 다시 보내기 전에 컴퓨터 화면을 확인해 주세요.":
        "It is not clear whether Codex got your message. Check the computer screen before you send it again.",
    "컴퓨터에서 코덱스 창을 위로 올려 둬서 멈추지 못했어요. 창을 맨 아래로 내린 뒤 다시 보내 주세요.":
        "It could not be stopped, because the Codex window on the computer is scrolled up. Scroll it to the bottom, "
        "then send it again.",
    "코덱스가 일하는 중인지 확인하지 못해서 멈추지 않았어요. 컴퓨터 화면을 확인해 주세요.":
        "Not stopped, because it is not clear whether Codex is working. Check the computer screen.",
    "고칠 내용:\n": "Changes:\n",
    "명령:\n": "Command:\n",
    "까닭:\n": "Reason:\n",

    # tools/grok.py
    "그록 창이 닫혔거나 그록이 꺼졌어요. 컴퓨터를 확인해 주세요.": "The Grok window was closed, or Grok stopped. Check the computer.",
    "그록 창의 상태를 확인하지 못했어요. 컴퓨터를 확인해 주세요.": "The state of the Grok window is not clear. Check the computer.",
    "그록이 답하다가 오류를 냈어요. 컴퓨터 화면을 확인해 주세요.": "Grok had an error while answering. Check the computer screen.",
    "컴퓨터에서 다른 글이나 새 대화를 넣어서 이 글의 답을 받지 못했어요. 컴퓨터 화면을 확인해 주세요.":
        "There is no answer to this message, because something else was typed or a new chat was started on the "
        "computer. Check the computer screen.",
    "거절했어요. 그록이 하던 일을 멈췄어요.": "Denied. Grok stopped what it was doing.",
    "그록이 답을 남기지 않고 멈췄어요. 컴퓨터 화면을 확인해 주세요.": "Grok stopped without an answer. Check the computer screen.",
    "그록이 컴퓨터 화면에서 허가를 기다려요.": "Grok is waiting for permission on the computer screen.",
    "그록이 물어보고 있어요. 질문을 읽지 못했어요.": "Grok is asking something. The question could not be read.",
    "파일을 저장한 곳의 이름 때문에 그록에 전달하지 못했어요.":
        "The file could not be given to Grok, because of the name of the folder it is in.",
    "그록의 대화 기록을 찾지 못해서 전달하지 않았어요. 컴퓨터를 확인해 주세요.":
        "Your message was not delivered, because Grok's chat record was not found. Check the computer.",
    "글이 그록 입력칸에 들어갔는지 확인하지 못해서 보내지 않았어요. 컴퓨터 화면을 확인해 주세요.":
        "Not sent, because it is not clear whether your text went into the Grok input box. Check the computer "
        "screen.",
    "컴퓨터에 복사해 둔 사진이 글에 같이 붙어서 보내지 않았어요. 컴퓨터에서 다른 글자를 복사한 뒤 다시 보내 주세요.":
        "Not sent, because a photo copied on the computer was pasted along with your message. Copy some text on the "
        "computer, then send it again.",
    "그록이 글을 받았는지 확인하지 못했어요. 다시 보내기 전에 컴퓨터 화면을 확인해 주세요.":
        "It is not clear whether Grok got your message. Check the computer screen before you send it again.",
    "그록이": "Grok",

    # tools/cursor.py
    "커서 창이 닫혔거나 커서가 꺼졌어요. 컴퓨터를 확인해 주세요.": "The Cursor window was closed, or Cursor stopped. Check the computer.",
    "커서 창의 상태를 확인하지 못했어요. 컴퓨터를 확인해 주세요.": "The state of the Cursor window is not clear. Check the computer.",
    "커서가 답하다가 오류를 냈어요. 컴퓨터 화면을 확인해 주세요.": "Cursor had an error while answering. Check the computer screen.",
    "커서가 답을 남기지 않고 멈췄어요. 컴퓨터 화면을 확인해 주세요.": "Cursor stopped without an answer. Check the computer screen.",
    "커서의 대화 기록을 찾지 못해서 답을 읽지 못했어요. 컴퓨터 화면을 확인해 주세요.":
        "The answer could not be read, because Cursor's chat record was not found. Check the computer screen.",
    "커서가 컴퓨터 화면에서 허가를 기다려요.": "Cursor is waiting for permission on the computer screen.",
    "커서가 물어보고 있어요. 질문을 읽지 못했어요.": "Cursor is asking something. The question could not be read.",
    "파일을 저장한 곳의 이름 때문에 커서에 전달하지 못했어요.":
        "The file could not be given to Cursor, because of the name of the folder it is in.",
    "이 창은 이름만 커서이고 실제로는 그록 빌드가 돌고 있어서 글을 넣지 않았어요. 다시 보내 주세요.":
        "Your text was not entered, because this window is named Cursor but runs Grok Build. Send it again.",
    "이 창에서 도는 프로그램이 그록 빌드나 커서인지 확인하지 못해서 붙지 않았어요. 컴퓨터를 확인해 주세요.":
        "Not connected, because it is not clear that this window runs Grok Build or Cursor. Check the computer.",
    "커서의 대화 기록을 찾지 못해서 전달하지 않았어요. 컴퓨터를 확인해 주세요.":
        "Your message was not delivered, because Cursor's chat record was not found. Check the computer.",
    "글이 커서 입력칸에 들어갔는지 확인하지 못해서 보내지 않았어요. 컴퓨터 화면을 확인해 주세요.":
        "Not sent, because it is not clear whether your text went into the Cursor input box. Check the computer "
        "screen.",
    "커서가 글을 받았는지 확인하지 못했어요. 다시 보내기 전에 컴퓨터 화면을 확인해 주세요.":
        "It is not clear whether Cursor got your message. Check the computer screen before you send it again.",
    "커서가": "Cursor",

    # setup/service.py
    "등록 파일에 적을 수 없는 글자(줄바꿈 등)가 있어서 등록하지 않았어요. 바꾼 것은 없어요.\n"
    "환경 변수 PATH, TMUX_TMPDIR, LANG, LC_ALL 과 홈 폴더, 프로그램을 넣은 폴더의 이름을 봐 주세요.":
        "Not set up, because something has a character that cannot go into the autostart file, such as a line "
        "break. Nothing was changed.\n"
        "Check the environment variables PATH, TMUX_TMPDIR, LANG and LC_ALL, and the names of your home folder and "
        "the program folder.",

    # setup/local_server.py
    "LM Studio 의 LM Link 를 켜 두면, 이어 둔 다른 기기에서 모델이 돌 수 있어요. 그때는 보낸 글과 사진이 그 기기로 가요.\n"
    "브릿지는 어느 기기에서 도는지 알 수 없어요. 이 컴퓨터에서만 돌리려면 LM Studio 설정에서 LM Link 를 꺼 주세요.":
        "If LM Link is on in LM Studio, the model may run on another device you linked. Your messages and photos "
        "then go to that device.\n"
        "The bridge cannot tell which device it runs on. To use only this computer, turn off LM Link in LM Studio's "
        "settings.",
    "멈췄어요. 저장한 것은 없어요. 이 컴퓨터에서 도는 모델을 받은 뒤 다시 해 주세요.":
        "Stopped. Nothing was saved. Download a model that runs on this computer, then try again.",
    "그래도 이 모델을 쓸까요?": "Use this model anyway?",

    # setup/install.py
    "  (이 컴퓨터 밖에서 돌아요)": "  (does not run on this computer)",

    # tools/local_files.py
    "워드 파일이 너무 길어요. 나눠서 보내거나, 필요한 곳만 복사해서 보내 주세요.":
        "The Word file is too long. Split it, or copy and send only the part you need.",

    # tools/local_model.py
    "이 모델은 이 컴퓨터 밖(Ollama 의 서버)에서 돌아요. 보낸 글과 사진이 그리로 가요.":
        "This model does not run on this computer. It runs on Ollama's servers, and your messages and photos go "
        "there.",
    "이 모델은 이제 이 컴퓨터 밖(Ollama 의 서버)에서 돌아요. 허락한 적이 없어서 아무것도 보내지 않아요. 그래도 쓰려면 컴퓨터에서 unified-bridge setup 을 다시 해서 골라 "
    "주세요.":
        "This model now runs on Ollama's servers, not on this computer. You have not allowed that, so nothing is "
        "sent. To use it anyway, run unified-bridge setup again on the computer and pick it.",
    "※ 답이 너무 길어서 여기까지만 받았어요.": "Note: the answer was too long, so it was cut off here.",

    # tools/transcribe.py
    "1시간이 넘는 음성은 글로 바꾸지 못해요. 나눠서 보내 주세요.": "Voice messages over 1 hour cannot be turned into text. Send them in parts.",

    # tools/gemini.py
    "컴퓨터에 제미나이(Antigravity CLI)가 없어요. 설치한 뒤 다시 보내 주세요.":
        "Gemini (Antigravity CLI) is not on your computer. Install it, then send this again.",
    "제미나이가 일할 폴더가 없어요. unified-bridge setup 으로 다시 골라 주세요.":
        "The folder Gemini works in is gone. Run unified-bridge setup and pick one again.",
    "홈 폴더나 그 위의 폴더에서는 쓸 수 없어요. 제미나이는 일하는 폴더 안의 파일을 묻지 않고 읽어요. 그 안의 폴더 하나를 골라 주세요.":
        "Your home folder, or a folder above it, cannot be used. Gemini reads files in its work folder without asking. "
        "Pick one folder inside it.",
    "제미나이에 로그인돼 있지 않아요. 컴퓨터에서 agy login 으로 로그인한 뒤 다시 보내 주세요.":
        "Gemini is not signed in. Run agy login on your computer, then try again.",
    "제미나이의 사용량 한도에 걸린 것 같아요. /usage 를 보내면 남은 양이 나와요. 슬랙에서는 앞을 한 칸 띄워요.":
        "It looks like you hit Gemini's usage limit. Send /usage to see how much is left. In Slack, put a space before it.",
    "제미나이가 켜지지 않았어요. 컴퓨터에서 agy 가 켜지는지 봐 주세요.":
        "Gemini did not start. Check on your computer that agy starts.",
    "제미나이가 답을 마치지 못하고 꺼졌어요. 다시 보내 주세요.":
        "Gemini closed before it finished answering. Please send it again.",
    "제미나이가 오류를 냈어요. 잠시 뒤에 다시 보내 주세요.": "Gemini reported an error. Please try again in a moment.",
    "새 대화를 시작할게요. 다음 글부터 앞의 말을 모르는 새 대화예요.":
        "Starting a new chat. From your next message on, Gemini will not know what was said before.",
    "뒤에서 도는 명령이 있어서 새 대화를 시작하지 않았어요. 「멈춰」라고 보낸 뒤 다시 보내 주세요.":
        "A command is still running in the background, so a new chat was not started. Send \"stop\" first, then "
        "try again.",
    "※ 앞의 대화를 열지 못해서 새 대화로 시작했어요.": "Note: the earlier chat could not be opened, so this is a new one.",
    "거절해서 하지 않았어요.": "You rejected it, so it was not done.",
    "※ 메신저에 옮길 수 없는 질문이 있어서 답하지 않고 넘겼어요.":
        "Note: Gemini asked something that cannot be shown here, so it was skipped without an answer.",
    "※ 답이 길거나 일이 많아서 제미나이가 중간에 끝냈어요. 이어서 하라고 보내면 이어서 해요.":
        "Note: Gemini stopped partway because the answer or the work was too long. Tell it to continue if you want more.",
    "제미나이가 이 말에는 답하지 않겠다고 했어요.": "Gemini declined to answer this.",
    "※ 뒤에서 도는 명령이 있어요. 끝나면 소식을 보낼게요. 그사이 글을 보내면 이어서 하고, 「멈춰」라고 보내면 그 명령도 꺼요.":
        "Note: a command is still running in the background. You will hear when it ends. You can keep sending messages "
        "meanwhile. Send \"stop\" to end the command too.",
    "제미나이를 강제로 껐어요. 뒤에서 돌리던 명령은 컴퓨터에 남아 있을 수 있어요.":
        "Gemini was forced to close. Commands it ran in the background may still be running on your computer.",
    "제미나이가 멈췄는지 확인하지 못했어요. 컴퓨터를 확인해 주세요.":
        "Could not confirm that Gemini stopped. Please check your computer.",
    "이 종류는 제미나이에 보낼 수 없어요.": "This kind of message cannot be sent to Gemini.",
    "제미나이에는 하나에 20MB, 모두 30MB 까지 붙일 수 있어요. 줄이거나 나눠서 보내 주세요.":
        "Gemini takes up to 20 MB per attachment and 30 MB in total. Make it smaller or send it in parts.",
    "이 음성 형식은 못 읽어요. 메신저에서 바로 녹음하거나 MP3 로 보내 주세요.":
        "This audio format cannot be read. Record it in the messenger, or send an MP3.",
    "음성으로 보낸 말이에요. 듣고 답해 주세요.": "This is a voice message. Listen to it and answer.",

    # tools/gemini_ask.py
    "무엇을 허락하는지 다 보이지 않아서 여기서는 거절만 할 수 있어요. 꼭 필요하면 컴퓨터의 그 폴더에서 agy -c 를 켜서 시켜 주세요.":
        "What it asks for cannot be shown in full, so you can only deny it here. If you need it, start agy -c in that "
        "folder on your computer and ask there.",
    "꼭 있어야 할 값(명령, 파일 이름, 내용)이 오지 않았어요.": "A value it needs (the command, file name or content) did not come.",
    "보여 주지 않은 값이 있어요: %s.": "Some values are not shown: %s.",
    "무엇을 하려는지 읽지 못했어요.": "Could not read what it wants to do.",
    "숫자로 답해 주세요.": "Please answer with a number.",
    "예": "Yes",
    "아니요": "No",
    "폴더": "Folder",
    "쓸 파일": "File to write",
    "덮어쓰기": "Overwrite",
    "바꿀 글": "Text to replace",
    "새 글": "New text",
    "도구:\n": "Tool:\n",

    # setup/gemini_folder.py
    "제미나이 (Google Antigravity CLI)": "Gemini (Google Antigravity CLI)",
    "제미나이": "Gemini",
    "제미나이가": "Gemini",
    "제미나이를": "Gemini",
    "제미나이는 글이 올 때마다 저절로 켜져요.": "Gemini starts by itself each time you send a message.",
    "제미나이(Antigravity CLI)를 찾지 못했어요. 이렇게 한 뒤 setup 을 다시 해 주세요.\n\n"
    "  1. curl -fsSL https://antigravity.google/cli/install.sh | bash\n"
    "  2. agy login 을 치고 브라우저에서 구글 계정으로 로그인":
        "Gemini (Antigravity CLI) was not found. Do this, then run setup again.\n\n"
        "  1. curl -fsSL https://antigravity.google/cli/install.sh | bash\n"
        "  2. Type agy login and sign in with your Google account in the browser",
    "무료 계정은 처음에 대화를 구글의 제품과 AI 개선에 쓰게 되어 있고, 구글의 직원이 볼 수 있어요.\n"
    "끄려면 터미널에서 agy 를 켜고 /config 를 친 뒤 Enable Telemetry 를 off 로 바꿔요.":
        "On a free account, your chats are used to improve Google's products and AI by default, and Google staff may "
        "see them.\n"
        "To turn this off, start agy in a terminal, type /config, and set Enable Telemetry to off.",
    "제미나이는 고른 폴더 안의 파일을 묻지 않고 읽어요. 믿는 폴더만 골라 주세요.":
        "Gemini reads files in the folder you pick without asking. Pick only a folder you trust.",
    "로그인돼 있어요. 일할 폴더: %s": "Signed in. Work folder: %s",
    "일할 폴더 (그냥 엔터면 %s): ": "Work folder (press Enter for %s): ",
    "그 폴더는 없어요. 다시 적어 주세요.": "That folder does not exist. Please type it again.",
}
