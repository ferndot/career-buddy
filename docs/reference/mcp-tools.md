# MCP tools

`career-buddy mcp` serves these tools over stdio (see [Connect an MCP client](../how-to/connect-an-mcp-client.md)). The in-app chat uses the same list, except `import_file`.
The list comes from the registry in `src/career_buddy/mcp_server/`. A tool call first catches up with events other processes appended.

## Answers

- Text is JSON (the answer of the web route of the same name) or plain words. A file (docx, pdf) is one embedded resource, with its bytes in base64.
- A failure is a text that starts with `Failed:`, with `isError` set. A bad argument, an unknown id or a missing model says why; any other error says only that the tool failed.
- A write tool takes `dry_run`. With `true` it answers what it would do, in words, and changes nothing. With `false` (the default) it makes the change and answers `Changed: <the same words>`.
  The in-app chat always calls `dry_run: true` first, to show the person the change.

## Annotations

| Name | Meaning |
|---|---|
| read | `readOnlyHint` true. No `dry_run`. |
| adds | `readOnlyHint` false, `destructiveHint` false. |
| changes | `readOnlyHint` false, `destructiveHint` true: an edit, a removal or a replacement. |
| repeatable | `idempotentHint` true: the same call again changes nothing more. |
| model | `openWorldHint` true: the tool sends text to the connected model, or to a public web page. |

## Facts

| Tool | Arguments | Annotation | `dry_run` | Returns |
|---|---|---|---|---|
| `find_facts` | `query?`, `kind?` | read | no | `{total, facts}`: at most 25 facts |
| `get_position` | `fact_id` | read | no | A position, its organization and its achievements |
| `list_skills` | none | read | no | `{total, skills}` |
| `get_relationships` | `fact_id` | read | no | The fact and each of its links |
| `list_merges` | none | read | no | Each merge that can be undone |
| `get_overview` | none | read | no | Words: the person, the count of each kind, each position with its id |
| `get_graph` | none | read | no | Every fact as a node and every link as an edge |
| `get_profile` | none | read | no | The profile a resume is built from |
| `list_duplicates` | none | read | no | Pairs that look like duplicates |
| `list_templates` | none | read | no | The templates, their inputs and formats |
| `add_fact` | `kind`, `title`, `parent_id?`, `attributes?` | adds | yes | The change in words |
| `add_relationship` | `source_id`, `target_id`, `kind` | adds | yes | The change in words |
| `dismiss_duplicate` | `a_id`, `b_id` | adds, repeatable | yes | The change in words |
| `edit_fact` | `fact_id`, `title?`, `changes?` | changes | yes | The change in words |
| `delete_fact` | `fact_id` | changes | yes | The change in words |
| `merge_facts` | `canonical_id`, `alias_ids` | changes | yes | The change in words |
| `unmerge_fact` | `alias_id`, `canonical_id` | changes | yes | The change in words |
| `remove_relationship` | `source_id`, `target_id`, `kind` | changes | yes | The change in words |

## Sources

| Tool | Arguments | Annotation | `dry_run` | Returns |
|---|---|---|---|---|
| `list_sources` | none | read | no | Each source with its fact count and `state` |
| `get_source` | `source` | read | no | The source: fact count, status, step, progress, error |
| `fetch_job_posting` | `url` | read, model | no | The posting's text. Imports nothing. Private addresses are refused |
| `import_text` | `text`, `source?` | adds, model | yes | Waits for the job (progress is sent), then the finished source |
| `import_file` | `path`, `source?` | adds, model | yes | As `import_text`, for a PDF, DOCX, TXT or MD file of at most 10 MB. Not in the in-app chat |
| `reindex_source` | `source` | adds, model | yes | Waits for the job, then the finished source |
| `remove_source` | `source` | changes | yes | The change in words |

## Documents

The `template`, `job_text`, `overrides`, `inputs`, `format`, `font` and `paper` arguments are the fields of the [Documents API](documents-api.md) bodies.

| Tool | Arguments | Annotation | `dry_run` | Returns |
|---|---|---|---|---|
| `preview_document` | `template`, `job_text?`, `overrides?`, `inputs?`, `format?` | read | no | The lines, the match with the job and the ATS check |
| `check_document` | `template`, `format`, `job_text?`, `overrides?`, `inputs?`, `font?`, `paper?` | read | no | Whether it passes, and each issue |
| `render_document` | as `check_document` | read | no | A docx or pdf as a file; markdown or html as text |
| `export_resume` | `format?` | read | no | The whole resume: markdown (the default) or html as text, docx or pdf as a file |
| `suggest_rewordings` | `template`, `job_text`, `overrides?`, `inputs?` | read, model | no | A better wording for each bullet, only those that keep to the facts |
| `analyze_fit` | `job_text` | read, model | no | What the posting requires, and which terms no fact covers |
| `generate_document` | `template`, `job_text?`, `overrides?`, `inputs?`, `instructions?`, `pinned?`, `resume_pages?`, `template_instructions?`, `font?`, `paper?` | adds, model | yes | The draft, not saved. With `dry_run`: the plan in words, after checking the template and the model |

## Saved documents

| Tool | Arguments | Annotation | `dry_run` | Returns |
|---|---|---|---|---|
| `list_saved_documents` | none | read | no | Newest first: id, label, template, file name, date, ATS issues |
| `get_saved_document` | `id` | read | no | The layout, your wording, the model's text, what it was built from and each slot's text |
| `download_saved_document` | `id`, `format?` | read | no | docx (the default) or pdf as a file; txt as text |
| `save_document` | `template`, `job_text?`, `overrides?`, `inputs?`, `font?`, `paper?`, `label?`, `job_title?`, `company?`, `job_url?`, `sections?`, `instructions?`, `resume_pages?`, `template_instructions?` | adds | yes | `Changed:` and the saved document's entry |
| `regenerate_saved_document` | `id`, `instructions?`, `resume_pages?` | adds, model | yes | `Changed:` and the new draft |
| `delete_saved_document` | `id` | changes | yes | The change in words. It cannot be undone |

## Writing settings

| Tool | Arguments | Annotation | `dry_run` | Returns |
|---|---|---|---|---|
| `get_writing_settings` | none | read | no | `{rules, strictness}`: the rules of each kind, own or default |
| `set_writing_rules` | `kind`, `rules` | changes, repeatable | yes | The change in words. An empty list brings the defaults back |
| `set_strictness` | `strictness` (`strict`, `balanced` or `loose`) | adds, repeatable | yes | The change in words |
