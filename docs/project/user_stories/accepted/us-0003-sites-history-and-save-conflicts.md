---
id: '0003'
title: "Sites: version history and save conflicts"
status: Accepted
created: 2026-11-19
persona: "Job seeker"
target_bc: "sites"
feature: "WEB-003 History, restore and the save-conflict dialog"
governing_prd: "PRD-0002"
scenarios:
  - "List and preview versions"
  - "Restore creates a new version"
  - "A stale save is a conflict"
  - "Keep mine after a conflict"
  - "Load the newer version after a conflict"
---

# US-0003 — Sites: version history and save conflicts

## Governing PRD
- [`PRD-0002: Sites (personal website manager)`](../../product/accepted/prd-0002-personal-website.md)

## User Story

**As a** Job seeker,
**I want** every save kept and any version restorable,
**So that** I never lose work, even when two edits collide.

## Acceptance Criteria

```gherkin
Scenario: List and preview versions
  Given the page "index.html" has versions 1, 2 and 3
  When I click "History" in the editor header
  Then the history dialog lists versions 1, 2 and 3 with author and time
  When I select version 1
  Then its preview is shown in a sandboxed iframe

Scenario: Restore creates a new version
  Given the page "index.html" is hidden and has versions 1, 2 and 3
  When I restore version 1 from the history dialog
  Then "GET /api/sites/<siteId>/pages/<pageId>/versions" lists version 4
  And version 4 has the same html as version 1
  And the page is still hidden

Scenario: A stale save is a conflict
  Given the page "index.html" is at version 3
  When I send "PUT /api/sites/<siteId>/pages/<pageId>" with "base_version" 2
  Then the response status is 409
  And the page is still at version 3

Scenario: Keep mine after a conflict
  Given I have the editor open on "index.html" at version 3
  And another client saved version 4 through "PUT /api/sites/<siteId>/pages/<pageId>"
  When I edit the canvas and auto-save runs
  Then a dialog offers "Keep mine" and "Load version 4"
  When I click "Keep mine"
  Then version 5 exists with my edit

Scenario: Load the newer version after a conflict
  Given the save-conflict dialog offers "Load version 4"
  When I click "Load version 4"
  Then the canvas shows the content of version 4
  And no version 5 is created
```
