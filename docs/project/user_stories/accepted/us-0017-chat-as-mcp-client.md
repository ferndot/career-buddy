---
id: '0017'
title: "Chat: the in-app chat uses the same tools as the MCP server"
status: Accepted
created: 2026-11-19
persona: "Job seeker"
target_bc: "mcp"
feature: "MCP-008 Chat as an MCP client"
governing_prd: "PRD-0003"
scenarios:
  - "The model is offered every MCP tool"
  - "A document read tool answers without approval"
  - "A write shows the dry-run text on the approval card"
  - "An approved write applies with the same words"
  - "A declined write changes nothing"
  - "A file result reaches the model as a note"
  - "Existing chat tests pass unchanged"
---

# US-0017 — Chat: the in-app chat uses the same tools as the MCP server

## Governing PRD
- [`PRD-0003: Career MCP server and chat client`](../../product/idea/prd-0003-career-mcp.md)

## User Story

**As a** Job seeker,
**I want** the in-app chat to do everything my AI client can do through MCP, including documents,
**So that** I can ask for a tailored resume or a saved document from the chat sidebar.

## Acceptance Criteria

```gherkin
Background:
  Given a scripted model is connected as a custom model connection in settings (ADR-0014 point 11)
  And Jane's resume is imported through "POST /api/import/text"

Scenario: The model is offered every MCP tool
  When I post any chat run to "POST /api/chat"
  Then the tool names in the request sent to the model equal the names from the stdio server's "tools/list"
  And no tool schema sent to the model has a "dry_run" argument

Scenario: A document read tool answers without approval
  Given the scripted model calls "list_templates", then replies "Done."
  When I post the chat run
  Then the "list_templates" result the app sent back to the model equals the JSON of "GET /api/templates"
  And the run ends without an interrupt

Scenario: A write shows the dry-run text on the approval card
  Given the scripted model calls "set_writing_rules" with kind "resume" and rules ["Use past tense"]
  When I post the chat run
  Then the run ends with an interrupt whose message equals the text "set_writing_rules" returns over MCP with dry_run true
  And "GET /api/writing/rules" is unchanged

Scenario: An approved write applies with the same words
  Given the transcript holds that open "set_writing_rules" call
  When I post a run with a resume entry resolved with approved true
  Then the tool result the app sent back to the model is "Changed: " followed by the dry-run text
  And "GET /api/writing/rules" shows ["Use past tense"]

Scenario: A declined write changes nothing
  Given the transcript holds an open "delete_saved_document" call for a saved document
  When I post a run with a resume entry resolved with approved false
  Then the tool result the app sent back to the model is "Declined by the user."
  And "GET /api/saved-documents" still lists it

Scenario: A file result reaches the model as a note
  Given the scripted model calls "render_document" with template "resume-classic" and format "docx"
  When I post the chat run
  Then the tool result the app sent back to the model names the file and its size
  And it contains no base64 data

Scenario: Existing chat tests pass unchanged
  Given "tests/test_chat_api.py", "tests/test_chat_writes.py" and "tests/test_chat_merges.py" as they were before this change
  When I run "uv run pytest"
  Then they pass with no edits to those files
```
