---
id: '0014'
title: "MCP: save, list, download, regenerate and delete documents"
status: Accepted
created: 2026-11-19
persona: "Job seeker"
target_bc: "mcp"
feature: "MCP-005 Saved document tools"
governing_prd: "PRD-0003"
scenarios:
  - "Save a document"
  - "List, read and download a saved document"
  - "Regenerate keeps my own wording"
  - "Delete a saved document"
  - "An unknown id is a Failed result"
---

# US-0014 — MCP: save, list, download, regenerate and delete documents

## Governing PRD
- [`PRD-0003: Career MCP server and chat client`](../../product/idea/prd-0003-career-mcp.md)

## User Story

**As a** Job seeker,
**I want** my AI client to keep the documents it makes for me with my other saved documents,
**So that** I find them later on the Documents screen.

## Acceptance Criteria

```gherkin
Background:
  Given the web app runs on a fresh data directory with Jane's resume imported
  And the stdio MCP server runs on the same data directory

Scenario: Save a document
  When the MCP client calls "save_document" with template "resume-classic", job title "SRE" and company "Initech", with dry_run true
  Then the result says it will save a document named for "SRE" at "Initech"
  And "GET /api/saved-documents" is empty
  When it calls again with dry_run false
  Then the result starts with "Changed:" and has a second line with the new id
  And "GET /api/saved-documents" lists that id

Scenario: List, read and download a saved document
  Given a document saved through "POST /api/saved-documents"
  When the MCP client calls "list_saved_documents"
  Then the result lists it with the fields "GET /api/saved-documents" shows
  When it calls "get_saved_document" with its id
  Then the result has its slots and source, as "GET /api/saved-documents/{id}/content" returns them
  When it calls "download_saved_document" with format "docx"
  Then the result is an embedded DOCX resource
  When it calls it with format "txt"
  Then the result is text

Scenario: Regenerate keeps my own wording
  Given a scripted model is connected as a custom connection in settings (ADR-0014 point 11)
  And a saved document has one slot with my own wording
  When the MCP client calls "regenerate_saved_document" with dry_run true
  Then the model receives no request
  And "GET /api/saved-documents/{id}/content" is unchanged
  When it calls again with dry_run false
  Then the content has new generated text and my own wording is unchanged

Scenario: Delete a saved document
  When the MCP client calls "delete_saved_document" with dry_run true
  Then the result names the document and says it cannot be undone
  When it calls again with dry_run false
  Then "GET /api/saved-documents" no longer lists it

Scenario: An unknown id is a Failed result
  When the MCP client calls "get_saved_document" or "delete_saved_document" with id "nope"
  Then the result is an error whose text starts with "Failed:"
```
