FROM debian:bookworm-slim AS compiler
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl cmake g++ make && rm -rf /var/lib/apt/lists/*
WORKDIR /build
RUN curl -fLsS 'https://codeload.github.com/ggml-org/whisper.cpp/tar.gz/refs/tags/v1.8.3' -o source.tar.gz \
 && echo '870ba21409cdf66697dc4db15ebdb13bc67037d76c7cc63756c81471d8f1731a  source.tar.gz' | sha256sum -c - \
 && tar -xzf source.tar.gz --strip-components=1 \
 && cmake -S . -B out -DCMAKE_BUILD_TYPE=Release -DWHISPER_BUILD_TESTS=OFF -DWHISPER_BUILD_EXAMPLES=ON -DWHISPER_BUILD_SERVER=OFF -DGGML_NATIVE=OFF -DBUILD_SHARED_LIBS=OFF \
 && cmake --build out --target whisper-cli -j 2 \
 && curl -fLsS 'https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small-q5_1.bin?download=true' -o model.bin \
 && echo 'ae85e4a935d7a567bd102fe55afc16bb595bdb618e11b2fc7591bc08120411bb  model.bin' | sha256sum -c -

FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY --from=compiler /build/out/bin/whisper-cli /usr/local/bin/whisper-cli
COPY --from=compiler /build/model.bin /models/ggml-small-q5_1.bin
COPY report_asr/server.py audio_feedback.py ./
ENV PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
EXPOSE 8079
CMD ["python","-u","server.py"]
