# Connect an MCP client

Use this to let an AI client such as Claude Desktop or Claude Code read and change your career facts. The client starts career-buddy as a local program and talks to it over stdio. It sees the tools in the [MCP tools reference](../reference/mcp-tools.md).

## The command

```
uv --directory <path to the career-graph folder> run career-buddy mcp
```

It reads the data folder from `CAREER_BUDDY_DATA`, or uses the default folder (see [Configuration](../reference/configuration.md)). Set `CAREER_BUDDY_DATA` to the folder your app uses, or the client works on a different career. It runs until the client closes it, and logs go to stderr, never stdout.

## Claude Code

```
claude mcp add career-buddy -e CAREER_BUDDY_DATA=<data folder> -- uv --directory <path to the career-graph folder> run career-buddy mcp
```

Run `/mcp` in Claude Code to see that `career-buddy` is connected.

## Claude Desktop

Add the server to `claude_desktop_config.json` (on Windows `%APPDATA%\Claude\`, on macOS `~/Library/Application Support/Claude/`), then restart Claude Desktop:

```json
{
  "mcpServers": {
    "career-buddy": {
      "command": "uv",
      "args": ["--directory", "<path to the career-graph folder>", "run", "career-buddy", "mcp"],
      "env": { "CAREER_BUDDY_DATA": "<data folder>" }
    }
  }
}
```

## Use the app and the client together

The app and one or more MCP servers can use the same data folder at the same time. Each append to the event log takes a file lock, and each side reads what the other appended before it answers, so edits show in both. A source is imported by one process at a time.

Do not run an older copy of career-buddy on that folder beside the client: it does not lock the log, and two writers could mix lines.

## Writes

Every tool that changes something takes `dry_run`. Ask the client to call it with `dry_run: true` first, and read the change to you before it runs. Tools that import a file (`import_file`) read a path on your computer, so connect only clients you trust.

The model connection is the one set in the app (see [Connect a model](connect-a-model.md)). Tools that need a model answer `Failed:` when none is connected.
