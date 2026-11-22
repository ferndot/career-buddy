---
id: '0003'
title: Career MCP server and chat client
status: Idea
created: 2026-11-19
target_persona: Job seeker
component: mcp
---

# PRD-0003 — Career MCP server and chat client

Status: Idea

## Who this is for

- **Job seeker**: wants to work with their career facts and documents from an AI client they already use, such as a desktop chat app or a coding assistant, as well as from the in-app chat.
- **Riley — The Human Developer**: wants one tool surface to test and maintain, not two.

Personas: `docs/project/user_stories/PERSONAS.md`.

## What the person cannot do today

- Career facts and documents can only be reached through the web app and its chat.
- The in-app chat has 14 fact tools (`application/chat_tools.py`). It cannot import sources, write documents, manage saved documents, or change writing settings.
- The chat's tools and the web routes are two separate surfaces over the same services.

## What good looks like

1. **One tool surface**: a local MCP server (stdio) exposes the whole app except LLM connections and keys.
2. **Same tools everywhere**: the in-app chat is an MCP client of the same server, using an in-memory transport. It gets the same tool list, including document tools.
3. **Writes are reviewable**: every write tool has a dry run that returns the change in words and applies nothing. The in-app chat shows that text on its approval card, then applies on approval. External clients use their own permission prompts, guided by MCP tool annotations.
4. **Safe sharing**: the stdio server and the web app can run at the same time on one data directory without losing or hiding each other's changes.
5. **Extractable chat**: the chat engine is a package with no career imports, so it can be published as open source later.
6. **Screen-aware chat**: the chat knows which screen the person is on and prefers that screen's tools, without hiding any.

## What this does not do

- No tools for LLM connections, providers, keys or the active connection. No tool returns a key, a key hint or a connection URL.
- No network transport for MCP (no HTTP or SSE). stdio only, plus in-memory inside the app.
- No new app features. Each tool calls an existing service.
- No change to the approval rules of the in-app chat: every write still waits for the person.
- No hiding of tools by screen. The screen only adds a line to the system prompt.
- No finer-grained screen context than the screen and the open document or site id.

## What it does

### Tools

Existing tool names, argument schemas and result texts are kept exactly, because the chat tests check them. "Kind" maps to annotations:
- **read**: `readOnlyHint: true`
- **add**: `readOnlyHint: false`, `destructiveHint: false`
- **change**: `readOnlyHint: false`, `destructiveHint: true`

"Open" sets `openWorldHint: true`: the tool calls the connected model or the network.

| Tool | Area | Kind | Open | Backed by |
|---|---|---|---|---|
| `find_facts`, `get_position`, `list_skills`, `get_relationships`, `list_merges` | facts | read | | `ChatTools` (unchanged) |
| `get_overview` | facts | read | | `ChatTools.context()` (the chat's starting context) |
| `get_graph`, `get_profile`, `list_duplicates` | facts | read | | `CareerQueries` |
| `list_templates` | facts | read | | `TEMPLATES`, as `GET /api/templates` |
| `add_fact`, `add_relationship`, `dismiss_duplicate` | facts | add | | `ChatTools` / `EditService` |
| `edit_fact`, `delete_fact`, `merge_facts`, `unmerge_fact`, `remove_relationship` | facts | change | | `ChatTools` |
| `list_sources` (shape unchanged: `source`, `facts`, `status`), `get_source` (full record) | sources | read | | `CareerQueries` |
| `import_text`, `import_file`, `reindex_source` | sources | add | yes | `ImportService` |
| `remove_source` | sources | change | | `ChatTools` |
| `fetch_job_posting` | sources | read | yes | `JobLinkFetcher` (returns posting text; does not import facts; keeps its refusal of loopback and private addresses, so it cannot reach the app's own API) |
| `preview_document`, `check_document`, `render_document`, `export_resume` | documents | read | | `DocumentService` |
| `suggest_rewordings`, `generate_document`, `analyze_fit` | documents | read | yes | `DocumentService`, `DocumentGeneration`, `CareerQueries.fit` |
| `list_saved_documents`, `get_saved_document`, `download_saved_document` | saved | read | | `SavedDocuments` |
| `save_document` | saved | add | | `SavedDocuments.save` |
| `regenerate_saved_document` | saved | change | yes | `SavedDocuments.regenerate` |
| `delete_saved_document` | saved | change | | `SavedDocuments.delete` |
| `get_writing_settings` | writing | read | | `WritingRulesStore` |
| `set_writing_rules` (empty list resets) | writing | change | | `WritingRulesStore.save` |
| `set_strictness` | writing | add | | `WritingRulesStore.set_strictness` |

`idempotentHint: true` on `set_writing_rules`, `set_strictness`, `dismiss_duplicate`.

### Results

- A read returns JSON text, shaped like the matching HTTP route, trimmed where the route returns layout data. For example, `preview_document` returns `lines` and `ats`.
- A failure is an MCP error result whose text starts with `Failed:`. Known errors keep their safe messages, as the HTTP handlers do. Any other exception gives a generic line, never the raw text, as in `jobs.user_message`.
- Files (`render_document` docx and pdf, `download_saved_document`) are embedded resources with base64 data, a MIME type and a file name. Markdown, HTML and text come back as text.
- In the in-app chat, a file is shown to the model as a one-line note (name, type, size), never as base64. Downloads stay on the Documents screen.

### Dry run

- Every write tool takes `dry_run: boolean = false`.
- A dry run runs the same checks as a real call, writes nothing, makes no model call and uses no network. It returns the change in words. For example, `edit_fact` returns `Position 'Senior Engineer': title 'Senior Engineer' -> 'Staff Engineer'`.
- A real call returns `Changed: <the same words>`. A write that creates something adds a second line of JSON with the new id. Existing tools keep their exact current text.
- Writes that need the model (`import_*`, `reindex_source`, `regenerate_saved_document`) describe what they will do, not the model's output.

### In-app chat

- The chat engine moves to `src/career_buddy/chat/`, which imports nothing from `career_buddy` outside itself.
- Per request, the chat opens an in-memory MCP session to the career server. The server is built over the web process's live `App`.
- The chat lists the server's tools and removes `dry_run` from the schemas the model sees. Approval is decided by annotation: a tool without `readOnlyHint: true` needs approval.
- For a write, the chat calls it with `dry_run: true` and ends the run with an AG-UI interrupt carrying that text. After approval, it calls the tool again with `dry_run: false`. A declined write gives `Declined by the user.` The approval card stays in LangGraph.
- The frontend sends `forwardedProps.route` (the current path) with each run. The server checks it against the app's routes and adds one line to the system prompt, for example `Screen: Documents. Prefer the document and saved-document tools.` An unknown or missing route adds nothing.

### Stdio server

- `career-buddy mcp` (and `python -m career_buddy.mcp_server`) runs the server on stdio over `CAREER_BUDDY_DATA`.
- Logs go to stderr only.
- Imports and reindexes wait for their job and send MCP progress notifications.
- The server rebuilds its `App` when the active LLM connection changes, as the web app does.

## Checkable Outcomes

1. `tools/list` on the stdio server returns every tool in the table, each with annotations. No tool name, description or schema mentions connections, providers or keys.
2. After a key is saved through `/api/llm/connections`, no MCP tool result contains the key or its hint.
3. Every write tool called with `dry_run: true` leaves `GET /api/facts`, `GET /api/sources`, `GET /api/saved-documents` and `GET /api/writing/rules` unchanged. It returns the same words that the real call returns after `Changed: `.
4. A fact added through the stdio server shows in `GET /api/facts` of a web app already running on the same data directory, without a restart, and the reverse is true too.
5. Two concurrent reindexes of one source, one per process, give one run and one `Failed:` that the source is busy.
6. `tests/test_chat_api.py`, `test_chat_writes.py` and `test_chat_merges.py` pass with no edits after the chat becomes an MCP client.
7. The model request from `POST /api/chat` lists the same tools as `tools/list` (without `dry_run`), on every screen.
8. A chat run with `forwardedProps.route: "/documents"` sends a system message containing `Screen: Documents` and naming the document tools as preferred.
9. An automated test fails if any module under `src/career_buddy/chat/` imports `career_buddy` outside that package.
10. `uv run spec-ops health` reports 0 violations and 0 warnings, and the new pure modules reach at least 80% mutmut kill score.

## Backlog

Each slice is `target_bc: mcp`, cites PRD-0003 and ADR-0015, and is governed by ADR-0003, ADR-0006, ADR-0007 and ADR-0010. Every file stays under 400 lines (the health warning line).

### Prerequisites

| ID | Artifact |
|---|---|
| MCP-000a | This PRD shaped and accepted. ADR-0015 accepted. |
| MCP-000b | Owner answers on ADR-0014 point 1. MCP-007 and MCP-008 implement the generic toolset that WEB-007a planned (see ADR-0015). |

### Slices

| ID | Slice | New modules | Changed files | Story |
|---|---|---|---|---|
| MCP-001 | **(a) Skeleton and reads.** Add the `mcp` dependency. Add the stdio entry, the table-driven tool registry and the server. Read tools for facts, graph, profile, duplicates, templates and overview. Each request first projects events other processes appended (log tail). Key-exclusion check. | `mcp_server/__init__.py`, `__main__.py`, `server.py`, `registry.py`, `fact_tools.py`; `tests/mcp_support.py` | `pyproject.toml`, `uv.lock` (`mcp`; `also_copy` += `src/career_buddy/mcp_server`); `__init__.py` (`mcp` subcommand); `adapters/storage/jsonl_event_log.py` (`tail()`; replay and tail ignore an unfinished last line); `composition.py` (`App.refresh()`) | US-0010 |
| MCP-002 | **(b) Writes, dry run and annotations.** Fact write tools and `dismiss_duplicate`, with `dry_run` and annotations. Locked appends. The web app catches up on each `/api/*` request. | none | `mcp_server/registry.py`, `fact_tools.py`; `jsonl_event_log.py` (cross-process lock, one write per line); `web/app.py` (catch-up middleware) | US-0011 |
| MCP-003 | **(c) Sources and imports.** `list_sources`, `get_source`, `import_text`, `import_file` (path; pdf, docx, txt, md; 10 MB cap), `reindex_source`, `remove_source`, `fetch_job_posting`. Stdio waits for jobs and sends progress. Cross-process source lease. `App` rebuild on connection change. | `mcp_server/source_tools.py`; `adapters/jobs/source_lease.py` | `application/jobs.py` (take the lease in `run`); `composition.py` (`job_fetcher`, lease); `web/app.py` (`job_fetcher` from `App`) | US-0012 |
| MCP-004 | **(d1) Documents.** `preview_document`, `check_document`, `render_document`, `export_resume`, `suggest_rewordings`, `generate_document`, `analyze_fit`. File results as embedded resources. | `mcp_server/document_tools.py` | `mcp_server/registry.py` (file results) | US-0013 |
| MCP-005 | **(d2) Saved documents.** `list_saved_documents`, `get_saved_document`, `download_saved_document`, `save_document`, `regenerate_saved_document`, `delete_saved_document`. | `mcp_server/saved_tools.py` | none | US-0014 |
| MCP-006 | **(e) Writing settings.** `get_writing_settings`, `set_writing_rules`, `set_strictness`. Atomic file writes. | `mcp_server/writing_tools.py` | `adapters/storage/writing_rules_store.py` (temp file and `os.replace`) | US-0015 |
| MCP-007 | **(f1) Extract the chat package.** Move the graph into `career_buddy/chat/` behind small interfaces, still backed by `ChatTools`. Import-boundary test. Chat tests unchanged. | `chat/__init__.py`, `ports.py`, `agent.py`, `transcript.py`, `rules.py`; `adapters/inference/career_chat.py`; `tests/test_chat_boundary.py` | `adapters/inference/connections.py` (build via `career_chat`); `web/chat_routes.py`; delete `adapters/inference/chat_graph.py`; `pyproject.toml` (`also_copy` += `src/career_buddy/chat`, so `mutmut run` still works) | US-0016 |
| MCP-008 | **(f2) Chat as an MCP client.** In-memory session per request. Full tool list. Approval through dry run. Prompt v2. Chat tests unchanged. | `chat/mcp_source.py`; `application/chat_context.py`; `adapters/inference/prompts/career_chat_v2.txt` | `adapters/inference/career_chat.py` (drop the `ChatTools` adapter); `web/chat_routes.py`; `web/app.py` (build the server once) | US-0017 |
| MCP-009 | **Screen context.** `forwardedProps.route` checked against an allow-list of routes and added as one prompt line naming the preferred tools. | none | `application/chat_context.py` (`screen_line`); `frontend/src/components/chat/ChatSidebar.tsx` (send the route) | US-0018 |
| MCP-010 | **(g) Health and mutation checks.** Mutmut targets for the new pure code. Hypothesis properties complete. Health clean. Docs. | `docs/how-to/connect-an-mcp-client.md`, `docs/reference/mcp-tools.md` | `pyproject.toml` (`[tool.mutmut]` `source_paths` += the four target modules); `docs/reference/chat-api.md`, `career-buddy-cli.md` | US-0019 |

All paths are under `src/career_buddy/` unless they start with `tests/`, `docs/` or `frontend/`.

### File sizes

| File | Now | After | Note |
|---|---|---|---|
| `application/services.py` | 371 | 371 | Not touched. Near the 400 warning, so new logic goes elsewhere. |
| `web/app.py` | 343 | about 360 | Middleware and wiring only. Any route move goes to a new router module. |
| `application/chat_tools.py` | 326 | 326 | Not touched. Its describe, apply and run back the fact tools. |
| `mcp_server/fact_tools.py` | new | about 250 | Split into `fact_reads.py` and `fact_writes.py` if it passes 350. |
| `chat/agent.py` | new | about 160 | From `chat_graph.py` (152) less the transcript code. |
| `adapters/inference/chat_graph.py` | 152 | deleted | |

No planned file goes over 400 lines.

### Properties and mutation targets (ADR-0010)

| Module | Property |
|---|---|
| `mcp_server/registry.py` | Every write tool has `dry_run` in its schema and every read tool lacks it. Every tool has annotations. Destructive implies not read-only. |
| `chat/rules.py` | Stripping `dry_run` keeps every other schema field. Approval is needed exactly when `readOnlyHint` is not true. Any error text becomes a text starting with `Failed:`. |
| `adapters/storage/jsonl_event_log.py` (line splitter) | Splitting a byte stream at any point never yields a partial event. Tailing in any chunks yields the same events as one replay. |
| `application/chat_context.py` (`screen_line`) | Any string gives either no line or a line built only from the allow-list and a valid id. User text never appears in the prompt. |

## Linked User Stories

| Story | Slice |
|---|---|
| [US-0010](../../user_stories/accepted/us-0010-mcp-read-tools.md) | MCP-001 |
| [US-0011](../../user_stories/accepted/us-0011-mcp-write-tools-dry-run.md) | MCP-002 |
| [US-0012](../../user_stories/accepted/us-0012-mcp-sources-and-imports.md) | MCP-003 |
| [US-0013](../../user_stories/accepted/us-0013-mcp-document-tools.md) | MCP-004 |
| [US-0014](../../user_stories/accepted/us-0014-mcp-saved-documents.md) | MCP-005 |
| [US-0015](../../user_stories/accepted/us-0015-mcp-writing-settings.md) | MCP-006 |
| [US-0016](../../user_stories/accepted/us-0016-chat-package-boundary.md) | MCP-007 |
| [US-0017](../../user_stories/accepted/us-0017-chat-as-mcp-client.md) | MCP-008 |
| [US-0018](../../user_stories/accepted/us-0018-chat-screen-context.md) | MCP-009 |
| [US-0019](../../user_stories/accepted/us-0019-mcp-health-and-mutation.md) | MCP-010 |

## Implementing Backlog Tasks

<!-- Added during decomposition -->

## Open questions

| # | Question | Proposed |
|---|---|---|
| Q1 | Does this replace WEB-007a's backend work (ADR-0014 point 1)? | **Decided: yes.** WEB-007a (generic chat toolset, extracted `ChatThread`) is delivered by MCP-007 and MCP-008. Site tools (WEB-007b) become MCP tools on the same server. |
| Q2 | `import_file` reads a local path. In the in-app chat that is a file read the model can request (behind approval). Allow it? | **Decided: the in-app chat uses a file picker, not a model-requested path.** The user attaches a file in the browser, and the app imports it through the existing upload route. The model never names a local path. External MCP clients keep `import_file` with a path, behind their own permission prompt, with the extension allowlist and 10 MB cap. |
| Q3 | Job progress is per process. A web import in progress shows as ready with 0 facts in the stdio server, and the reverse. Accept for now? | **Decided: a status file per source.** The running job writes its progress atomically, and each process reads it. Busy-checks and crash detection stay on the lease. Progress is not written to the event log. |
| Q5 | Should `set_strictness` be non-destructive? | **Decided: yes.** It only changes a setting, so it is additive (`destructiveHint: false`). |
| Q4 | 41 tools go to the model on every chat turn. Accept the prompt cost? | Accept. Measure in MCP-008. Screen context does not trim the list. |
