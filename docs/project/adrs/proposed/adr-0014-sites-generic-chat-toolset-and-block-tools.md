# ADR-0014: Sites: career chat as a generic AG-UI toolset with block-level page tools

## Status
Proposed (PRD-0002; builds on ADR-0009's check-and-revise loop for grounding)

## Context
`GraphCareerChat` (`adapters/inference/chat_graph.py`) is a LangGraph graph streamed as AG-UI events at `POST /api/chat`. A write tool never runs in the run that proposes it: the run ends with one AG-UI interrupt per write, and the next run executes only writes the user approved. It is wired to the career tools only. Sites need the same chat with page tools, and a model that rewrites whole pages as HTML could drop facts, invent claims or inject markup.

## Decision
1. **Generic toolset first (WEB-007a).** The chat graph takes a toolset instead of the fixed career tools. The career chat becomes one toolset; existing chat tests pass unchanged. `ChatThread` is extracted from `ChatSidebar.tsx`.
2. **Approval interrupts stay.** Every mutating tool ends the run with an AG-UI interrupt and runs only after approval, as today.
3. **Block-level tools for pages.** `get_outline(page)` and `get_block(block_id)` read; `apply_blocks(page, base_version, ops[])` applies a batch of `replace`, `insert_after`, `delete` and `move` ops; `generate_pages(kinds, instructions)` creates pages; `set_page_visibility(page, shown)` changes metadata only. Existing read tools (`find_facts`, `get_position`, `list_skills`) are included.
4. **One batch, one version, one approval.** An approved `apply_blocks` batch creates exactly one version. The approval card shows each block before and after. A stale `base_version` returns a conflict and applies nothing. A batch holds at most about 20 ops.
5. **No raw HTML from the model.** Each block has a section kind from a fixed enum (heading, paragraph, bullet list, experience entry, skill list) plus text. The server renders and sanitizes the HTML.
6. **Stable block ids.** Every block carries `data-block-id`. The agent calls `get_outline` first; unknown ids are rejected.
7. **Per-block citations and grounding.** Each op carries `fact_ids`. `ground()` with `verify_prose` (`domain/grounding.py`) runs only on changed blocks. A changed block that cites no fact is rejected.
8. **Privacy.** No name or contact details go to the model; the server inserts them from the profile after the copy is written.
9. User edits made in the editor are not grounded.
10. The site chat is served at `POST /api/sites/{id}/chat`, with `page_id` and `base_version` in `forwardedProps`.
11. **A scripted model is a public frontdoor for the AI stories (US-0007 to US-0009).** The model provider is an external system, so tests replace it at the app's outbound HTTP boundary, as `tests/test_chat_api.py` does today.
    - **Faked:** only the provider's chat-completions responses. A script supplies each reply (text or tool calls) and records every request the app sent.
    - **Real:** everything in the app. The model connection is saved through `/api/llm/connections` and made active through `/api/llm/active`. Also real: the chat graph, tool execution, approval interrupts, `ground()` and `verify_prose`, HTML rendering and sanitizing, `Sites` storage and the HTTP routes.
    - **How it is wired:** pytest passes `create_app(llm_transport=httpx.MockTransport(...))`. Browser tests start a local OpenAI-compatible stub server and enter its URL as a custom connection in settings. No Playwright setup exists yet; WEB-001 adds it, and WEB-007a adds the stub server.
    - **Allowed assertions:** API responses, the rendered UI, and the requests the app sent to the model (what crossed the boundary). Not allowed: patching the graph, tools or grounding, and asserting on the model's own reply text as proof of app behaviour, since the script wrote it.

**Why a scripted model counts (point 11).** ADR-0003 forbids reaching into the app's internals, not replacing systems outside it. The model is outside: it is reached over HTTP through a connection the user configures. A real model would make the scenarios non-deterministic and impossible to drive into edge cases (an uncited block, `raw_html`, a script tag). Faking only the wire keeps every rule the stories check (grounding, sanitizing, approvals, versions, privacy) running in real code. `verify_prose` is pure code, so grounding verdicts are never scripted.

## Consequences
- Positive: one chat engine for career and site work; AI changes are reviewable, cited and undoable through versions.
- Negative: the refactor changes a shipped feature (PRD-0002 R2); the existing chat tests are the guard.
- Negative: the section-kind enum limits what the AI can produce; richer layouts are made by hand in the editor.
- Depends on the WEB-001 spike (ADR-0012) confirming block ids survive GrapesJS. If the spike fails, WEB-007b and WEB-008 stop until this ADR names another id scheme.
