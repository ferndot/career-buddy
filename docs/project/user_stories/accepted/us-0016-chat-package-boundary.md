---
id: '0016'
title: "Chat: engine in its own package with no career imports"
status: Accepted
created: 2026-11-19
persona: "Riley — The Human Developer"
target_bc: "mcp"
feature: "MCP-007 Extract the chat package"
governing_prd: "PRD-0003"
scenarios:
  - "The chat package imports nothing from the app"
  - "The import check catches a violation"
  - "The career chat behaves as before"
  - "Existing chat tests pass unchanged"
---

# US-0016 — Chat: engine in its own package with no career imports

## Governing PRD
- [`PRD-0003: Career MCP server and chat client`](../../product/idea/prd-0003-career-mcp.md)

## User Story

**As** Riley, the human developer,
**I want** the chat engine in its own package that never imports career code,
**So that** it can be published as open source later without untangling it.

## Acceptance Criteria

```gherkin
Scenario: The chat package imports nothing from the app
  Given the modules under "src/career_buddy/chat/"
  When "uv run pytest tests/test_chat_boundary.py" parses their imports
  Then no import names a "career_buddy" module outside "career_buddy.chat"
  And the only third-party imports are "langgraph", "langchain_core", "ag_ui", "mcp" and the standard library

Scenario: The import check catches a violation
  Given a temporary folder laid out like the chat package, with a module that imports "career_buddy.application.chat_tools"
  When the boundary check runs on that folder
  Then it fails and names that module and import

Scenario: The career chat behaves as before
  Given a scripted model is connected as a custom model connection in settings (ADR-0014 point 11)
  And Jane's resume is imported
  When I post a chat run to "POST /api/chat" that makes the model call "edit_fact"
  Then the run ends with an interrupt whose message is the change in words
  And "GET /api/facts" is unchanged until a run approves it

Scenario: Existing chat tests pass unchanged
  Given "tests/test_chat_api.py", "tests/test_chat_writes.py" and "tests/test_chat_merges.py" as they were before this change
  When I run "uv run pytest"
  Then they pass with no edits to those files
```
