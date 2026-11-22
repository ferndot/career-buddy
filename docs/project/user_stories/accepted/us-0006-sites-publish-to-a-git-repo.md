---
id: '0006'
title: "Sites: publish to a git repo"
status: Accepted
created: 2026-11-19
persona: "Job seeker"
target_bc: "sites"
feature: "WEB-006 Git export target"
governing_prd: "PRD-0002"
scenarios:
  - "Publish commits and pushes"
  - "Refuse a dirty working copy"
  - "Refuse a push that is not a fast-forward"
  - "Nothing to publish makes no commit and uses no number"
  - "A refused publish uses no number"
  - "The confirm dialog shows the plan and commit message"
---

# US-0006 — Sites: publish to a git repo

## Governing PRD
- [`PRD-0002: Sites (personal website manager)`](../../product/accepted/prd-0002-personal-website.md)

## User Story

**As a** Job seeker,
**I want** to publish my site as a commit pushed to my site's repo,
**So that** my host deploys it, without the app holding my credentials or rewriting history.

## Acceptance Criteria

```gherkin
Background:
  Given a bare git repo "remote.git" created with "git init --bare"
  And a clone of it, with one commit pushed, set as the git export target of the site "Portfolio" in site settings

Scenario: Publish commits and pushes
  Given the site has a shown page "index.html" and has never been published
  When I click "Publish" and confirm
  Then "git log" in "remote.git" shows a new commit with the message "Publish Portfolio v1"
  And that commit contains "index.html"

Scenario: Refuse a dirty working copy
  Given I changed a tracked file in the clone with no commit
  When I click "Publish" and confirm
  Then publish refuses and says the working copy has uncommitted changes
  And "remote.git" has no new commit

Scenario: Refuse a push that is not a fast-forward
  Given another clone pushed a new commit to "remote.git"
  When I click "Publish" and confirm
  Then publish refuses and says the push is not a fast-forward
  And the head of "remote.git" is still the other clone's commit

Scenario: Nothing to publish makes no commit and uses no number
  Given I published the site once, as "Publish Portfolio v1", and changed nothing since
  When I click "Publish"
  Then the plan says nothing changed
  And "remote.git" has no new commit
  When I edit "index.html", click "Publish" and confirm
  Then the new commit in "remote.git" has the message "Publish Portfolio v2"

Scenario: A refused publish uses no number
  Given I published the site once, as "Publish Portfolio v1"
  And another clone pushed a new commit to "remote.git"
  When I edit "index.html", click "Publish" and confirm
  Then publish refuses and says the push is not a fast-forward
  When I pull the other clone's commit into my clone, click "Publish" and confirm
  Then the new commit in "remote.git" has the message "Publish Portfolio v2"

Scenario: The confirm dialog shows the plan and commit message
  Given the site has an unpublished change to "index.html"
  When I click "Publish"
  Then the dialog lists "index.html" as changed and shows the commit message
  And "remote.git" has no new commit until I click "Confirm"
```
