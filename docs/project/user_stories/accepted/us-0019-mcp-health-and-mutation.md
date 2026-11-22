---
id: '0019'
title: "MCP: health and mutation checks for the new code"
status: Accepted
created: 2026-11-19
persona: "Riley — The Human Developer"
target_bc: "mcp"
feature: "MCP-010 Health and mutation checks"
governing_prd: "PRD-0003"
scenarios:
  - "Health is clean"
  - "Property tests pass"
  - "Mutation score is at least 80%"
  - "Docs build"
---

# US-0019 — MCP: health and mutation checks for the new code

## Governing PRD
- [`PRD-0003: Career MCP server and chat client`](../../product/idea/prd-0003-career-mcp.md)

## User Story

**As** Riley, the human developer,
**I want** the MCP server and chat package held to the same checks as the domain,
**So that** the tool surface the whole app depends on does not rot.

## Acceptance Criteria

```gherkin
Scenario: Health is clean
  When I run "uv run spec-ops health"
  Then it reports 0 file limit violations and 0 warnings
  And no file under "src/career_buddy/mcp_server/" or "src/career_buddy/chat/" is 400 lines or longer

Scenario: Property tests pass
  When I run "uv run pytest"
  Then the Hypothesis properties for the tool registry, the chat rules, the event log line splitter and the screen line pass

Scenario: Mutation score is at least 80%
  Given "[tool.mutmut]" lists "mcp_server/registry.py", "chat/rules.py", the event log line splitter and "application/chat_context.py" as targets
  And "also_copy" includes "src/career_buddy/mcp_server" and "src/career_buddy/chat"
  When I run "uv run mutmut run"
  Then each target reaches at least 80% killed mutants

Scenario: Docs build
  Given "docs/how-to/connect-an-mcp-client.md" and "docs/reference/mcp-tools.md" exist
  And "docs/reference/chat-api.md" documents forwardedProps route
  When I run "uv run spec-ops docs build"
  Then it builds with no errors
```
