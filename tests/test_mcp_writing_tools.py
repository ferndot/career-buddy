"""US-0015: a client reads and changes the writing rules and the strictness through the MCP server, on the data directory of a running web app.
Each test mirrors one scenario of the story. The web app's public routes give the answers the tools must equal."""

import json
import string

import pytest
from hypothesis import given
from hypothesis import strategies as st
from mcp import types
from pydantic import ValidationError

from career_buddy.domain.writing_rules import DEFAULT_RULES, RESUME_RULES
from career_buddy.mcp_server.writing_tools import rules_change_words
from career_buddy.web.writing_routes import RulesBody

from test_mcp_document_tools import Pair, failed, listed, no_env_llm, plain  # noqa: F401  (fixtures)

RULES = "/api/writing/rules"
STRICTNESS = "/api/writing/strictness"
MINE = ["Use past tense"]
TEXTS = st.text(alphabet=string.ascii_letters + " ", min_size=1, max_size=300).map(str.strip).filter(bool)


def web_rules(pair: Pair) -> dict:
    return pair.web.get(RULES).json()


def web_level(pair: Pair) -> str:
    return pair.web.get(STRICTNESS).json()["strictness"]


# the tools carry annotations and dry_run

def test_reading_the_writing_settings_is_read_only(listed: dict[str, types.Tool]) -> None:
    assert listed["get_writing_settings"].annotations == types.ToolAnnotations(read_only_hint=True)


def test_reading_the_writing_settings_takes_no_dry_run(listed: dict[str, types.Tool]) -> None:
    assert "dry_run" not in listed["get_writing_settings"].input_schema["properties"]


def test_replacing_the_rules_is_destructive_and_idempotent(listed: dict[str, types.Tool]) -> None:
    assert listed["set_writing_rules"].annotations == types.ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=True)


def test_setting_the_strictness_is_not_destructive_and_idempotent(listed: dict[str, types.Tool]) -> None:
    assert listed["set_strictness"].annotations == types.ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True)


@pytest.mark.parametrize("name", ["set_writing_rules", "set_strictness"])
def test_a_writing_change_takes_dry_run(listed: dict[str, types.Tool], name: str) -> None:
    assert listed[name].input_schema["properties"]["dry_run"]["type"] == "boolean"


# Scenario: Read the writing settings

def test_the_settings_hold_the_rules_of_the_web_app(plain: Pair) -> None:
    assert json.loads(plain.mcp.text("get_writing_settings"))["rules"] == web_rules(plain)


def test_the_settings_hold_the_strictness_of_the_web_app(plain: Pair) -> None:
    assert json.loads(plain.mcp.text("get_writing_settings"))["strictness"] == plain.web.get(STRICTNESS).json()


def test_the_settings_show_rules_saved_on_the_web(plain: Pair) -> None:
    plain.web.put(f"{RULES}/letter", json={"rules": MINE})
    assert json.loads(plain.mcp.text("get_writing_settings"))["rules"]["letter"]["rules"] == MINE


# Scenario: Replace the resume rules

def test_a_dry_run_lists_the_rules_that_would_replace_the_current_ones(plain: Pair) -> None:
    assert "- Use past tense" in plain.mcp.text("set_writing_rules", kind="resume", rules=MINE, dry_run=True)


def test_a_dry_run_leaves_the_rules_unchanged(plain: Pair) -> None:
    before = web_rules(plain)
    plain.mcp.call("set_writing_rules", kind="resume", rules=MINE, dry_run=True)
    assert web_rules(plain) == before


def test_a_dry_run_leaves_no_file_behind(plain: Pair, tmp_path) -> None:
    plain.mcp.call("set_writing_rules", kind="resume", rules=MINE, dry_run=True)
    assert not (tmp_path / "writing-rules.json").exists()


def test_replacing_the_rules_shows_them_on_the_web_as_custom(plain: Pair) -> None:
    plain.mcp.call("set_writing_rules", kind="resume", rules=MINE)
    assert web_rules(plain)["resume"] == {"rules": MINE, "default": list(RESUME_RULES), "custom": True}


def test_replacing_the_resume_rules_leaves_the_letter_rules(plain: Pair) -> None:
    before = web_rules(plain)["letter"]
    plain.mcp.call("set_writing_rules", kind="resume", rules=MINE)
    assert web_rules(plain)["letter"] == before


def test_a_replacement_starts_with_changed_and_the_words_of_the_dry_run(plain: Pair) -> None:
    said = plain.mcp.text("set_writing_rules", kind="resume", rules=MINE, dry_run=True)
    assert plain.mcp.text("set_writing_rules", kind="resume", rules=MINE) == f"Changed: {said}"


def test_the_rules_are_trimmed_as_the_web_app_trims_them(plain: Pair) -> None:
    plain.mcp.call("set_writing_rules", kind="resume", rules=["  Use past tense  "])
    assert web_rules(plain)["resume"]["rules"] == MINE


def test_replacing_the_rules_twice_leaves_the_same_rules(plain: Pair) -> None:
    plain.mcp.call("set_writing_rules", kind="resume", rules=MINE)
    plain.mcp.call("set_writing_rules", kind="resume", rules=MINE)
    assert web_rules(plain)["resume"]["rules"] == MINE


def test_a_replacement_leaves_no_temp_file_beside_the_rules(plain: Pair, tmp_path) -> None:
    plain.mcp.call("set_writing_rules", kind="resume", rules=MINE)
    assert list(tmp_path.glob("*.tmp")) == []


# Scenario: An empty list resets to the defaults

def test_an_empty_list_brings_back_the_default_rules(plain: Pair) -> None:
    plain.mcp.call("set_writing_rules", kind="resume", rules=MINE)
    plain.mcp.call("set_writing_rules", kind="resume", rules=[])
    assert web_rules(plain)["resume"] == {"rules": list(RESUME_RULES), "default": list(RESUME_RULES), "custom": False}


def test_a_dry_run_reset_lists_the_default_rules(plain: Pair) -> None:
    said = plain.mcp.text("set_writing_rules", kind="resume", rules=[], dry_run=True)
    assert said.startswith("Reset the resume rules to the defaults") and f"- {RESUME_RULES[0]}" in said


# Scenario: Set the strictness

def test_a_dry_run_says_the_level_and_keeps_the_current_one(plain: Pair) -> None:
    before = web_level(plain)
    said = plain.mcp.text("set_strictness", strictness="loose", dry_run=True)
    assert "loose" in said and web_level(plain) == before


def test_setting_the_strictness_shows_the_level_on_the_web(plain: Pair) -> None:
    plain.mcp.call("set_strictness", strictness="loose")
    assert web_level(plain) == "loose"


def test_setting_the_strictness_starts_with_changed_and_the_words_of_the_dry_run(plain: Pair) -> None:
    said = plain.mcp.text("set_strictness", strictness="strict", dry_run=True)
    assert plain.mcp.text("set_strictness", strictness="strict") == f"Changed: {said}"


def test_setting_the_strictness_keeps_the_saved_rules(plain: Pair) -> None:
    plain.mcp.call("set_writing_rules", kind="resume", rules=MINE)
    plain.mcp.call("set_strictness", strictness="loose")
    assert web_rules(plain)["resume"]["rules"] == MINE


def test_saving_rules_keeps_the_strictness(plain: Pair) -> None:
    plain.mcp.call("set_strictness", strictness="loose")
    plain.mcp.call("set_writing_rules", kind="resume", rules=MINE)
    assert web_level(plain) == "loose"


def test_setting_the_strictness_leaves_no_temp_file_beside_the_rules(plain: Pair, tmp_path) -> None:
    plain.mcp.call("set_strictness", strictness="loose")
    assert list(tmp_path.glob("*.tmp")) == []


# Scenario: Invalid settings are refused

REFUSED = [
    {"kind": "poem", "rules": MINE},
    {"kind": "resume", "rules": ["x"] * 21},
    {"kind": "resume", "rules": ["x" * 301]},
    {"kind": "resume", "rules": ["   "]},
    {"rules": MINE},
]


@pytest.mark.parametrize("arguments", REFUSED)
def test_a_rule_change_the_web_app_refuses_is_a_failed_result(plain: Pair, arguments: dict) -> None:
    assert failed(plain.mcp.call("set_writing_rules", **arguments))


@pytest.mark.parametrize("arguments", REFUSED[:2])
def test_a_refused_rule_change_writes_nothing(plain: Pair, tmp_path, arguments: dict) -> None:
    plain.mcp.call("set_writing_rules", **arguments)
    assert not (tmp_path / "writing-rules.json").exists()


def test_a_refused_rule_change_leaves_the_rules_as_they_were(plain: Pair) -> None:
    plain.mcp.call("set_writing_rules", kind="resume", rules=MINE)
    plain.mcp.call("set_writing_rules", kind="resume", rules=["x"] * 21)
    assert web_rules(plain)["resume"]["rules"] == MINE


def test_an_unknown_strictness_is_a_failed_result(plain: Pair) -> None:
    assert failed(plain.mcp.call("set_strictness", strictness="loose-ish"))


def test_an_unknown_strictness_changes_nothing(plain: Pair) -> None:
    before = web_level(plain)
    plain.mcp.call("set_strictness", strictness="loose-ish")
    assert web_level(plain) == before


def test_a_dry_run_of_an_unknown_strictness_fails(plain: Pair) -> None:
    assert failed(plain.mcp.call("set_strictness", strictness="loose-ish", dry_run=True))


def test_a_dry_run_of_an_unknown_kind_fails(plain: Pair) -> None:
    assert failed(plain.mcp.call("set_writing_rules", kind="poem", rules=MINE, dry_run=True))


# the words of a change, and the count the web app allows

@given(st.lists(TEXTS, min_size=1, max_size=20))
def test_the_words_of_a_replacement_list_every_rule(rules: list[str]) -> None:
    assert {f"- {rule}" for rule in rules} <= set(rules_change_words("resume", rules).splitlines())


@given(st.sampled_from(sorted(DEFAULT_RULES)))
def test_the_words_of_a_reset_list_the_defaults_of_the_kind(kind: str) -> None:
    assert {f"- {rule}" for rule in DEFAULT_RULES[kind]} <= set(rules_change_words(kind, []).splitlines())  # type: ignore[index]


@given(st.lists(TEXTS, min_size=21, max_size=40))
def test_more_than_twenty_rules_are_refused(rules: list[str]) -> None:
    with pytest.raises(ValidationError):
        RulesBody(rules=rules)


@given(st.lists(TEXTS, max_size=20))
def test_up_to_twenty_rules_are_accepted(rules: list[str]) -> None:
    assert RulesBody(rules=rules).rules == rules
