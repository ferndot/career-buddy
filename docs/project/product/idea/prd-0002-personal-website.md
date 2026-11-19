---
id: '0002'
title: Personal website manager
status: Idea
created: 2026-11-19
target_persona: Job seeker
component: websites
---

# PRD-0002 — Personal website manager

Status: design draft. Not yet accepted. Prerequisites are listed in [Backlog](#backlog).

## Who this is for

- **Job seeker**: wants a portfolio site built from their career facts, edited by hand where needed, and published to a repo that their site host deploys. Does not want to write HTML.

No persona exists yet for this job seeker in `docs/project/user_stories/PERSONAS.md` (see WEB-000a).

## What it does

A **Websites** output option. A site has pages. Each page has versioned content, can be shown or hidden, and is edited in a full-page editor. An AI chat can update pages or generate new ones from career facts. Sites are exported to a folder or to a git repo.

### Decisions so far

| Topic | Decision |
|---|---|
| Output option | Top-level **Websites** nav item (assumed; see Open questions Q1) |
| Editor | GrapesJS core, lazy-loaded (ADR-0011 to write) |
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
- A per-site manifest in the data directory records the files the app wrote. Only manifest files can be removed. Other files in the folder are never touched.
- No network access.

### Git target

- Built on the folder target. Publish writes the same files, then `git add`, `git commit`, and `git push`.
- Setting: a local folder that is already a git repo with its remote configured. The user sets this up once. Git's own credential helper handles authentication, so the app stores no tokens.
- Refuses to publish if the working copy has uncommitted changes, or if the push is not a fast-forward. Never force-pushes.
- Commit message: `Publish <site> v<n>`. If nothing changed, publish says so and makes no commit.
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

Stored via the existing `ObjectStore`, under `sites/<site_id>/`. Key segments are uuids or numbers. File names never appear in keys.

```
sites/<site_id>/site.json                     # Site metadata incl. export target; written LAST as commit marker
sites/<site_id>/pages/<page_id>/v/<n>.json    # one PageVersion, written once
sites/<site_id>/publish-manifest.json         # files last written by publish
```

Append-only is enforced in `Sites`: a per-site lock, an `exists()` check before writing a version, and a `base_version` check that returns 409 on conflict. `ObjectStore.put` itself overwrites, so this check is the only guard.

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
- `/websites` inside `<AppShell>`.
- `/websites/:siteId/:pageId?` as a sibling of the shell, so the editor is full page.

| File (under ~400 lines each) | Role |
|---|---|
| `screens/websites/WebsitesScreen.tsx` | Site list with status, create, delete |
| `screens/websites/SiteEditorScreen.tsx` | Three-column layout and state |
| `screens/websites/PagesSidebar.tsx` | Page list, add, rename, show/hide |
| `screens/websites/EditorHeader.tsx` | File name, dirty dot, Save, History, Export |
| `screens/websites/GrapesCanvas.tsx` | Lazy GrapesJS mount behind an `EditorHandle` interface |
| `screens/websites/DeviceToolbar.tsx` | Floating device switcher |
| `screens/websites/RightSidebar.tsx` | AI, Page details, Components, Style tabs. Collapses to icons when narrow. |
| `screens/websites/PageDetailsTab.tsx` | Title, description, file name, visibility. Auto-saves with the page. |
| `screens/websites/HistoryDialog.tsx` | Versions, sandboxed preview, Restore |
| `screens/websites/SiteSettingsDialog.tsx` | Export target: folder path, or git folder and branch |
| `screens/websites/PublishDialog.tsx` | Plan, then confirm |
| `components/chat/ChatThread.tsx` | Extracted from `ChatSidebar.tsx` |

Visual design: see [websites-mockup.html](websites-mockup.html), with tokens from `frontend/src/theme/tokens.ts`.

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

Each slice is `target_bc: websites`, cites PRD-0002, and needs its own user story in `docs/project/user_stories/accepted/`.

### Prerequisites

| ID | Artifact |
|---|---|
| WEB-000a | This PRD, accepted. Plus a Job seeker persona in `PERSONAS.md` (today the personas are template placeholders). |
| WEB-000b | ADR-0010 site storage and append-only versions. ADR-0011 GrapesJS core as the editor (supersedes the stale note in `plan-v2.md:307`). ADR-0012 export targets and publish confirmation. ADR-0013 career chat on AG-UI as a generic toolset. |
| WEB-000c | Fix the ADR-0009 numbering conflict. AGENTS.md invariants 1, 4, and 5 cite ADR-0009 for Hypothesis and mutmut, but ADR-0009 is the document writer. Add `pytest-bdd` to dev dependencies. |

### Slices

| ID | Slice | Extra ADRs |
|---|---|---|
| WEB-001 | Create a site. Open the editor. Edit in GrapesJS. Switch devices. Auto-save creates versions. Reload shows them. Includes the block-id round-trip spike. | 0010, 0011 |
| WEB-002 | Pages sidebar: add, rename, switch. File-name uniqueness. Page details tab. | 0010 |
| WEB-003 | History: list, preview, restore as a new version. Save-conflict dialog (Keep mine / Load version N). | 0010 |
| WEB-004 | Show and hide pages. | 0010 |
| WEB-005 | Folder export target: site settings, plan view, manifest, confirmed publish. | 0012 |
| WEB-006 | Git export target: dirty-tree and non-fast-forward refusals, commit and push, confirmed publish. | 0012 |
| WEB-007a | Refactor the career chat into a generic toolset. Extract `ChatThread`. Existing chat tests unchanged. | 0009, 0013 |
| WEB-007b | AI tab: `get_outline`, `get_block`, `apply_blocks`, grounded per block, one version per batch, Send disabled while dirty. | 0009, 0013 |
| WEB-008 | `generate_pages` with section-kind enum, the grounding accept loop, and server-side sanitizing. | 0009, 0013 |

## Open questions

| # | Question | Assumed |
|---|---|---|
| Q1 | Is "output option" a top-level nav item or a tab under Documents? | Top-level Websites |
| Q2 | GrapesJS bundle size and licence check | Measure in WEB-001. Core only, lazy-loaded. |
| Q3 | Links from shown pages to hidden pages: block export, or warn? | Warn, listed in the plan |
| Q4 | Keep how many versions? | Keep all |
| Q6 | Delete a page: hard or soft? | Hard, with confirmation |
| Q7 | Approve AI changes, given that versions make them undoable? | Yes, consistent with the career chat |
| Q8 | Pages are frozen snapshots and don't follow fact edits. Add a regenerate action? | Snapshots, with `generate_pages` available |
| R1 | Canvas is a same-origin iframe and the app has no CSP | Server-side sanitizing, sandboxed history previews, CSP task later |
| R2 | Chat refactor changes a shipped feature | Chat tests must pass unchanged |
| R3 | Block ids may not survive GrapesJS round trip | Spike in WEB-001 |
