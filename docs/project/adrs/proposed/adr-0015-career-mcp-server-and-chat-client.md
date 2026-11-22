# ADR-0015: Career MCP server as the single tool surface, with the in-app chat as its client

## Status
Proposed (PRD-0003). Amends ADR-0014 point 1: the generic toolset is the MCP tool list.

## Context
- The in-app chat (`adapters/inference/chat_graph.py`) is a LangGraph graph over 14 tools in `application/chat_tools.py`. Writes end the run with an AG-UI interrupt and run only after approval (ADR-0014 point 2).
- The web routes are a second surface over the same services.
- The owner wants a comprehensive MCP server for external AI clients, the in-app chat as a client of that server, and the chat engine extractable as an open-source package.
- Each process builds its fact projection by replaying `events.jsonl` once at startup (`composition.build_app`) and never reads it again. `JsonlEventLog.append` opens the file in `"a"` mode with no lock. `SourceJobs` keeps job state in memory (`InMemoryJobStore`). `WritingRulesStore` rewrites `writing-rules.json` with no lock. So a second process on the same data directory would read stale facts, could tear lines, and could not see a source being processed by the other process.

## Decision

### 1. One tool surface
- `src/career_buddy/mcp_server/` holds an MCP server built on the SDK's low-level `Server`, with a table-driven registry (`registry.py`). Each tool has a name, description, pydantic argument model, annotations and handler.
- Tool groups live in their own modules (`fact_tools.py`, `source_tools.py`, `document_tools.py`, `saved_tools.py`, `writing_tools.py`), each under 400 lines.
- Handlers call the existing application services, as the web routes do.
- The server is built with `career_server(app: Callable[[], App], wait_for_jobs: bool)`. It reads `app()` at each call, so a rebuilt `App` (after a connection change) is used at once.
- The 14 existing tools delegate to `ChatTools.run`, `describe` and `apply`, with the same names, argument models and result texts. The registry dispatches unknown names itself (`Failed: there is no tool called X`).
- `edit_fact`'s description carries the `field_guide()` suffix that `chat_graph._tools()` adds today.

### 2. Dry run for writes
- Every tool that is not read-only accepts `dry_run: boolean = false`, which the registry adds to its schema.
- A dry run runs the same checks as a real call. It writes nothing, calls no model and uses no network. It returns the change in words.
- A real call returns `Changed: <the same words>` (today's `ChatTools.apply` contract). A write that creates something adds a JSON line with the new id.
- Failures are MCP error results whose text starts with `Failed:`. Unexpected exceptions give a generic line and are logged, never echoed, as in `jobs.user_message`.

### 3. Annotations
- Reads: `readOnlyHint: true`.
- Purely additive writes: `destructiveHint: false`, set explicitly, because MCP assumes destructive when the hint is absent.
- Other writes: `destructiveHint: true`.
- `openWorldHint: true` on tools that call the model or the network.
- `idempotentHint` where repeating a call changes nothing more.
- External clients rely on their own permission prompts, guided by these hints. The server never asks for approval itself.

### 4. Keys and connections excluded
- No tool reads or changes LLM connections, providers, keys or the active connection.
- The server may use the active connection internally (fit, suggest, generate, extraction), as the services do today. It never returns connection data.
- A test saves a key through `/api/llm/connections`, then calls every read tool and checks that neither the key nor its hint appears.

### 5. The in-app chat as an MCP client
- The chat engine moves to `src/career_buddy/chat/` (section 8).
- For each `POST /api/chat`, the web app opens an in-memory MCP session (the SDK's `mcp.shared.memory`) to one `career_server` instance. That instance is built once in `create_app` over the same lazy `app()` the routers use. A second `build_app` in the web process is forbidden: two projections in one process would diverge.
- The chat lists tools, strips `dry_run` from the schemas the model sees, and sets it itself.
- A tool needs approval when `readOnlyHint` is not true.
- For such a call the chat calls `dry_run: true`:
  - An error result goes back to the model as `Failed: ...`.
  - Otherwise the run ends with an AG-UI interrupt whose message is the dry-run text.
- On approval, the next run calls `dry_run: false`. Any other answer gives `Declined by the user.`
- Error results are prefixed `Failed: ` when the SDK's own text lacks it. This covers schema rejections and unknown tools, so the chat does not depend on SDK wording.
- Files reach the model as a one-line note, never as base64.
- `tests/test_chat_api.py`, `test_chat_writes.py` and `test_chat_merges.py` must pass unedited. They check exact success texts and `Failed:` prefixes.

### 6. Screen context
- The frontend sends `forwardedProps.route`, the current path, with each run. It carries only the screen and the open document or site id.
- The app matches it against an allow-list from `frontend/src/app/routes.tsx` and a strict id pattern. It adds one system-prompt line naming the screen and the preferred tool groups.
- No tool is hidden.
- An unknown, missing or malformed route adds nothing. The raw string never reaches the prompt.

### 7. Sources and jobs in the server
- The server calls `ImportService` and `EditService` as the routes do, so jobs run in the process that hosts the server.
- **In-app chat:** shares the web app's `SourceJobs`. Imports return the source record while queued, as the 202 routes do.
- **Stdio:** `wait_for_jobs=True`. The tool polls `CareerQueries.source` until the job ends and sends MCP progress notifications when the client gave a progress token. If the client closes the session mid-job, the job is lost. The `SourceRegistered` event is already logged, so `reindex_source` can retry.
- **Cross-process busy check:** `SourceJobs.run` holds an OS file lock per source (`adapters/jobs/source_lease.py`, `data_dir/jobs/<sha256(source)>.lock`) for the job's life. A held lock is `SourceBusy`. The OS releases the lock when a process dies, so no lock goes stale.
- Job progress is a status file per source, `data_dir/jobs/<sha256(source)>.status.json`, written by the running job through a temp file and `os.replace`, so readers never see a partial file. Each process reads it on request. The event log records only final outcomes, as before. A status file that says "running" while no lease is held means the job was interrupted, and the UI says so.
- The stdio server rebuilds its `App` before a call when the active connection has changed, so the extractor and the background flag follow Settings, as the web app's `rebuild()` does.

### 8. Chat package and its extraction boundary
- **Public interface** (`career_buddy/chat/__init__.py`):
  - `ChatAgent(model: BaseChatModel, prompt: str, error_text: Callable[[Exception], str])` with `run(input: RunAgentInput, tools: ToolSource, context: ContextProvider) -> AsyncIterator[BaseEvent]`;
  - `ToolSource` (protocol: `specs()`, `call(name, args, dry_run)`), `ToolSpec`, `ToolResult`;
  - `McpToolSource(session: ClientSession, needs_approval=default_rule)`;
  - `ContextProvider` (protocol: `async (RunAgentInput) -> str`);
  - `DECLINED`.
- **Dependencies:** `langgraph`, `langchain-core`, `ag-ui-protocol`, `mcp`. No FastAPI.
- **Rule:** no module under `career_buddy/chat/` imports `career_buddy` outside that package. An AST test enforces it.
- **Stays in the app:**
  - the MCP server and its tools;
  - the career prompt text (`prompts/career_chat_v2.txt`);
  - `CareerContext` (overview and screen line, `application/chat_context.py`);
  - the error formatter (`errors.model_unavailable`, whose exact text a chat test checks);
  - the no-model message in `chat_routes.py`;
  - the wiring in `adapters/inference/career_chat.py`.
- Approval rules plug in through `needs_approval`, and the approval text comes from the server's dry run.
- Extraction later is a move of the folder and a rename. Until then the package stays in this repo.

### 9. Sharing one data directory
- **Appends:** `JsonlEventLog.append` takes an exclusive OS lock on `events.jsonl.lock` (`msvcrt.locking` on Windows, `fcntl.flock` elsewhere; standard library only). It writes the encoded line with one write, flushes, then releases.
- **Catch-up:** each process tails the log by byte offset. `App.refresh()` projects events that other processes appended since the last offset. It runs before every MCP call and, through a middleware, before every `/api/*` request. When the file size has not changed, it is one `stat`.
- **Own appends:** they advance the offset under the same lock. Foreign bytes found at append time are queued for the next refresh.
- **Unfinished lines:** replay and tail ignore a final line with no newline until it is complete.
- **Order:** the projector overlays revisions, merges and removals independently of event order (`application/projector.py`). The exceptions are last-word link overrides and merge or undo pairs. A tailed process may order a same-moment cross-process race differently until restart. Restart replays file order, which is the truth.
- **Writing settings:** `writing-rules.json` is written to a temp file, then `os.replace`, so a reader never sees half a file. Last writer wins.
- **Saved documents:** uuid keys in the object store, so they do not collide.
- **Connections:** the stdio server only reads them.

### What to check
1. Add a fact through stdio, then read it through HTTP from a web app already running on the same data directory, with no restart. Then the reverse.
2. Many appends from two processes at once give a file where every line parses and no event is lost.
3. The tailed projection equals a full replay (Hypothesis, any chunking).
4. Two concurrent reindexes of one source, one per process, give one run and one `Failed:` busy result. Killing the process that holds the lease frees it.
5. A torn last line is skipped by replay, not raised.
6. Locks work on Windows and POSIX (CI on both if available).
7. The stdio server writes nothing to stdout except protocol messages, including from library code during import and extraction.

## Consequences
- **Positive:**
  - one tool surface for the in-app chat and external clients;
  - the in-app chat gains sources, documents, saved documents and settings;
  - the web app now sees changes made elsewhere without a restart;
  - the chat engine can be extracted.
- **Negative:**
  - 41 tools go to the model on each chat turn;
  - each chat request pays for an in-memory MCP handshake;
  - each `/api/*` request pays one `stat`;
  - a status file is written on each import step, not shared through the log;
  - `import_file` takes a local path for external MCP clients only. The in-app chat uses a file picker and never sends a path.
- **Risk:**
  - The chat swap changes a shipped feature. The three chat test files are the guard, and the swap is split into extraction (MCP-007) and the MCP switch (MCP-008), each guarded.
  - SDK details to confirm in MCP-001: the in-memory session helper, input-schema validation and progress notifications.
