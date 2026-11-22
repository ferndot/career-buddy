---
id: '0013'
title: "MCP: preview, check, render and write documents"
status: Accepted
created: 2026-11-19
persona: "Job seeker"
target_bc: "mcp"
feature: "MCP-004 Document tools"
governing_prd: "PRD-0003"
scenarios:
  - "Preview a tailored resume"
  - "Check and render a document"
  - "Export the resume as Markdown"
  - "Write a draft and suggest rewordings with the model"
  - "Analyze fit against a posting"
  - "Without a model, model tools say so"
---

# US-0013 — MCP: preview, check, render and write documents

## Governing PRD
- [`PRD-0003: Career MCP server and chat client`](../../product/idea/prd-0003-career-mcp.md)

## User Story

**As a** Job seeker,
**I want** my AI client to preview, check and render resumes and letters from my facts,
**So that** I can tailor a document for a job in the same conversation where I read the posting.

## Acceptance Criteria

```gherkin
Background:
  Given the web app runs on a fresh data directory with Jane's resume imported
  And the stdio MCP server runs on the same data directory

Scenario: Preview a tailored resume
  When the MCP client calls "preview_document" with template "resume-classic" and a job text mentioning "Kubernetes"
  Then the result has "lines" and "ats"
  And its "lines" equal the "lines" of "POST /api/documents/preview" for the same body

Scenario: Check and render a document
  When the MCP client calls "check_document" with template "resume-classic" and format "docx"
  Then the result equals "POST /api/documents/check" for the same body
  When it calls "render_document" with the same arguments
  Then the result is an embedded resource with MIME type for DOCX, a file name ending ".docx", and base64 data

Scenario: Export the resume as Markdown
  When the MCP client calls "export_resume" with format "markdown"
  Then the result is text equal to "GET /api/resume/markdown"

Scenario: Write a draft and suggest rewordings with the model
  Given a scripted model is connected as a custom connection in settings (ADR-0014 point 11)
  When the MCP client calls "generate_document" with template "resume-classic"
  Then the result is the draft JSON, as "POST /api/documents/generate" returns it
  And "GET /api/saved-documents" is unchanged
  When it calls "suggest_rewordings" with a job text
  Then the result lists suggestions, as "POST /api/documents/suggest" returns them

Scenario: Analyze fit against a posting
  Given a scripted model is connected that returns a review with must-have "Go"
  When the MCP client calls "analyze_fit" with the posting
  Then the result lists "Go" under "missing_must_have"

Scenario: Without a model, model tools say so
  Given no model is connected
  When the MCP client calls "analyze_fit", "generate_document" or "suggest_rewordings"
  Then the result is an error whose text starts with "Failed:" followed by the service's no-model message (the same "detail" the matching HTTP route returns with code "llm_unavailable")
```
