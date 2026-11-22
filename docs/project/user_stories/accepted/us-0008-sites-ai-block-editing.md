---
id: '0008'
title: "Sites: AI edits page blocks"
status: Accepted
created: 2026-11-19
persona: "Job seeker"
target_bc: "sites"
feature: "WEB-007b AI tab with block-level tools"
governing_prd: "PRD-0002"
scenarios:
  - "Send is disabled while the page has unsaved changes"
  - "An approved batch creates one version"
  - "A block without fact citations is rejected"
  - "A stale batch is a conflict"
  - "An AI version does not overwrite unsaved edits"
---

# US-0008 — Sites: AI edits page blocks

## Governing PRD
- [`PRD-0002: Sites (personal website manager)`](../../product/accepted/prd-0002-personal-website.md)

## User Story

**As a** Job seeker,
**I want** to ask the AI tab to rewrite parts of a page from my career facts,
**So that** I get grounded copy I can review before it lands.

## Acceptance Criteria

```gherkin
Background:
  Given a scripted model is connected as a custom model connection in settings (ADR-0014 point 11)
  And my career graph has the position "Engineer at Acme" and the skill "Python"
  And I have the editor open on "index.html" at version 3, with blocks "intro" and "skills", and the "AI" tab selected

Scenario: Send is disabled while the page has unsaved changes
  When I edit the canvas and auto-save has not run yet
  Then "Send" is disabled with the note "Save first"
  When auto-save completes
  Then "Send" is enabled

Scenario: An approved batch creates one version
  Given the scripted model calls "get_outline", then "apply_blocks" with base_version 3 replacing "intro" and "skills", each op citing a fact id of "Engineer at Acme" or "Python"
  When I send "Rewrite the intro and the skills list from my facts"
  Then an approval card shows each changed block before and after
  And the page is still at version 3
  When I approve
  Then "GET /api/sites/<siteId>/pages/<pageId>/versions" lists exactly one new version, version 4, with author "ai"
  And the canvas shows version 4

Scenario: A block without fact citations is rejected
  Given the scripted model calls "apply_blocks" with an op replacing "intro" and no "fact_ids"
  When I send "Rewrite the intro"
  Then the tool result the app sent back to the model rejects the op for citing no fact
  And no approval card is shown
  And the page is still at version 3

Scenario: A stale batch is a conflict
  Given the scripted model's "apply_blocks" batch with "base_version" 3 is waiting for approval
  And I saved version 4 from the editor
  When I approve the batch
  Then the chat reports a conflict
  And the page is still at version 4

Scenario: An AI version does not overwrite unsaved edits
  Given the scripted model's "apply_blocks" batch with "base_version" 3 is waiting for approval
  When I approve it, and before version 4 loads I type into the canvas
  Then a banner offers to review version 4
  And the canvas still shows my unsaved edit
```
