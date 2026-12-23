# Visual feedback widget

One launcher enables free selection. Predefined flags guide users to specified targets. The two modes can coexist. The demo uses free selection on the dashboard and shop and predefined flags on the music recommendations. A direct composer example is available at `/flags`. No name or email is requested.

## Install once

Copy the files in `src/` to a directory served by your own web app. Add one same-origin script tag:

```html
<script src="/feedback/feedback-widget.js"
        data-feedback-init
        data-feedback-namespace="my-app"
        defer></script>
```

The entry loads its own locale dictionary, composer, client adapter and isolated styles relative to its URL. Default API endpoints: `/api/feedback` and `/api/report-assist`. They still need a backend, HTTPS (or localhost), authorization and persistence. A static hosting service cannot save shared feedback by itself. Never place OpenRouter or administrative secrets in the browser.

For custom route prefixes, use `data-feedback-endpoint="/my/api/feedback"`, `data-feedback-assist="/my/api/report-assist"`. Set `data-feedback-selection="false"` or `data-feedback-launcher="false"` for an explicit-button-only installation; set `data-feedback-flags="false"` to disable explicit-button delegation.

For programmatic initialization, omit `data-feedback-init` and call from an external same-origin script:
```js
const widget = await initFeedbackKit({
  namespace: "my-app",
  locale: "auto",
  endpoint: "/api/feedback",
  assistEndpoint: "/api/report-assist",
  getViewId: () => "inventory", // stable route/business name, not personal data
  onSent: (context) => console.log("Report saved", context.reportId),
});
```

Voice transcription defaults to the server. For opt-in browser inference and explicit fallback, see [browser speech transcription](BROWSER-ASR.md).

The widget is a singleton for a document. It uses a Shadow DOM for its launcher and composer; explicit CSS variables `--ff-surface`, `--ff-ink`, `--ff-muted`, `--ff-border`, `--ff-inset`, `--ff-accent` are optional form theme tokens. The widget supports English and Brazilian Portuguese. Report language is independent of interface language.

## Interface language

The default `locale: "auto"` resolves the host document's `<html lang>` at initialization: Portuguese tags (e.g. `pt` or `pt-BR`) select Brazilian Portuguese; other or missing tags fall back to English. Override it with `data-feedback-locale="pt-BR"` or `data-feedback-locale="en"` on the script tag, or `locale: "pt-BR"` / `locale: "en"` in `initFeedbackKit`. No dictionary or backend changes are needed. For a language switch after initialization, close any open report, destroy the widget and initialize it again with the new locale. Host-authored flag text/ARIA labels remain your application's responsibility. Audio transcription and AI rewriting preserve the report language independently.

## Two targeting modes

- **Free selection:** click or tap the launcher, choose an element (tap/click) or press and drag to draw a region, then send. The target is frozen on selection so the later submit does not depend on where the pointer moved. An unmarked element uses a bounded structural locator and a generated ID. The view defaults to a hash of the path (no queries or fragments; no raw pathname). Supply a stable, non-sensitive `getViewId` for long-lived dynamic routes. Automatic IDs identify a structural slot, not a business object: reordering can change an item’s ID, and another item in the old slot can receive the same ID. For lists that sort, filter or refresh, use a unique stable named anchor on each logical item; canvas/SVG selection is of the element as a whole, not a rendered data point. Iframe contents and shadow-root internals are not supported.
- **Region gesture:** while free selection is active, press and drag with mouse or touch for at least 10 CSS px in both dimensions. A rectangle previews the selection and the existing dialog opens once when released. The existing locator describes a contextual common ancestor when possible, otherwise the available start/end element or page root for a broad region; viewport coordinates describe the selected area and not a persistent business ID. Escape or the launcher cancels selection. Normal page scrolling works when selection is inactive.
- **Named anchor:** optional explicit stable business ID on a component; the named ancestor is used when selecting inside it. Recommended for repeated or dynamic content, e.g. a specific recommended track. The anchor is invisible; use the track’s stable ID rather than its position or label, and keep it unique within the project.
```html
<article data-feedback-anchor="track.123">…</article>
```
- **Explicit flag/trigger:** optional button linked to a registered component. No extra per-button JavaScript.
```html
<button type="button" data-feedback-target="track.123"
        aria-label="Feedback on this track">⚐</button>
```
- A native button with an accessible label also makes a specific static target reachable with Tab and Enter/Space. Free selection supports keyboard activation on focusable elements; it does not make every static element focusable. A named anchor and a flag can share the same registered component ID, so both paths identify the same item.
- Add `data-feedback-ignore` to any area not eligible for automatic selection. The widget never copies visible text, HTML, query strings, or automatically captures a screenshot. Users can attach their own image. No target metadata is printed in the form by default.

## Backend reference

Python `backend/server.py` is intentionally local-only, with a SQLite database. Its options endpoint advertises `visualSelection`, `attachments`, `transcribe`, `rewrite`, and `resumable`. Enable/disable visual selection using `FEEDBACK_VISUAL_SELECTION=1/0`. Set `FEEDBACK_REVISION` for deployed app version. Optional `FEEDBACK_TARGETS_FILE` points to your JSON registry:
```json
{"track.123":{"viewId":"recommendations","instanceId":"track-123","description":"Recommended music track"}}
```

The `reports` table stores each report; `report_targets` stores inert structural locator, selection view and optional anchor on new visual reports, joined by report ID. The optional `selection.region` JSON contains integer `x`, `y`, `width`, `height`, `viewportWidth`, `viewportHeight`, `scrollX`, `scrollY` in CSS pixels. The top-left rectangle coordinates are viewport-relative; scroll coordinates record the document's scroll offset. Bounds must fit the viewport (maximum 32,768 px per dimension; scroll offsets within ±10,000,000 px). Region records are stored separately in `report_regions(id, region)`, linked to `report_targets.id`. Existing reports and targets remain unchanged. The server validates format and recomputes unnamed selection IDs. This metadata is not evidence of authorization or a DOM selector to be executed automatically. In production use the host application's authenticated write routes, per-user/project rate limits, session-specific draft namespaces, and a persistent database volume; do not expose the local demo server.

For lower-level integration, the initializer wraps `openFeedbackReport`. Audio transcription uses the existing private Whisper sidecar; optional rewrite uses existing OpenRouter opt-in and free routes. See [integration guide](INTEGRATION.md). The selection and isolated UI are independently implemented in this project; [SitePing](https://github.com/siteping/siteping) was a design reference for the selection mode, semantic anchors and CSS isolation. No SitePing source has been copied.

## Limits

No automatic image capture. Region geometry is approximate after scrolling within nested containers or changes to viewport, zoom, responsive layout or DOM; manual image attachment remains available. No claim of universal DOM identity across deployments; use explicit IDs where exact identification matters. Do not use a user identifier inside a structural anchor by default. On anonymous/public applications use appropriate access and rate-limit policies. The widget stops ordinary click/keyboard activation while selection is active; custom handlers registered earlier or outside normal DOM propagation may need a host-specific integration. Production audio, AI and auth need separate end-to-end verification.

