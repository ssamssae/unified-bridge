# 로컬 모델에 사진·파일·음성 보내기

글만 주고받을 때는 더 깔 것이 없다. `unified-bridge doctor` 가 고른 모델이 사진을 보는지, 음성을 글로 바꿀 수 있는지를 보여 준다. 이 컴퓨터에서 도는 모델을 고르면 글·사진·파일·음성은 이 컴퓨터의 모델과 도구만 읽는다. 다만 메신저로 보낸 것은 그 메신저의 서버를 지난다.

## 이 컴퓨터 밖에서 도는 모델

Ollama 와 LM Studio 에는 주소는 이 컴퓨터인데 모델은 다른 곳에서 도는 기능이 있다. 그때는 보낸 글과 사진, 파일의 글, 받아쓴 음성이 그리로 간다.

- Ollama 의 [클라우드 모델](https://docs.ollama.com/cloud)은 Ollama 의 서버에서 돈다. 설치할 때 그렇다고 알리고, `y` 라고 답할 때만 고른다. 브릿지를 켤 때와 `unified-bridge doctor` 에도 나온다.
- 고른 모델이 나중에 클라우드 모델로 바뀌면 아무것도 보내지 않고 알려 준다. 브릿지는 글을 보낼 때마다 Ollama 에 물어본다.
- LM Studio 의 [LM Link](https://lmstudio.ai/docs/lmlink)는 이어 둔 내 다른 기기에서 모델을 돌린다. LM Studio 가 어느 기기인지 알려 주지 않아서 브릿지도 모른다. 이 컴퓨터에서만 돌리려면 LM Studio 설정에서 LM Link 를 끈다.

## 사진

사진을 보는 모델이 있어야 한다.

- Ollama: `ollama pull qwen2.5vl:3b`(3.2GB)처럼 [vision 표시가 있는 모델](https://ollama.com/search?c=vision)을 받는다.
- LM Studio: Vision 표시가 있는 모델을 받는다.

그다음 `unified-bridge setup` 을 다시 해서 그 모델을 고른다. JPG, PNG, WebP 를 읽는다. 아이폰의 HEIC 원본 파일은 못 읽는다. 「파일」이 아니라 「사진」으로 보내면 텔레그램이 JPG 로 바꿔 준다.

## 파일

- 글로 된 파일(txt, md, csv, json, 코드)과 워드(docx)의 본문을 읽는다. 한글은 UTF-8 과 CP949 를 알아본다.
- 한 번에 앞의 12,000자까지 읽는다. 넘으면 답 끝에 어디까지 읽었는지 적는다.
- 슬랙과 디스코드에서 한 글에 여러 개를 보내면 모두 합쳐서 12,000자다. 하나라도 못 읽으면 아무것도 보내지 않고 알려 준다.
- PDF, 엑셀, 한글 문서(hwp)는 못 읽는다. 엑셀은 csv 로, 나머지는 docx 나 txt 로 저장해서 보낸다.

## 음성

이 컴퓨터의 받아쓰기 도구가 음성을 글로 바꾸고, 그 글을 모델에 넣는다. 답 앞에 「들은 말」을 보여 준다. 잘못 들었으면 글로 다시 보낸다.

맥은 두 줄을 친다. 둘째 줄은 받아쓰기 모델(약 490MB)을 받는다.

    brew install whisper-cpp
    curl -L --create-dirs -o ~/.local/share/whisper/ggml-small.bin https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small.bin

우분투와 데비안은 한 줄을 친다. 처음 음성을 보낼 때 받아쓰기 모델을 내려받아서 첫 답이 늦다.

    sudo apt install ffmpeg pipx && pipx install openai-whisper

받아쓰기는 한 번에 5분까지 기다린다. 더 걸리면 멈추고 알려 준다. 1시간이 넘는 음성은 받아쓰지 않는다. 받은 모델을 지우려면 맥은 `~/.local/share/whisper`, 우분투는 `~/.cache/whisper` 폴더를 지운다.

## 기억

앞에서 나눈 말은 8,000자까지 기억한다. 사진과 파일은 여기에 넣지 않고 마지막에 보낸 것만 기억한다. 그래서 방금 보낸 사진을 이어서 물을 수 있고, 긴 파일을 보내도 앞의 말을 잊지 않는다. 새 사진이나 파일을 보내면 그 앞의 것은 잊는다.

Ollama 는 글이 길면 모델이 한 번에 읽는 길이(`num_ctx`)를 브릿지가 32,768 까지 늘린다. 늘릴 때 모델을 다시 올려서 그 답만 늦다. 그래도 넘치면 앞에서 나눈 말을 잊고, 잊었다고 알려 준다. LM Studio 는 모델을 불러올 때 정한 길이를 쓴다.
