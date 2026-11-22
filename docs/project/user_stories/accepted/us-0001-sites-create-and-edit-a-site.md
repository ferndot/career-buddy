---
id: '0001'
title: "Sites: create a site and edit it"
status: Accepted
created: 2026-11-19
persona: "Job seeker"
target_bc: "sites"
feature: "WEB-001 Create a site and edit it in GrapesJS"
governing_prd: "PRD-0002"
scenarios:
  - "Create a site from the Sites screen"
  - "Open the full-page editor"
  - "Auto-save creates a version that survives a reload"
  - "Switch the canvas device"
  - "Block ids survive the editor round trip"
---

# US-0001 — Sites: create a site and edit it

## Governing PRD
- [`PRD-0002: Sites (personal website manager)`](../../product/accepted/prd-0002-personal-website.md)

## User Story

**As a** Job seeker,
**I want** to create a site and edit its page in a visual editor,
**So that** I can build a portfolio page without writing HTML.

## Acceptance Criteria

```gherkin
Scenario: Create a site from the Sites screen
  Given I am on the "/sites" screen
  When I click "New site" and enter the name "Portfolio"
  Then the site list shows "Portfolio" with its page count, last updated time and status
  And "GET /api/sites" includes a site named "Portfolio"

Scenario: Open the full-page editor
  Given I created the site "Portfolio" through "POST /api/sites"
  When I open "Portfolio" from the site list
  Then the URL is "/sites/<siteId>/<pageId>"
  And the editor shows the pages list, the canvas and the tabs "AI", "Page details", "Components" and "Style"
  And the app shell navigation is not shown

Scenario: Auto-save creates a version that survives a reload
  Given I have the editor open on a page at version 1
  When I type "Hello from my site" into the canvas and stop typing
  Then "GET /api/sites/<siteId>/pages/<pageId>/versions" lists version 2 with author "user"
  When I reload the browser
  Then the canvas shows "Hello from my site"

Scenario: Switch the canvas device
  Given I have the editor open
  When I click "Mobile" in the device toolbar
  Then the canvas frame is narrower than with "Tablet"
  When I click "Desktop"
  Then the canvas frame returns to full width

Scenario: Block ids survive the editor round trip
  Given I saved a version through "PUT /api/sites/<siteId>/pages/<pageId>" whose html has blocks with "data-block-id" values "b1" and "b2"
  When I open the page in the editor, edit the text of block "b2" and auto-save
  Then "GET /api/sites/<siteId>/pages/<pageId>" returns html that still has "data-block-id" values "b1" and "b2"
```
