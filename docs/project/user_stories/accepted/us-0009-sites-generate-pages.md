---
id: '0009'
title: "Sites: AI generates pages from career facts"
status: Accepted
created: 2026-11-19
persona: "Job seeker"
target_bc: "sites"
feature: "WEB-008 generate_pages with section kinds, grounding and sanitizing"
governing_prd: "PRD-0002"
scenarios:
  - "Generate a page after approval"
  - "Every generated block cites a fact"
  - "Model text is never rendered as HTML"
  - "An unknown section kind is rejected"
  - "Contact details never go to the model"
---

# US-0009 — Sites: AI generates pages from career facts

## Governing PRD
- [`PRD-0002: Sites (personal website manager)`](../../product/accepted/prd-0002-personal-website.md)

## User Story

**As a** Job seeker,
**I want** the AI to generate new pages from my career facts,
**So that** I start from grounded content instead of a blank page.

## Acceptance Criteria

```gherkin
Background:
  Given a scripted model is connected as a custom model connection in settings (ADR-0014 point 11)
  And my career graph has the position "Engineer at Acme" and the skill "Python"
  And I have the editor open on the site "Portfolio" with the "AI" tab selected

Scenario: Generate a page after approval
  Given the scripted model calls "generate_pages" for an experience page whose blocks each cite "Engineer at Acme" or "Python"
  When I send "Make an experience page"
  Then an approval card describes the new page
  And "GET /api/sites/<siteId>" lists no new page yet
  When I approve
  Then the pages sidebar lists a new page
  And its first version has author "ai"

Scenario: Every generated block cites a fact
  Given the scripted model calls "generate_pages" with a page in which one block cites no fact, and answers every revision request with that block still uncited
  When I send "Make an experience page"
  Then the next request the app sent to the model asks it to revise only the rejected block
  And no approval card is shown
  And "GET /api/sites/<siteId>" lists no new page

Scenario: Model text is never rendered as HTML
  Given the scripted model calls "generate_pages" with a cited paragraph whose text is "<script>alert(1)</script>"
  When I send "Make an experience page" and approve the generated page
  Then "GET /api/sites/<siteId>/pages/<pageId>" returns html with no "script" element
  And the canvas shows the text literally

Scenario: An unknown section kind is rejected
  Given the scripted model calls "generate_pages" with a block of section kind "raw_html"
  When I send "Make an experience page"
  Then the tool result the app sent back to the model rejects the block for its section kind
  And "GET /api/sites/<siteId>" lists no page with that block

Scenario: Contact details never go to the model
  Given my profile has the name "Sam Example" and the email "sam@example.com"
  And the scripted model calls "generate_pages" for an about page with a cited heading block
  When I send "Make an about page" and approve it
  Then no request to the model contains "Sam Example" or "sam@example.com"
  And the generated page shows "Sam Example" where the profile name belongs
```
