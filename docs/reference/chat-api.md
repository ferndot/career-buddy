# Chat API

The career chat answers questions about the career facts and, with the person's approval, adds, edits and deletes facts, merges and unmerges them, links and unlinks them, and removes sources. It needs a connected model
(see [Connect a model](../how-to/connect-a-model.md)).

`POST /api/chat` takes an [AG-UI](https://docs.ag-ui.com) `RunAgentInput` (JSON, camelCase: `threadId`, `runId`, `state`, `messages`, `tools`, `context`,
`forwardedProps`) and answers an event stream (`text/event-stream`, one `data:` line per AG-UI event). The server keeps no history: each request carries the
whole thread in `messages` (user messages, assistant messages with their `toolCalls`, and `tool` messages with the result).

The events of a run: `RUN_STARTED`; for each model reply `TEXT_MESSAGE_START/CONTENT/END` (the whole text in one `CONTENT` event) and
`TOOL_CALL_START/ARGS/END` for each call; `TOOL_CALL_RESULT` for each tool that ran; then `RUN_FINISHED`. A run that proposes a change ends with an interrupt (see Approved changes). A run that fails ends with `RUN_ERROR` instead (the
HTTP status is still 200): `code: "no_model"` with the text "Connect a model in Settings to chat about your career." when no model is connected, or
the model server's status code. A run stops after 12 steps of the loop, with a short text answer.

## Tools

The chat takes its tools from the career MCP server, which the app builds in memory: every tool in the [MCP tools reference](mcp-tools.md) except `import_file`, because the model never names a path on the computer.
A tool answers as that reference says: JSON or plain text. A bad argument, an unknown id or a missing model answers `Failed: ...` and the run goes on. The model also starts from a short context:
the person's name and summary, the number of facts of each kind, and each position with its id (at most 30). Hidden facts are not shown.

A file a tool makes (a docx or a pdf) is not given to the model: it sees one line with the file's name, type and size, and the person downloads it on the Documents screen.

### Write tools

A tool is a write tool when its `readOnlyHint` annotation is not `true`. It has `dry_run` in the server's schema, but the model never sees that argument: the chat sets it.
A write call that cannot be made (unknown id, kinds that do not match, nothing to change, a link already there or not there, a merge that was not made, an unknown source, a missing model)
answers `Failed: <the reason>` at once and shows no approval card. The tool descriptions tell the model to write only what the person said or confirmed.

A card with several lines (a merge) keeps its line breaks:

```
Merge into Skill 'Python' (kept):
- 'Py'
- 'Pyton'
They are shown as 'Python' from now on. This can be undone.
```

## Approved changes

A write tool never runs in the run that proposes it. The run first calls it with `dry_run: true`, and the answer is the card's `message`. The run ends with `RUN_FINISHED` whose `outcome` is
`{"type": "interrupt", "interrupts": [{"id": <tool call id>, "reason": "tool_call", "toolCallId": <tool call id>, "message": <the exact change in words>}]}`,
one interrupt per proposed write. assistant-ui shows each as a tool call waiting for approval, with `message` as the prompt, for example
`Position 'Senior Engineer': title 'Senior Engineer' -> 'Staff Engineer'; started '2019-03' -> '2018-03'`.

The person's answer starts the next run: the same transcript (the assistant message with the open tool call, no `tool` message for it yet) plus
`resume: [{"interruptId": <id>, "status": "resolved", "payload": {"approved": true | false}}]`, one entry per interrupt. The server runs a write only when its
entry is `resolved` with `payload.approved` exactly `true`, and the call is in the last assistant message. Every other open write call (a decline, `cancelled`,
no entry, an entry for another id) is answered `Declined by the user.` and changes nothing. A run's `TOOL_CALL_RESULT` for an applied write is
`Changed: <the same words>`, from the same tool called with `dry_run: false`; the server checks the change again as it is then, so one that no longer fits answers `Failed:` and changes nothing. The model sees these answers as the tool results.

The chat sidebar then refetches the career queries (`facts`, `graph`, `duplicates`, `sources`), so the career screen shows the change without a reload.

## Screen context

The sidebar sends the screen the person is on as `forwardedProps.route`. The server matches it against fixed routes and adds one line to the system message
that names the tools to prefer. The model keeps every tool. Any other value, or none, adds nothing.

| `route` | Line |
|---|---|
| `/documents` | `Screen: Documents. Prefer the document and saved-document tools.` |
| `/documents/<id>` (`<id>` of 1 to 64 letters and digits, not `new`) | The same, and `Saved document <id> is open.` |
| `/sources` | `Screen: Sources. Prefer the source tools.` |
| `/career` | `Screen: Career. Prefer the fact tools.` |

## Adding a file

The attach button in the composer sends the picked file to `POST /api/import/file` (see [Import API](import-api.md); up to 10 MB), then starts a run whose last user message names the file
and tells the model to check it with `get_source`. No path reaches the chat.
