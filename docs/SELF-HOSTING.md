# Independent service (Docker Compose)

The widget is framework-agnostic; the service is written in Python. The two communicate via HTTP on the host application's origin. Your Java, Node.js, PHP, .NET or Python app continues to run as before.

## Start

1. Copy `.env.example` to `.env` and fill `FEEDBACK_PUBLIC_ORIGIN` with the exact HTTPS application origin. Generate `FEEDBACK_GATEWAY_TOKEN` with `openssl rand -hex 32`. Keep both the gateway token and any OpenRouter key server-side. Set a separate port and compose project name for each application.
2. Optional: edit `deploy/targets.json` using the registry format in the widget guide (for predefined flags; free selection does not require a registry).
3. Run `docker compose up -d --build`. The service port is bound to host loopback and SQLite persists in its own named volume. This is not a public web server.
4. For an existing HTTPS host, route only the widget assets and public feedback API paths through your gateway. See the [nginx example](../deploy/nginx.example.conf); the gateway must enforce the application's access policy, strip client-provided gateway credentials, pass the real origin and host, apply request limits, and inject the private token. Do not expose internal host-adapter routes. For a containerized gateway, join a dedicated network and use the service DNS name instead of the loopback port.
5. Add the widget script once: `<script src="/src/feedback-widget.js" data-feedback-init defer></script>`. If desired, add registered flags. Use `data-feedback-anchor` on dynamic targets for stable selection.

The sample gateway is a routing template, **not** a complete authentication or TLS configuration. Do not expose the feedback API publicly until access controls and abuse limits are in place. Never forward application cookies or Authorization credentials into the feedback service.

### Optional assistance

- Server speech: set `FEEDBACK_LOCAL_ASR=1` and start the voice profile with `docker compose --profile voice up -d --build`. Whisper runs on a private network with no database, API credentials or external connectivity. The optional voice service and feedback service start with the same Compose command. The separated resource budgets protect feedback availability during CPU-intensive processing. Speech language defaults to automatic detection; set `FEEDBACK_WHISPER_LANGUAGE=pt` (or another Whisper language code) in .env to pin it. The model is loaded per request and released when it finishes; the reference configuration reserves 2 CPU threads and 1 GiB for speech, processing one audio job at a time. Recordings are limited to two minutes; inference has a 220-second deadline. Actual speed depends on the host CPU and load. Accepted jobs are independent of browser visibility; a restart interrupts active jobs. Temporary audio is deleted after processing, and logs record status and timing, not audio or transcript.
- Rewriting: set `FEEDBACK_REPORT_AI=1` and the optional private `FEEDBACK_OPENROUTER_KEY`. No paid fallback.
- Browser inference: optional experimental assets are not bundled in this Docker recipe. See BROWSER-ASR.md for a custom asset setup.

### Endpoints and data

Public gateway routes: GET /api/report-assist; POST /api/feedback; POST /api/report-assist/jobs (audio), POST /api/report-assist/jobs/rewrite (text), GET /api/report-assist/jobs/{id}, POST /api/report-assist/jobs/{id}/cancel. A resume token is required on job routes. The service's /health is a private readiness probe. The data volume belongs exclusively to the service. Do not run multiple service replicas against that SQLite file; use one instance per application.

A host with its own validated component metadata may explicitly enable `FEEDBACK_HOST_ADAPTER=1` and use the internal `/api/feedback/host` and `/api/report-assist/jobs/rewrite-host` API from its own trusted server only. The general widget never uses those routes. See [the contract](openapi.yaml).

For management, inspect SQLite through an authorized server-side connection; the service does not expose feedback records to browsers. Back up the SQLite database using a consistent SQLite backup; never delete the Compose volume to upgrade. The default reference demo (`python backend/server.py`) remains loopback-only and unchanged.
