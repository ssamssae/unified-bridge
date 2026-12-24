# Answer Claude's permission requests

[한국어](permit.md)

This works in the three Claude combinations (`claude-telegram`, `claude-slack`, `claude-discord`). There is nothing to set up. When Claude asks to use a tool, you get **Allow once** and **Deny** in the messenger.

- **Allow once** is for this one time only.
- "Don't ask again" and switching to automatic mode are not offered in the messenger. Pick those on the computer.
- **Deny** stops what Claude was doing. Send a message to start again. If you deny something a subagent asked for, only that task stops and Claude goes on answering.

## What you see

| Claude wants to | You see |
| --- | --- |
| Run a command | The whole command, the folder it runs in, and any warning Claude added |
| Edit, create or overwrite a file | The file name, the change, and the folder |
| Read a file outside the work folder | The path of the file |
| Read or search the web | The address or the search words |
| Use an MCP tool | The tool's name and the values it gets |
| Start with a plan | The plan. If you allow it, Claude switches to manual mode and asks again each time it changes a file |

## When you only get Deny

If the bridge cannot show everything you would allow, there is no **Allow once**. Look at it and choose on the computer.

- The command or the change is longer than the Claude window. A bigger tmux window shows longer ones.
- It is over 1,500 characters.
- It has characters with no width, or characters that change the direction of the text.
- The command, the address or the file name has a character that looks like a space but is not one. It is written like `[U+00A0]`.
- The screen does not match Claude's chat record, or the folder it runs in is not known.
- Sometimes only Deny is offered when Claude wants to read a web address (2.1.357). We are fixing this.

## Good to know

- While Claude waits for permission, it often does not write in its chat record what it wants to do. So the bridge reads Claude's screen. Once you allow it, it is recorded right away, and the bridge compares that with what it showed you. If they differ, it says "What was recorded is not what you allowed." By then it has already started. MCP tools cannot always be compared.
- You cannot answer from the messenger when Claude asks whether to trust a folder you opened for the first time. Once you choose, Claude keeps trusting it.
- After Claude has finished its answer, permission requests from a subagent still running in the background do not reach the messenger. Answer them on the computer.
- For a permission window it does not know, the bridge only tells you that Claude is waiting.

## What we tried

On 2026-12-24 with Claude Code 2.1.357 (Sonnet 5.6), with the bridge in Korean.

- `claude-slack`: we allowed a command and reading the web, and denied writing a new file. We also sent `멈춰` (stop) while Claude was waiting for permission.
- `claude-discord`: we allowed editing a file, a plan and writing a new file, and denied a command. For a command of 60 lines, only Deny was offered.
- `claude-telegram`: we allowed reading a file, a command and writing a new file, and denied a command, pressing the buttons in the Telegram desktop app. An MCP tool was allowed by a test program.
