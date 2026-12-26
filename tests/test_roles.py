"""Role files in `agents/`: the seven roles and their frontmatter values."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "agents"

MODELS = {"opus", "sonnet", "haiku", "fable"}
EFFORTS = {"low", "medium", "high", "xhigh"}
EXPECTED = {"auditor-mini", "auditor", "cto", "developer", "scout", "scribe", "tech-writer"}


def _text(path: Path) -> str:
    return path.read_bytes().decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")


def _names(folder: Path) -> set[str]:
    return {p.stem for p in folder.glob("*.md")}


def frontmatter(path: Path) -> dict[str, str] | None:
    """The frontmatter fields, or None when the file has no frontmatter block."""
    m = re.match(r"---\n(.*?)\n---\n", _text(path), re.S)
    if not m:
        return None
    fields = {}
    for line in m.group(1).split("\n"):
        key, _, value = line.partition(":")
        fields[key.strip()] = value.strip()
    return fields


def value_errors(path: Path) -> list[str]:
    """Problems with `model` and `effort` in one role file; empty when valid."""
    fm = frontmatter(path)
    if fm is None:
        return ["frontmatter: missing"]
    errors = []
    if fm.get("model") not in MODELS:
        errors.append(f"model: {fm.get('model')!r}")
    if fm.get("effort") not in EFFORTS:
        errors.append(f"effort: {fm.get('effort')!r}")
    return errors


TOOLS = {"Read", "Grep", "Glob", "Edit", "Write", "Bash"}


def tools(name: str) -> set[str]:
    value = (frontmatter(SOURCE / f"{name}.md") or {}).get("tools", "")
    return {t.strip() for t in value.split(",") if t.strip()}


RECORD_ROLES = {"auditor", "auditor-mini", "cto"}
RECORD_TOOLS = ("status", "tasks", "decisions", "findings", "lessons", "log")


def record_tool_names() -> set[str]:
    """The names a role file lists for the server's record tools: plugin name, server key, tool."""
    plugin = json.loads(_text(ROOT / ".claude-plugin" / "plugin.json"))
    (server,) = plugin["mcpServers"]
    return {f"mcp__plugin_{plugin['name']}_{server}__{tool}" for tool in RECORD_TOOLS}


def test_every_role_has_a_tool_list_of_known_tools():
    for name in sorted(EXPECTED):
        known = TOOLS | record_tool_names() if name in RECORD_ROLES else TOOLS
        assert tools(name) and tools(name) <= known, name


def test_only_the_three_record_roles_hold_the_server_tools():
    for name in sorted(EXPECTED):
        held = {t for t in tools(name) if t.startswith("mcp__")}
        assert held == (record_tool_names() if name in RECORD_ROLES else set()), name


def test_every_record_tool_is_registered_in_the_server():
    registered = set(re.findall(r'@server\.tool\(\s*name="(\w+)"', _text(ROOT / "server" / "main.py")))
    assert set(RECORD_TOOLS) <= registered


def test_who_can_edit_and_who_only_reads():
    assert {n for n in EXPECTED if "Edit" in tools(n)} == {"developer", "scribe", "tech-writer"}
    assert not tools("scout") & {"Edit", "Write"}
    assert "Bash" not in tools("tech-writer")


def test_the_folder_holds_the_seven_roles():
    assert _names(SOURCE) == EXPECTED


def _role(tmp_path: Path, model: str, effort: str) -> Path:
    p = tmp_path / "role.md"
    p.write_text(f"---\nname: r\nmodel: {model}\neffort: {effort}\n---\n\nBody\n", encoding="utf-8")
    return p


def test_model_and_effort_values_are_valid():
    for path in sorted(SOURCE.glob("*.md")):
        assert value_errors(path) == [], path.name


def test_valid_role_has_no_errors(tmp_path):
    assert value_errors(_role(tmp_path, "sonnet", "medium")) == []


def test_bad_model_is_reported(tmp_path):
    errors = value_errors(_role(tmp_path, "gpt", "medium"))
    assert len(errors) == 1 and errors[0].startswith("model")


def test_bad_effort_is_reported(tmp_path):
    errors = value_errors(_role(tmp_path, "sonnet", "max"))
    assert len(errors) == 1 and errors[0].startswith("effort")


def test_missing_frontmatter_is_reported(tmp_path):
    p = tmp_path / "plain.md"
    p.write_text("No frontmatter here\n", encoding="utf-8")
    assert value_errors(p) == ["frontmatter: missing"]
