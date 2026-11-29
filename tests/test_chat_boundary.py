"""US-0016: the chat package imports nothing from the app, and only the libraries it is allowed. The check reads source, so it needs no running chat."""

import ast
import sys
from pathlib import Path

import career_buddy.chat

CHAT = Path(career_buddy.chat.__file__).parent
ALLOWED = {"langgraph", "langchain_core", "ag_ui", "mcp", "mutmut"} | set(sys.stdlib_module_names)  # mutmut: its trampoline in a mutated copy


def violations(folder: Path) -> list[str]:
    """Each import that leaves the package or uses an unlisted library, as "<file>: <module>"."""
    found = []
    for path in sorted(folder.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom):
                modules = ["career_buddy" if node.level > 1 else "career_buddy.chat"] if node.level else [node.module or ""]
            elif isinstance(node, ast.Import):
                modules = [a.name for a in node.names]
            else:
                continue
            for module in modules:
                own = module == "career_buddy.chat" or module.startswith("career_buddy.chat.")
                if not own and module.split(".")[0] not in ALLOWED:
                    found.append(f"{path.name}: {module}")
    return found


def test_the_chat_package_imports_nothing_from_the_app():
    assert violations(CHAT) == []


def test_the_check_names_a_module_that_imports_the_app(tmp_path):
    (tmp_path / "ok.py").write_text("import json\nfrom ag_ui.core import BaseEvent\nfrom . import ports\n")
    (tmp_path / "bad.py").write_text("from career_buddy.application.chat_tools import ChatTools\n")
    assert violations(tmp_path) == ["bad.py: career_buddy.application.chat_tools"]
