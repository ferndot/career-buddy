---
id: '0002'
title: "Sites: add, rename and switch pages"
status: Accepted
created: 2026-11-19
persona: "Job seeker"
target_bc: "sites"
feature: "WEB-002 Pages sidebar and Page details tab"
governing_prd: "PRD-0002"
scenarios:
  - "Add a page"
  - "Switch between pages"
  - "Rename a page without creating a version"
  - "Reject a duplicate file name"
  - "Reject an invalid file name"
  - "Edit page title and description"
---

# US-0002 — Sites: add, rename and switch pages

## Governing PRD
- [`PRD-0002: Sites (personal website manager)`](../../product/accepted/prd-0002-personal-website.md)

## User Story

**As a** Job seeker,
**I want** to add, rename and switch between pages of my site,
**So that** my portfolio can have more than one page with clean file names.

## Acceptance Criteria

```gherkin
Scenario: Add a page
  Given I have the editor open on the site "Portfolio"
  When I click "Add page" in the pages sidebar and enter the file name "about.html"
  Then the pages sidebar lists "about.html"
  And "GET /api/sites/<siteId>" lists a page with file name "about.html"

Scenario: Switch between pages
  Given the site "Portfolio" has pages "index.html" and "about.html" with different content
  When I click "about.html" in the pages sidebar
  Then the URL is "/sites/<siteId>/<aboutPageId>"
  And the canvas shows the content of the head version of "about.html"

Scenario: Rename a page without creating a version
  Given the page "about.html" has 2 versions
  When I change its file name to "about-me.html" in the "Page details" tab
  Then the pages sidebar lists "about-me.html"
  And "GET /api/sites/<siteId>/pages/<pageId>/versions" still lists 2 versions

Scenario: Reject a duplicate file name
  Given the site "Portfolio" has a page "about.html"
  When I send "POST /api/sites/<siteId>/pages" with file name "about.html"
  Then the response is a 4xx error naming the duplicate file name
  And the site still has one page named "about.html"

Scenario Outline: Reject an invalid file name
  Given I have the editor open on the site "Portfolio"
  When I add a page with the file name "<name>"
  Then the page is not created and an error explains the allowed file names

  Examples:
    | name         |
    | About.html   |
    | my page.html |
    | about        |
    | about.htm    |

Scenario: Edit page title and description
  Given I have the "Page details" tab open for "about.html"
  When I set the title to "About me" and the description to "Who I am" and stop typing
  Then "GET /api/sites/<siteId>" shows the page "about.html" with title "About me" and description "Who I am"
```
