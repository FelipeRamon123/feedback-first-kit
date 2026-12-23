# Validation

The reference implementation uses isolated, reproducible integration tests. See [CONTRIBUTING](../CONTRIBUTING.md) for the commands and dependencies. No live provider keys are needed for the software tests.

| Check | What it verifies |
| --- | --- |
| HTTP and service | Component IDs, attachment normalization, request validation, duplicate handling, origin and gateway authorization, persistence after restart |
| Browser and widget | Direct composer, widget entry, host-style isolation, draft restoration, text and images, mobile touch emulation |
| Independent host fixture | The widget is installed by one script on a standalone synthetic task board; native actions still work before and after feedback. Distinct targets and image persistence are checked. |
| Identity and region | Stable IDs after sorting, keyboard-accessible flags, click/drag selection, geometry and legacy migration |
| Multimodal and rewrite UI | Real browser recording with controlled assistance responses; review, submit, retry and preserve the original |
| ASR timeout and rewrite latency | Controlled timeout, cancellation, quota, fallback and bounded requests; no live inference |
| Locale | English and Brazilian Portuguese labels, accessibility, automatic detection and override, Portuguese error/retry/audio and persistence, independent report language |
| Evaluation metrics | Known reference speech and reports; word error rate and latency measurement, term checks and human review |

The browser tests use Chromium touch emulation, not physical Android. CI builds the self-hosted Docker stack and exercises its private Whisper sidecar with synthetic reference speech. See the Actions run for the actual outcome; successful mock responses are not evidence of real model quality. Live OpenRouter evaluations are opt-in and never run in CI. Free routes are subject to provider availability. Reference demos are not production authorization; configure the host gateway as documented.

### Speech evaluation limits

The Portuguese eSpeak fixture can trigger repetitive output with automatic language detection. The fixed `FEEDBACK_WHISPER_LANGUAGE=pt` setting resolved this on that fixture. Two human-recorded reference phrases from the [TTS-Portuguese Corpus](https://edresson.github.io/TTS-Portuguese-Corpus/) (phrases 1 and 14, Casanova et al., CC BY 4.0) were correctly transcribed in both modes. This small comparison is not an accuracy guarantee. For a known single-language deployment, explicitly setting its language may help with atypical speech. Keep the automatic mode for multilingual use; results are always reviewed before submission.

The GIFs illustrate the workflow. The widget supports English and Brazilian Portuguese, while reports retain their original language.
