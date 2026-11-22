---
id: '0004'
title: "Sites: show and hide pages"
status: Accepted
created: 2026-11-19
persona: "Job seeker"
target_bc: "sites"
feature: "WEB-004 Page visibility"
governing_prd: "PRD-0002"
scenarios:
  - "Hide a page"
  - "Show a hidden page again"
  - "Visibility changes do not create versions"
  - "Restore keeps the current visibility"
---

# US-0004 — Sites: show and hide pages

## Governing PRD
- [`PRD-0002: Sites (personal website manager)`](../../product/accepted/prd-0002-personal-website.md)

## User Story

**As a** Job seeker,
**I want** to hide pages that are not ready,
**So that** drafts stay out of my published site.

## Acceptance Criteria

```gherkin
Scenario: Hide a page
  Given the site "Portfolio" has a shown page "draft.html"
  When I click "Hide" for "draft.html" in the pages sidebar
  Then the pages sidebar marks "draft.html" as hidden
  And "GET /api/sites/<siteId>" shows "draft.html" with visibility "hidden"

Scenario: Show a hidden page again
  Given the page "draft.html" is hidden
  When I click "Show" for "draft.html" in the pages sidebar
  Then "GET /api/sites/<siteId>" shows "draft.html" with visibility "shown"

Scenario: Visibility changes do not create versions
  Given the page "draft.html" has 2 versions
  When I send "PATCH /api/sites/<siteId>/pages/<pageId>" with visibility "hidden"
  Then "GET /api/sites/<siteId>/pages/<pageId>/versions" still lists 2 versions

Scenario: Restore keeps the current visibility
  Given the page "draft.html" is hidden and has versions 1 and 2
  When I send "POST /api/sites/<siteId>/pages/<pageId>/versions/1/restore"
  Then version 3 exists
  And "draft.html" is still hidden
```
