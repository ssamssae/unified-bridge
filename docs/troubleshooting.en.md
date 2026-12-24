# When something goes wrong

[한국어](troubleshooting.md)

First type `unified-bridge doctor`. The lines marked ❌ say what to do. Text in quotation marks is what you see on the screen or in the messenger.

If your problem is not here, or the steps do not help, send the bot only `feedback`. You get the address of a form to write in. If the bot does not answer, type `unified-bridge feedback` in a terminal. If the command does not work either, open the [feedback form](https://kangdaejong.com/bridge/feedback/) directly.

## While installing

| What you see | Why | What to do |
| --- | --- | --- |
| `ensurepip is not available` | Ubuntu and Debian ship Python without venv | Type `sudo apt install python3-venv`, delete the half-made folder with `rm -r ~/.local/share/unified-bridge`, and start over |
| `No matching distribution found for setuptools` | `pip` could not download the tool it needs to install | Check your internet connection and try again |
| `does not appear to be a Python project` | You typed it in another folder | Go to the folder with `pyproject.toml` and try again |
| `unified-bridge: command not found` | A new terminal does not know where the command is | Type `export PATH="$PATH:$HOME/.local/share/unified-bridge/bin"` |

## While connecting

| What you see | Why | What to do |
| --- | --- | --- |
| "tmux is not installed." | tmux is missing | On Ubuntu, `sudo apt install tmux`. With Homebrew on a Mac, `brew install tmux` |
| "No tmux window with" | The AI is not running, or runs outside tmux | Start `claude` in the window you open with `tmux new-session -s claude` |
| "it is not clear that this window runs Grok Build or Cursor." | It is named `agent` or `cursor-agent`, but it is another program | Start `grok` in that window |
| "server does not answer at" | The local model's server is off | Start the Ollama or LM Studio server |
| "That looks like a token, so it was not accepted." | You pasted a token where a number goes | Type the number. Paste a token only where it says "token". If the token is still on the screen, clear it |
| "That does not look like a bot token." | You copied only part of the token, or something else | Follow the steps for your messenger and copy the whole token again |
| "Telegram did not accept the bot token." | The token is wrong, or it is old because you got a new one | Send `/token` to BotFather to get a new one |
| "already uses this bot." | Two combinations tried to use one bot | Make another bot |
| "The Slack app is missing scopes." | The Slack app lacks permissions | Give the bot `chat:write`, `im:history`, `files:read` and `files:write`, give the app token `connections:write`, and install the app again |
| Slack has no box to type in | The Messages Tab is off | Turn it on under App Home in the app's settings |
| You cannot send the bot a 1:1 message on Discord | You and the bot do not share a server | Do step 4 under [Discord](../README.en.md#discord) |
| You sent the code and nothing happens | You sent it to another bot or to a group, or a messenger setting is missing | Send it in a 1:1 chat to the bot named on the screen. For Slack, check that you added `message.im` |
| "The 10 minutes for the code are over." | The code is too old | Run `unified-bridge setup` again |
| "so their messages are ignored now." | Someone sent 5 wrong codes | If it was you, stop with Ctrl+C and start again. If it was someone else, leave it |

## While starting

| What you see | Why | What to do |
| --- | --- | --- |
| "This combination is already running." | You started it in another terminal | Keep using it, or stop that one |
| "Not started, because the older bridge" | One of our older bridges uses the same bot | Stop the older bridge with the command on the screen |
| "The bridge could not start." | The AI window is gone or has moved | Start the AI and look at `unified-bridge doctor`. If the window moved, run `unified-bridge setup` again |
| "Another program is getting this bot's messages." | Two programs use one bot | Stop that program, or make a new bot |
| "This bot has a webhook, so the bridge cannot get its messages." | The bot is connected to another service | Disconnect it there, or make a new bot |
| "Other users can read the token file." | The file's permission changed | Type the `chmod` command that `unified-bridge doctor` shows |
| "The connection address Discord gave is not on discord.gg" | The bridge stopped so that the token does not go to the wrong place. For Slack it is slack.com | Start it again later. If it keeps happening, check whether a company proxy or security program changes the answers |
| "Discord does not let this bot receive direct messages." | A setting of the bot is in the way | See "Good to know" in the [Discord guide](discord.en.md) |

## While using it

| What you see | Why | What to do |
| --- | --- | --- |
| No answer comes | The bridge or the AI stopped, you are not logged in to the AI, or the AI is asking something on the computer | Look at `unified-bridge doctor` and at the AI window on the computer |
| "Busy with something else." | The AI is still working on the last thing | Send it again when that is done |
| "Your message is waiting. It cannot go in yet." | The AI is doing earlier work or work from the computer, or its screen cannot take text. The reason comes with it | It goes in by itself. If it takes long, look at the AI window on the computer. If it is urgent, send "stop" |
| "Use the buttons to choose." | You sent text while a permission or a question was open. The AI did not get that text | Press a button on the card that came before. Send new work after that |
| "A command that Codex started is still running on the computer." | Stopping Codex does not end the commands it started | Type `/stop` in the Codex window on the computer |
| "A command that Claude runs in the background is still running on the computer." | Stopping Claude does not end commands it left running in the background, such as a development server | End it in the Claude window on the computer. You can also leave it and keep sending messages |
| "Commands running in the background may still be there." | Stopping Grok Build does not end commands it runs in the background | Look for them in the Grok Build window on the computer |
| "It is not clear whether it stopped." | The bridge asked the AI to stop but did not see its window change | Look at the AI window on the computer |
| "The AI window on the computer shows a screen the bridge does not know" | The AI tool is a newer version with a different window, or a menu is open on the computer | Look at the AI window on the computer, and choose or close it |
| "an AI in another folder is in the place of the window you chose" | You started the AI in another folder than at setup, or closed a window so that the next one took its place | Start the AI in the same folder. To use the folder it is in now, type `unified-bridge run <combination>` in a terminal and answer `y`. This also works when the bridge was started by autostart |
| With the old Cursor, "typing" does not end after you deny a command | The bridge missed an empty box that came up late. The denied command did not run | Send `stop`. If it still does not end, look at the Cursor window on the computer |
| "If this keeps happening, tell us here:" | The bridge could not read the AI window or its record, or it does not know the reason. It is added once a day for each error | First look at the AI window on the computer and send your message again. If it happens again, open the address and write what you were doing |
| "Answer it on the computer." | This combination cannot answer that question from the messenger | Choose in the AI window on the computer |
| It does things without asking for permission | The AI started in a mode that reviews commands by itself. The bridge only passes on what the AI asks | Change the mode in the AI window on the computer. [If it goes ahead without asking](permit.en.md#if-it-goes-ahead-without-asking) |
| It asks for permission but only offers **Deny** | The bridge cannot show everything you would allow. The message says why | Look at it and choose on the computer. With Claude, a bigger tmux window shows longer ones. [Answer Claude's permission requests](permit.en.md) |
| "What was recorded is not what you allowed." | What Claude did differs from what its screen showed | Look at the Claude window on the computer right away, and stop it if something is wrong |
| "Not delivered, because Claude is asking whether to trust this folder." | You opened this folder for the first time. Once you choose, Claude keeps trusting it | Choose on the computer, then send your message again |
| "do not work from the messenger. Type them on the computer." | Text that starts with `/` is a command of the AI tool | Type it on the computer |
| "Your answer was not entered, because the Claude window on the computer is scrolled up." | The tmux window is showing an earlier part of the screen | Press `q` in that window and answer again |
| "Check the computer screen." | The bridge does not know whether your text reached the AI | Look at the AI window on the computer before you send it again. If you send it again right away, it may go in twice |
| "This model now runs on Ollama's servers, not on this computer." | The model you picked became an Ollama cloud model. Your message was not sent | Pick a model that runs on this computer in `unified-bridge setup`. If it may run elsewhere, pick the same model again and answer `y`. [Local model guide](local.en.md) |
| "This model cannot see photos." | The local model only reads text | Download a model that sees photos and pick it in `unified-bridge setup`. [Local model guide](local.en.md) |
| "The computer has no tool to turn voice into text." | A local model cannot listen to sound | Type the line in the message on the computer. [Local model guide](local.en.md) |
| "Only text files (txt, md, csv, json, code) and Word (docx) can be read." | You sent a local model a file that is not text | Save Excel as csv, and HWP documents as docx or txt |
| "The text is too long for this model to read at once." | It is longer than the local model can read at once | Send it in parts. In LM Studio, raise Context Length when you load the model |
| "Telegram bots cannot receive files over 20MB." | This is Telegram's limit | Make it smaller or split it |
| "Files over 20MB cannot be received." | On Slack and Discord too, each file can be up to 20MB | Make it smaller or split it. Send the files that went with it again too |
| "This Slack app is not allowed to read files (files:read)." | You did not add that permission when you made the app | Do [Add file permissions to an app you already made](slack.en.md#add-file-permissions-to-an-app-you-already-made) |
| "this Slack app is not allowed to upload files (files:write)." | You did not add that permission when you made the app | Do [Add file permissions to an app you already made](slack.en.md#add-file-permissions-to-an-app-you-already-made) |
| "Some files were not sent." | The bridge refused a file the AI wanted to send | Look up the reason in [Get files the AI made](files.en.md) |
| "The bridge could not ask whether to send the file." | The question did not reach the messenger | Ask for the file again |
| You asked for a file but only text comes | The AI only made the file, or did not follow the way to send it | Say "send me that file" again |
| "Only files uploaded to Slack work." | The file is outside Slack, for example on Google Drive | Download it, then upload it to Slack |
| "Your file could not be downloaded." | The internet was down for a moment, or the disk is full | Send it again. If it keeps happening, check that the disk has free space |

## While removing

| What you see | Why | What to do |
| --- | --- | --- |
| "This combination's bridge is running." | You tried to remove it while it was on | Stop it with Ctrl+C and try again |
| "This folder was kept because it has other files in it" | There are files the bridge did not make | Open the folder, look, and delete it yourself |
