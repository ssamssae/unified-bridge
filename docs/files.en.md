# Get files the AI made

[한국어](files.md)

This works in the three Claude combinations (`claude-telegram`, `claude-slack`, `claude-discord`), the three Codex combinations (`codex-telegram`, `codex-slack`, `codex-discord`), the three Grok Build combinations (`grok-telegram`, `grok-slack`, `grok-discord`) and the three Gemini combinations (`gemini-telegram`, `gemini-slack`, `gemini-discord`). There is nothing to set up, but a Slack app needs the `files:write` scope. See the [Slack guide](slack.en.md).

## How to use it

1. Ask for a file in the messenger, for example "Draw it as a chart and send it to me".
2. After the AI's answer, you get "Send this file?". Look at where the file is and how big it is, then press **Send** or **Do not send**.
3. The file comes when you press **Send**.

If you ask again for a file you already approved, it comes without a question. If its contents changed, or if you registered another person with `setup`, the bridge asks again. A question you did not answer is gone when the bridge stops. Ask for the file again.

## The line added to your message

The AI does not know how to send files to the messenger. So when your message may be asking for a file, and only then, the bridge adds this line at the end for the AI. You also see it in the AI window on the computer.

```
[Bridge note] To send a file to the messenger, write only [send: "file path"] on the last line of your answer, one line per file. Only files inside the work folder (<work folder>) or the outbox folder (<outbox folder>) can be sent. If there is no file to send, do not write it.
```

It is added when your message has one of these words: file, photo, picture, image, document, attach, attachment, send, share, upload, download, pdf, excel, xlsx, csv, zip, png, jpg, jpeg, or some Korean words like these. Nothing is added to other messages.

A file is sent only if the AI puts that mark on a line of its own at the very end of its answer. The bridge removes the line and shows you the rest. A file name or a path in the answer is not enough.

## Where files can come from

- **The work folder**: the folder where you started the AI. Go to the folder with `cd`, then start `claude`.
- **The outbox folder**: `~/.local/state/unified-bridge/combos/<combination>/outbox`. It is removed together with the combination.

If you started the AI in your home folder, that is too wide to be a work folder, and only the outbox folder works. The AI puts the file there and sends it.

## What is not sent

Text hidden in a web page or a document can trick the AI into sending out a secret file. So the bridge refuses these files before it asks you, and tells you the name and the reason.

| Message | Meaning |
| --- | --- |
| "It is outside the AI's work folder and the outbox folder." | It is in neither of the two folders above |
| "It is a link that points outside the work folder." | It looks like it is in the folder, but the real file is outside |
| "The work folder or the outbox folder was replaced by a link or moved." | The folder started to point somewhere else after the work began. If you did not do it, look at the AI window on the computer |
| "The AI's work folder is your whole home folder, so nothing is sent from there." | Ask the AI to put it in the outbox folder, or start the AI in another folder |
| "It is a hidden file or folder that starts with a dot." | Like `.env` or `.git` |
| "Its name looks like a key or password file." | Names like `id_rsa`, `credentials`, `secret`, `password`, `token`, `api_key`, `auth.json`, `cookies.sqlite`, `kubeconfig`, `.pem`, `.key` or `.tfstate`, even with `.bak` at the end |
| "It has a private key in it." | The name is ordinary, but there is a private key inside |
| "It is locked so that only you can read it (0600)." | It was set so that other users cannot see it |
| "This messenger only allows files up to" | 50MB on Telegram and Slack, 20MB on Discord |
| "The file is empty." | Its size is 0 |
| "There is no such file, or it cannot be read." | The AI got the path wrong, or it is something that cannot be sent, like a folder |
| "It could not be prepared for sending." | The disk may be full |
| "Only 5 files are sent at a time." | Ask for the rest again |

The bridge makes a copy before it asks you. Even if the original changes after you press **Send**, you get what you were asked about. The copy is deleted when it is sent or when you decide not to send it.

## What it cannot stop

If the AI copies a secret into an ordinary file and offers to send it, the name and the place do not show that. Before you press **Send**, check that it is the file you asked for. The file goes through the messenger's servers and stays in the chat.

## What we checked

On 2026-12-24 with Claude Code (Sonnet 5.6), Codex 0.180.0 (GPT-6 Luna) and Grok Build 2.0.25 (Grok 4.7), with the bridge in Korean.

- `claude-slack` and `claude-discord`: we asked for a picture and a text file, pressed the button, and got them. `.env`, a file outside the work folder and a link pointing outside were not sent, and the reason came instead. Claude started in the home folder put the file in the outbox folder and sent it.
- `claude-telegram`, `codex-telegram`, `grok-telegram`: we asked for a text file, pressed the button in the Telegram desktop app, and got it.
- `codex-discord`: we asked for a table file (csv), pressed the button, and got it. We did not try this with `codex-slack`.
- `grok-slack`: we asked for a text file, pressed the button, and got it. We did not try this with `grok-discord`. With the old Grok CLI 1.0.115 and the old Cursor CLI we only checked, without a messenger, that the file goes out after the question is answered.

Not confirmed: whether other models follow the way to send files this well. If only text comes and no file, say "send me that file" again.
