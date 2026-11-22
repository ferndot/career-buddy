---
id: '0010'
title: "MCP: read my career from an AI client"
status: Accepted
created: 2026-11-19
persona: "Job seeker"
target_bc: "mcp"
feature: "MCP-001 MCP server skeleton with read tools"
governing_prd: "PRD-0003"
scenarios:
  - "The server lists read tools with annotations"
  - "Find facts through MCP"
  - "Graph, profile, duplicates, templates and overview"
  - "A bad call is a Failed result"
  - "A change made in the web app is seen without a restart"
  - "No tool exposes connections or keys"
---

# US-0010 — MCP: read my career from an AI client

## Governing PRD
- [`PRD-0003: Career MCP server and chat client`](../../product/idea/prd-0003-career-mcp.md)

## User Story

**As a** Job seeker,
**I want** to read my career facts from an AI client through a local MCP server,
**So that** I can use the assistant I already have without copying my resume into it.

## Acceptance Criteria

```gherkin
Background:
  Given the web app runs on a fresh data directory
  And I import Jane's resume text through "POST /api/import/text"
  And the stdio MCP server runs with "career-buddy mcp" on the same data directory

Scenario: The server lists read tools with annotations
  When the MCP client calls "tools/list"
  Then the list contains "find_facts", "get_position", "list_skills", "get_relationships", "list_merges", "get_overview", "get_graph", "get_profile", "list_duplicates" and "list_templates"
  And each of them has "readOnlyHint" true
  And none of them has a "dry_run" argument

Scenario: Find facts through MCP
  When the MCP client calls "find_facts" with query "kubernetes"
  Then the result is JSON whose facts include "Migrated 40 services to Kubernetes"
  And it is the same text the in-app chat gets for the same call

Scenario: Graph, profile, duplicates, templates and overview
  When the MCP client calls "get_graph", "get_profile", "list_duplicates" and "list_templates"
  Then each result equals the JSON of "GET /api/graph", "GET /api/profile", "GET /api/duplicates" and "GET /api/templates"
  And "get_overview" names "Jane Doe" and lists each position with its id

Scenario: A bad call is a Failed result
  When the MCP client calls "get_position" with fact_id "nope"
  Then the result is an error whose text starts with "Failed:"

Scenario: A change made in the web app is seen without a restart
  Given the MCP server has answered one call
  When I add the skill "Terraform" through "POST /api/facts"
  And the MCP client calls "list_skills"
  Then the result includes "Terraform"

Scenario: No tool exposes connections or keys
  Given I saved a model connection with key "sk-test-123" through "/api/llm/connections"
  When the MCP client calls "tools/list" and every read tool
  Then no tool name or description mentions a connection, provider or key
  And no result contains "sk-test-123" or its hint
```
