# ADR-0016: Sites: each site is a git repository

## Status
Proposed (PRD-0002). Supersedes ADR-0011. Amends ADR-0013 point 7.

## Context
Sites (PRD-0002) keep every page save as a version, kept indefinitely, and restore creates a new version. ADR-0011 built that on `ObjectStore` with hand-written append-only rules: a version counter in `site.json`, a commit marker, and orphan-file handling. Git already gives immutable versions, an atomic commit, history and diffs. The owner has decided that page versions are git commits and the app mirrors the repo.

## Decision
1. **One git repo per site**, in the data directory, never in the source repo: `<data>/sites/<site_id>/`. The `Sites` service reaches it through a `SiteRepo` port; the adapter runs the `git` CLI.
2. **Pages are files.** Each page is `pages/<file_name>.html` with its GrapesJS project JSON beside it as `pages/<file_name>.grapes.json`. `site.json` at the repo root holds site metadata, the page list (page id, file name, title, description, visibility) and the export target. A rename is a `git mv` plus a `site.json` change in one commit.
3. **Version = commit.** Every change (save, AI batch, restore, rename, delete, settings) is exactly one commit. The API returns each version with its full commit id and a `number`: its 1-based position among the commits that touched that page, so the user-facing "version N" in the user stories and PRD keeps working. The version list for a page is `git log` of that page's files; `GET ?version=<number>` reads the files at that commit.
4. **Restore is a new commit** that copies the page's files from the old commit onto the current tree. History stays linear: no reset, revert of other commits, branch or rewrite, ever. Only one branch, `main`, exists.
5. **`base_version` is the commit the edit was based on.** A write succeeds only if `base_version` is the latest commit that touched that page's files; otherwise it is a conflict (HTTP 409) and writes nothing. The new commit's parent is the repo's current `HEAD`. Checking per page, not against `HEAD`, keeps a save to one page from making every other open page stale.
6. **Auto-save rule: every auto-save the server accepts is one commit.** The editor already waits for a pause in typing before it sends a save, so commits are bounded by that pause; a save whose files are identical to the current tree makes no commit and returns the current id. Batching saves into a later commit would add a second unsaved state between editor and repo, and a crash would lose edits the user saw as saved.
7. **Hidden pages stay in the repo.** Visibility is a field in `site.json`; export (ADR-0013) excludes hidden pages. The site repo is never pushed anywhere; the git export target is a separate repo.
8. **Publish label `v<n>` is a tag per publish.** After a publish succeeds, the app creates an annotated tag `v<n>` on the site-repo commit that was published, with `n` one more than the highest existing `v<n>` tag. This replaces the `publish_count` in the publish manifest (ADR-0013 point 7): the tag names the exact published state and the counter is derived from git, so there is nothing extra to keep in sync. Refused, failed and no-change publishes create no tag.
9. **git must be installed.** At startup the app runs `git --version`. If git is missing, Sites are disabled: Sites routes return HTTP 503 with an install message, and the rest of the app runs. Each site repo sets its own `user.name` and `user.email` on creation, so no global git config is needed.
10. **Writes are serialised** by one in-process lock per site. A crash mid-commit leaves the previous commit as `HEAD`; on load, uncommitted changes in a site's working tree are discarded (`git checkout -- .` and removal of untracked files), since they were never acknowledged to the client. A stale `.git/index.lock` from a crash is removed on load under the site lock.
11. Pure domain rules (conflict check, next tag number, export plan) keep Hypothesis property tests and mutmut coverage (ADR-0010). Service tests drive `Sites` through its public methods against a real temporary git repo.

## Consequences
- Positive: no hand-written versioning, commit marker or orphan rules; git's commit is the atomic step.
- Positive: the user can inspect, back up or clone any site with standard git tools.
- Positive: `git log`, `git show` and `git diff` give the version list, old content and before/after views for free.
- Negative: git becomes a runtime dependency; Sites are unavailable without it.
- Negative: each save spawns git processes, slower than a file write. Acceptable at auto-save rates.
- Negative: versions are never pruned, so each repo grows with every save (PRD-0002 Q4). Git's delta compression limits this.
- Negative: the per-site lock is in-process; git's `index.lock` makes a second process fail rather than corrupt the repo, but it is not a supported setup.
- Sites no longer use `ObjectStore`, so a non-filesystem storage adapter cannot hold sites.
