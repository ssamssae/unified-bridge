# Answer Claude's permission requests

[한국어](permit.md)

This works in the three Claude combinations (`claude-telegram`, `claude-slack`, `claude-discord`). When Claude asks to use a tool, you get **Allow once** and **Deny** in the messenger. There is nothing to set up in the bridge. But **Claude does not ask in a mode where it reviews commands by itself.** Read the next part first.

- **Allow once** is for this one time only.
- "Don't ask again" and switching to automatic mode are not offered in the messenger. Pick those on the computer.
- **Deny** stops what Claude was doing. Send a message to start again. If you deny something a subagent asked for, only that task stops and Claude goes on answering.

## If it goes ahead without asking

The bridge only passes on what the AI asks. It does not block what the AI does without asking, and does not tell you about it. Claude Code, Codex and Grok Build may all start in a mode where they review commands by themselves. The AI then runs what it considers safe without asking you. To make it ask you, change the mode in the AI window on the computer.

| AI | The mode that reviews by itself | How to make it ask you | What it still does without asking |
| --- | --- | --- | --- |
| Claude Code | The bottom line says `auto mode on` | Press Shift+Tab until it says `manual mode on` | Things Claude treats as safe, such as reading files in the work folder |
| Grok Build | `auto-review` on the lower border of the input box | Press Shift+Tab until neither `auto-review` nor `always-approve` is there. `always-approve` allows everything, so do not stop there | Reading files, also outside the work folder |
| Codex | Not shown on the screen | Type `/permissions` and choose `Ask for approval`. It asks before it uses the internet or changes files outside the work folder | Reading files, and changing files in the work folder and the temporary folders. To be asked about changes too, choose `Read Only` |

- The AI may go back to its first mode when you close it and start it again. Look each time you start it. `claude --permission-mode default` and `grok --permission-mode default` start Claude and Grok in the mode that asks.
- Codex sometimes runs a command with the internet blocked and stops without asking. Then send "Ask me for approval and try again."
- The first mode depends on the version, the account and the settings of the AI. We saw the above on 2026-12-24 with Claude Code 2.1.357, Grok Build 2.0.25 and Codex 0.180.0.

## What you see

| Claude wants to | You see |
| --- | --- |
| Run a command | The whole command, the folder it runs in, and any warning Claude added |
| Edit, create or overwrite a file | The file name, the change, and the folder |
| Read a file outside the work folder | The path of the file |
| Read a web page | The whole address and what Claude wants to find there. Letters outside English look like `%EB%8C%80` in the address |
| Search the web | The search words |
| Use an MCP tool | The tool's name and the values it gets |
| Start with a plan | The plan. If you allow it, Claude switches to manual mode and asks again each time it changes a file |

## When you only get Deny

If the bridge cannot show everything you would allow, there is no **Allow once**. Look at it and choose on the computer.

- The command or the change is longer than the Claude window. A bigger tmux window shows longer ones.
- It is over 1,500 characters.
- It has characters with no width, or characters that change the direction of the text.
- The command, the address or the file name has a character that looks like a space but is not one. It is written like `[U+00A0]`.
- The bridge could not match the web address a subagent wants to read with Claude's record exactly. This happens with an `@` in front (`https://a@b`) or with `..` in the address.
- The screen does not match Claude's chat record, or the folder it runs in is not known.

## Good to know

- While Claude waits for permission, it often does not write in its chat record what it wants to do. So the bridge reads Claude's screen. Once you allow it, it is recorded right away, and the bridge compares that with what it showed you. If they differ, it says "What was recorded is not what you allowed." By then it has already started. MCP tools cannot always be compared.
- You cannot answer from the messenger when Claude asks whether to trust a folder you opened for the first time. Once you choose, Claude keeps trusting it.
- After Claude has finished its answer, permission requests from a subagent still running in the background do not reach the messenger. Answer them on the computer.
- For a permission window it does not know, the bridge only tells you that Claude is waiting.

## What we tried

On 2026-12-24 with Claude Code 2.1.357 (Sonnet 5.6), with the bridge in Korean.

- `claude-slack`: we allowed a command and reading the web, and denied writing a new file. We also sent `멈춰` (stop) while Claude was waiting for permission.
- Reading the web: at first you could only allow short addresses in plain English letters. An address wider than the Claude window, or with Korean letters in it, only offered **Deny**, so we fixed that. After the fix we connected Claude's real screen to a fake AI server and allowed a long address and a Korean one. We also did this through `claude-discord`: Claude asked to read an address wider than the window and a Korean one, we pressed **Allow once**, and the answers came back.
- `claude-discord`: we allowed editing a file, a plan and writing a new file, and denied a command. For a command of 60 lines, only Deny was offered.
- `claude-telegram`: we allowed reading a file, a command and writing a new file, and denied a command, pressing the buttons in the Telegram desktop app. An MCP tool was allowed by a test program.
