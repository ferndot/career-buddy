---
id: '0007'
title: "Sites: career chat on a generic toolset"
status: Accepted
created: 2026-11-19
persona: "Job seeker"
target_bc: "sites"
feature: "WEB-007a Generic chat toolset and ChatThread"
governing_prd: "PRD-0002"
scenarios:
  - "A read tool answers without approval"
  - "A write tool waits for approval"
  - "A declined write changes nothing"
  - "Existing chat tests pass unchanged"
---

# US-0007 — Sites: career chat on a generic toolset

## Governing PRD
- [`PRD-0002: Sites (personal website manager)`](../../product/accepted/prd-0002-personal-website.md)

## User Story

**As a** Job seeker,
**I want** the career chat to keep working exactly as before after it becomes a generic toolset,
**So that** the same chat can later edit my site without breaking what I use today.

## Acceptance Criteria

```gherkin
Background:
  Given a scripted model is connected as a custom model connection in settings (ADR-0014 point 11)
  And my career graph has a position "Engineer at Acme"

Scenario: A read tool answers without approval
  Given the scripted model calls "find_facts" with kind "Position", then replies "Done."
  When I ask the chat sidebar "Which positions do I have?"
  Then the "find_facts" result the app sent back to the model contains "Engineer at Acme"
  And no approval card is shown

Scenario: A write tool waits for approval
  Given the scripted model calls "edit_fact" to rename "Engineer at Acme" to "Senior Engineer at Acme"
  When I ask the chat to rename my position
  Then the "POST /api/chat" run ends with an interrupt for the "edit_fact" call
  And the chat sidebar shows an approval card
  And "GET /api/facts" still shows "Engineer at Acme" until I approve

Scenario: A declined write changes nothing
  Given the chat shows an approval card for an "edit_fact" call
  When I decline it
  Then the tool result the app sent back to the model is "Declined by the user."
  And "GET /api/facts" still shows "Engineer at Acme"

Scenario: Existing chat tests pass unchanged
  Given the chat tests that exist before this change, including "tests/test_chat_api.py" and "ChatSidebar.test.tsx"
  When I run "uv run pytest" and the frontend test suite
  Then they pass with no edits to those test files
```
