# Use Gemini from a messenger

[한국어](gemini.md)

This is the guide for the three Gemini combinations (`gemini-telegram`, `gemini-slack`, `gemini-discord`). They connect to Google's Antigravity CLI (the `agy` command). The bridge only uses the way Google made for other interfaces (`agy acp`, the Agent Client Protocol). Only `agy` sees your sign-in. The bridge does not read it.

## Get ready

On macOS and Linux, type two lines. The first installs it. The second opens a browser, where you sign in with your Google account. A free account works without payment details.

    curl -fsSL https://antigravity.google/cli/install.sh | bash
    agy login

Then pick Gemini in `unified-bridge setup` and type the folder it should work in. You do not need tmux. The bridge starts Gemini each time you send a message and closes it when the answer is done.

## Keep your chats out of Google's improvement data

On a free account this is **on by default.** While it is on, Google uses your chats to improve its products and AI, and Google staff may see them ([terms](https://antigravity.google/terms)). There are two places to turn it off. One of them is enough.

- The "Terms of Service & Data Use" screen the first time you start `agy`. On the `[x]` before "Yes, I agree to help improve…", press Enter so it becomes `[ ]`, then pick Done.
- If you are past that, start `agy` and type `/config`. Set `Enable Telemetry` to `off`.

Even when it is off, Google uses your chats to answer you and to keep the service safe. Do not send secrets.

## What works

- **Photos, voice, PDF and other files.** Gemini sees photos and hears voice messages itself, so you need no speech-to-text tool. Up to 20MB each and 30MB in total per message.
- **Permissions.** You are asked in the messenger before commands, writing and changing files, and reading files outside the work folder. You see the exact values the tool will get. **Allow once** is for that one time only. If it is over 1,500 characters, has characters that do not show, has a shape we do not know, or comes without the command, file name or content, you can only deny it. If you need it done, deny it and ask at the computer with `agy -c`. When you deny, Gemini leaves that step out and goes on.
- **Questions.** Pick one, pick several, or write your own answer. If it asks several at once, they come one by one.
- **Commands in the background.** When Gemini starts something that keeps running, such as a development server, you get the answer so far first. Messages you send meanwhile go in, and you hear when the command ends.
- **Stopping.** Send `stop` and both the work and the background commands end.
- **Getting files.** Files Gemini makes also come [after a question](files.en.md).

## Go on at the computer

The bridge continues the latest chat of that folder. To go on at the computer, wait until the answer in the messenger is done and type this in that folder.

    agy -c

It works the other way too: the messenger picks up what you said at the computer. An `agy` window that is already open does not show the messages from the messenger. Close it and start it again. Do not use the same chat in both places at once.

- Send `new chat` or `/new` to start a new chat.
- Send `/usage` to see how much you have left. Slack does not give the bot messages that start with `/`, so put a space before it.

## Good to know

- **Gemini reads files in the folder and searches the web without asking.** That is how `agy` works. So you cannot pick your home folder or a folder above it. Do not pick a folder with secrets in it either.
- Even if you set `agy` to approve things by itself, the bridge starts it in the mode that asks. But commands you marked as always allowed in the settings file of `agy` are not asked about.
- **A free account is enough for about 20 short messages a day.** The free allowance refills once a week. With the default settings, 40 short messages used 26% of a week (measured on 2026-12-24). Work that reads several files or runs several commands uses more each time. Google can change the amount.
- While a command runs in the background, photos and files wait and do not go in. They can go in when you send `stop` or when the command ends.
- When you stop the bridge, the work Gemini was doing stops too.
- The terms forbid sharing one account between several people and putting your sign-in into other programs. They allow using it through another interface. Use your own account, alone.

## What we tried

On 2026-12-24, on macOS with `agy` 1.6.3 and a free account.

- In all three messengers: a photo, an audio file with speech, a csv and a PDF, allowing and denying, a question with several picks, a command in the background, stopping, and getting a file it made.
- We tried a written answer and a new message during a background command in Discord, a new chat in Slack and Telegram, and `/usage` in Slack.
- Going on at the computer: the `agy -c` window showed the chat from the messenger, and the messenger remembered what was said at the computer.

What we have not tried yet:

- Linux.
- A message recorded with the microphone button. We only sent an audio file with speech.
- Running out of the free allowance. The bridge is made to say that you seem to have hit the limit, but we have not seen the real error.
- Gemini started by the [automatic start](service.en.md). Automated tests only cover what gets registered, and waiting when the folder is missing.
