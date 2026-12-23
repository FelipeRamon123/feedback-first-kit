# Browser speech transcription (experimental)

The default remains the server-side Whisper.cpp sidecar: no browser model download, predictable shared execution, and server jobs can continue while the page is closed. The optional browser provider runs Whisper Small in a module worker with [Transformers.js 3.8.1](https://huggingface.co/docs/transformers.js) and ONNX Runtime Web CPU/WASM, using the pinned [quantized model](https://huggingface.co/Xenova/whisper-small/tree/2d67713f236afa48a18992566e7647f6ca848e13). No API key or paid service is needed for transcription in either mode. Text rewriting is separate.

## Configure

Prepare optional model/runtime files once on your development machine or deployment host (Node.js/npm, curl and sha256sum):

```sh
sh scripts/prepare-browser-asr.sh
```

Copy the complete `src/` folder, including the generated `browser-asr/` assets, to your application's static asset directory. The generated files are ignored by Git and are not bundled with the kit. Serve them over HTTPS (localhost is also supported), as same-origin assets; use the proper JavaScript and WASM MIME types. Preserve the current app's CSP and add `'wasm-unsafe-eval'` to its script-src only for deployments enabling browser ASR. Allow same-origin workers (and blob workers when required by the runtime). For multithreaded WASM, enable COOP `same-origin` and COEP `require-corp` only after checking compatibility with embedded content and resources. Without isolation the worker uses one thread; isolated contexts use up to four. The model and runtime are served by your own static host, not downloaded from a third party by the end user.

Select one of the following configurations (programmatic initialization or equivalent script attributes):

```js
// Unchanged default
await initFeedbackKit({transcriptionMode: 'server', transcriptionFallback: 'off'});

// Server primary; local browser offered if server fails
await initFeedbackKit({transcriptionMode: 'server', transcriptionFallback: 'browser'});

// Browser primary; server offered if browser fails
await initFeedbackKit({transcriptionMode: 'browser', transcriptionFallback: 'server'});
```

```html
<script src="/feedback/feedback-widget.js" defer data-feedback-init
  data-feedback-transcription="server"
  data-feedback-transcription-fallback="browser"></script>
```

Fallback is **off by default**; retry the original provider first, preserving the audio on ordinary failures. Both configured fallback directions are **explicit user choices**. The browser does not automatically download the model after a server error. If the user selects the server after a local failure, the retained audio is uploaded to the host's configured transcription API; there is no silent audio transfer. Browser mode without fallback can be selected with `transcriptionFallback: 'off'`.

### Run the local reference demo

Prepare assets as above, then run `FEEDBACK_BROWSER_ASR=1 python backend/server.py` (set `FEEDBACK_LOCAL_ASR=1` as usual if the private server-side Whisper sidecar is also running). Open:

- `http://127.0.0.1:8000/browser-asr` (browser primary, server explicitly available only if configured).
- `http://127.0.0.1:8000/browser-asr-fallback` (server primary, browser fallback).

The normal `/` demo is unchanged. No browser ASR routes or additional CSP permissions are enabled unless the environment flag is set. The reference server is local-only; integrate the routes in your own authenticated backend before public deployment.

## Trade-offs and test evidence

- First local use can download approximately **260 MiB** (model weights, tokenizer and runtime). Subsequent recordings reuse the loaded worker and browser cache when available; storage can be cleared or evicted. Do not enable it by default for occasional visitors or metered connections.
- The current experimental worker uses multilingual automatic language detection, CPU/WASM, up to 120 seconds per recording. No real-time streaming or WebGPU claim is made.
- Browser inference keeps the raw audio on the device. The reviewed text and optional image still go to the feedback backend on explicit submission. Local browser jobs cannot guarantee continuation during tab closure, browser suspension, memory pressure or OS termination. Server mode retains its existing resumable jobs. An interrupted local recording may need to be recorded again.
- Browser compatibility, CPU/RAM, battery, cache, mobile performance and longer speech accuracy require device-specific validation. Do not treat the sample below as a universal benchmark.
- Controlled Chromium/Linux tests with public synthetic Portuguese recordings: Whisper.cpp Q5_1 demo: 6.7 s audio in 29.8 s (2 threads), 26.2 s (8 threads); Transformers.js q8: same clip in 9.9 s inference; 53.6 s of varied concatenated samples in 28.4 s, plus 3.7 s initial model load from a local HTTP host. A repetitive stress sample was deduplicated by the recognizer, illustrating transcription limitations. These are functional/latency checks, not a word-error-rate or mobile benchmark.
- Integration test: the reference widget transcribed a supplied Portuguese audio fixture in the browser, made zero audio POSTs, and saved the reviewed text in SQLite under `dashboard.summary`. The standard server route did not expose optional assets. With simulated provider failures, each configured fallback remained explicit and made no request until selected. Physical microphone and Android validation remain pending.
- The browser is a way to distribute processing, not necessarily a speed upgrade. The default server is preferable unless the measured deployment workload justifies browser mode.

The model is from the Whisper family (Apache 2.0 model card); Transformers.js is Apache 2.0 and ONNX Runtime is MIT. The preparation script pins the Transformers.js package and model revision, verifies downloaded model SHA-256 hashes and stores upstream notices. Review third-party licenses before redistributing generated assets. No model binaries are included in Git.
