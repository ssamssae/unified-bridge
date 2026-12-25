# Unified Bridge

[한국어](https://github.com/ssamssae/unified-bridge/blob/main/README.md)

Talk to the AI tool on your own computer from a messenger on your phone. You connect one AI tool to one messenger, and the bridge only accepts the 1:1 chat of the one person you register.

**Setup, the commands and the messages in your messenger speak English.** Only the guide about moving from our older bridges is still in Korean.

## What works

**All fifteen combinations have been used end to end with a real account and a real AI** (2026-12-23 and 24). They may fail on a system other than the one in the "Used on" column. We used Codex 0.180.0 (free ChatGPT account), Grok Build 2.0.25, exaone3.5:7.8b on Ollama, and for Gemini the Antigravity CLI 1.6.3 (free Google account). We used the old Cursor CLI 2026.12.04 with all three messengers on Ubuntu 24.04 (WSL). LM Studio was tested only against a fake server.

Every combination is built to send text and receive the answer. The rest depends on the combination.

| Combination | Send photos, files, voice | Answer the AI's questions from the messenger | "Typing" indicator | Used on |
| --- | --- | --- | --- | --- |
| `claude-telegram` | ✅ | ✅ | ✅ | macOS |
| `claude-slack` | ✅ | ✅ | ✅ | macOS |
| `claude-discord` | ✅ | ✅ | ✅ | macOS |
| `codex-telegram` | ✅ photos, files | ✅ | ✅ | macOS |
| `codex-slack` | ✅ photos, files | ✅ | ✅ | macOS |
| `codex-discord` | ✅ photos, files | ✅ | ✅ | macOS |
| `grok-telegram` | ✅ | ✅ | ✅ | macOS |
| `grok-slack` | ✅ | ✅ | ✅ | macOS |
| `grok-discord` | ✅ | ✅ | ✅ | macOS |
| `local-telegram` | ✅ | no questions | ✅ | macOS |
| `local-slack` | ✅ | no questions | ✅ | macOS |
| `local-discord` | ✅ | no questions | ✅ | macOS |
| `gemini-telegram` | ✅ | ✅ | ✅ | macOS |
| `gemini-slack` | ✅ | ✅ | ✅ | macOS |
| `gemini-discord` | ✅ | ✅ | ✅ | macOS |

`claude` is Claude Code, `codex` is the Codex CLI, `grok` is Grok Build, `local` is Ollama or LM Studio on this computer, and `gemini` is Google's Antigravity CLI (`agy`).

You answer questions from Claude, Codex and Grok Build with buttons or text in the messenger. When they ask to use a tool, you see the exact command, file name or web address and pick **Allow once** or **Deny**. "Always allow" can only be picked on the computer. All three stop their work when you deny. For the old Grok CLI 1.0, Grok Build commands over 1,500 characters, MCP tools in Grok Build and permission windows we do not know, you only get a notice.

**The AI does not always ask.** All three may start in a mode that reviews commands by itself. The AI then runs what it considers safe without asking, and no card comes to the messenger. The bridge only passes on what the AI asks. [If it goes ahead without asking](https://github.com/ssamssae/unified-bridge/blob/main/docs/permit.en.md#if-it-goes-ahead-without-asking) shows how to make it ask you.

When Claude asks, you can allow commands, editing, writing and reading files, reading and searching the web, MCP tools and plans (2.1.357). You also see the change itself and the folder a command runs in. If it is too long to show in full, you can only deny it. The details are in [docs/permit.en.md](https://github.com/ssamssae/unified-bridge/blob/main/docs/permit.en.md).

When Grok Build asks to change a file, you see the new text. If it is over 1,500 characters or has characters that do not show, you see only the start and can only deny it. If the bridge cannot read the change, you can only deny it too.

When Codex asks to change files, you see the change itself. If the command or the change is too long to show in full, or we cannot confirm the command and its folder in Codex's own record, you can only deny it. On Ubuntu, Codex was tested only with a fake model.

In Slack the indicator is a line under your message saying that the app is working. Photos, files and voice in Slack and Discord have been used with `claude` and `local`, and photos and text files also with `codex` and `grok`. In Telegram we sent a photo and a text file from the Windows desktop app through all five combinations and got correct answers (2026-12-24).

`claude-telegram`, `local-telegram` and the three Grok combinations also understood voice. We attached a recorded audio file; we have not tried a message recorded with the microphone button. Claude and Grok use a speech-to-text tool (whisper-cli) if this computer has one. In a mode that asks you, they ask for permission each time. `codex` receives a voice file but could not tell what was said.

When Gemini asks for permission, you see the exact values the tool will get. If you deny, it leaves that step out and goes on. It sees photos and hears voice messages itself, so you need no speech-to-text tool. In all three combinations we sent a photo, an audio file with speech, a text file and a PDF and got correct answers. A free account works. On a free account your chats are used for Google's improvements by default, so turn that off first. The [Gemini guide](https://github.com/ssamssae/unified-bridge/blob/main/docs/gemini.en.md) says how to do that, what `agy` does without asking, and what we have not tried yet (Linux, messages recorded with the microphone button, running out of the allowance, automatic start).

A local model sees photos only if it is a vision model. Voice messages are turned into text by a speech-to-text tool on this computer. Text files and Word (docx) files are read as text. For `local-telegram` we sent a photo, a file and voice from the Telegram app and got answers (qwen2.5vl:3b on Ollama, whisper-cli). What to install is in the [local model guide](https://github.com/ssamssae/unified-bridge/blob/main/docs/local.en.md).

`claude`, `codex`, `grok` and `gemini` can also send you the files they make. The bridge asks "Send this file?" first, with the buttons **Send** and **Do not send**. The details are in [docs/files.en.md](https://github.com/ssamssae/unified-bridge/blob/main/docs/files.en.md).

To stop what the AI is doing, send only `stop` (or `멈춰`, `그만`, `중지`). Mixed with other words it is an ordinary message. In Telegram `/stop` works too. The bridge shows the end of what was written so far. If the AI was waiting for an answer or a permission, that is declined. Files already changed stay changed. Commands that Claude, Codex or Grok Build runs in the background may keep running; the bridge then tells you. Commands that Gemini runs end with it. If other messages were waiting, it asks whether to continue or clear them. Until you press **Continue** they do not go in; only a new message does.

If something does not work, or you would like something, send the bot only `feedback` (or `피드백`, `/feedback`). You get the address of a form to write in. It does not go to the AI, and the work and any open question go on as they were. Mixed with other words it is an ordinary message. Slack does not give the bot messages that start with `/`, so put a space before `/feedback`.

[Cursor was renamed to Grok Build](https://grok.com/news/cursor-is-now-grok-build) on November 30, 2026. The bridge also connects to a window with the old Cursor CLI. It looks at the program in the window, so pick Grok Build in the setup even if you start it with `cursor-agent` or `agent`. If you installed a combination that starts with `cursor-` before, it keeps working as it is.

## Install in 5 minutes

### 1. Get ready

- macOS, Linux, or WSL on Windows. Python 3.9 or later.
- An internet connection while installing. `pip` downloads the bridge. It needs no other Python package.
- `tmux`. You can skip it if you only use a local model or Gemini.
- On Ubuntu and Debian, `sudo apt install python3-venv tmux` gives you both. With Homebrew on macOS, use `brew install tmux`.
- The AI tool you want to use, installed on this computer. Start it once and finish logging in. The bridge does not log in for you.
- Install Grok Build with `curl -fsSL https://x.ai/cli/unified/install.sh | bash`. The first time you type `grok`, a browser opens and you sign in there ([official guide](https://docs.grok.com/build/overview)).
- For Gemini, install it and sign in with the two lines in the [Gemini guide](https://github.com/ssamssae/unified-bridge/blob/main/docs/gemini.en.md).
- One bot in your messenger. See [Make a bot](https://github.com/ssamssae/unified-bridge/blob/main/README.en.md#make-a-bot). Telegram is the shortest.

### 2. Start the AI

With `cd`, go to the folder the AI should work in. Then start Claude Code like this. For Codex type `codex`, for Grok Build type `grok`.

    tmux new-session -s claude
    claude

The first time, it asks whether you trust the folder. If you do, pick yes with the arrow keys. Pressing Enter right away can mean no and close the AI. Wait until you see the input box. Leave it running: press Ctrl+B, then D. For a local model, start the Ollama or LM Studio server and download one model. Do not start Gemini yourself. The bridge starts it when a message comes.

### 3. Install the bridge

Run these in a terminal, in order. The bridge comes from [PyPI](https://pypi.org/project/unified-bridge/).

    python3 -m venv ~/.local/share/unified-bridge
    ~/.local/share/unified-bridge/bin/pip install --no-cache-dir --upgrade unified-bridge
    export PATH="$PATH:$HOME/.local/share/unified-bridge/bin"

The third line only affects the terminal you have open. Run it again in a new terminal.

**To update later**, run the second line again, then stop the bridge and start it again. Your bots and settings stay.

**To install from the code**, download [this repository](https://github.com/ssamssae/unified-bridge), `cd` into the folder with `pyproject.toml`, and type `.` instead of `unified-bridge` in the second line.

### 4. Connect

    unified-bridge setup

The screen is in English unless your computer's language is Korean. To switch, type `en` or `ko` at the first question. The bridge's messages in the messenger use the same language. It asks these things in order.

| Screen | What to do |
| --- | --- |
| `1/3` | Pick the AI by number: `1` Claude Code, `2` Codex, `3` Grok Build, `4` local model, `5` Gemini (Google Antigravity CLI) |
| `2/3` | Pick the messenger by number: `1` Telegram, `2` Slack, `3` Discord |
| `3/3` | Paste the bot token and press Enter. Nothing is shown while you paste. Slack asks for the bot token (`xoxb-`) first, then the app token (`xapp-`) |
| A code like `ABCD-2345` | Send it to your bot in a 1:1 chat from your phone. It works once, for 10 minutes. Whoever sends it becomes the registered person |

If you see more numbered choices, several AI windows or models are open: pick one. `[y/N]` is a yes or no question, and plain Enter means no.

### 5. Run

    unified-bridge run claude-telegram

Send your bot a message and the AI's answer comes back. The bridge stops when you close the terminal. To keep it running, start it inside `tmux new-session -s bridge`.

If something fails, run `unified-bridge doctor` and look at the lines marked ❌. The full list of problems is in [docs/troubleshooting.en.md](https://github.com/ssamssae/unified-bridge/blob/main/docs/troubleshooting.en.md). If that does not help, write to us in the [feedback form](https://kangdaejong.com/bridge/feedback/). You do not sign in.

## Make a bot

### Telegram

1. Open a chat with `@BotFather` and send `/newbot`.
2. Choose a name, then a username of 5 to 32 characters that ends in `bot`.
3. Copy the token it gives you.
4. During setup, open your bot, press **Start**, and send the code.

### Slack

1. Open <https://api.slack.com/apps>, press **Create New App**, choose **Pick features** and **Continue**.
2. Type a name, pick your workspace, and **Continue**.
3. **What it can do in Slack?**: search for `chat:write`, `im:history`, `files:read` and `files:write` and add all four under **Bot scopes**. `files:read` is for photos, files and voice you send. `files:write` is for files the AI sends you. **Continue**.
4. **What it can respond to in Slack?**: search for `message.im` and add it under **Bot events**. **Continue**.
5. **Create and Install**, then allow it in the window that opens. Your workspace may need an admin's approval.
6. **Go to App Settings** → **OAuth & Permissions**: copy the **Bot User OAuth Token** (`xoxb-`).
7. **Basic Information** → **App-Level Tokens**: open the token named **Default … App Token** and copy it (`xapp-`).

When we did this on 2026-12-23, Socket Mode, Events, Interactivity and the Messages Tab were already on. If the bridge does not answer, check those pages in the left menu. The app's 1:1 chat is under **Apps** in Slack's left sidebar.

### Discord

1. Create an app at <https://discord.com/developers/applications>.
2. **Bot** → **Reset Token**: copy the token now. You cannot see it again.
3. Keep other people from installing your bot. The order matters. First **Installation** → **Install Link**: choose **None** and save. Then **Bot**: turn off **Public Bot** and save.
4. **OAuth2** → **OAuth2 URL Generator**: pick only the `bot` scope and no permissions. Open the link at the bottom and add the bot to your own server. You and the bot must share a server to open a 1:1 chat.
5. **General Information**: leave **Interactions Endpoint URL** empty.

We followed the Slack and Discord steps on the real screens on 2026-12-23. The Telegram names come from the official documents, read on 2026-12-22. The links, and the names we could not confirm, are at the end of [docs/telegram.en.md](https://github.com/ssamssae/unified-bridge/blob/main/docs/telegram.en.md), [docs/slack.en.md](https://github.com/ssamssae/unified-bridge/blob/main/docs/slack.en.md) and [docs/discord.en.md](https://github.com/ssamssae/unified-bridge/blob/main/docs/discord.en.md). Those pages also say what to do if someone saw your token, and how to delete the bot.

## Everyday commands

Replace `claude-telegram` with the combination you installed.

| Command | What it does |
| --- | --- |
| `unified-bridge run claude-telegram` | Starts the bridge. Ctrl+C stops it |
| `unified-bridge doctor` | Checks file permissions, tokens, the AI, and whether the bridge is running. ✅ is good, ❌ is not |
| `unified-bridge list` | Shows the combinations you installed |
| `unified-bridge feedback` | Shows the address of the form for telling us what does not work. It also works when the bot does not answer or nothing is installed yet |
| `unified-bridge setup` | Installs another combination, or reinstalls one. Each combination needs its own bot |
| `unified-bridge import --dry-run` | Shows whether settings from our older bridges can be copied. Changes nothing. [Guide, in Korean](https://github.com/ssamssae/unified-bridge/blob/main/docs/import.md) |
| `unified-bridge service install claude-telegram` | Starts the bridge whenever you log in to the computer. If the AI window is missing, the bridge waits for it. [Details](https://github.com/ssamssae/unified-bridge/blob/main/docs/service.en.md) |
| `unified-bridge service status` | Shows whether the bridge started this way is working, and why if it is not |
| `unified-bridge service uninstall claude-telegram` | Stops it and removes the registration. Your settings stay |
| `unified-bridge remove claude-telegram` | Asks, then deletes the files that combination created and its autostart registration |

On Telegram and Slack, bold text (`**text**`), inline code, code blocks and links (`[text](https://…)`) in the AI's answer are sent as the messenger's own formatting. Only `http` and `https` links are changed, and a link whose visible text looks like a different address is left as typed. Tables, other formatting, permission cards and the bridge's own notices stay exactly as typed. Discord formats answers by itself, so nothing changes there. We saw formatted answers on the real screens of `claude-telegram` and `claude-slack` on 2026-12-25. We have not checked them with the other AI tools. To turn this off, write `"format_answers": false` in `~/.config/unified-bridge/settings.json` and start the bridge again. Answers then go out exactly as the AI typed them.

## Uninstall

1. Stop the running bridge with Ctrl+C.
2. For each combination in `unified-bridge list`, run `unified-bridge remove <combination>` and answer `y`. This deletes its settings, tokens and received files.
3. Delete the program folder: `rm -r ~/.local/share/unified-bridge`
4. If you ever ran the bridge, an empty lock file is left. Delete its folder too: `rm -r ~/.local/state/unified-bridge`
5. The bot still exists in your messenger. In Telegram, send `/deletebot` to `@BotFather`. In Slack and Discord, delete the app on the page where you created it.

If you did step 3 before step 2, the tokens are still in `~/.config/unified-bridge`. Install again and start from step 2.

## Safety

**Who can talk to it.** Only the one person who sent the code during setup, and only in their 1:1 chat. Messages from other people and from groups are dropped. Someone who sends 5 wrong codes cannot register any more, even with the right one.

**What that person can do.** The same as sitting at your computer and telling the AI what to do. Anyone who gets into your messenger account can use the AI on your computer. Turn on two-step verification in your messenger.

**Where the token is.** In `~/.config/unified-bridge/<combination>/token.json`. Only your user can read the file (`0600`), but it is not encrypted. When you overwrite a combination, the old token moves to `~/.config/unified-bridge/backups/`. `remove` deletes both.

**Can the AI send my files on its own.** A file goes out only if the AI marks it for sending and you press **Send**. Files outside the AI's work folder and the bridge's outbox folder, hidden files, and files that look like keys are refused before you are asked. When your message seems to ask for a file, the bridge adds one line to it, so that the AI knows how to send files. [docs/files.en.md](https://github.com/ssamssae/unified-bridge/blob/main/docs/files.en.md) shows that exact line and has more.

**Can a secret leak through a link the AI writes.** Text hidden in a web page or a document can trick the AI into writing a link with a secret in it. Messengers open links by themselves to make a preview. So the bridge turns previews off and sends links in a way that the messenger's servers do not open. **If you press a link, it does open.** Before you press one you do not know, check whether there is long text after the `?`. An AI that can read the web can also send things out without the messenger, so check the address when you allow it to read a page.

**Where your messages go.** Your messages and the AI's answers pass through the servers of the messenger you chose, even with a local model. With a cloud model in Ollama or LM Link in LM Studio, they also go to [a model outside this computer](https://github.com/ssamssae/unified-bridge/blob/main/docs/local.en.md#models-that-run-somewhere-else). Do not send anything that must not be stored there.

**Does anything go to the makers on its own.** No. The address of the feedback form only holds the version of the bridge and the kind of AI, messenger and computer. Your messages, files, tokens, and the names of folders and accounts are not in it. When you open the address, those four go to our website. What you write goes only when you send it. The same address is added to messages about errors that are hard to solve yourself, once a day for each error.

**Which files stay on the computer.** The numbers of received messages, the files you sent, and the dates when the feedback address was added to an error are in `~/.local/state/unified-bridge/`. Removing a combination deletes its own. The bridge does not store your conversation, but the AI tool keeps its own record of it.

**You follow the messenger's rules for your own bot.** Slack and Discord have developer terms. Discord forbids training AI models on message content. If your AI has a setting that uses your chats for training, turn it off. [docs/discord.en.md](https://github.com/ssamssae/unified-bridge/blob/main/docs/discord.en.md) has more.

## What does not work

- **Messages you send on Slack or Discord while the bridge is off never arrive.** Send them again. Telegram keeps messages for up to 24 hours and delivers them later.
- Codex with a changed `CODEX_HOME`. Codex older than 0.178.0 was not tested, and the bridge may not be able to type into it.
- Receiving files made by a local model.
- Answering a permission request from a background agent after Claude has finished its answer. It does not reach the messenger. Answer it on the computer.
- Group chats, server channels, or more than one person.
- Starting before you log in. Autostart begins after you log in to the computer. On WSL you have to open a Linux window once.
- Windows without WSL.
- Letting a local model find, read or change files on the computer. It only sees what you send. While the bridge is running it remembers up to 8,000 characters of the conversation, and only the last photo or file.
- Sending PDF, Excel or HWP files to a local model.
- A local model server on another computer. Only this computer's address is accepted.
- Keeping messages that were waiting in line when the bridge stopped. They are lost.
- Grok Build with a changed `GROK_HOME`, Grok Build with several chats open in one window (`/new` does this too; quit and restart Grok to begin a new chat), and tmux sessions whose name starts with `$`.
- Finding an AI window that moved. While the bridge is running, it follows the window it is connected to. If the AI in that place was started in another folder than at setup, the bridge does not connect and tells you. To use that folder, type `unified-bridge run <combination>` in a terminal and answer `y`. You keep your token and pairing. After you changed the order of your tmux windows, run `unified-bridge setup` again.
- Sending a message or stopping at the very moment someone types in the AI window on the computer. What was being typed may be sent along with your message, or erased.
- Stopping messages that were queued on the computer as well. `stop` ends only what the AI is doing now. Claude goes on with the queued message.

## License

[MIT](https://github.com/ssamssae/unified-bridge/blob/main/LICENSE)
