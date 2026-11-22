# ADR-0011: Sites: storage and append-only page versions

> **Superseded by ADR-0016** (each site is a git repository).

## Status
Superseded by ADR-0016 (PRD-0002)

## Context
Sites (PRD-0002) keep every page save as a version, kept indefinitely, and restore creates a new version. The app already has an `ObjectStore` port (`application/ports.py`) with `put`, `get`, `exists`, `delete` and `list(prefix)`. `put` overwrites, so the store alone cannot keep versions immutable. Two writers (auto-save and an AI batch) can target the same page at once.

## Decision
1. Sites are stored through the existing `ObjectStore`, under `sites/<site_id>/`:
   - `sites/<site_id>/site.json`: site metadata, pages and export target.
   - `sites/<site_id>/pages/<page_id>/v/<n>.json`: one `PageVersion`, written once.
   - `sites/<site_id>/publish-manifest.json`: files last written by publish, their target path, and the publish counter (ADR-0013).
2. Key segments are uuids or version numbers. File names never appear in keys, so a rename touches only `site.json`.
3. The `Sites` application service enforces append-only, since `ObjectStore.put` does not:
   - one lock per site around every write;
   - a new version is always numbered head + 1, where head is the value in `site.json`; a number at or below head is never written;
   - a `base_version` check: a write whose `base_version` is not the current head is a conflict (HTTP 409) and writes nothing.
4. `site.json` is written last in every change and is the commit marker. The head in `site.json` bounds every read: the version list and `GET ?version=n` never go above it, and never use `list(prefix)` to find versions.
5. **Orphan versions are garbage.** A version file above the head (left by a crash before `site.json` was written) is ignored on load and overwritten by the next write of that number. The site always loads. Deleting a page removes it from `site.json` first, so its leftover version files are orphans under the same rule.
6. Version numbering and the conflict rule are pure domain functions (`next_version`, `restored`) with Hypothesis property tests and mutmut coverage (ADR-0010). A property test covers point 5: `next_version` depends only on the head, whatever version files exist. A service test drives `Sites` through its public methods with an `ObjectStore` adapter that fails the `site.json` put once, then checks that the site loads at the old head and the next save takes the orphan's number. No Gherkin scenario: a crash is not a user action, and planting files is a backdoor (ADR-0003).
7. Git working copies and the folder manifest live in the data directory, never in the source repo.

**Why orphans are overwritten, not refused (point 5).** Refusing to load would turn a crash into a site the user cannot open or repair from the app. The orphan holds a save that never returned success, so the editor still has those edits and retries them; overwriting loses nothing the user was told was saved. Skipping to the next free number would break contiguous numbering. Overwriting keeps numbering contiguous and needs no repair step.

## Consequences
- Positive: no new storage dependency; works with every existing `ObjectStore` adapter.
- Positive: a crash between the version write and `site.json` leaves an orphan version, never a corrupt head.
- Negative: the per-site lock is in-process. Two app processes on one data directory are not protected.
- Negative: versions are never pruned, so storage grows with every save (PRD-0002 Q4).
- Negative: overwriting orphans removes the only tripwire against a second process writing the same version. That case was already unprotected (in-process lock).
- An orphan's content is lost, but it was never acknowledged to the client: the save had not returned success.
