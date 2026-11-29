---
id: '0002'
title: Sites (personal website manager)
status: Accepted
created: 2026-11-19
target_persona: Job seeker
component: sites
---

# PRD-0002 — Sites (personal website manager)

Status: Accepted
Accepted pending owner review.

## Who this is for

- **Job seeker**: wants a portfolio site built from their career facts, edited by hand where needed, and published to a repo that their site host deploys. Does not want to write HTML.

Persona: Job seeker in `docs/project/user_stories/PERSONAS.md`.

## What the person cannot do today

- CareerBuddy writes documents from career facts, but cannot make a website.
- Turning career facts into a portfolio site means writing HTML by hand, and the site then drifts from the facts.
- There is no way to publish to a folder or repo that a site host deploys.

## What good looks like

1. **Sites with pages**: the person creates a site, adds pages, and edits them in a full-page visual editor without writing HTML.
2. **Nothing is lost**: every save is a new version; any version can be restored; conflicting saves are caught, not overwritten.
3. **AI grounded in facts**: the AI chat edits blocks or generates pages, and every AI-written block cites career facts.
4. **Manual, safe publish**: publish always shows a plan and needs a confirm. It writes to a folder or commits and pushes to a git repo, and never force-pushes.

## What this does not do

- No hosting. The app does not deploy to Cloudflare Pages or any host.
- No zip export.
- No automatic publish.
- No tokens or credentials stored by the app. Git's credential helper handles authentication.
- The model never writes raw HTML.
- Pages do not follow later fact edits. They are snapshots.

## What it does

A **Sites** output option. A site has pages. Each page has versioned content, can be shown or hidden, and is edited in a full-page editor. An AI chat can update pages or generate new ones from career facts. Sites are exported to a folder or to a git repo.

### Decisions so far

| Topic | Decision |
|---|---|
| Output option | Top-level **Sites** nav item (Q1) |
| Editor | GrapesJS core, lazy-loaded (ADR-0012, proposed) |
| Editor layout | Full page, no app shell. Left: pages list. Middle: file name header with **Save**, GrapesJS canvas, floating device toolbar at the bottom (Desktop / Tablet / Mobile). Right: tabs **AI**, **Page details**, **Components**, **Style**. Right tabs collapse to icons when the panel is narrow. |
| Site list | Shows name, page count, last updated, and **status** |
| Page save | **Auto-save** after a short pause in typing. Each save creates a new version. |
| Save conflict | Dialog offers **Keep mine** (save my content as a new version on top of the newer one) and **Load version N** (discard my edits and load the newer one) |
| AI Send | Sends a message to the AI chat. The chat can edit blocks on the current page or generate new pages. **Disabled while the page has unsaved changes**, with a "Save first" note. Auto-save keeps this brief. |
| Versions | Append-only, kept indefinitely (Q4). Restore creates a new version. |
| Visibility | Shown or hidden per page. Hidden pages are not exported. Restore never changes visibility. |
| Publish | **Manual.** Always a plan, then a confirm. Never automatic. |
| Export targets | **Folder** and **Git**. Set per site in site settings. Zip is not a target. |
| Cloudflare Pages | **Out of scope for the app.** The owner of the target repo connects it to Cloudflare Pages. |

## Export targets

### Folder target

- Setting: a local folder path.
- Publish writes the shown pages' files into the folder.
- The plan lists files to add, change, and remove.
- A per-site manifest in the data directory records the files the app wrote and the folder path. Only manifest files can be removed. Other files in the folder are never touched. If the folder path changed since the last publish, nothing is removed.
- No network access.

### Git target

- Built on the folder target. Publish writes the same files, then `git add`, `git commit`, and `git push`.
- Setting: a local folder that is already a git repo with its remote configured. The user sets this up once. Git's own credential helper handles authentication, so the app stores no tokens.
- Refuses to publish if the working copy has uncommitted changes, or if the push is not a fast-forward. Never force-pushes.
- Commit message: `Publish <site> v<n>`, where `n` is one more than the highest existing `v<n>` tag on the site repo. A successful publish creates that tag on the published commit (ADR-0016 point 8). If nothing changed, publish says so, makes no commit and creates no tag.
- Publish is a confirmed action. The confirm dialog shows the plan and the commit message.
- Two histories: app versions are the source of truth for editing. Git commits record what was published.
- Caveat: a public repo makes the site and its history public. Use a dedicated repo.

## Domain model

Pure domain code in `src/career_buddy/domain/`.

| Type | Fields | Notes |
|---|---|---|
| `Site` | `id`, `name`, `created_at`, `pages`, `export_target` | Aggregate root. All page changes go through it. |
| `Page` | `id`, `file_name`, `title`, `description`, `visibility: shown \| hidden`, `head` | Visibility lives on the page, not on a version. |
| `PageVersion` | `number`, `blocks`, `html`, `css`, `project`, `author: user \| ai`, `note`, `created_at`, `fact_ids` | Immutable. `project` is the GrapesJS project JSON, used for exact reloads. AI-made versions have `project = None`. |
| `ExportTarget` | `kind: folder \| git`, `path`, `branch` (git only) | |

Invariants, each a pure function with a Hypothesis property test and mutmut coverage:

| Invariant | Function |
|---|---|
| Versions are append-only and contiguous. A stale `base_version` gives a conflict. | `next_version` |
| Restore creates a new version with the old content. Visibility is unchanged. | `restored` |
| File names are unique case-insensitively and match `[a-z0-9-]+\.html`. | `valid_file_name` |
| Exactly one shown `index.html`, or export refuses. | `export_plan` |
| Hidden pages are excluded from export. Links from shown pages to hidden or missing pages are flagged. | `export_plan` |
| Only manifest-recorded files are removed on export. | `export_plan` |
| Block ids are unique within a page. | `page_blocks` |

Export planning is in `domain/site_export.py`. The folder and git adapters only apply a plan.

## Storage

Each site is its own git repository in the data directory, never inside the source repo (ADR-0016). Pages are files; each commit is one version.

```
sites/<site_id>/.git/                         # the repo; branch main; commit = version; tag v<n> = publish
sites/<site_id>/site.json                     # site metadata, page list (id, file_name, title, description, visibility), export target
sites/<site_id>/pages/<file_name>.html        # page HTML
sites/<site_id>/pages/<file_name>.grapes.json # GrapesJS project JSON for exact reloads
sites/<site_id>/publish-manifest.json         # files last written by a folder publish, and their target paths (ADR-0013)
```


Each site is a git repository (ADR-0016). Every change is one commit, so versions are append-only by construction: a per-site lock serialises writes, a `base_version` check returns 409 when the page changed since that commit, and a crash mid-commit leaves the previous commit as `HEAD`. Uncommitted working-tree changes are discarded on load (ADR-0016 point 10).

Git working copies and the folder manifest live in the data directory, not in the repo.

## AI chat tools

The chat exposes block-level tools. The agent does not rewrite whole pages.

| Tool | Purpose | Mutates |
|---|---|---|
| `get_outline(page)` | Blocks in order: `block_id`, section kind, short text preview | No |
| `get_block(block_id)` | Full text and citations for one block | No |
| `apply_blocks(page, base_version, ops[])` | Batch of `replace`, `insert_after`, `delete`, `move` ops. Creates **one** new version. | Yes |
| `generate_pages(kinds, instructions)` | New pages built from facts, as block lists | Yes |
| `set_page_visibility(page, shown)` | Metadata only | Yes |
| `find_facts`, `get_position`, `list_skills` | Existing read tools | No |

Rules:

1. **The model never writes raw HTML.** It picks a section kind from a fixed enum (heading, paragraph, bullet list, experience entry, skill list) and supplies text. The server renders and sanitizes the HTML.
2. **Stable block ids.** Every block carries a `data-block-id` attribute. The agent must call `get_outline` first. The server rejects unknown ids.
3. **Per-op citations.** Each op carries `fact_ids`. `ground()` runs only on changed blocks, using `verify_prose`. Blocks that cite no fact are rejected.
4. **One batch, one version, one approval.** The approval card shows a per-block before and after. A stale `base_version` returns a conflict rather than applying.
5. **Batch cap** of about 20 ops. Larger changes take another turn.
6. **Privacy.** No name or contact details go to the model. The server inserts them from the profile after the copy is written.
7. **User edits in the editor are not grounded.** They are the user's own words.

The career chat is a generic toolset refactor first (WEB-006a), since `GraphCareerChat` is currently wired to the career tools.

## Editor

| Topic | Design |
|---|---|
| Package | `grapesjs` core (BSD-3) and `grapesjs-blocks-basic`. Not the Studio SDK. Lazy-loaded with `React.lazy`. |
| Stored per version | `project` (`getProjectData()`), `html` (`getHtml()`), `css` (`getCss()`). The backend cannot run GrapesJS, so it needs HTML for export. |
| Load | `loadProjectData(project)` if present, otherwise `setComponents(html)` and `setStyle(css)`. |
| Auto-save | After a pause in editing, `PUT` with `base_version`. Each save creates a version. |
| Save conflict (409) | Dialog: **Keep mine** (save on top of the newer version) or **Load version N** (discard mine). |
| Device toolbar | Floating segmented control at the bottom of the canvas. Calls `setDevice`. |
| Components and Style | GrapesJS `blockManager` and `styleManager` mounted into the right panel tabs. Keep them mounted and hide them when inactive. |
| AI while editing | Send is disabled while there are unsaved changes. When an AI version lands and the editor is clean, the page reloads. If the editor became dirty in between, a banner offers to review the new version. Refetches never write into GrapesJS state. |

**Risk to check first (WEB-001):** block ids must survive the GrapesJS round trip. If GrapesJS drops or renames `data-block-id`, the block-id scheme breaks. Confirm with a spike before building the AI tab.

## Frontend

Routes (`frontend/src/app/routes.tsx`):
- `/sites` inside `<AppShell>`.
- `/sites/:siteId/:pageId?` as a sibling of the shell, so the editor is full page.

| File (under ~400 lines each) | Role |
|---|---|
| `screens/sites/SitesScreen.tsx` | Site list with status, create, delete |
| `screens/sites/SiteEditorScreen.tsx` | Three-column layout and state |
| `screens/sites/PagesSidebar.tsx` | Page list, add, rename, show/hide |
| `screens/sites/EditorHeader.tsx` | File name, dirty dot, Save, History, Export |
| `screens/sites/GrapesCanvas.tsx` | Lazy GrapesJS mount behind an `EditorHandle` interface |
| `screens/sites/DeviceToolbar.tsx` | Floating device switcher |
| `screens/sites/RightSidebar.tsx` | AI, Page details, Components, Style tabs. Collapses to icons when narrow. |
| `screens/sites/PageDetailsTab.tsx` | Title, description, file name, visibility. Auto-saves with the page. |
| `screens/sites/HistoryDialog.tsx` | Versions, sandboxed preview, Restore |
| `screens/sites/SiteSettingsDialog.tsx` | Export target: folder path, or git folder and branch |
| `screens/sites/PublishDialog.tsx` | Plan, then confirm |
| `components/chat/ChatThread.tsx` | Extracted from `ChatSidebar.tsx` |

Visual design: see [websites-mockup.html](../idea/websites-mockup.html), with tokens from `frontend/src/theme/tokens.ts`.

Testing: Vitest against a fake `EditorHandle`. Playwright (ADR-0006) against the real editor.

## API

Prefix `/api/sites`, in the style of `saved_document_routes.py`.

| Method and path | Purpose |
|---|---|
| `GET /` · `POST /` · `GET /{id}` · `DELETE /{id}` | Sites |
| `PATCH /{id}` | Name and export target |
| `POST /{id}/pages` · `PATCH /{id}/pages/{pid}` · `DELETE /{id}/pages/{pid}` | Pages (metadata; PATCH never creates a version) |
| `GET /{id}/pages/{pid}?version=n` | A version (default head) |
| `PUT /{id}/pages/{pid}` | New version. 409 on conflict. |
| `GET /{id}/pages/{pid}/versions` · `POST .../versions/{n}/restore` | History |
| `POST /{id}/publish/plan` | Plan: files, skipped hidden pages, broken links, deletions |
| `POST /{id}/publish` | Requires `confirm: true` and the plan hash |
| `POST /{id}/chat` | AG-UI chat with `page_id` and `base_version` in `forwardedProps` |

The publish plan and publish endpoints are the only ones with side effects outside the app.

## Backlog

Each slice is `target_bc: sites`, cites PRD-0002, and needs its own user story in `docs/project/user_stories/accepted/`.

### Prerequisites

| ID | Artifact |
|---|---|
| WEB-000a | This PRD, accepted (pending owner review). Job seeker persona added to `PERSONAS.md`. |
| WEB-000b | ADR-0016 sites as git repositories (supersedes ADR-0011). ADR-0012 GrapesJS core as the editor (supersedes, for Sites, the note in `plan-v2.md:307`). ADR-0013 export targets and publish confirmation. ADR-0014 career chat on AG-UI as a generic toolset. All Proposed. |
| WEB-000c | ADR-0009 numbering conflict fixed: AGENTS.md invariant 8, DoR items 4-5 and DoD items 3-4 now cite ADR-0010 (property-based and mutation testing). Still open: add `pytest-bdd` to dev dependencies. |

### Slices

| ID | Slice | Extra ADRs |
|---|---|---|
| WEB-001 | Create a site. Open the editor. Edit in GrapesJS. Switch devices. Auto-save creates versions. Reload shows them. Includes the block-id round-trip spike. | 0016, 0012 |
| WEB-002 | Pages sidebar: add, rename, switch. File-name uniqueness. Page details tab. | 0016 |
| WEB-003 | History: list, preview, restore as a new version. Save-conflict dialog (Keep mine / Load version N). | 0016 |
| WEB-004 | Show and hide pages. | 0016 |
| WEB-005 | Folder export target: site settings, plan view, manifest, confirmed publish. | 0013 |
| WEB-006 | Git export target: dirty-tree and non-fast-forward refusals, commit and push, confirmed publish. | 0013 |
| WEB-007a | Refactor the career chat into a generic toolset. Extract `ChatThread`. Existing chat tests unchanged. | 0009, 0014 |
| WEB-007b | AI tab: `get_outline`, `get_block`, `apply_blocks`, grounded per block, one version per batch, Send disabled while dirty. | 0010, 0014 |
| WEB-008 | `generate_pages` with section-kind enum, the grounding accept loop, and server-side sanitizing. | 0009, 0014 |

All slices are also governed by ADR-0010 (property-based and mutation testing) for the domain invariants above.

## Checkable Outcomes

1. `POST /api/sites` creates a site; `GET /api/sites` lists it with name, page count, last updated and status.
2. Each `PUT /api/sites/{id}/pages/{pid}` with the current `base_version` creates exactly one new version; a stale `base_version` returns 409 and creates none.
3. Restoring version N creates version head+1 with N's content and leaves visibility unchanged.
4. A second page with the same file name, ignoring case, or a name not matching `[a-z0-9-]+\.html`, is rejected.
5. `POST /api/sites/{id}/publish/plan` excludes hidden pages, flags links to hidden or missing pages, and refuses without exactly one shown `index.html`.
6. Folder publish removes only files listed in the publish manifest; other files in the folder are unchanged.
7. Git publish refuses a dirty working copy and a push the remote rejects without force (remote branch has commits the local branch lacks), never force-pushes, and makes no commit when nothing changed. Each pushed commit is `Publish <site> v<n>`, with `n` one more than the last pushed publish.
8. `POST /api/sites/{id}/publish` without `confirm: true` and the current plan hash writes nothing.
9. One approved `apply_blocks` batch creates exactly one version; every changed block cites at least one fact, or the batch is rejected.
10. AI-generated pages contain no HTML that the model wrote: only server-rendered, sanitized section kinds.

## Linked User Stories

| Story | Slice |
|---|---|
| [US-0001](../../user_stories/accepted/us-0001-sites-create-and-edit-a-site.md) | WEB-001 |
| [US-0002](../../user_stories/accepted/us-0002-sites-manage-pages.md) | WEB-002 |
| [US-0003](../../user_stories/accepted/us-0003-sites-history-and-save-conflicts.md) | WEB-003 |
| [US-0004](../../user_stories/accepted/us-0004-sites-show-and-hide-pages.md) | WEB-004 |
| [US-0005](../../user_stories/accepted/us-0005-sites-publish-to-a-folder.md) | WEB-005 |
| [US-0006](../../user_stories/accepted/us-0006-sites-publish-to-a-git-repo.md) | WEB-006 |
| [US-0007](../../user_stories/accepted/us-0007-sites-generic-chat-toolset.md) | WEB-007a |
| [US-0008](../../user_stories/accepted/us-0008-sites-ai-block-editing.md) | WEB-007b |
| [US-0009](../../user_stories/accepted/us-0009-sites-generate-pages.md) | WEB-008 |

## Implementing Backlog Tasks

<!-- Added during decomposition -->


## Open questions

All decided by the design owner on 2026-11-19. None changes the scope the owner set.

| # | Question | Status | Decision |
|---|---|---|---|
| Q1 | Is "output option" a top-level nav item or a tab under Documents? | Decided | Top-level **Sites**. The editor already runs outside the app shell at `/sites/...`, so a Documents tab would add a level without sharing any screen. |
| Q2 | GrapesJS bundle size and licence check | Decided | WEB-001 gate: both packages declare BSD-3-Clause, and GrapesJS appears only in a lazy chunk, never the main entry chunk. Editor chunk size is recorded, not capped (ADR-0012). |
| Q3 | Links from shown pages to hidden pages: block export, or warn? | Decided | Warn, listed in the plan before confirm. Blocking would force edits to every linking page just to hide a draft. |
| Q4 | Keep how many versions? | Decided | Keep all. Versions are small JSON, and pruning would break "any version can be restored". |
| Q6 | Delete a page: hard or soft? | Decided | Not a separate concept. The app mirrors the target repo: deleting a page removes it from the site, and the next publish removes its file. Recovery is the git history of the target repo, not an in-app trash. Deletion is still confirmed. The app keeps no soft-delete state. |
| Q7 | Approve AI changes, given that versions make them undoable? | Decided | Yes. Every mutating tool waits for approval, as in the career chat (ADR-0014). |
| Q8 | Pages are frozen snapshots and don't follow fact edits. Add a regenerate action? | Decided | No regenerate action. Pages are snapshots; `generate_pages` makes a fresh page when wanted. |
| Q9 | What is `n` in `Publish <site> v<n>`? | Decided | One more than the highest `v<n>` tag on the site repo. A successful publish creates the tag (ADR-0016 point 8). |
| Q10 | A version left by a crash mid-save? | Decided | Not possible as a partial version: a version is a git commit, and a crash leaves the previous commit as `HEAD` (ADR-0016). |
| Q11 | Does a scripted test model count as a public frontdoor for the AI stories? | Decided | Yes. Only the provider's HTTP responses are faked; the connection, graph, tools, grounding, sanitizing and storage are real (ADR-0014). |
| R1 | Canvas is a same-origin iframe and the app has no CSP | Decided | Server-side sanitizing of AI HTML; history previews in `<iframe sandbox>` without scripts or same-origin. CSP is a follow-up task outside this PRD (ADR-0012). |
| R2 | Chat refactor changes a shipped feature | Decided | Existing chat tests must pass with no edits (US-0007). |
| R3 | Block ids may not survive GrapesJS round trip | Decided | Spike in WEB-001. If ids do not survive, WEB-007b and WEB-008 stop until ADR-0014 names another id scheme. |
