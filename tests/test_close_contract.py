"""Tests for the close script (tools/close_contract.py) and the contract's `Tests:` line.

The test commands are small Python files in the temp project, started with this interpreter, so
they behave the same on Windows and Linux.
"""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import close_contract as cc  # noqa: E402
from tools import events as ev  # noqa: E402
from tools import scope_guard as sg  # noqa: E402

SCRIPT = ROOT / "tools" / "close_contract.py"
TODAY = "2026-01-02"
PY = f'"{Path(sys.executable).as_posix()}"'  # quoted: the path may hold a space; no backslash is allowed

PASS = "open('ran.txt', 'w').close()\n"
FAIL = "import sys\nopen('ran.txt', 'w').close()\nsys.exit(3)\n"


# --- helpers -------------------------------------------------------------------

def contract_text(tests: str | None) -> str:
    lines = ["## T-5 Sample task", "- Files in: `src/a.py`", "- Files out: `docs/`"]
    if tests is not None:
        lines.append(f"- Tests: {tests}")
    return "\n".join(lines) + "\n"


def make(tmp_path: Path, tests: str | None, **scripts: str) -> Path:
    """A project with one contract; each keyword is a `<name>.py` file in the root."""
    root = tmp_path / "my proj"
    (root / ".sdlc").mkdir(parents=True)
    (root / ".sdlc" / "project.md").write_text("# Project\n", encoding="utf-8", newline="\n")
    (root / ".sdlc" / "active-contract.md").write_bytes(contract_text(tests).encode("utf-8"))
    for name, body in scripts.items():
        (root / f"{name}.py").write_text(body, encoding="utf-8", newline="\n")
    return root


def run_py(script: str) -> str:
    return f"`{PY} {script}`"


def close(root: Path, *options: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = cc.main(["--root", str(root), *options], stdout=out, stderr=err, today=TODAY)
    return code, out.getvalue(), err.getvalue()


def contract_path(root: Path) -> Path:
    return root / ".sdlc" / "active-contract.md"


def recorded(root: Path) -> list[dict]:
    path = root / ".sdlc" / "metrics.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def assert_refused(root: Path, before: bytes, result: tuple[int, str, str]) -> str:
    code, out, err = result
    assert code == 1
    assert contract_path(root).read_bytes() == before
    assert recorded(root) == []
    assert "Nothing was removed" in err and err.count("\n") == 1
    assert "closed" not in out
    return err


# --- the Tests line ------------------------------------------------------------

@pytest.mark.parametrize("line, argv", [
    ("- Tests: `python -m pytest -q`", ["python", "-m", "pytest", "-q"]),
    ("Tests: run `npm test` and expect green", ["npm", "test"]),
    ("  * tests : `./run-tests.sh`", ["./run-tests.sh"]),
    ('+ TESTS: `python "my tests/run.py" \'a b\'`', ["python", "my tests/run.py", "a b"]),
    ("- Tests: `pytest -k x#1`", ["pytest", "-k", "x#1"]),
    ("- Tests: none", None),
    ("- Tests: NONE, text only", None),
    ("- Tests: None.", None),
])
def test_a_tests_line_gives_the_command_or_no_tests(line: str, argv: list[str] | None) -> None:
    assert sg.parse_test_command(f"## T-1 x\n{line}\n- Customer test: `open it`\n") == argv


@pytest.mark.parametrize("lines, word", [
    ([], "no `Tests` line"),
    (["- Tests: `a`", "- Tests: none"], "line 3: `Tests` is repeated"),
    (["- Tests: `a` then `b`"], "line 2"),
    (["- Tests:"], "line 2"),
    (["- Tests: all of them, green"], "line 2"),
    (["- Tests: nonetheless all"], "line 2"),
    (["- Tests: ``"], "line 2"),
    (["- Tests: `   `"], "line 2"),
    (["- Tests: <one command in backticks>"], "line 2"),
    (["- Tests: `<test command>`"], "line 2"),
    (["- Tests: `a` and a stray `"], "line 2"),
    (["- Tests: `python \"a`"], "quote"),
    (["- Tests: `\"\"`"], "empty"),
    (["- Tests: `pytest\t-q`"], "control character"),
    (["- Tests: `pytest \x01`"], "control character"),
    (["- Tests: `" + "a " * 2000 + "`"], "longer than"),
])
def test_a_bad_tests_line_is_refused_with_what_to_write(lines: list[str], word: str) -> None:
    text = "\n".join(["## T-1 x", *lines]) + "\n"
    with pytest.raises(sg.ConfigError) as caught:
        sg.parse_test_command(text)
    message = str(caught.value)
    assert word in message and "none" in message and "backticks" in message


@pytest.mark.parametrize("sign", ["&", "|", ";", "<", ">", "$", "%", "^", "!", "\\"])
def test_a_shell_sign_is_refused_and_nothing_runs(tmp_path: Path, sign: str) -> None:
    root = make(tmp_path, f"`{PY} mark.py x{sign}y`", mark=PASS)
    with pytest.raises(sg.ConfigError, match="line 4"):
        sg.parse_test_command(contract_path(root).read_text(encoding="utf-8"))
    if sign == "\\":
        assert "forward slashes" in close(root, "--run")[2]
    before = contract_path(root).read_bytes()
    assert_refused(root, before, close(root, "--run"))
    assert not (root / "ran.txt").exists()
    assert sg.check_contract(root)[0] == 1


def test_a_long_tests_line_is_parsed_in_bounded_time() -> None:
    for value in ("`" + "a" * 500_000 + "`", "`" * 200_000, "x" * 500_000, " " * 500_000 + "`a`"):
        started = time.perf_counter()
        try:
            sg.parse_test_command(f"## T-1 x\n- Tests: {value}\n")
        except sg.ConfigError:
            pass
        assert time.perf_counter() - started < 0.5


def test_check_contract_refuses_a_contract_without_a_tests_line(tmp_path: Path) -> None:
    root = make(tmp_path, None)
    code, message = sg.check_contract(root)
    assert code == 1 and "no `Tests` line" in message and "- Tests:" in message


def test_a_contract_without_a_tests_line_still_works_in_the_hook(tmp_path: Path) -> None:
    root = make(tmp_path, None)
    assert sg.parse_contract(contract_path(root).read_text(encoding="utf-8")).task_id == "T-5"
    state, contract, _always, reason = sg.load_state(root)
    assert state == sg.ACTIVE and contract is not None and reason == ""
    hook = {"tool_name": "Write", "tool_input": {"file_path": str(root / "src" / "a.py")}}
    assert sg.main(["--root", str(root)], stdin_bytes=json.dumps(hook).encode("utf-8"), today=TODAY) == 0


# --- run -----------------------------------------------------------------------

def test_a_failing_command_is_refused_and_the_contract_stays_byte_identical(tmp_path: Path) -> None:
    root = make(tmp_path, run_py("fail.py"), fail=FAIL)
    before = b"\xef\xbb\xbf" + contract_path(root).read_bytes().replace(b"\n", b"\r\n")
    contract_path(root).write_bytes(before)
    err = assert_refused(root, before, close(root, "--run"))
    assert "exited with code 3" in err and (root / "ran.txt").exists()


def test_a_passing_command_closes_removes_and_records(tmp_path: Path) -> None:
    root = make(tmp_path, run_py("ok.py"), ok=PASS)
    code, out, err = close(root, "--run")
    assert code == 0 and err == ""
    assert out.startswith("T-5: running: ") and "T-5 closed: the test command exited 0" in out
    assert (root / "ran.txt").exists() and not contract_path(root).exists()
    assert recorded(root) == [{"date": TODAY, "event": "contract", "result": "closed", "task": "T-5", "tests": "passed"}]
    got = ev.totals(ev.read_events(root))
    assert (got["other"], got["malformed"], got["allow"], got["deny"]) == (1, 0, 0, 0)


def test_the_command_runs_in_the_root_with_no_input_and_keeps_quoted_arguments(tmp_path: Path) -> None:
    body = ("import os, sys\n"
            "assert sys.argv[1:] == ['a b', 'c'], sys.argv\n"
            "assert sys.stdin.read() == ''\n"
            "assert os.path.exists('.sdlc/active-contract.md')\n")
    root = make(tmp_path, f'`{PY} args.py "a b" c`', args=body)
    code, _, err = close(root, "--run")
    assert code == 0, err


def test_the_output_of_the_command_is_between_the_two_messages(tmp_path: Path) -> None:
    root = make(tmp_path, run_py("say.py"), say="print('CHILD-OUT')\n")
    res = subprocess.run([sys.executable, str(SCRIPT), "--run"], cwd=root, capture_output=True, text=True,
                         encoding="utf-8", timeout=60)
    assert res.returncode == 0, res.stderr
    assert res.stdout.index("running:") < res.stdout.index("CHILD-OUT") < res.stdout.index("T-5 closed")


def test_a_non_ascii_command_is_printed_on_an_ascii_stream(tmp_path: Path) -> None:
    root = make(tmp_path, f"`{PY} ok.py caf\u00e9`", ok=PASS)
    env = {**os.environ, "PYTHONIOENCODING": "ascii"}
    res = subprocess.run([sys.executable, str(SCRIPT), "--root", str(root)], capture_output=True, env=env, timeout=60)
    assert res.returncode == 0, res.stderr
    assert b"caf\\xe9" in res.stdout


@pytest.mark.parametrize("command", ["no-such-program-for-this-test -q", "./no-such-file", "tools/none.py"])
def test_a_command_that_is_not_found_is_refused(tmp_path: Path, command: str) -> None:
    root = make(tmp_path, f"`{command}`")
    before = contract_path(root).read_bytes()
    assert "command not found" in assert_refused(root, before, close(root, "--run"))


def test_a_command_that_cannot_start_is_refused(tmp_path: Path) -> None:
    root = make(tmp_path, "`./notes.txt`")
    (root / "notes.txt").write_text("not a program\n", encoding="utf-8")
    before = contract_path(root).read_bytes()
    assert "cannot start" in assert_refused(root, before, close(root, "--run"))


def test_a_contract_without_a_tests_line_is_not_closed(tmp_path: Path) -> None:
    root = make(tmp_path, None)
    before = contract_path(root).read_bytes()
    assert "no `Tests` line" in assert_refused(root, before, close(root, "--run"))


def test_a_missing_contract_is_refused(tmp_path: Path) -> None:
    root = make(tmp_path, "none")
    contract_path(root).unlink()
    for options in ((), ("--run",), ("--drop",)):
        code, _, err = close(root, *options)
        assert code == 1 and "no active contract" in err
    assert recorded(root) == []


def test_at_the_time_limit_the_command_and_its_child_are_stopped(tmp_path: Path) -> None:
    beat = ("import time\n"
            "for _ in range(100):\n"
            "    with open('beat.txt', 'a') as handle:\n"
            "        handle.write('x')\n"
            "    time.sleep(0.1)\n")
    slow = ("import subprocess, sys, time\n"
            "subprocess.Popen([sys.executable, 'beat.py'])\n"
            "time.sleep(10)\n")
    root = make(tmp_path, run_py("slow.py"), slow=slow, beat=beat)
    before = contract_path(root).read_bytes()
    started = time.perf_counter()
    result = close(root, "--run", "--timeout", "3")
    assert time.perf_counter() - started < 9  # the command alone takes 10 s
    assert "did not finish within 3 seconds" in assert_refused(root, before, result)
    size = (root / "beat.txt").stat().st_size
    assert size > 0  # the grandchild did start
    time.sleep(1.0)
    assert (root / "beat.txt").stat().st_size == size


@pytest.mark.parametrize("change", ["handle.write('- Flag: none\\n')", "os.remove(path)"])
def test_a_contract_changed_or_removed_during_the_run_is_refused(tmp_path: Path, change: str) -> None:
    body = ("import os\n"
            "path = '.sdlc/active-contract.md'\n"
            "with open(path, 'a', newline='\\n') as handle:\n"
            "    pass\n")
    if change.startswith("handle"):
        body = body.replace("    pass\n", f"    {change}\n")
    else:
        body += change + "\n"
    root = make(tmp_path, run_py("edit.py"), edit=body)
    code, out, err = close(root, "--run")
    assert code == 1 and "closed" not in out and recorded(root) == []
    if change.startswith("handle"):
        assert "changed while" in err and contract_path(root).read_text(encoding="utf-8").endswith("- Flag: none\n")
    else:
        assert "it was there when this script started" in err


def test_a_failed_event_write_refuses_and_keeps_the_contract(tmp_path: Path) -> None:
    root = make(tmp_path, run_py("ok.py"), ok=PASS)
    (root / ".sdlc" / "metrics.jsonl").mkdir()
    before = contract_path(root).read_bytes()
    for option in ("--run", "--drop"):
        code, out, err = close(root, option)
        assert code == 1 and "event line cannot be written" in err and "closed" not in out
        assert contract_path(root).read_bytes() == before


def test_a_failed_removal_is_reported(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = make(tmp_path, "none")

    def fail(self: Path, missing_ok: bool = False) -> None:
        raise PermissionError("locked")

    monkeypatch.setattr(Path, "unlink", fail)
    code, out, err = close(root, "--run")
    assert code == 1 and "could not be removed (PermissionError)" in err and "closed" not in out
    assert contract_path(root).exists()


def test_a_contract_that_links_out_of_the_root_is_refused(tmp_path: Path) -> None:
    root = make(tmp_path, "none")
    outside = tmp_path / "outside"
    outside.mkdir()
    target = outside / "active-contract.md"
    target.write_bytes(contract_path(root).read_bytes())
    contract_path(root).unlink()
    (root / ".sdlc" / "project.md").unlink()
    (root / ".sdlc").rmdir()
    link = root / ".sdlc"
    if os.name == "nt":  # a junction needs no privilege
        made = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(outside)], capture_output=True).returncode == 0
    else:
        link.symlink_to(outside, target_is_directory=True)
        made = True
    if not made:
        pytest.skip("cannot create a symlink or junction here")
    code, _, err = close(root, "--run")
    assert code == 1 and "resolves outside the project root" in err
    assert target.exists() and sorted(p.name for p in outside.iterdir()) == ["active-contract.md"]


@pytest.mark.skipif(os.name != "nt", reason="batch files are a Windows thing")
def test_a_batch_file_on_path_runs_from_a_folder_with_a_space(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    tools = tmp_path / "bin with space"
    tools.mkdir()
    (tools / "sdlcprobe.cmd").write_text('@echo off\nif "%~1"=="a b" exit /b 0\nexit /b 7\n', encoding="ascii")
    monkeypatch.setenv("PATH", str(tools) + os.pathsep + os.environ["PATH"])
    bad = make(tmp_path / "bad", "`sdlcprobe other`")
    assert "exited with code 7" in close(bad, "--run")[2]
    for number, command in enumerate(('`sdlcprobe "a b"`', '`sdlcprobe "a b" "c d"`')):
        root = make(tmp_path / str(number), command)
        code, _, err = close(root, "--run")
        assert code == 0, err


# --- no tests, drop, show, usage -----------------------------------------------

def test_none_closes_and_does_not_claim_that_tests_passed(tmp_path: Path) -> None:
    root = make(tmp_path, "none, text only")
    code, out, err = close(root, "--run")
    assert code == 0 and err == "" and "no tests named" in out and "passed" not in out and "exited" not in out
    assert not contract_path(root).exists()
    assert recorded(root)[0]["tests"] == "none" and recorded(root)[0]["result"] == "closed"


@pytest.mark.parametrize("tests", [None, "whatever runs", "`{py} mark.py`"])
def test_drop_removes_without_a_run_and_says_dropped(tmp_path: Path, tests: str | None) -> None:
    root = make(tmp_path, tests.replace("{py}", PY) if tests else tests, mark=PASS)
    code, out, err = close(root, "--drop")
    assert code == 0 and err == ""
    assert "T-5 dropped" in out and "closed" not in out and "done" not in out
    assert not contract_path(root).exists() and not (root / "ran.txt").exists()
    assert recorded(root) == [{"date": TODAY, "event": "contract", "result": "dropped", "task": "T-5",
                               "tests": "not run"}]


def test_drop_refuses_a_broken_contract(tmp_path: Path) -> None:
    root = make(tmp_path, "none")
    contract_path(root).write_text("## T-5 x\n- Files in: `a`\n", encoding="utf-8", newline="\n")
    before = contract_path(root).read_bytes()
    err = assert_refused(root, before, close(root, "--drop"))
    assert err.startswith("drop refused") and "Files out" in err


def test_without_an_action_it_shows_the_command_and_changes_nothing(tmp_path: Path) -> None:
    root = make(tmp_path, f'`{PY} mark.py "a b"`', mark=PASS)
    before = contract_path(root).read_bytes()
    listing = sorted(p.relative_to(root).as_posix() for p in root.rglob("*"))
    code, out, err = close(root)
    assert code == 0 and err == ""
    assert out.startswith("T-5: would run: ") and "mark.py" in out and "'a b'" in out
    assert contract_path(root).read_bytes() == before
    assert sorted(p.relative_to(root).as_posix() for p in root.rglob("*")) == listing
    none = make(tmp_path / "none", "none")
    assert close(none)[1] == "T-5: no tests named\n" and contract_path(none).exists()


def test_without_an_action_a_broken_contract_is_exit_1(tmp_path: Path) -> None:
    root = make(tmp_path, "all of them")
    code, out, err = close(root)
    assert code == 1 and out == "" and "line 4" in err


@pytest.mark.parametrize("options", [
    ["--run", "--drop"], ["--bogus"], ["--ru"], ["--dro"], ["run"], ["--run", "--timeout", "0"],
    ["--run", "--timeout", "-1"], ["--run", "--timeout", "nan"], ["--run", "--timeout", "inf"],
    ["--run", "--timeout", "soon"],
])
def test_a_usage_error_is_exit_2_and_changes_nothing(tmp_path: Path, options: list[str]) -> None:
    root = make(tmp_path, run_py("ok.py"), ok=PASS)
    before = contract_path(root).read_bytes()
    assert close(root, *options)[0] == 2
    assert contract_path(root).read_bytes() == before and recorded(root) == []
    assert not (root / "ran.txt").exists()
