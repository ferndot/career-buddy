---
id: '0011'
title: "MCP: change facts with a dry run first"
status: Accepted
created: 2026-11-19
persona: "Job seeker"
target_bc: "mcp"
feature: "MCP-002 Write tools with dry run and annotations"
governing_prd: "PRD-0003"
scenarios:
  - "Write tools carry annotations and dry_run"
  - "A dry run says the change and writes nothing"
  - "A real call applies the change in the same words"
  - "A refused write is a Failed result"
  - "Writes from both processes are kept and seen"
---

# US-0011 — MCP: change facts with a dry run first

## Governing PRD
- [`PRD-0003: Career MCP server and chat client`](../../product/idea/prd-0003-career-mcp.md)

## User Story

**As a** Job seeker,
**I want** my AI client to show me exactly what a change will do before it changes my facts,
**So that** nothing is written that I did not mean.

## Acceptance Criteria

```gherkin
Background:
  Given the web app runs on a fresh data directory with Jane's resume imported
  And the stdio MCP server runs on the same data directory

Scenario: Write tools carry annotations and dry_run
  When the MCP client calls "tools/list"
  Then "add_fact", "add_relationship" and "dismiss_duplicate" have "readOnlyHint" false and "destructiveHint" false
  And "edit_fact", "delete_fact", "merge_facts", "unmerge_fact" and "remove_relationship" have "readOnlyHint" false and "destructiveHint" true
  And each of them has a boolean "dry_run" argument

Scenario: A dry run says the change and writes nothing
  When the MCP client calls "edit_fact" on "Senior Engineer" with title "Staff Engineer" and dry_run true
  Then the result is "Position 'Senior Engineer': title 'Senior Engineer' -> 'Staff Engineer'"
  And "GET /api/facts" is unchanged

Scenario: A real call applies the change in the same words
  When the MCP client calls the same "edit_fact" with dry_run false
  Then the result is "Changed: Position 'Senior Engineer': title 'Senior Engineer' -> 'Staff Engineer'"
  And "GET /api/facts" shows "Staff Engineer" without a restart of the web app

Scenario Outline: A refused write is a Failed result
  When the MCP client calls <tool> with <arguments> and dry_run <dry>
  Then the result is an error whose text starts with "Failed:"
  And "GET /api/facts" and "GET /api/graph" are unchanged

  Examples:
    | tool          | arguments                                   | dry   |
    | merge_facts   | a skill into a position                     | true  |
    | delete_fact   | fact_id "nope"                              | false |
    | add_fact      | an Achievement without parent_id            | true  |

Scenario: Writes from both processes are kept and seen
  When the MCP client adds 50 skills while "POST /api/facts" adds 50 other skills at the same time
  Then "GET /api/facts" lists all 100 skills
  And the MCP client's "list_skills" lists all 100 skills
  And after both processes restart, both still list all 100 skills
```
