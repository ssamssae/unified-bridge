# More about the Slack app

[한국어](slack.md)

The steps to make the app are in the [README](../README.en.md#slack). This page has the rest.

## Add file permissions to an app you already made

Without `files:read` you cannot send photos, files or voice messages. Without `files:write` you cannot get files the AI made. Text works. `unified-bridge doctor` tells you which one is missing. Add both at once. The tokens stay the same, so you do not have to run `setup` again, and you can leave the bridge on.

1. Open your app at <https://api.slack.com/apps> and go to **OAuth & Permissions**.
2. Under **Bot Token Scopes**, press **Add an OAuth Scope** and pick `files:read`. Add `files:write` the same way.
3. Near the top of the same page, press **Reinstall to (your workspace)**, then **Allow**. A company workspace may need an admin's approval.
4. Send the file again in Slack, or ask the AI for the file again.

## What has to be on

When we followed the steps, all of these were already on. If your app is older or the bridge gets no messages, check them one by one in the left menu.

- **Socket Mode**: **Enable Socket Mode**.
- **Event Subscriptions**: **Enable Events**. `message.im` under **Subscribe to bot events**. Leave the Request URL empty.
- **Interactivity & Shortcuts**: **Interactivity**. The buttons on a question need it.
- **App Home**: **Messages Tab**, and under it **Allow users to send Slash commands and messages from the messages tab**.

If you change a scope or an event, install the app again with **Reinstall to (your workspace)** under **OAuth & Permissions**. The bot needs `chat:write`, `im:history`, `files:read` and `files:write`. The app token needs `connections:write`.

## Good to know

- Photos, files and voice messages can be up to 20MB each. You can send several in one message. If even one cannot be received, the whole message is not delivered and the bridge tells you.
- Only files uploaded to Slack work. Download a file from somewhere else, such as Google Drive, and upload it.
- While the AI works, Slack shows a line under your message that the app is working. It is not a new message, so you are only notified when the answer comes. If you stop the bridge while the AI works, the line goes away by itself a little later.
- Use one app for one program only. If two programs use it, Slack splits the messages between them.
- Messages sent while the bridge was off did not arrive when it was turned on again.
- Bold text (`**text**`), inline code, code blocks and links (`[text](https://…)`) in the AI's answer are sent as Slack formatting. Other formatting, such as tables, italics and headings, is shown exactly as the AI typed it. Permission cards and the bridge's own notices are not changed. We saw formatted answers on the real Slack screen with `claude-slack` on 2026-12-25. The README says how to turn this off.

## If someone saw your token

Open your app at <https://api.slack.com/apps>.

- App token: under **Basic Information** → **App-Level Tokens**, press the token, press **Revoke**, and make a new one with **Generate Token and Scopes**.
- Bot token: press **Revoke Tokens** under **OAuth & Permissions**, then install the app again.

Then run `unified-bridge setup` again.

## Delete the app

Press **Delete App** at the bottom of your app's **Basic Information** page.

## What we checked

We made and connected an app on the real screens on 2026-12-23. The two file scopes were not included then. We added them later in the way described above. We used photos, files, voice messages and the "working" line with `claude-slack` on 2026-12-24. The rest comes from Slack's official documents, read from 2026-12-22 to 24.

- No Request URL needed: <https://docs.slack.dev/apis/events-api/using-socket-mode/>
- Installing again: <https://docs.slack.dev/app-management/quickstart-app-settings/>
- The first letters of a token: <https://docs.slack.dev/authentication/tokens/>
- Admin approval: <https://docs.slack.dev/app-management/distribution>
- The scope for downloading files: <https://docs.slack.dev/messaging/working-with-files/>
- The scope for uploading files: <https://docs.slack.dev/reference/methods/files.getUploadURLExternal/>
- The "working" line, which goes away after 2 minutes: <https://docs.slack.dev/reference/methods/assistant.threads.setStatus/>

Not confirmed: we saw the "working" line only on the web, in a workspace that was trying the paid features. We do not know whether a free workspace or the phone app shows it. Text and files work without it. We saw the **Revoke**, **Revoke Tokens** and **Delete App** buttons but did not press them.
