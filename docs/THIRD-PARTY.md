# Third-party notices
The repository contains original adapter code and a build recipe, not third-party model weights or built binaries.
- [Whisper.cpp](https://github.com/ggml-org/whisper.cpp/blob/master/LICENSE): MIT; recipe pins v1.8.3 and a source hash. Preserve upstream notices.
- [Whisper code and weights](https://github.com/openai/whisper): MIT upstream. Quantized weights obtained separately from [the model repository](https://huggingface.co/ggerganov/whisper.cpp); verify its distribution metadata/hash.
- [FFmpeg](https://ffmpeg.org/legal.html): LGPL/GPL depending on the distribution build; check exact binary configuration and distribution obligations before shipping an image.
- [Pillow](https://github.com/python-pillow/Pillow/blob/main/LICENSE): upstream HPND/PIL license; installed via pip, not vendored.
- Python, Debian packages, Docker runtime and browser have their own licenses. OpenRouter and each hosted model have separate service terms and quotas.
