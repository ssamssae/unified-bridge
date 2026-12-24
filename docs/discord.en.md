# More about the Discord bot

[한국어](discord.md)

The steps to make the bot are in the [README](../README.en.md#discord). This page has the rest.

## Good to know

- To open a 1:1 chat, press the bot's name in the server you share. The box in the small window that opens is the 1:1 chat (DM). Send the code from setup there.
- Photos, files and voice messages can be up to 20MB each. You can send several in one message. If even one cannot be received, the whole message is not delivered and the bridge tells you. The bot needs no more permissions for this.
- You do not have to turn on the Message Content Intent. We used the bot with it off. If nothing happens after you send the code, turn it on under **Bot** → **Privileged Gateway Intents** and run `unified-bridge setup` again.
- Messages sent while the bridge was off do not arrive when it is turned on again.
- If your account has two-factor authentication, **Reset Token** asks for it once more. Discord may also ask you to prove that you are human. Do that yourself.

## Rules for the person who made the bot

These are only the parts of Discord's Developer Terms of Service and Developer Policy that touch this bridge. This is not legal advice. Read the originals.

- Write a privacy policy for each bot and put its address on the developer page (Terms 5(a)).
- Do not train AI models on the messages you get (Policy 21). If your AI has a setting that uses your chats for training, turn it off.
- If data you received leaks, tell Discord and the users promptly (Terms 5(c)).
- Do not put the token in public code (Terms 2(d)). Only you can read the bridge's token file, but it is not encrypted. Turn on disk encryption on your computer.
- When you stop, delete the bot and the data you received (Terms 9(b)).

## If you lost the token or someone saw it

Press **Bot** → **Reset Token**. The old token stops working. Run `unified-bridge setup` again with the new one.

## Delete the bot

Open your app at <https://discord.com/developers/applications> and press **Delete App** at the bottom of **General Information**.

## What we checked

We made the bot, added it to a server and connected it on the real screens on 2026-12-23. We used photos, files and voice with `claude-discord` on 2026-12-24. We could not send a voice message recorded in Discord, so we uploaded a sound file. We saw the screens in Korean, so we did not confirm these English names on the screen: None, Scopes, OAuth2 URL Generator, Authorize, Delete App. The rest comes from the official documents.

- Terms and policy (in force since 2024-07-08): <https://support-dev.discord.com/hc/articles/8562894815383> · <https://support-dev.discord.com/hc/articles/8563934450327>
- Interactions Endpoint URL: <https://docs.discord.com/developers/interactions/overview>
- 1:1 messages need no intent: <https://docs.discord.com/developers/events/gateway>
- Messages fail without a shared server (error 50278): <https://docs.discord.com/developers/topics/opcodes-and-status-codes>

Not confirmed:

- Whether you must share a server when you write first. The official documents only have the error for when the bot writes.
- We saw the **Delete App** button but did not press it.
