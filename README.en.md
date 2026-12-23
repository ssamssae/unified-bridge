# Unified Bridge

[한국어](README.md)

Talk to the AI tool on your own computer from a messenger on your phone. You connect one AI tool to one messenger, and the bridge only accepts the 1:1 chat of the one person you register.

**The setup screens, the bridge's own messages and the guides in `docs/` are in Korean for now.** This page explains every step you need in English.

## What works

**All fifteen combinations have been used end to end with a real account and a real AI** (2026-12-23). They may fail on a system other than the one in the "Used on" column. Ubuntu is 24.04 on WSL. We used Codex 0.180.0 (free ChatGPT account), Grok 2.0.25, Cursor 2026.12.04, and exaone3.5:7.8b on Ollama. LM Studio was tested only against a fake server.

Every combination is built to send text and receive the answer. The rest depends on the combination.

| Combination | Send photos, files, voice | Answer the AI's questions from the messenger | "Typing" indicator | Used on |
| --- | --- | --- | --- | --- |
| `claude-telegram` | ✅ | ✅ | ✅ | macOS |
| `claude-slack` | ❌ | ✅ | ❌ | macOS |
| `claude-discord` | ❌ | ✅ | ✅ | macOS |
| `codex-telegram` | ✅ | ❌ | ✅ | macOS |
| `codex-slack` | ❌ | ❌ | ❌ | macOS |
| `codex-discord` | ❌ | ❌ | ✅ | macOS |
| `cursor-telegram` | ✅ | ❌ | ✅ | Ubuntu |
| `cursor-slack` | ❌ | ❌ | ❌ | Ubuntu |
| `cursor-discord` | ❌ | ❌ | ✅ | Ubuntu |
| `grok-telegram` | ✅ | ❌ | ✅ | macOS |
| `grok-slack` | ❌ | ❌ | ❌ | macOS |
| `grok-discord` | ❌ | ❌ | ✅ | macOS |
| `local-telegram` | ❌ | no questions | ✅ | macOS |
| `local-slack` | ❌ | no questions | ❌ | macOS |
| `local-discord` | ❌ | no questions | ✅ | macOS |

`claude` is Claude Code, `codex` is the Codex CLI, `cursor` is the Cursor CLI, `grok` is the Grok CLI, and `local` is Ollama or LM Studio on this computer. When Codex, Cursor or Grok asks something or waits for permission, the messenger only tells you. Codex's and Grok's questions are shown with their options. For Cursor you only see that it is asking. You answer on the computer.

The Cursor CLI is turning into Grok. After you start Cursor, it downloads Grok in the background, and from then on `cursor-agent` may open Grok. In that case start it with `grok` and pick Grok in the setup.

## Install in 5 minutes

### 1. Get ready

- macOS, Linux, or WSL on Windows. Python 3.9 or later.
- An internet connection while installing. `pip` downloads its build tool (setuptools). The bridge itself needs no other Python package.
- `tmux`. You can skip it if you only use a local model.
- On Ubuntu and Debian, `sudo apt install python3-venv tmux` gives you both. With Homebrew on macOS, use `brew install tmux`.
- The AI tool you want to use, installed on this computer. Start it once and finish logging in. The bridge does not log in for you.
- One bot in your messenger. See [Make a bot](#make-a-bot). Telegram is the shortest.

### 2. Start the AI

Start Claude Code like this. For Codex type `codex`, for Cursor type `cursor-agent`, for Grok type `grok`.

    tmux new-session -s claude
    claude

The first time, it asks whether you trust the folder. Answer, and wait until you see the input box. Leave it running: press Ctrl+B, then D. For a local model, start the Ollama or LM Studio server and download one model.

### 3. Install the bridge

Download this repository: on the GitHub page, use **Code** → **Download ZIP** and unpack it, or use `git clone`. In a terminal, `cd` into that folder (the one with `pyproject.toml`) and run these in order.

    python3 -m venv ~/.local/share/unified-bridge
    ~/.local/share/unified-bridge/bin/pip install --no-cache-dir .
    export PATH="$PATH:$HOME/.local/share/unified-bridge/bin"

The third line only affects the terminal you have open. Run it again in a new terminal.

### 4. Connect

    unified-bridge setup

The screen is in Korean. It asks these things in order.

| Screen | What to do |
| --- | --- |
| `1/3` | Pick the AI by number: `1` Claude Code, `2` Codex, `3` Cursor, `4` Grok, `5` local model |
| `2/3` | Pick the messenger by number: `1` Telegram, `2` Slack, `3` Discord |
| `3/3` | Paste the bot token and press Enter. Nothing is shown while you paste. Slack asks for the bot token (`xoxb-`) first, then the app token (`xapp-`) |
| A code like `ABCD-2345` | Send it to your bot in a 1:1 chat from your phone. It works once, for 10 minutes. Whoever sends it becomes the registered person |

If you see more numbered choices, several AI windows or models are open: pick one. `[y/N]` is a yes or no question, and plain Enter means no.

### 5. Run

    unified-bridge run claude-telegram

Send your bot a message and the AI's answer comes back. The bridge stops when you close the terminal. To keep it running, start it inside `tmux new-session -s bridge`.

If something fails, run `unified-bridge doctor` and look at the lines marked ❌. The full list of problems is in [docs/troubleshooting.md](docs/troubleshooting.md), in Korean.

## Make a bot

### Telegram

1. Open a chat with `@BotFather` and send `/newbot`.
2. Choose a name, then a username of 5 to 32 characters that ends in `bot`.
3. Copy the token it gives you.
4. During setup, open your bot, press **Start**, and send the code.

### Slack

1. Open <https://api.slack.com/apps>, press **Create New App**, choose **Pick features** and **Continue**.
2. Type a name, pick your workspace, and **Continue**.
3. **What it can do in Slack?**: search for `chat:write` and `im:history` and add both under **Bot scopes**. **Continue**.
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

We followed the Slack and Discord steps on the real screens on 2026-12-23. The Telegram names come from the official documents, read on 2026-12-22. The links, and the names we could not confirm, are at the end of [docs/telegram.md](docs/telegram.md), [docs/slack.md](docs/slack.md) and [docs/discord.md](docs/discord.md).

## Everyday commands

Replace `claude-telegram` with the combination you installed.

| Command | What it does |
| --- | --- |
| `unified-bridge run claude-telegram` | Starts the bridge. Ctrl+C stops it |
| `unified-bridge doctor` | Checks file permissions, tokens, the AI, and whether the bridge is running. ✅ is good, ❌ is not |
| `unified-bridge list` | Shows the combinations you installed |
| `unified-bridge setup` | Installs another combination, or reinstalls one. Each combination needs its own bot |
| `unified-bridge import --dry-run` | Shows whether settings from our older bridges can be copied. Changes nothing. [Guide, in Korean](docs/import.md) |
| `unified-bridge service --dry-run` | Shows what an autostart file would contain. Registering it is not supported yet |
| `unified-bridge remove claude-telegram` | Asks, then deletes the files that combination created |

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

**Where your messages go.** Your messages and the AI's answers pass through the servers of the messenger you chose, even with a local model. Do not send anything that must not be stored there.

**Which files stay on the computer.** The numbers of received messages and the files you sent are in `~/.local/state/unified-bridge/`. Removing a combination deletes its own. The bridge does not store your conversation, but the AI tool keeps its own record of it.

**You follow the messenger's rules for your own bot.** Slack and Discord have developer terms. Discord forbids training AI models on message content. If your AI has a setting that uses your chats for training, turn it off. [docs/discord.md](docs/discord.md) has more, in Korean.

## What does not work

- **You cannot stop the AI from the messenger.** A message like "stop" waits in line until the current answer is done. Press Esc in the AI window on the computer.
- **Messages you send on Slack or Discord while the bridge is off never arrive.** Send them again. Telegram keeps messages for up to 24 hours and delivers them later.
- Answering Codex's questions and permission requests from the messenger. You only get a notice.
- Codex with a changed `CODEX_HOME`. Codex older than 0.178.0 was not tested, and the bridge may not be able to type into it.
- Receiving files that the AI made.
- Sending photos and files from Slack or Discord.
- Answering Cursor's and Grok's questions and permission requests from the messenger.
- Group chats, server channels, or more than one person.
- Starting automatically when the computer starts.
- Windows without WSL.
- An English interface.
- Letting a local model read or change files. It only answers text. It remembers up to 8,000 characters of the conversation while the bridge is running.
- A local model server on another computer. Only this computer's address is accepted.
- Keeping messages that were waiting in line when the bridge stopped. They are lost.
- Grok with a changed `GROK_HOME`, Grok with several chats open in one window, and tmux sessions whose name starts with `$`.
- Finding an AI window that moved. If you changed the order of your tmux windows, run `unified-bridge setup` again.

## License

[MIT](LICENSE)
