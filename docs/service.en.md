# Start by itself

[한국어](service.md)

The bridge can start when you log in to the computer. It uses launchd on a Mac and a systemd user service on Linux. You register each combination on its own.

## Turn it on and off

First install the combination with `unified-bridge setup` and start it once to see that it works. Register it while the AI window is open.

    unified-bridge service install claude-telegram
    unified-bridge service status
    unified-bridge service uninstall claude-telegram

To see the files first, type `unified-bridge service --dry-run`. The token is not in the registered file. It is only in `token.json` in the settings folder.

If you change to a new version of the program or run `unified-bridge setup` again, register again too.

## The AI window

The bridge types into the tmux window where the AI is running. That window is gone when you restart the computer.

- If there is no window, the bridge stays on and waits. If you send a message then, it answers that the window "is not open on the computer yet". Open the window, then send it again.
- If you start the AI in a tmux session with the same name as during setup, it connects again by itself. You do not have to restart the bridge.
- When you register, it asks whether to open the window as well. It shows the exact command and writes it into the registered file only if you answer `y`. It does not ask if the window is not open or is not the first window of its session.
- A local model has no window, so it works right away. Set up the Ollama or LM Studio server to start on its own separately.
- Gemini has no window either, so it works right away. Commands that Gemini runs use the `PATH` from when you registered. After you install a new tool, type `service install` again.

## When it stops

- If the bridge crashes, it starts again within 30 seconds.
- Without internet, it waits until there is a connection. It tries at least once a minute.
- If the same combination is running in a terminal, it waits until that one stops, then takes over.
- If the token is wrong or the settings file is damaged, it stops instead of trying again and again. `unified-bridge service status` and `unified-bridge doctor` show why. After you fix it, type `unified-bridge service install <combination>` again.

The log is in `~/.local/state/unified-bridge/combos/<combination>/service.log`. Its two files together never go over 1MB. Your messages and tokens are not written there.

## Differences between computers

- **Mac.** When you register, you may see a "Background Items Added" notice. If you turn it off under Login Items in System Settings, the bridge does not start.
- **Linux.** It stops when you log out. To keep it on, type `loginctl enable-linger` once.
- **WSL.** After you start Windows, open the Linux window once. If you close every window, it may stop a little later together with WSL. If systemd is off, it tells you how to turn it on when you register.
- **Windows itself.** Not yet.
