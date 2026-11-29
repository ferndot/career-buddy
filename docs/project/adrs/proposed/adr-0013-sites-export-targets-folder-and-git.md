# ADR-0013: Sites: export targets as a port (folder and git)

## Status
Proposed (PRD-0002). Point 2's manifest path and point 7's counter are amended by ADR-0016 (the site repo is git; publish labels come from `v<n>` tags, not `publish_count`).

## Context
A job seeker publishes a site to a folder, or to a git repo that their site host deploys. Publishing writes outside the app and, for git, to a remote that may be public, so it must never happen by accident or destroy files the app did not write.

## Decision
1. Export targets are a port. Planning is pure domain code (`domain/site_export.py`, `export_plan`); adapters only apply a plan. Two adapters exist: **folder** and **git**. The target is set per site in site settings.
2. **Folder target**: writes the shown pages' files into a local folder. A per-site publish manifest (`sites/<site_id>/publish-manifest.json`) records the files the app wrote and the target path they were written to. Only manifest-listed files can be removed; other files are never touched. If the target path in settings differs from the manifest's path, the plan removes nothing. No network access.
3. **Git target** is built on the folder target: it writes the same files, then runs `git add`, `git commit` and `git push`.
   - The folder must already be a git repo with its remote configured by the user.
   - The app stores no tokens. Git's own credential helper authenticates.
   - Publish refuses if the working copy has uncommitted changes, or if the push is not a fast-forward. The fast-forward check (fetch, then compare with the remote branch) runs before any file is written or committed. It never force-pushes.
   - Commit message: `Publish <site> v<n>` (`n` per point 7). If nothing changed, no commit is made.
4. Publish is always two steps: `POST /api/sites/{id}/publish/plan` returns the plan and its hash; `POST /api/sites/{id}/publish` needs `confirm: true` and that hash. A changed plan or missing confirm writes nothing.
5. The plan excludes hidden pages, flags links to hidden or missing pages as warnings (they do not block publish), lists additions, changes and removals, and refuses unless exactly one shown `index.html` exists.
6. Cloudflare Pages, other hosts and zip export are out of scope. The repo owner connects the repo to a host.
7. **`n` is a site-level publish counter** (superseded by ADR-0016 point 8: `n` is one more than the highest `v<n>` tag on the site repo; the manifest keeps no counter). Original text: stored as `publish_count` in the publish manifest. A publish uses `publish_count + 1`; the manifest is written with the new count only after the files were written (folder) or the push succeeded (git). Refused, failed and no-change publishes do not use a number. The counter belongs to the site, so it continues across target changes. The folder target shows the same number in its plan.

**Why a publish counter, not the home page head (point 7).** The home page's head version changes on every auto-save and restore, not on publish, so the number would jump between publishes. Worse, a publish that changes only `about.html` would repeat the previous message. A counter gives one number per published state, in order. The manifest is the right home: publish already writes it, under the per-site lock, as its last step.

## Consequences
- Positive: publish cannot delete user files, overwrite remote history, or leak credentials through the app.
- Positive: export rules are testable as pure functions with Hypothesis and mutmut (ADR-0010).
- Negative: the user must set up the git repo and credentials once, outside the app.
- Negative: two histories exist. App versions are the editing source of truth; git commits record what was published.
- A public repo makes the site and its publish history public. The UI tells the user to use a dedicated repo.
