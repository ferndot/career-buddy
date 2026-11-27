"""What the chat is told about the screen the person is on (US-0018). The route is client input: it is matched against fixed screens, and only a
strict id is ever copied into the prompt. No tool is hidden; the line only says which tools to prefer."""

from __future__ import annotations

import re

SCREENS = {
    "/documents": ("Documents", "the document and saved-document tools"),
    "/sources": ("Sources", "the source tools"),
    "/career": ("Career", "the fact tools"),
}
OPEN_DOCUMENT = re.compile(r"/documents/(?!new\Z)([0-9A-Za-z]{1,64})")  # /documents/new is the new-document screen, not an id


def _line(screen: str, tools: str, open_id: str | None = None) -> str:
    opened = f" Saved document {open_id} is open." if open_id else ""
    return f"Screen: {screen}.{opened} Prefer {tools}."


def screen_line(route: object) -> str | None:
    """One prompt line for the screen at `route`, or None when the route is not one of the app's screens."""
    if not isinstance(route, str):
        return None
    if route in SCREENS:
        return _line(*SCREENS[route])
    opened = OPEN_DOCUMENT.fullmatch(route)
    return _line(*SCREENS["/documents"], opened.group(1)) if opened else None
