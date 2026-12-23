#!/usr/bin/env sh
# Run from repo root. Optional: no downloads for the default server mode.
set -eu
dest="src/browser-asr"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
npm install --prefix "$tmp" --ignore-scripts --no-audit --no-fund @huggingface/transformers@3.8.1
mkdir -p "$dest/models/Xenova/whisper-small/onnx"
dist="$tmp/node_modules/@huggingface/transformers/dist"
for f in transformers.min.js ort-wasm-simd-threaded.jsep.mjs ort-wasm-simd-threaded.jsep.wasm; do cp "$dist/$f" "$dest/$f"; done
cp "$tmp/node_modules/@huggingface/transformers/LICENSE" "$dest/TRANSFORMERS-LICENSE"
model="https://huggingface.co/Xenova/whisper-small/resolve/2d67713f236afa48a18992566e7647f6ca848e13"
for f in config.json tokenizer.json tokenizer_config.json preprocessor_config.json generation_config.json onnx/encoder_model_quantized.onnx onnx/decoder_model_merged_quantized.onnx; do
  curl --fail --location --silent --show-error "$model/$f" -o "$dest/models/Xenova/whisper-small/$f"
done
(cd "$dest/models/Xenova/whisper-small" && sha256sum -c <<'HASHES'
5a6429d21d7a3379dd0861b74510f9f7076f32b563bffc9fcb072482d55ab3be  config.json
27fc476bfe7f17299480be2273fc0608e4d5a99aba2ab5dec5374b4482d1a566  tokenizer.json
2a4c4281cf9f51ac6ccc406fdc711a087afe6530f671fa7b80953edc498275ce  tokenizer_config.json
a6a76d28c93edb273669eb9e0b0636a2bddbb1272c3261e47b7ca6dfdbac1b8d  preprocessor_config.json
0b7407a4e53a677f826e03c75d409e6f830663932bf43dda3b08c5efa2223279  generation_config.json
969f5ac12974340386bf7a02ea6626003e5e2dee396ffc6ab0eec282bf55ba06  onnx/encoder_model_quantized.onnx
fcfc6100dc7339e7507e10f8b274350be7c4f8d8b575f0293f94cc0e156d6d24  onnx/decoder_model_merged_quantized.onnx
HASHES
)
curl -fsSL "$model/README.md" -o "$dest/MODEL-CARD.md"
curl -fsSL https://raw.githubusercontent.com/microsoft/onnxruntime/main/LICENSE -o "$dest/ONNXRUNTIME-LICENSE"
printf '%s\n' 'Browser ASR assets prepared; serve src/browser-asr/ over HTTPS with cacheable model/runtime files.'
