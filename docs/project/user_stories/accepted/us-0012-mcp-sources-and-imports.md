---
id: '0012'
title: "MCP: import sources and fetch job postings"
status: Accepted
created: 2026-11-19
persona: "Job seeker"
target_bc: "mcp"
feature: "MCP-003 Sources and imports"
governing_prd: "PRD-0003"
scenarios:
  - "Import pasted text"
  - "Import a file by path"
  - "An unsupported file is refused"
  - "Reindex waits and reports progress"
  - "A source busy in the other process is refused"
  - "Remove a source"
  - "Fetch a job posting"
  - "A link to this computer or a private network is refused"
---

# US-0012 — MCP: import sources and fetch job postings

## Governing PRD
- [`PRD-0003: Career MCP server and chat client`](../../product/idea/prd-0003-career-mcp.md)

## User Story

**As a** Job seeker,
**I want** my AI client to import my resume and fetch job postings,
**So that** I can build my career graph without opening the web app.

## Acceptance Criteria

```gherkin
Background:
  Given the web app runs on a fresh data directory with no model connected
  And the stdio MCP server runs on the same data directory

Scenario: Import pasted text
  When the MCP client calls "import_text" with Jane's resume text, source "resume-text" and dry_run true
  Then the result says it will import text as source "resume-text"
  And "GET /api/sources" is empty
  When the MCP client calls it again with dry_run false
  Then the result starts with "Changed:"
  And "GET /api/sources" lists "resume-text" with 12 facts and status "ready"
  And the MCP client's "list_sources" returns exactly [{"source": "resume-text", "facts": 12, "status": "ready", "state": "ready"}]

Scenario: Import a file by path
  Given a DOCX resume file on disk
  When the MCP client calls "import_file" with its path
  Then "get_source" for its file name shows status "ready" and a fact count above 0

Scenario: An unsupported file is refused
  When the MCP client calls "import_file" with the path of a ".exe" file, or a file over 10 MB
  Then the result is an error whose text starts with "Failed:"
  And "GET /api/sources" is unchanged

Scenario: Reindex waits and reports progress
  Given a scripted model is connected as a custom connection in settings (ADR-0014 point 11)
  When the MCP client calls "reindex_source" for "resume-text" with a progress token
  Then the client receives at least one progress notification
  And the call returns only after "get_source" shows status "ready"

Scenario: A source busy in the other process is refused
  Given "POST /api/sources/resume-text/reindex" has started and the scripted model has not answered yet
  When the MCP client calls "reindex_source" for "resume-text"
  Then the result is an error whose text starts with "Failed:" and says the source is busy

Scenario: Remove a source
  When the MCP client calls "remove_source" for "resume-text" with dry_run true
  Then the result is "Remove source 'resume-text'. Its 12 facts are hidden unless another source states them."
  When it calls again with dry_run false
  Then "GET /api/sources" no longer lists "resume-text"

Scenario: Fetch a job posting
  Given the MCP server is started in-process through "career_server" over "create_app(job_fetcher=...)", with the posting site faked at the transport as "tests/test_job_link.py" does
  When the MCP client calls "fetch_job_posting" with the posting's public URL
  Then the result contains the posting text
  And "GET /api/sources" is unchanged

Scenario: A link to this computer or a private network is refused
  When the MCP client calls "fetch_job_posting" with "http://127.0.0.1:8000/api/llm/connections"
  Then the result is an error whose text starts with "Failed:" and says the link points to a private or internal address
```
