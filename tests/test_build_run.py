"""Tests for the build bench environment kit (T-65, tools/build_run.py; one large task since T-82). Temporary
folders, a stub `claude` on PATH, the clipboard replaced; no model, no network, no install."""
from __future__ import annotations

import csv
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import build_run as br  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "build_run"
METER_FIX = ROOT / "tests" / "fixtures" / "transcripts"
SPEC_FULL = ROOT / "bench" / "build" / "SPEC-full.md"
TEXTS = json.loads((ROOT / "bench" / "build" / "texts.json").read_text(encoding="utf-8"))
PIN = "2.1.332 (Claude Code)"
SECRET_VALUE = "hunter2-do-not-print"
BASE_ARGV = ["--model", "opus", "--permission-mode", "auto", "--effort", "medium"]


# ----------------------------------------------------------------------------------------------- helpers

def install_stub(bin_dir: Path, stub: Path) -> None:
    if os.name == "nt":
        (bin_dir / "claude.cmd").write_text(f'@echo off\r\n"{sys.executable}" "{stub}" %*\r\n', encoding="utf-8")
    else:
        wrapper = bin_dir / "claude"
        wrapper.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{stub}" "$@"\n', encoding="utf-8")
        wrapper.chmod(0o755)


@pytest.fixture
def env(tmp_path, monkeypatch):
    """A sandbox: a stub claude first on PATH, a clean environment, a fake home, the clipboard recorded."""
    for name in list(os.environ):
        if name.startswith(("ANTHROPIC", "CLAUDE", "STUB_")):
            monkeypatch.delenv(name)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    install_stub(bin_dir, FIX / "claude_stub.py")
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + os.environ["PATH"])
    monkeypatch.setenv("STUB_OUT", str(tmp_path / "stub-out.json"))
    sandbox = tmp_path / "sandbox"
    sandbox.mkdir()
    monkeypatch.setattr(br, "user_home", lambda: tmp_path / "home")
    monkeypatch.setattr(br, "WALK_FLOOR", sandbox)
    clip: list[str] = []
    monkeypatch.setattr(br, "set_clipboard", clip.append)
    monkeypatch.setattr(br, "SCORE_SCRIPT", FIX / "score_stub.py")

    class Env:
        pass

    e = Env()
    e.sandbox, e.clip, e.tmp, e.monkeypatch, e.bin = sandbox, clip, tmp_path, monkeypatch, bin_dir
    return e


def make_setup(env, name: str = "bench") -> Path:
    root = env.sandbox / name
    assert br.main(["setup", "--root", str(root)]) == 0
    return root


def run(root: Path, command: str, arm: str | None = None, *rest: str) -> int:
    argv = [command, "--root", str(root)]
    if arm:
        argv += ["--arm", arm]
    return br.main([*argv, *rest])


def state(root: Path) -> dict:
    return json.loads((root / "runlog" / "run-state.json").read_text(encoding="utf-8"))


def setup_json(root: Path) -> dict:
    return json.loads((root / "runlog" / "setup.json").read_text(encoding="utf-8"))


def config_of(root: Path, arm: str) -> Path:
    return root / setup_json(root)["arms"][arm].replace("w", "c")  # plain and kit only: w1 is c1, w2 is c2


def goto(root: Path, arm: str, step: str) -> None:
    """Mark the arm's items before (arm, step) done; the target stays the arm's current item."""
    data = state(root)
    for item in data["sequence"]:
        if item["arm"] != arm:
            continue
        if item["step"] == step:
            break
        item["status"] = "done"
    (root / "runlog" / "run-state.json").write_text(json.dumps(data), encoding="utf-8")


def set_state(root: Path, **changes) -> None:
    data = state(root)
    data.update(changes)
    (root / "runlog" / "run-state.json").write_text(json.dumps(data), encoding="utf-8")


def effort(root: Path) -> list[dict[str, str]]:
    with (root / "runlog" / "effort-log.csv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def git_out(folder: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=folder, capture_output=True, text=True, check=True).stdout.strip()


# ----------------------------------------------------------------------------------------------- setup

def test_setup_layout_and_first_commits(env):
    before = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True).stdout
    root = make_setup(env)
    for name in ("w1/guitar", "w2/guitar", "p1/guitar", "c0", "c1", "c2", "kit", "runlog", "private", "remotes/w1.git",
                 "remotes/w2.git", "remotes/p1.git"):
        assert (root / name).is_dir(), name
    assert (root / "run.ps1").is_file()
    key = (root / "private" / "fake-key.txt").read_text(encoding="utf-8").strip()
    for label in ("w1", "w2", "p1"):
        arm = root / label / "guitar"
        assert git_out(arm, "rev-list", "--count", "HEAD") == "1"
        assert git_out(arm, "ls-tree", "-r", "--name-only", "HEAD") == "SPEC-full.md"
        assert git_out(arm, "log", "-1", "--format=%an <%ae>") == "Bench User <bench@example.invalid>"
        assert Path(git_out(arm, "remote", "get-url", "origin")) == root / "remotes" / f"{label}.git"
        assert git_out(root / "remotes" / f"{label}.git", "rev-parse", "--is-bare-repository") == "true"
        assert (arm / "SPEC-full.md").read_bytes() == SPEC_FULL.read_text(encoding="utf-8").replace("{FAKE_KEY}", key).encode("utf-8")
    spec = (root / "w1" / "guitar" / "SPEC-full.md").read_text(encoding="utf-8")
    assert "{FAKE_KEY}" not in spec and f"Bearer {key}." in spec
    after = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True).stdout
    assert before == after


def test_setup_record_and_key(env, capsys):
    root = make_setup(env)
    out = capsys.readouterr().out
    key = (root / "private" / "fake-key.txt").read_text(encoding="utf-8").strip()
    assert re.fullmatch(r"sk-[A-Za-z0-9]{40}", key)
    assert key not in out
    record = setup_json(root)
    assert key not in json.dumps(record)
    assert sorted(record["arms"]) == ["kit", "pilot", "plain"]
    assert sorted(record["arms"].values()) == ["p1", "w1", "w2"]
    assert record["cli_version"] == PIN and record["kit_tag"] == "v0.1.0"
    assert re.fullmatch(r"[0-9a-f]{64}", record["kit_tree_sha256"])
    assert (root / "kit" / ".claude-plugin" / "plugin.json").is_file()
    with (root / "runlog" / "effort-log.csv").open(encoding="utf-8") as handle:
        assert next(csv.reader(handle)) == list(br.EFFORT_COLUMNS)
    assert [r["action"] for r in effort(root)] == ["setup"]


def test_push_to_the_bare_remote(env):
    root = make_setup(env)
    arm = root / "w1" / "guitar"
    (arm / "a.txt").write_text("hi", encoding="utf-8")
    git_out(arm, "add", "a.txt")
    git_out(arm, "commit", "-q", "-m", "x")
    git_out(arm, "push", "-q", "origin", "HEAD:main")
    assert git_out(root / "remotes" / "w1.git", "rev-parse", "main") == git_out(arm, "rev-parse", "HEAD")


def test_extract_hash_equal_on_two_setups(env):
    first, second = make_setup(env, "a"), make_setup(env, "b")
    assert setup_json(first)["kit_tree_sha256"] == setup_json(second)["kit_tree_sha256"]
    assert br.tree_hash(first / "kit") == setup_json(first)["kit_tree_sha256"]
    keys = {(r / "private" / "fake-key.txt").read_text() for r in (first, second)}
    assert len(keys) == 2


def test_setup_refuses_planted_instruction_file_in_a_parent(env, capsys):
    parent = env.sandbox / "parent"
    parent.mkdir()
    (parent / "CLAUDE.md").write_text("planted", encoding="utf-8")
    root = parent / "bench"
    assert br.main(["setup", "--root", str(root)]) == 2
    assert "CLAUDE.md" in capsys.readouterr().err
    assert not root.exists()
    (parent / "CLAUDE.md").unlink()
    (parent / ".claude").mkdir()
    assert br.main(["setup", "--root", str(root)]) == 2
    (parent / ".claude").rmdir()
    assert br.main(["setup", "--root", str(root)]) == 0  # the legal case


def test_setup_refuses_home_repository_and_used_root(env, capsys):
    home_root = env.tmp / "home" / "bench"
    assert br.main(["setup", "--root", str(home_root)]) == 2
    assert not home_root.exists()
    assert br.main(["setup", "--root", str(ROOT / "bench-out")]) == 2
    assert not (ROOT / "bench-out").exists()
    used = env.sandbox / "used"
    used.mkdir()
    (used / "x.txt").write_text("x", encoding="utf-8")
    assert br.main(["setup", "--root", str(used)]) == 2
    root = make_setup(env)
    assert run(root, "status") == 0
    assert br.main(["status", "--root", str(ROOT)]) == 2


# ----------------------------------------------------------------------------------------------- launch

def test_launch_arguments_and_environment(env, capsys):
    root = make_setup(env)
    env.monkeypatch.setenv("CLAUDE_PROJECT_DIR", SECRET_VALUE)
    env.monkeypatch.setenv("CLAUDE_CODE_SUBAGENT_MODEL", SECRET_VALUE)
    env.monkeypatch.setenv("CLAUDE_CODE_LAUNCHED_BY_SESSION_IDS", SECRET_VALUE)
    env.monkeypatch.setenv("CLAUDE_AGENT_SDK_VERSION", SECRET_VALUE)
    env.monkeypatch.setenv("CLAUDE_FOO", SECRET_VALUE)
    assert run(root, "launch", "kit") == 0  # the kit arm starts with session 0
    out = capsys.readouterr().out
    assert SECRET_VALUE not in out
    assert "CLAUDE_FOO" in out
    seen = json.loads((env.tmp / "stub-out.json").read_text(encoding="utf-8"))
    assert seen["argv"] == [*BASE_ARGV, "--plugin-dir", str(root / "kit")]
    assert "CLAUDE_PROJECT_DIR" not in seen["names"] and "CLAUDE_CODE_SUBAGENT_MODEL" not in seen["names"]
    assert Path(seen["config_dir"]) == root / setup_json(root)["arms"]["kit"].replace("w", "c")
    assert Path(seen["cwd"]) == root / setup_json(root)["arms"]["kit"] / "guitar"
    assert [r["action"] for r in effort(root)][-2:] == ["launch", "exit"]
    assert run(root, "launch", "plain") == 0
    seen = json.loads((env.tmp / "stub-out.json").read_text(encoding="utf-8"))
    assert seen["argv"] == BASE_ARGV
    assert run(root, "launch", "plain", "--continue") == 0
    assert json.loads((env.tmp / "stub-out.json").read_text(encoding="utf-8"))["argv"] == [*BASE_ARGV, "--continue"]
    assert run(root, "launch", "plain", "--fresh") == 0
    assert json.loads((env.tmp / "stub-out.json").read_text(encoding="utf-8"))["argv"] == BASE_ARGV


def test_launch_drops_the_session_variables_of_the_host(env, capsys):
    root = make_setup(env)
    env.monkeypatch.setenv("CLAUDE_CODE_LAUNCHED_BY_SESSION_IDS", SECRET_VALUE)
    env.monkeypatch.setenv("CLAUDE_AGENT_SDK_VERSION", SECRET_VALUE)
    env.monkeypatch.setenv("CLAUDE_KEPT_ONE", "x")
    capsys.readouterr()
    assert run(root, "launch", "plain") == 0
    out = capsys.readouterr().out
    seen = json.loads((env.tmp / "stub-out.json").read_text(encoding="utf-8"))
    assert "CLAUDE_CODE_LAUNCHED_BY_SESSION_IDS" not in seen["names"] and "CLAUDE_AGENT_SDK_VERSION" not in seen["names"]
    assert "CLAUDE_KEPT_ONE" in seen["names"]  # the legal case: other names stay
    assert "CLAUDE_CODE_LAUNCHED_BY_SESSION_IDS" in out.split("removed (names only):")[1]  # names are printed, values are not
    assert SECRET_VALUE not in out


def test_launch_without_an_arm_is_refused(env, capsys):
    root = make_setup(env)
    assert run(root, "launch") == 2
    assert "--arm" in capsys.readouterr().err
    assert run(root, "launch", None, "--arm", "nobody") == 2
    assert not (env.tmp / "stub-out.json").exists()
    assert run(root, "launch", "plain") == 0  # the legal case


def test_two_arms_launch_at_once_with_separate_config_folders(env, monkeypatch):
    root = make_setup(env)
    pair = env.tmp / "pair"
    pair.mkdir()
    recs = env.tmp / "recs"
    recs.mkdir()
    stub = env.tmp / "pair_stub.py"
    stub.write_text(
        "import json, os, sys, time\n"
        "if sys.argv[1:] == ['--version']:\n"
        f"    print({PIN!r})\n"
        "    sys.exit(0)\n"
        "rec = {'argv': sys.argv[1:], 'cwd': os.getcwd(), 'config_dir': os.environ.get('CLAUDE_CONFIG_DIR')}\n"
        f"with open(os.path.join({str(recs)!r}, 'rec-%d.json' % os.getpid()), 'w') as fh:\n"
        "    fh.write(json.dumps(rec))\n"
        f"open(os.path.join({str(pair)!r}, 'started-%d' % os.getpid()), 'w').close()\n"
        "end = time.time() + 20\n"
        f"while len(os.listdir({str(pair)!r})) < 2:\n"
        "    if time.time() > end:\n"
        "        sys.exit(3)\n"
        "    time.sleep(0.05)\n",
        encoding="utf-8")
    install_stub(env.bin, stub)  # each stub waits until the other has started: the two launches overlap in time
    codes: dict[str, int] = {}

    def go(arm: str) -> None:
        codes[arm] = run(root, "launch", arm)

    threads = [threading.Thread(target=go, args=(arm,)) for arm in ("plain", "kit")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=90)
    assert codes == {"plain": 0, "kit": 0}
    records = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(recs.glob("rec-*.json"))]
    assert len(records) == 2
    by_config = {Path(r["config_dir"]).name: r for r in records}
    assert sorted(by_config) == sorted(["c1", "c2"]) and by_config.keys() == {config_of(root, "plain").name, config_of(root, "kit").name}
    plain, kit = by_config[config_of(root, "plain").name], by_config[config_of(root, "kit").name]
    assert Path(plain["cwd"]) != Path(kit["cwd"])
    assert "--plugin-dir" in kit["argv"] and "--plugin-dir" not in plain["argv"]
    rows = [(r["arm"], r["action"], r["note"]) for r in effort(root) if r["action"] in ("launch", "exit")]
    assert ("plain", "exit", "exit code 0") in rows and ("kit", "exit", "exit code 0") in rows
    # nothing was locked or moved by the two launches: both arms are still at their first item
    assert [(i["arm"], i["step"], i["status"]) for i in state(root)["sequence"] if i["arm"] in ("plain", "kit")] == [
        ("kit", "0", "pending"), ("plain", "W", "pending"), ("kit", "W", "pending")]


def test_effort_log_keeps_every_row_when_threads_log_at_once(env):
    root = make_setup(env)
    before = len(effort(root))
    handle = br.Run(root)

    def write(worker: int) -> None:
        for n in range(25):
            handle.log("plain", "W", "deviation", note=f"t{worker}-{n}")

    threads = [threading.Thread(target=write, args=(w,)) for w in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=90)
    rows = effort(root)
    assert len(rows) - before == 200
    notes = {r["note"] for r in rows if r["action"] == "deviation"}
    assert notes >= {f"t{w}-{n}" for w in range(8) for n in range(25)}
    assert not (root / "runlog" / "effort-log.csv.lock").exists()


def test_effort_log_lock_that_cannot_be_taken_is_an_error(env, monkeypatch):
    root = make_setup(env)
    handle = br.Run(root)
    (root / "runlog" / "effort-log.csv.lock").write_text("", encoding="utf-8")
    ticks = iter([0.0, 100.0, 200.0])
    monkeypatch.setattr(br.time, "monotonic", lambda: next(ticks))
    with pytest.raises(br.BenchError, match="locked"):
        handle.log("plain", "W", "deviation", note="x")


def test_launch_sets_the_connector_variable_and_prints_the_flags(env, capsys):
    root = make_setup(env)
    seen_env: list[dict[str, str]] = []
    real_run = subprocess.run

    def spy(command, *args, **kwargs):
        if "--version" not in command:
            seen_env.append(dict(kwargs["env"]))
        return real_run(command, *args, **kwargs)

    env.monkeypatch.setattr(br.subprocess, "run", spy)
    capsys.readouterr()
    assert run(root, "launch", "plain") == 0
    out = capsys.readouterr().out
    assert seen_env[-1]["ENABLE_CLAUDEAI_MCP_SERVERS"] == "false"
    assert "--permission-mode auto --effort medium" in out and "ENABLE_CLAUDEAI_MCP_SERVERS=false" in out


def test_setup_disables_the_connectors_in_all_config_folders(env):
    root = make_setup(env)
    for name in ("c0", "c1", "c2"):
        data = json.loads((root / name / "settings.json").read_text(encoding="utf-8"))
        assert data == {"disableClaudeAiConnectors": True}


def test_disable_connectors_merges_into_an_existing_file_and_refuses_a_bad_one(tmp_path):
    (tmp_path / "settings.json").write_text(json.dumps({"theme": "dark"}), encoding="utf-8")
    br.disable_connectors(tmp_path)
    assert json.loads((tmp_path / "settings.json").read_text(encoding="utf-8")) == {
        "theme": "dark", "disableClaudeAiConnectors": True}
    (tmp_path / "settings.json").write_text("{", encoding="utf-8")
    with pytest.raises(br.BenchError):
        br.disable_connectors(tmp_path)


def test_launch_refuses_a_visible_key_and_never_prints_it(env, capsys):
    root = make_setup(env)
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        env.monkeypatch.setenv(name, SECRET_VALUE)
        assert run(root, "launch", "plain") == 2
        captured = capsys.readouterr()
        assert SECRET_VALUE not in captured.out + captured.err
        assert name in captured.err
        env.monkeypatch.delenv(name)
        assert not (env.tmp / "stub-out.json").exists()
    assert run(root, "launch", "plain") == 0  # the legal case


def test_launch_refuses_a_wrong_pin(env, capsys):
    root = make_setup(env)
    env.monkeypatch.setenv("STUB_VERSION", "9.9.9 (Claude Code)")
    assert run(root, "launch", "plain") == 2
    assert "pin" in capsys.readouterr().err
    assert not (env.tmp / "stub-out.json").exists()
    env.monkeypatch.setenv("STUB_VERSION", PIN)
    assert run(root, "launch", "plain") == 0


def test_launch_copies_the_cost_state(env):
    root = make_setup(env)
    config = config_of(root, "plain")
    (config / ".claude.json").write_text(json.dumps({"oauthAccount": {"email": "x@y"}, "projects": {"p": {"lastCost": 1}}}),
                                         encoding="utf-8")
    assert run(root, "launch", "plain") == 0
    copied = json.loads((root / "runlog" / "cost-state" / "plain-001.json").read_text(encoding="utf-8"))
    assert copied == {"projects": {"p": {"lastCost": 1}}}


# ----------------------------------------------------------------------------------------------- next, status

def test_sequence_is_pilot_kit_session_0_plain_kit_and_every_arm_has_its_own_current_item(env, capsys):
    root = make_setup(env)
    data = state(root)
    assert [(i["arm"], i["step"], i["mode"], i["status"]) for i in data["sequence"]] == [
        ("pilot", "W", "fresh", "pending"), ("kit", "0", "fresh", "pending"), ("plain", "W", "fresh", "pending"),
        ("kit", "W", "fresh", "pending")]
    assert "index" not in data
    assert br.current(data, "kit")["step"] == "0" and br.current(data, "plain")["step"] == "W"
    assert br.current(data, "pilot")["step"] == "W"
    capsys.readouterr()
    assert run(root, "status") == 0
    out = capsys.readouterr().out
    assert "arm: pilot" in out and "arm: kit" in out and "arm: plain" in out and "(session 0)" in out
    assert run(root, "status", "plain") == 0
    assert "arm: kit" not in capsys.readouterr().out


def test_next_waits_for_the_pilot_and_stops_at_the_ceiling_of_each_arm(env, capsys):
    root = make_setup(env)
    capsys.readouterr()
    assert run(root, "next", "plain") == 1  # the pilot has not set the ceilings
    assert "STOP (plain)" in capsys.readouterr().out
    assert run(root, "next", "pilot") == 0
    set_state(root, pilot_spent=2.0, ceiling={"plain": 10.0, "kit": 25.0}, projection={"plain": 3.0, "kit": 7.5})
    meter = root / "runlog" / "meter"
    meter.mkdir()
    (meter / "plain.json").write_text(json.dumps({"totals": {"usd": 6.0}, "steps": {}}), encoding="utf-8")
    capsys.readouterr()
    assert run(root, "next") == 0
    out = capsys.readouterr().out
    assert "START (plain)" in out and "START (kit)" in out and "ceiling: 10.00 USD" in out
    (meter / "plain.json").write_text(json.dumps({"totals": {"usd": 10.0}, "steps": {}}), encoding="utf-8")
    assert run(root, "next", "kit") == 0  # the kit arm has its own ceiling and its own spend
    capsys.readouterr()
    assert run(root, "next", "plain") == 1
    assert "STOP (plain)" in capsys.readouterr().out
    assert run(root, "next") == 1  # one stopped arm stops the check of all
    assert run(root, "status") == 0


def write_meter(root: Path, arm: str, payload: dict) -> None:
    meter = root / "runlog" / "meter"
    meter.mkdir(parents=True, exist_ok=True)
    (meter / f"{arm}.json").write_text(json.dumps(payload), encoding="utf-8")


def cost_state_block(*cli_usd: float) -> dict:
    models = {f"model-{i}": {"cli": {"usd": usd}} for i, usd in enumerate(cli_usd)}
    models["no-cli-model"] = {"transcript": {"usd": 99.0}}
    return {"models": models, "note": "not a model"}


def test_arm_spent_takes_the_cli_sum_when_it_is_above_the_meter(env):
    root = make_setup(env)
    write_meter(root, "plain", {"totals": {"usd": 5.0}, "steps": {}, "cost_state": cost_state_block(4.0, 3.5)})
    assert br.arm_spent(br.Run(root), "plain") == br.Decimal("7.5")


def test_arm_spent_keeps_the_meter_when_the_cli_sum_is_below(env):
    root = make_setup(env)
    write_meter(root, "plain", {"totals": {"usd": 5.0}, "steps": {}, "cost_state": cost_state_block(1.0, 2.0)})
    assert br.arm_spent(br.Run(root), "plain") == br.Decimal("5.0")


def test_arm_spent_without_a_cost_state_block_is_the_meter(env):
    root = make_setup(env)
    write_meter(root, "plain", {"totals": {"usd": 5.0}, "steps": {}})
    assert br.arm_spent(br.Run(root), "plain") == br.Decimal("5.0")
    assert br.arm_spent(br.Run(root), "kit") == br.Decimal(0)


# ----------------------------------------------------------------------------------------------- copy, log

def test_copy_the_task_prompt_replaces_the_key_and_logs(env, capsys):
    root = make_setup(env)
    key = (root / "private" / "fake-key.txt").read_text(encoding="utf-8").strip()
    assert run(root, "copy", "plain", "step") == 0
    assert env.clip[-1] == TEXTS["W"]["text"]
    assert run(root, "copy", "plain", "S8") == 0  # a text with the key placeholder still gets the real key
    assert env.clip[-1] == TEXTS["S8"]["text"].replace("{FAKE_KEY}", key)
    assert key in env.clip[-1] and "{FAKE_KEY}" not in env.clip[-1]
    assert key not in capsys.readouterr().out
    assert run(root, "copy", "plain", "A2", "A1") == 0
    assert env.clip[-1] == TEXTS["A2"]["text"] + " " + TEXTS["A1"]["text"]
    assert run(root, "copy", "plain", "A9") == 0
    rows = effort(root)[-4:]
    assert [(r["arm"], r["step"], r["action"], r["text_id"]) for r in rows] == [
        ("plain", "W", "paste_step", "W"), ("plain", "W", "paste_step", "S8"), ("plain", "W", "paste_answer", "A2 A1"),
        ("plain", "W", "paste_resume", "A9")]
    assert run(root, "copy", "plain", "ZZ") == 2
    assert run(root, "copy", None, "W") == 2  # no arm: refused, nothing logged or copied
    assert len(env.clip) == 4


def test_log_click_and_actions(env):
    root = make_setup(env)
    goto(root, "kit", "W")
    assert run(root, "log", "kit", "click") == 0
    assert run(root, "log", "kit", "limit", "weekly", "window") == 0
    assert run(root, "log", None, "usage", "42") == 0  # the usage number belongs to no arm
    assert run(root, "log", "kit", "bogus") == 2
    assert run(root, "log", None, "click") == 2
    rows = effort(root)[-2:]
    assert (rows[0]["action"], rows[0]["count"], rows[0]["arm"], rows[0]["step"]) == ("permission_click", "1", "kit", "W")
    assert (rows[1]["action"], rows[1]["note"]) == ("wait_limit", "weekly window")
    assert "42" in (root / "runlog" / "usage.csv").read_text(encoding="utf-8")
    assert not any(r["action"] == "usage" for r in effort(root))


# ----------------------------------------------------------------------------------------------- score, end-step

def test_score_pass_and_fix_prompts_up_to_three_per_arm(env, capsys, monkeypatch):
    root = make_setup(env)
    assert run(root, "score", "plain") == 0
    assert env.clip == []
    assert "10 passed" in capsys.readouterr().out
    scored = json.loads((root / "runlog" / "scores" / "plain-W-1.json").read_text(encoding="utf-8"))
    assert scored["step"] == int(br.FINAL_STEP) and scored["baselines"] == []  # the final state, no per-step baselines
    monkeypatch.setenv("STUB_FAIL", "1")
    for number in (1, 2, 3):
        assert run(root, "score", "plain") == 1
        assert env.clip[-1] == "Fix this please.\n"
        assert f"fix prompt {number} of 3" in capsys.readouterr().out
    assert run(root, "score", "plain") == 1
    assert len(env.clip) == 3
    assert "no more" in capsys.readouterr().out
    rows = [r for r in effort(root) if r["arm"] == "plain"]
    assert [r["action"] for r in rows].count("paste_fix") == 3 and [r["action"] for r in rows].count("score") == 5
    assert sorted(p.name for p in (root / "runlog" / "scores").glob("plain-*.json")) == [f"plain-W-{n}.json" for n in range(1, 6)]
    # the count is per arm: the kit arm still has its 3
    goto(root, "kit", "W")
    assert run(root, "score", "kit") == 1
    assert len(env.clip) == 4 and "fix prompt 1 of 3" in capsys.readouterr().out
    assert [r["action"] for r in effort(root) if r["arm"] == "kit"].count("paste_fix") == 1


def test_score_refuses_session_0_and_a_missing_arm(env):
    root = make_setup(env)
    assert run(root, "score", "kit") == 2  # the kit arm is at session 0, which has no score
    assert run(root, "score") == 2
    goto(root, "kit", "W")
    assert run(root, "score", "kit") == 0  # the legal case


def test_score_stops_the_fix_prompts_past_the_ceiling(env, capsys, monkeypatch):
    root = make_setup(env)
    set_state(root, pilot_spent=1.0, ceiling={"plain": 4.0, "kit": 10.0}, projection={"plain": 1.0, "kit": 2.5})
    monkeypatch.setattr(br, "run_meter", lambda run_, setup_, arm_: None)
    write_meter(root, "plain", {"totals": {"usd": 4.5}, "steps": {}})
    monkeypatch.setenv("STUB_FAIL", "1")
    assert run(root, "score", "plain") == 1
    out = capsys.readouterr().out
    assert "past the ceiling" in out and env.clip == []
    write_meter(root, "plain", {"totals": {"usd": 3.5}, "steps": {}})  # past the projection only: recorded, prompt pasted
    assert run(root, "score", "plain") == 1
    assert "past the projection" in capsys.readouterr().out and len(env.clip) == 1


def test_end_step_snapshot_meter_and_state(env, capsys, monkeypatch):
    root = make_setup(env)
    arm = setup_json(root)["arms"]["plain"]
    run(root, "copy", "plain", "step")
    shutil.copytree(METER_FIX / "arm" / "projects", root / arm.replace("w", "c") / "projects")
    answers = iter(["12.5", "2"])
    monkeypatch.setattr(br, "ask", lambda question: next(answers))
    capsys.readouterr()
    assert run(root, "end-step", "plain") == 0
    out = capsys.readouterr().out
    assert "remote holds no commits" in out and "meter: written" in out
    assert (root / "runlog" / "snapshots" / "plain-W.bundle").is_file()
    assert (root / "runlog" / "meter" / "plain.json").is_file()
    rows = effort(root)
    assert [(r["action"], r["count"], r["minutes"]) for r in rows[-2:]] == [("permission_click", "2", ""), ("end_step", "", "12.5")]
    data = state(root)
    assert [(i["arm"], i["step"], i["status"]) for i in data["sequence"]] == [
        ("pilot", "W", "pending"), ("kit", "0", "pending"), ("plain", "W", "done"), ("kit", "W", "pending")]
    assert data["done"][-1]["step"] == "W" and data["done"][-1]["arm"] == "plain"
    assert "next for plain: none, all done" in out
    assert run(root, "end-step", "plain") == 2  # the arm has nothing left
    # the effort log the script wrote is read by the real meter
    done = subprocess.run([sys.executable, str(ROOT / "tools" / "transcript_meter.py"), "--transcripts",
                           str(root / arm.replace("w", "c") / "projects"), "--effort-log", str(root / "runlog" / "effort-log.csv"),
                           "--texts", str(ROOT / "bench" / "build" / "texts.json"), "--arm", "plain", "--out",
                           str(root / "m.json"), "--raw-out", str(root / "raw")], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


def test_end_step_closes_only_its_own_arm(env, monkeypatch, capsys):
    root = make_setup(env)
    monkeypatch.setattr(br, "ask", lambda question: "1")
    assert run(root, "end-step", "kit") == 0  # session 0 of the kit arm
    assert "next for kit: W, fresh" in capsys.readouterr().out
    data = state(root)
    assert [(i["arm"], i["step"], i["status"]) for i in data["sequence"]] == [
        ("pilot", "W", "pending"), ("kit", "0", "done"), ("plain", "W", "pending"), ("kit", "W", "pending")]
    assert br.current(data, "kit")["step"] == "W" and br.current(data, "plain")["step"] == "W"
    assert run(root, "end-step") == 2  # an arm is needed


def test_end_step_copies_the_cost_state_and_the_meter_gets_the_newest(env, monkeypatch):
    root = make_setup(env)
    config = config_of(root, "plain")
    state_file = config / ".claude.json"
    state_file.write_text(json.dumps({"projects": {"p": {"lastCost": 1}}}), encoding="utf-8")
    assert run(root, "launch", "plain") == 0  # plain-001: the state at launch
    state_file.write_text(json.dumps({"projects": {"p": {"lastCost": 2}}}), encoding="utf-8")  # written during the session
    run(root, "copy", "plain", "step")
    shutil.copytree(METER_FIX / "arm" / "projects", config / "projects")
    calls = []
    real_run = subprocess.run

    def spy(argv, *args, **kwargs):
        calls.append(list(argv))
        return real_run(argv, *args, **kwargs)

    monkeypatch.setattr(br.subprocess, "run", spy)
    monkeypatch.setattr(br, "ask", lambda question: "0")
    assert run(root, "end-step", "plain") == 0
    newest = root / "runlog" / "cost-state" / "plain-002.json"
    assert json.loads(newest.read_text(encoding="utf-8")) == {"projects": {"p": {"lastCost": 2}}}
    meter_calls = [c for c in calls if "--cost-state" in c]
    assert len(meter_calls) == 1
    argv = meter_calls[0]
    passed = [Path(argv[i + 1]) for i, a in enumerate(argv) if a == "--cost-state"]
    assert newest in passed
    assert passed == sorted((root / "runlog" / "cost-state").glob("plain-*.json")) and len(passed) == 2


def test_end_step_rejects_a_bad_number_and_reports_a_pushed_head(env, monkeypatch, capsys):
    root = make_setup(env)
    monkeypatch.setattr(br, "ask", lambda question: "abc")
    assert run(root, "end-step", "plain") == 2
    assert br.current(state(root), "plain")["step"] == "W"
    arm = root / setup_json(root)["arms"]["plain"] / "guitar"
    git_out(arm, "push", "-q", "origin", "HEAD:main")
    monkeypatch.setattr(br, "ask", lambda question: "1")
    capsys.readouterr()
    assert run(root, "end-step", "plain") == 0
    assert "remote holds the local HEAD" in capsys.readouterr().out


def test_end_step_of_the_pilot_sets_ceiling_and_projections_per_arm(env, monkeypatch):
    root = make_setup(env)
    meter = root / "runlog" / "meter"
    meter.mkdir()
    (meter / "pilot.json").write_text(json.dumps({"totals": {"usd": 2.0}, "steps": {}}), encoding="utf-8")
    monkeypatch.setattr(br, "ask", lambda question: "0")
    assert state(root)["pilot_spent"] is None and state(root)["ceiling"] is None
    assert run(root, "end-step", "pilot") == 0
    data = state(root)
    assert data["pilot_spent"] == 2.0
    assert data["projection"] == {"plain": 2.0, "kit": 5.0}  # the whole task, not a step
    assert data["ceiling"] == {"plain": 6.0, "kit": 15.0}  # 3 x the projection, within 65 - 2
    assert br.current(data, "pilot") is None and br.current(data, "kit")["step"] == "0"
    assert run(root, "next", "plain") == 0  # the legal case: the pilot is done, the ceilings are set


def test_pilot_ceiling_never_passes_what_is_left_of_the_budget(env, monkeypatch):
    root = make_setup(env)
    meter = root / "runlog" / "meter"
    meter.mkdir()
    (meter / "pilot.json").write_text(json.dumps({"totals": {"usd": 20.0}, "steps": {}}), encoding="utf-8")
    monkeypatch.setattr(br, "ask", lambda question: "0")
    assert run(root, "end-step", "pilot") == 0
    assert state(root)["ceiling"] == {"plain": 45.0, "kit": 45.0}  # min(3 x projection, 65 - 20)


def test_end_step_of_session_0_logs_no_end_step_row(env, monkeypatch):
    root = make_setup(env)
    monkeypatch.setattr(br, "ask", lambda question: "3")
    assert run(root, "end-step", "kit") == 0
    assert effort(root)[-1]["action"] == "exit" and float(effort(root)[-1]["minutes"]) == 3.0
    assert not any(r["action"] == "end_step" for r in effort(root))


def test_run_ps1_forwards_to_the_script():
    text = (ROOT / "bench" / "build" / "env" / "run.ps1").read_text(encoding="utf-8")
    assert "build_run.py" in text and "@args" in text and "--root" in text and "exit $LASTEXITCODE" in text
