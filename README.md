# Feedback First Kit

**v1.0.0**

[English](README.md) | [Português](README.pt-BR.md) | [← Back to portfolio](https://feliperamon123.github.io/)

A lightweight, self-hosted, open-source alternative to [Marker.io](https://marker.io/) for collecting feedback on individual parts of a web app, through free element or region selection, or optional predefined buttons. A report includes the component's identity, reviewed text and an optional screenshot, so developers can understand what the feedback refers to.

![Feedback First Kit demonstration](docs/assets/overview-en.gif)

[Portuguese GIF](README.pt-BR.md) · [Run locally](#quickstart) · [Install in your app](#integrate-into-your-app) · [Instructions for coding agents](docs/AGENT-INTEGRATION.md)

## Why

I built this kit to make feedback part of the development cycle: ship early, collect precise feedback and use it to guide the next iteration. I wanted a small, voice-first tool that works with my own applications and AI coding agents.

- Record voice feedback, attach reference images and optionally turn informal speech into a clear report with AI.
- Collect feedback from users or during your own testing, using free selection or predefined flags to guide reviewers to specific elements.
- Submit without requiring a name or email in the feedback form.
- Run independently with Docker Compose, using your own SQLite database and any web backend, or integrate directly with Python.

[Marker.io](https://marker.io/) and [SitePing](https://github.com/siteping/siteping) are useful references for visual feedback. This kit is an independent implementation with a different emphasis: lightweight, voice-first feedback for rapid iteration and AI-assisted development.

## Examples

Try the three fictional demos locally, without an account or API key.

### 1. Free selection via widget

Let users click an element or drag to select any area of the app, such as a dashboard chart or a store's purchase button.

![Free selection in a dashboard and online store](docs/assets/free-feedback-en.gif)

### 2. Guided feedback via predefined flags

Place feedback buttons next to the items you want users to evaluate, such as tracks in a music recommender.

![Feedback on a recommended track using a predefined flag](docs/assets/music-feedback-en.gif)

**Human review of AI outputs:** use flags to review AI-generated classifications or ML recommendations at scale. Item-level feedback can inform:

- LLM prompt refinement.
- Evaluation datasets.
- Labeled training data, after review.

The kit collects feedback; it does not retrain models automatically.

See the [targeting modes](docs/WIDGET.md#two-targeting-modes) for stable component IDs and setup.

## Capture and review

The web component allows text and optional images. With the optional adapters configured, voice is transcribed by a private Whisper sidecar and text can be rewritten through OpenRouter. Users review the text before sending; the AI does not submit or decide which change to implement. The bilingual video is an illustrated workflow; the interactive reference UI supports English and Brazilian Portuguese. Speech detection is multilingual and AI rewriting preserves the report language. Browser transcription is an opt-in experimental provider; the default remains server-side. See [browser configuration and trade-offs](docs/BROWSER-ASR.md).

## Architecture

![Architecture: free selection or flags, reviewable dialog, optional Whisper and OpenRouter assistance, feedback API, SQLite and authorized developer or agent access.](docs/assets/architecture-en.png)

## Quickstart

Python 3.12 is recommended for the reference server. From this repository:

```bash
python -m venv .venv
# Activate the virtual environment for your OS.
pip install -r requirements.txt
python backend/server.py
```

Open http://127.0.0.1:8000. The server binds only to loopback. No SQL account is needed: SQLite stores submissions in a local file. The audio and rewriting adapters are opt-in; the default example does not make calls to external providers.

Do not expose the local example to the internet.

## Self-host as an independent service

Recommended for integrating with an existing web app, regardless of backend language.

```bash
cp .env.example .env
# Set FEEDBACK_PUBLIC_ORIGIN and a random FEEDBACK_GATEWAY_TOKEN.
docker compose up -d --build
# Optional voice: set FEEDBACK_LOCAL_ASR=1, then:
docker compose --profile voice up -d --build
```

Configure your same-origin authenticated gateway using the [Docker Compose and gateway guide](docs/SELF-HOSTING.md), then install the widget. The voice profile adds a private CPU-intensive Whisper sidecar, not a second public service.

## Integrate into your app

### 1. Widget (recommended)

Copy `src/` into a directory served by your own web app (for example, `/feedback/`). Add this script once:

```html
<script src="/feedback/feedback-widget.js"
        data-feedback-init
        data-feedback-namespace="my-app"
        defer></script>
```

The widget loads the dialog and styles and enables free selection: click an element or drag a rectangle across an area. Use `data-feedback-anchor` for stable IDs on dynamic items. For guided feedback, add buttons with `data-feedback-target` and a registered backend ID. No per-flag JavaScript is needed.

### 2. Direct integration (advanced)

To build your own controls, use the `<report-composer>` element and its `.open()` method. The [integration guide](docs/INTEGRATION.md) shows the HTML and submission adapter.

### Interface language

By default the widget follows `<html lang>`: Portuguese selects Brazilian Portuguese and everything else falls back to English. Override the installation script with `data-feedback-locale="pt-BR"` or `data-feedback-locale="en"` (or `locale` in the JavaScript initializer). This affects the widget UI only, not the language of the feedback or transcription. See the [language configuration](docs/WIDGET.md#interface-language).

### Backend and optional features

The widget expects same-origin backend routes at `/api/feedback` and `/api/report-assist` (HTTPS or localhost). In direct integration, supply your own submission and optional assistance adapters. A Python/SQLite reference server is included for local testing. In production, integrate the host app's authentication, authorization, rate limits and persistence.

- Text and images: no AI key required.
- Voice: optional local Whisper service, isolated from database and credentials; no API key required. One Docker Compose command starts the full stack.
- AI rewrite: private OpenRouter server key, a fast no-thinking route followed by latency-prioritized eligible free routes if needed, and a zero-price ceiling. The 30-second local deadline preserves the original if exceeded. No paid fallback.

See the [widget guide](docs/WIDGET.md) and the [integration guide](docs/INTEGRATION.md) for configuration and limits.

## Repository

- `src/`: web component, style tokens and resumable client adapter.
- `backend/`: local Python + SQLite reference server, image normalization and optional ASR/AI adapters.
- `examples/`: fictional dashboard, shop and recommendation interface.
- `docs/`: integration, architecture, agent instructions and illustrated media.
- `tests/`: checks for the local reference server and browser regression.

## Validation

See [validation and current limits](docs/VALIDATION.md) and [how to run the tests](CONTRIBUTING.md).

## Limitations

- The default form does not request identity, but this is not a guarantee of anonymity: feedback content, target metadata, timestamps and host logs can identify someone.
- Voice consumes host CPU and RAM; the reference voice service handles one job at a time. Concurrent demand may require more resources. Browser inference is optional and experimental.
- Free OpenRouter routes have quotas and availability limits; text remains editable without AI.
- Web apps only; not a native mobile SDK. No automatic screenshot capture or session replay.
- Region coordinates describe the viewport at selection time and may not identify the same area after layout changes.
- Draft restoration is time-limited and local to the browser; attachments need to be selected again after a full reload.
- Accepted jobs continue while the server is running. A restart interrupts active jobs; audio upload interrupted before acceptance is not recoverable.
- The demo is single-user and local, not a production-ready public feedback endpoint. Agent triage and implementation require additional integration.

## License

MIT for the original code and documentation. See [LICENSE](LICENSE) and [third-party notices](docs/THIRD-PARTY.md). Third-party software, models and hosted services retain their own terms.

