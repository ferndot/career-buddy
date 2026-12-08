# Back up your career data

Run:

```powershell
career-buddy export
```

This writes `career-buddy-backup-<timestamp>.zip` in the current folder, containing every file in your data folder. Pass a path to choose the file: `career-buddy export C:\backups\career.zip`.

The data folder is `CAREER_BUDDY_DATA` if set, otherwise the OS default (`%LOCALAPPDATA%\career-buddy` on Windows).

- Stop the app or MCP server first so no write lands mid-copy.
- The backup includes stored API keys if any are saved; keep the zip private.

## Restore a backup

```powershell
career-buddy import C:\backups\career.zip
```

This refuses to run if the data folder already has data. To replace it, add `--force`: the current folder is moved aside to `career-buddy.before-import-<timestamp>` first, so nothing is lost.
