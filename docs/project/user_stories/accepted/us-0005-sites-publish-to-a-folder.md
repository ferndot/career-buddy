---
id: '0005'
title: "Sites: publish to a folder"
status: Accepted
created: 2026-11-19
persona: "Job seeker"
target_bc: "sites"
feature: "WEB-005 Folder export target"
governing_prd: "PRD-0002"
scenarios:
  - "Set a folder export target"
  - "The plan skips hidden pages and flags broken links"
  - "The plan refuses without one shown index page"
  - "Publish needs confirmation and the current plan hash"
  - "Publish removes only files it wrote"
  - "A new folder path removes nothing"
---

# US-0005 — Sites: publish to a folder

## Governing PRD
- [`PRD-0002: Sites (personal website manager)`](../../product/accepted/prd-0002-personal-website.md)

## User Story

**As a** Job seeker,
**I want** to publish my site's shown pages to a folder after reviewing a plan,
**So that** my host can serve them and nothing else in the folder is touched.

## Acceptance Criteria

```gherkin
Scenario: Set a folder export target
  Given I have the site "Portfolio" open
  When I open site settings, choose "Folder" and enter an empty folder path
  Then "GET /api/sites/<siteId>" shows an export target of kind "folder" with that path

Scenario: The plan skips hidden pages and flags broken links
  Given the site has shown pages "index.html" and "about.html" and a hidden page "draft.html"
  And "index.html" links to "draft.html" and to "missing.html"
  When I send "POST /api/sites/<siteId>/publish/plan"
  Then the plan lists "index.html" and "about.html" as files to add
  And lists "draft.html" as a skipped hidden page
  And flags the links to "draft.html" and "missing.html"

Scenario: The plan refuses without one shown index page
  Given the site has no shown page named "index.html"
  When I click "Publish"
  Then the plan says publish needs exactly one shown "index.html"
  And the "Confirm" button is disabled

Scenario: Publish needs confirmation and the current plan hash
  Given I fetched a publish plan and its hash
  When I send "POST /api/sites/<siteId>/publish" without "confirm: true"
  Then the response is an error and the folder is unchanged
  When I edit a page and send the publish request with "confirm: true" and the old hash
  Then the response is an error and the folder is unchanged
  When I click "Publish", review the plan and click "Confirm"
  Then the folder contains "index.html" and "about.html"

Scenario: Publish removes only files it wrote
  Given I published "index.html" and "about.html" to the folder
  And the folder also contains "notes.txt", which the app did not write
  When I hide "about.html" and publish again with confirmation
  Then the plan listed "about.html" for removal
  And the folder no longer contains "about.html"
  And "notes.txt" is unchanged

Scenario: A new folder path removes nothing
  Given I published "index.html" and "about.html" to folder A
  And folder B contains an "about.html" that the app did not write
  When I set the export target to folder B, hide "about.html" and publish with confirmation
  Then the plan lists no files for removal
  And the "about.html" in folder B is unchanged
```
