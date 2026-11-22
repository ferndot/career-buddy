---
id: '0015'
title: "MCP: read and change writing rules and strictness"
status: Accepted
created: 2026-11-19
persona: "Job seeker"
target_bc: "mcp"
feature: "MCP-006 Writing settings tools"
governing_prd: "PRD-0003"
scenarios:
  - "Read the writing settings"
  - "Replace the resume rules"
  - "An empty list resets to the defaults"
  - "Set the strictness"
  - "Invalid settings are refused"
---

# US-0015 — MCP: read and change writing rules and strictness

## Governing PRD
- [`PRD-0003: Career MCP server and chat client`](../../product/idea/prd-0003-career-mcp.md)

## User Story

**As a** Job seeker,
**I want** my AI client to read and change my writing rules and strictness,
**So that** documents it writes follow my style without a trip to Settings.

## Acceptance Criteria

```gherkin
Background:
  Given the web app runs on a fresh data directory
  And the stdio MCP server runs on the same data directory

Scenario: Read the writing settings
  When the MCP client calls "get_writing_settings"
  Then the result holds the rules of "GET /api/writing/rules" and the level of "GET /api/writing/strictness"

Scenario: Replace the resume rules
  When the MCP client calls "set_writing_rules" with kind "resume", rules ["Use past tense"] and dry_run true
  Then the result lists the rules that would replace the current ones
  And "GET /api/writing/rules" is unchanged
  When it calls again with dry_run false
  Then "GET /api/writing/rules" shows resume rules ["Use past tense"] with custom true

Scenario: An empty list resets to the defaults
  When the MCP client calls "set_writing_rules" with kind "resume" and rules []
  Then "GET /api/writing/rules" shows the default resume rules with custom false

Scenario: Set the strictness
  When the MCP client calls "set_strictness" with a valid level other than the default
  Then "GET /api/writing/strictness" returns that level

Scenario: Invalid settings are refused
  When the MCP client calls "set_writing_rules" with kind "poem", or with 21 rules, or "set_strictness" with "loose-ish"
  Then the result is an error whose text starts with "Failed:"
  And "GET /api/writing/rules" and "GET /api/writing/strictness" are unchanged
```
