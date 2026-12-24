# Send photos, files and voice to a local model

[한국어](local.md)

You need nothing more for text. `unified-bridge doctor` shows whether the model you picked sees photos and whether voice can be turned into text. If you pick a model that runs on this computer, only the model and the tools on this computer read your messages, photos, files and voice messages. What you send still goes through the messenger's servers.

## Models that run somewhere else

Ollama and LM Studio can both run a model somewhere else while the address is still this computer. Your messages and photos, the text of your files and the text of your voice messages then go there.

- Ollama's [cloud models](https://docs.ollama.com/cloud) run on Ollama's servers. Setup tells you so and picks one only if you answer `y`. You also see it when the bridge starts and in `unified-bridge doctor`.
- If the model you picked later becomes a cloud model, nothing is sent and you are told. The bridge asks Ollama each time it sends a message.
- [LM Link](https://lmstudio.ai/docs/lmlink) in LM Studio runs the model on another device you linked. LM Studio does not say which device it is, so the bridge does not know either. To use only this computer, turn off LM Link in LM Studio's settings.

## Photos

You need a model that sees photos.

- Ollama: download a [model marked vision](https://ollama.com/search?c=vision), for example with `ollama pull qwen2.5vl:3b` (3.2GB).
- LM Studio: download a model marked Vision.

Then run `unified-bridge setup` again and pick that model. It reads JPG, PNG and WebP. It cannot read the original HEIC files of an iPhone. If you send it as a photo and not as a file, Telegram turns it into a JPG.

## Files

- It reads the text in text files (txt, md, csv, json, code) and Word (docx) files. The text can be UTF-8 or the Korean CP949.
- It reads up to the first 12,000 characters at a time. If there is more, the end of the answer says how far it read.
- If you send several files in one message on Slack or Discord, the 12,000 characters are for all of them together. If even one cannot be read, nothing is sent to the model and the bridge tells you.
- It cannot read PDF, Excel or HWP files. Save Excel as csv, and the others as docx or txt.

## Voice

A tool on this computer turns the voice message into text, and the text goes to the model. The answer starts with "Heard:" and what it heard. If it heard wrong, send it as text.

On a Mac, type two lines. The second one downloads the speech model (about 490MB).

    brew install whisper-cpp
    curl -L --create-dirs -o ~/.local/share/whisper/ggml-small.bin https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small.bin

On Ubuntu and Debian, type one line. The speech model is downloaded with your first voice message, so the first answer is slow.

    sudo apt install ffmpeg pipx && pipx install openai-whisper

It waits up to 5 minutes for one voice message. If it takes longer, it stops and tells you. It does not turn voice messages over 1 hour into text. To remove the speech model, delete the folder `~/.local/share/whisper` on a Mac or `~/.cache/whisper` on Ubuntu.

## Memory

It remembers up to 8,000 characters of your chat. Photos and files are not counted, and only the last ones you sent are remembered. So you can go on asking about the photo you just sent, and a long file does not make it forget the chat. When you send a new photo or file, it forgets the ones before.

With Ollama, when the text is long, the bridge raises the length the model reads at once (`num_ctx`) up to 32,768. The model is loaded again then, so only that answer is slow. If it still does not fit, it forgets the earlier chat and tells you so. LM Studio uses the length you set when you loaded the model.
