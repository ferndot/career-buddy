# ADR-0012: Sites: GrapesJS core as the site editor

## Status
Proposed (PRD-0002; supersedes, for Sites, the GrapesJS note in `docs/project/product/plan-v2.md` line 307)

## Context
Sites need a full-page visual editor so a job seeker can edit pages without writing HTML. `plan-v2.md` line 307 says GrapesJS (BSD-3) "was accepted later for the Edit step, vendored and locked to ATS-safe blocks". That note is about the documents Edit step; no ADR recorded it, and it does not describe how Sites use the editor. GrapesJS also sells a commercial Studio SDK, which is not BSD-3.

## Decision
1. The site editor is `grapesjs` core (BSD-3) plus `grapesjs-blocks-basic`. The Studio SDK is not used.
2. It is lazy-loaded with `React.lazy`, so its bundle loads only when the editor opens. WEB-001 checks two things before it can be done (PRD-0002 Q2): the installed `grapesjs` and `grapesjs-blocks-basic` packages declare `BSD-3-Clause` in their `package.json`; and the production build puts GrapesJS only in a lazy chunk, never in the main entry chunk. WEB-001 records the gzip size of the editor chunk; there is no size cap, since the chunk loads only in the editor.
3. Each saved version stores three things: `project` (`getProjectData()`), `html` (`getHtml()`) and `css` (`getCss()`). The backend cannot run GrapesJS, so it exports from `html` and `css`.
4. Load uses `loadProjectData(project)` when present, otherwise `setComponents(html)` and `setStyle(css)`. AI-made versions have no `project`.
5. GrapesJS sits behind an `EditorHandle` interface (`GrapesCanvas.tsx`), so Vitest tests run against a fake handle and Playwright (ADR-0006) runs against the real editor.
6. Before the AI tab is built, a WEB-001 spike confirms that `data-block-id` attributes survive the GrapesJS round trip (PRD-0002 R3). If they do not, WEB-007b and WEB-008 stop until ADR-0014 names another id scheme.
7. Same-origin canvas without a CSP (PRD-0002 R1): AI-written HTML is rendered and sanitized on the server (ADR-0014); history previews use an `<iframe sandbox>` without `allow-scripts` or `allow-same-origin`. A CSP is a follow-up task outside PRD-0002.

## Consequences
- Positive: a mature open-source editor with device preview, block and style managers.
- Negative: every version stores the content twice (project JSON and HTML/CSS).
- Negative: the canvas is a same-origin iframe and the app has no CSP. Server-side sanitizing and sandboxed history previews are required (PRD-0002 R1).
- Risk: if block ids do not survive the round trip, the block-level AI tools in ADR-0014 need another id scheme.
