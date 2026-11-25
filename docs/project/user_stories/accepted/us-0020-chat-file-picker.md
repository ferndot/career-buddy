---
id: '0020'
title: "Chat: add a file with the file picker"
status: Accepted
created: 2026-11-25
persona: "Job seeker"
target_bc: "mcp"
feature: "Chat file picker import"
governing_prd: "PRD-0003"
scenarios:
  - "The picked file is imported through the upload route"
  - "The chat is told the file's name"
  - "The model reads the new source with its own tool"
  - "The chat has no tool that takes a path"
  - "A file over 10 MB is not uploaded"
  - "A refused file says why and tells the chat nothing"
  - "Send waits while the file uploads"
---

# US-0020 — Chat: add a file with the file picker

## Governing PRD
- [`PRD-0003: Career MCP server and chat client`](../../product/idea/prd-0003-career-mcp.md), question Q2: the in-app chat uses a file picker, not a model-requested path.

## User Story

**As a** Job seeker,
**I want** to attach my resume in the chat with a file picker,
**So that** the chat can work with it without me typing a path, and without the model ever reading a file from my computer.

## Acceptance Criteria

```gherkin
Background:
  Given a scripted model is connected as a custom model connection in settings (ADR-0014 point 11)
  And the chat sidebar is open in the app

Scenario: The picked file is imported through the upload route
  When I choose "resume.txt" with the attach button in the chat composer
  Then the app sends it as a multipart upload to "POST /api/import/file"
  And the chat shows "Imported resume.txt"
  And "GET /api/facts" lists the facts read from the file

Scenario: The chat is told the file's name
  When I choose "resume.txt" with the attach button
  Then the app posts a chat run to "POST /api/chat"
  And its last user message says "I added the file resume.txt" and to check its state with "get_source" first
  And no message or request carries a local path

Scenario: The model reads the new source with its own tool
  Given "resume.txt" was imported through "POST /api/import/file"
  When I post a chat run saying "I added the file resume.txt" and the model calls "get_source"
  Then the tool result shows the source "resume.txt" with its state

Scenario: The chat has no tool that takes a path
  When I post a chat run to "POST /api/chat"
  Then the tools sent to the model do not include "import_file"

Scenario: A file over 10 MB is not uploaded
  When I choose a file over 10 MB with the attach button
  Then the chat shows that the file is over 10 MB
  And nothing is sent to "POST /api/import/file" or "POST /api/chat"

Scenario Outline: A refused file says why and tells the chat nothing
  When I choose <file> with the attach button
  And "POST /api/import/file" answers <status> with <reason>
  Then the chat shows <reason>
  And nothing is sent to "POST /api/chat"

  Examples:
    | file       | status | reason                                        |
    | "cv.rtf"   | 415    | "Unsupported file type: use PDF, DOCX, TXT or MD" |
    | "scan.pdf" | 422    | "No text layer; OCR is not supported"         |

Scenario: Send waits while the file uploads
  Given I have typed a message
  When I choose "resume.txt" and the upload has not finished
  Then the chat shows "Importing…"
  And the Send button is disabled
```
