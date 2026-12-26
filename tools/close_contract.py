#!/usr/bin/env python3
"""Close the active contract after running the one test command it names.

    python tools/close_contract.py --root <folder>          show the task and the command; runs and changes nothing
    python tools/close_contract.py --root <folder> --run    run the command; remove the contract when it exits 0
    python tools/close_contract.py --root <folder> --drop   remove the contract of a dropped task; runs nothing

The command comes from the contract's `Tests:` line (`scope_guard.parse_test_command`). It runs in the
project root, without a shell, with no input and with its output passed through. `--timeout` sets the limit
in seconds (default 540); at the limit the command and the processes it started are killed. A `Tests: none`
line closes without a run. One line goes to .sdlc/metrics.jsonl before the contract is removed; it holds no
path and no command.

Exit 0: done. Exit 1: refused, the reason is printed and the contract is left as it was. Exit 2: usage.
This is not a security boundary: a shell can still delete or rewrite the contract file.

Standard library only; Python 3.10 or newer.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import shlex
import shutil
import signal
import subprocess
import sys
from pathlib import Path
from typing import Sequence, TextIO

if __package__ in (None, ""):  # started as a script: make `tools` importable
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.records import UnsafeFile, read_inside  # noqa: E402
from tools.scope_guard import (CONTRACT_FILE, EVENT_FILE, ConfigError, parse_contract,  # noqa: E402
                               parse_test_command)

DEFAULT_TIMEOUT = 540.0  # seconds; below the 10 minute limit of the CLI shell tool
MAX_TIMEOUT = 86400.0
KILL_WAIT = 10  # seconds to wait for a killed process


class Refused(Exception):
    """The contract stays. The message is one line that says why."""


def _seconds(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        value = 0.0
    if not 0 < value <= MAX_TIMEOUT:  # also false for nan
        raise argparse.ArgumentTypeError(f"needs a number of seconds above 0 and at most {MAX_TIMEOUT:.0f}")
    return value


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="close_contract", allow_abbrev=False,
                                     description="Close the active contract after its test command passes.")
    parser.add_argument("--root", default=".", help="project folder (default: the current folder)")
    parser.add_argument("--timeout", type=_seconds, default=DEFAULT_TIMEOUT,
                        help="seconds the test command may run (default: 540)")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--run", action="store_true", help="run the test command; remove the contract when it exits 0")
    action.add_argument("--drop", action="store_true", help="remove the contract of a dropped task without a run")
    return parser


def _read_contract(root: Path) -> bytes:
    try:
        return read_inside(root, CONTRACT_FILE)
    except FileNotFoundError:
        raise Refused(f"no active contract: {CONTRACT_FILE} does not exist") from None
    except UnsafeFile as exc:
        raise Refused(f"{CONTRACT_FILE} {exc}") from None
    except OSError as exc:
        raise Refused(f"{CONTRACT_FILE} cannot be read ({type(exc).__name__})") from None


def _resolve(root: Path, name: str) -> str:
    """The file to start: a name with `/` is relative to the root, a bare name is looked up on PATH."""
    if "/" in name:
        full = root / name
        if not full.is_file():
            raise Refused(f"command not found: {name}")
        return str(full)
    found = shutil.which(name)
    if found is None:
        raise Refused(f"command not found: {name}")
    return os.path.abspath(found)  # a relative hit is relative to this process, not to the root


def _kill_tree(process: subprocess.Popen) -> None:
    """Kill the started process and the processes it started."""
    try:
        if os.name == "nt":
            system = os.environ.get("SystemRoot", r"C:\Windows")
            subprocess.run([os.path.join(system, "System32", "taskkill.exe"), "/T", "/F", "/PID", str(process.pid)],
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=KILL_WAIT)
        else:
            os.killpg(process.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        process.kill()
        process.wait(timeout=KILL_WAIT)
    except (OSError, subprocess.SubprocessError):
        pass


def _run_tests(root: Path, argv: Sequence[str], timeout: float) -> None:
    """Run the command. Returns when it exits 0, else raises Refused."""
    line = [_resolve(root, argv[0]), *argv[1:]]  # on Windows a .cmd or .bat found here runs through cmd.exe
    try:
        process = subprocess.Popen(line, cwd=root, stdin=subprocess.DEVNULL, shell=False,
                                   start_new_session=os.name != "nt")
    except (OSError, ValueError) as exc:
        raise Refused(f"cannot start {argv[0]} ({type(exc).__name__})") from None
    try:
        code = process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_tree(process)
        raise Refused(f"the test command did not finish within {timeout:g} seconds and was stopped") from None
    except BaseException:  # an interrupt: leave no process behind
        _kill_tree(process)
        raise
    if code != 0:
        raise Refused(f"the test command exited with code {code}")


def _record(root: Path, task: str, result: str, tests: str, today: str) -> None:
    """Append the event line. Raises Refused when it cannot be written."""
    event = {"event": "contract", "date": today, "task": task, "result": result, "tests": tests}
    try:
        path = (root / EVENT_FILE).resolve()
        path.relative_to(root.resolve())
        if path.exists() and not path.is_file():
            raise OSError("not a regular file")
        with open(path, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(event, sort_keys=True) + "\n")
    except (OSError, ValueError, RuntimeError):  # ValueError: a link out of the root
        raise Refused(f"the event line cannot be written to {EVENT_FILE}") from None


def _remove(root: Path, before: bytes, task: str, result: str, tests: str, today: str) -> None:
    try:
        now = _read_contract(root)
    except Refused as exc:
        raise Refused(f"{exc}; it was there when this script started") from None
    if now != before:
        raise Refused(f"{CONTRACT_FILE} changed while this script was running")
    _record(root, task, result, tests, today)
    try:
        (root / CONTRACT_FILE).unlink()
    except OSError as exc:
        raise Refused(f"the event line was written, but {CONTRACT_FILE} could not be removed "
                      f"({type(exc).__name__})") from None


def _close(args: argparse.Namespace, out: TextIO, today: str) -> None:
    root = Path(os.path.abspath(args.root))
    before = _read_contract(root)
    text = before.decode("utf-8-sig", errors="replace")
    try:
        task = parse_contract(text).task_id
        command = None if args.drop else parse_test_command(text)
    except ConfigError as exc:
        raise Refused(f"{CONTRACT_FILE}: {exc}") from None

    if args.drop:
        _remove(root, before, task, "dropped", "not run", today)
        out.write(f"{task} dropped: contract removed, no tests run\n")
        return
    shown = "no tests named" if command is None else shlex.join(command)
    if not args.run:
        out.write(f"{task}: {shown}\n" if command is None else f"{task}: would run: {shown}\n")
        return
    if command is None:
        _remove(root, before, task, "closed", "none", today)
        out.write(f"{task} closed: no tests named; contract removed\n")
        return
    out.write(f"{task}: running: {shown}\n")
    out.flush()  # the command writes to the same output, after this line
    _run_tests(root, command, args.timeout)
    _remove(root, before, task, "closed", "passed", today)
    out.write(f"{task} closed: the test command exited 0; contract removed\n")


def main(
    argv: Sequence[str] | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
    today: str | None = None,
) -> int:
    try:
        args = _parser().parse_args(argv)
    except SystemExit as exc:  # argparse has printed the usage or the help
        return exc.code if isinstance(exc.code, int) else 2
    out = stdout if stdout is not None else sys.stdout
    err = stderr if stderr is not None else sys.stderr
    for stream in (out, err):
        reconfigure = getattr(stream, "reconfigure", None)
        if stream in (sys.stdout, sys.stderr) and callable(reconfigure):
            reconfigure(errors="backslashreplace")
    try:
        _close(args, out, today or datetime.date.today().isoformat())
    except Refused as exc:
        out.flush()
        err.write(f"{'drop' if args.drop else 'close'} refused: {exc}. Nothing was removed.\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
