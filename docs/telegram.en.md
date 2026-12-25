# More about the Telegram bot

[한국어](telegram.md)

The steps to make the bot are in the [README](../README.en.md#telegram). This page has the rest.

## Good to know

- The token is like a password. Do not send it to anyone.
- You cannot change the username later.
- Use one bot for one program only. If another bridge already uses the bot, make a new one.
- Files you send from your phone can be up to 20MB.
- Telegram keeps messages sent while the bridge was off for up to 24 hours and delivers them when it is on again.
- Bold text (`**text**`), inline code, code blocks and links (`[text](https://…)`) in the AI's answer are sent as Telegram formatting. Other formatting, such as tables, italics and headings, is shown exactly as the AI typed it. Permission cards and the bridge's own notices are not changed. If Telegram refuses the formatting, the bridge sends the same text once more exactly as typed. We saw formatted answers on the real Telegram screen with `claude-telegram` on 2026-12-25. The README says how to turn this off.

## If you lost the token or someone saw it

Send `/token` to BotFather to get a new token, then run `unified-bridge setup` again.

## Delete the bot

Send `/deletebot` to BotFather. This cannot be undone.

## What we checked

These come from Telegram's official documents, read on 2026-12-22.

- Making a bot, the rules for names, `/token`, `/deletebot` and the Start button: <https://core.telegram.org/bots/features>
- Treating the token like a password: <https://core.telegram.org/bots/tutorial>
- Keeping messages for up to 24 hours: <https://core.telegram.org/bots/api#getting-updates>
- 20MB: <https://core.telegram.org/bots/faq>

Not confirmed: the exact words BotFather uses when it asks for the name and the username.
