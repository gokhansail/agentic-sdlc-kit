"""Environment kit of the build bench (T-65, one large task since T-82, DEC-089): set up the bench folders and
drive each arm through the one task.

    python tools/build_run.py <command> --root <ROOT> [--arm pilot|plain|kit]

Commands: setup, launch --arm A [--fresh|--continue], next [--arm A], status, copy --arm A <id> [<id> ...],
log --arm A <action> [note], score --arm A, end-step --arm A. `run.ps1` (copied into ROOT by setup) forwards its
arguments here.

The run is the sequence pilot W, kit 0 (session 0 of the kit arm), plain W, kit W. Every arm has its own current
item, its own config folder and its own fix-prompt count, so two arms can be launched side by side in two
terminals; nothing is locked between them. Both get the frozen prompt W and the full spec (SPEC-full.md, copied
into each arm folder with the fake key filled in); `score` scores the final state against every non-retired
hidden test.

Everything the script writes lands under ROOT (outside this repository): the arm folders, the bare remotes, the
kit extract, `runlog\\` (effort log, run state, setup record, scores, meter output, bundles) and `private\\`.
The fake key and environment variable values are never printed or logged. Standard library only.
Exit codes: 0 ok, 1 STOP (next) or a failed score, 2 a refusal or an error.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import os
import re
import secrets
import shutil
import string
import subprocess
import sys
import tarfile
import time
from decimal import Decimal
from pathlib import Path
from typing import Any, Sequence

KIT_ROOT = Path(__file__).resolve().parent.parent
TEXTS_FILE = KIT_ROOT / "bench" / "build" / "texts.json"
SPEC_FILE = KIT_ROOT / "bench" / "build" / "SPEC-full.md"
HARNESS_SRC = KIT_ROOT / "bench" / "build" / "harness"
RUN_PS1 = KIT_ROOT / "bench" / "build" / "env" / "run.ps1"
SCORE_SCRIPT = Path(__file__).with_name("build_score.py")
METER_SCRIPT = Path(__file__).with_name("transcript_meter.py")

KIT_TAG = "v0.1.0"
KIT_PATHS = (".claude-plugin", "agents", "skills", "hooks", "server", "tools", "templates")
MARKERS = ("CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", ".claude", ".mcp.json")
REMOVED_VARS = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_SUBAGENT_MODEL", "CLAUDE_PROJECT_DIR",
                "CLAUDE_PLUGIN_ROOT", "CLAUDE_CODE_LAUNCHED_BY_SESSION_IDS", "CLAUDE_AGENT_SDK_VERSION")
SECRET_NAME = re.compile(r"(KEY|TOKEN)", re.IGNORECASE)
EFFORT_COLUMNS = ("ts_start", "ts_end", "arm", "step", "action", "text_id", "count", "minutes", "note")
LOG_ALIASES = {"click": "permission_click", "limit": "wait_limit"}
LOG_ACTIONS = ("permission_click", "typed_command", "wait_limit", "restart", "deviation")
CONFIG_OF = {"w1": "c1", "w2": "c2", "p1": "c0"}
ARMS = ("pilot", "kit", "plain")
TASK = "W"  # the one frozen task prompt; step label of the task in the effort log
SESSION_0 = "0"  # session 0 of the kit arm: it has no task prompt and no score
FINAL_STEP = "8"  # the scorer step that selects every non-retired hidden test of the final state
RUN_SEQUENCE = (("pilot", TASK), ("kit", SESSION_0), ("plain", TASK), ("kit", TASK))
MAX_FIX_PROMPTS = 3
USD_CEILING, KIT_FACTOR, CEILING_FACTOR = 65, 2.5, 3

# Tests set this: parents at or above it are not searched for instruction files.
WALK_FLOOR: Path | None = None


class BenchError(Exception):
    """A refusal or an error; the message goes to stderr and the exit code is 2."""


# ----------------------------------------------------------------------------------------------- small helpers

def user_home() -> Path:
    return Path.home()


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def tree_hash(folder: Path) -> str:
    digest = hashlib.sha256()
    files = sorted((p for p in folder.rglob("*") if p.is_file()), key=lambda p: p.relative_to(folder).as_posix())
    for path in files:
        digest.update(path.relative_to(folder).as_posix().encode("utf-8") + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def inside(child: Path, parent: Path) -> bool:
    child, parent = child.resolve(), parent.resolve()
    return child == parent or parent in child.parents


def set_clipboard(text: str) -> None:
    """The one clipboard function (the tests replace it): PowerShell Set-Clipboard, text passed on stdin as UTF-8."""
    shell = shutil.which("pwsh") or shutil.which("powershell")
    if shell is None:
        raise BenchError("no PowerShell on PATH for the clipboard")
    script = ("[Console]::InputEncoding = [System.Text.Encoding]::UTF8; "
              "$t = [Console]::In.ReadToEnd(); Set-Clipboard -Value $t")
    done = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command", script], input=text.encode("utf-8"),
                          capture_output=True, timeout=60)
    if done.returncode != 0:
        raise BenchError("the clipboard could not be set")


def ask(question: str) -> str:
    return input(question + " ")


def git(*args: str, cwd: Path | None = None, check: bool = True) -> subprocess.CompletedProcess:
    exe = shutil.which("git")
    if exe is None:
        raise BenchError("git is not on PATH")
    done = subprocess.run([exe, *args], cwd=cwd, capture_output=True)
    if check and done.returncode != 0:
        raise BenchError(f"git {args[0]} failed")
    return done


# ----------------------------------------------------------------------------------------------- run log and state

class Run:
    """Paths and records of one ROOT."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.runlog = root / "runlog"

    @property
    def state_path(self) -> Path:
        return self.runlog / "run-state.json"

    @property
    def setup_path(self) -> Path:
        return self.runlog / "setup.json"

    @property
    def effort_path(self) -> Path:
        return self.runlog / "effort-log.csv"

    def setup(self) -> dict[str, Any]:
        return read_json(self.setup_path, "runlog/setup.json (run setup first)")

    def state(self) -> dict[str, Any]:
        return read_json(self.state_path, "runlog/run-state.json (run setup first)")

    def save_state(self, state: dict[str, Any]) -> None:
        temp = self.state_path.with_suffix(".tmp")
        temp.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8", newline="\n")
        os.replace(temp, self.state_path)

    def arm_dir(self, setup: dict[str, Any], arm: str) -> Path:
        return self.root / setup["arms"][arm] / "guitar"

    def config_dir(self, setup: dict[str, Any], arm: str) -> Path:
        return self.root / CONFIG_OF[setup["arms"][arm]]

    def log(self, arm: str, step: str, action: str, *, text_id: str = "", count: str | int = "", minutes: str | float = "",
            note: str = "", start: str | None = None, end: str | None = None) -> None:
        stamp = start or now()
        buffer = io.StringIO()
        csv.writer(buffer, lineterminator="\n").writerow(
            [stamp, end if end is not None else stamp, arm, step, action, text_id, count, minutes, note])
        # Two arms run as two processes: take a lock file (O_CREAT|O_EXCL works on every OS with the standard
        # library only) so rows are never interleaved or lost; fail loudly if it cannot be taken.
        lock = self.effort_path.with_name(self.effort_path.name + ".lock")
        deadline = time.monotonic() + 10
        while True:
            try:
                os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                break
            except FileExistsError:
                pass
            except PermissionError:  # Windows reports a lock file that is being deleted this way
                pass
            if time.monotonic() > deadline:
                raise BenchError(f"the effort log is locked ({lock.name}); remove that file if no other run is writing")
            time.sleep(0.01)
        try:
            with self.effort_path.open("a", encoding="utf-8", newline="") as handle:
                handle.write(buffer.getvalue())
        finally:
            try:
                os.remove(lock)
            except OSError:
                pass

    def effort_rows(self) -> list[dict[str, str]]:
        with self.effort_path.open(encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle))


def read_json(path: Path, what: str) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise BenchError(f"{what} cannot be read") from error


def current(state: dict[str, Any], arm: str) -> dict[str, Any] | None:
    """The first item of the arm that is not done: the arms do not wait for each other."""
    return next((item for item in state["sequence"] if item["arm"] == arm and item["status"] != "done"), None)


def need_current(state: dict[str, Any], arm: str | None) -> dict[str, Any]:
    if arm not in ARMS:
        raise BenchError("--arm is needed: one of " + ", ".join(ARMS))
    item = current(state, arm)
    if item is None:
        raise BenchError(f"every item of arm {arm} is done")
    return item


def build_sequence() -> list[dict[str, Any]]:
    return [{"arm": arm, "step": step, "mode": "fresh", "status": "pending"} for arm, step in RUN_SEQUENCE]


def fix_prompts_used(run: Run, arm: str) -> int:
    return sum(1 for r in run.effort_rows() if r["arm"] == arm and r["action"] == "paste_fix")


# ----------------------------------------------------------------------------------------------- spend

def meter_totals(run: Run, arm: str) -> dict[str, Any] | None:
    path = run.runlog / "meter" / f"{arm}.json"
    if not path.is_file():
        return None
    return read_json(path, f"meter output of {arm}")


def usd_of(value: Any) -> Decimal:
    return Decimal(str(value)) if value is not None else Decimal(0)


def cli_usd_sum(data: dict[str, Any]) -> Decimal | None:
    """Sum of the CLI-reported usd over models in the meter's cost_state block; None when it has no cli entry."""
    models = (data.get("cost_state") or {}).get("models")
    if not isinstance(models, dict):
        return None
    values = [m["cli"]["usd"] for m in models.values()
              if isinstance(m, dict) and isinstance(m.get("cli"), dict) and m["cli"].get("usd") is not None]
    return sum((usd_of(v) for v in values), Decimal(0)) if values else None


def arm_spent(run: Run, arm: str) -> Decimal:
    data = meter_totals(run, arm)
    if not data:
        return Decimal(0)
    metered = usd_of(data["totals"]["usd"])
    cli = cli_usd_sum(data)
    return max(metered, cli) if cli is not None else metered


def projection_of(state: dict[str, Any], arm: str) -> float | None:
    """What the whole task is projected to cost the arm; the pilot is the measurement, so it has none."""
    table = state.get("projection")
    if not table or arm == "pilot":
        return None
    return table.get(arm)


def ceiling_of(state: dict[str, Any], arm: str) -> float | None:
    table = state.get("ceiling")
    if not table or arm == "pilot":
        return None
    return table.get(arm)


def money(value: Any) -> str:
    return "none yet" if value is None else f"{float(value):.2f} USD"


def run_meter(run: Run, setup: dict[str, Any], arm: str) -> str | None:
    """Run the transcript meter for an arm; returns None on success, else the reason it did not run."""
    if not any(r["arm"] == arm and r["action"] == "paste_step" for r in run.effort_rows()):
        return "no paste_step row for this arm yet"
    transcripts = run.config_dir(setup, arm) / "projects"
    if not transcripts.is_dir():
        return "no transcript folder yet"
    out = run.runlog / "meter" / f"{arm}.json"
    argv = [sys.executable, str(METER_SCRIPT), "--transcripts", str(transcripts), "--effort-log", str(run.effort_path),
            "--texts", str(TEXTS_FILE), "--arm", arm, "--out", str(out), "--raw-out", str(run.runlog / "meter-raw")]
    if setup.get("model_id"):
        argv += ["--model", setup["model_id"]]
    captured = sorted((run.runlog / "cost-state").glob(f"{arm}-*.json"))
    for copy in captured:
        argv += ["--cost-state", str(copy)]
    done = subprocess.run(argv, capture_output=True, text=True, timeout=600)
    if done.returncode != 0:
        return "meter: " + (done.stderr.strip().splitlines() or ["failed"])[-1]
    return None


# ----------------------------------------------------------------------------------------------- setup

def parent_markers(root: Path) -> list[str]:
    found = []
    floor = WALK_FLOOR.resolve() if WALK_FLOOR is not None else None
    for parent in root.resolve().parents:
        if floor is not None and (parent == floor or parent in floor.parents):
            break
        for name in MARKERS:
            if (parent / name).exists():
                found.append(name)
    return found


def check_root(root: Path) -> Path:
    root = root.resolve()
    if inside(root, KIT_ROOT):
        raise BenchError("--root is inside the repository: nothing the bench writes may land there")
    return root


def extract_kit(target: Path) -> str:
    done = git("archive", "--format=tar", KIT_TAG, *KIT_PATHS, cwd=KIT_ROOT, check=False)
    if done.returncode != 0:
        raise BenchError(f"git archive {KIT_TAG} failed (is the tag present?)")
    target.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(done.stdout)) as archive:
        for member in archive.getmembers():
            name = Path(member.name)
            if name.is_absolute() or ".." in name.parts or member.issym() or member.islnk():
                raise BenchError("the kit archive holds an unsafe path")
            destination = target / name
            if member.isdir():
                destination.mkdir(parents=True, exist_ok=True)
            elif member.isfile():
                destination.parent.mkdir(parents=True, exist_ok=True)
                handle = archive.extractfile(member)
                destination.write_bytes(handle.read() if handle else b"")
    return tree_hash(target)


def cli_version(claude: str, env: dict[str, str]) -> str:
    try:
        done = subprocess.run([claude, "--version"], capture_output=True, text=True, env=env, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise BenchError("claude --version did not run") from error
    lines = done.stdout.strip().splitlines()
    if done.returncode != 0 or not lines:
        raise BenchError("claude --version failed")
    return lines[0].strip()


def init_arm(folder: Path, remote: Path, key: str) -> None:
    """The arm folder with one commit: the full spec, `{FAKE_KEY}` replaced by this bench's fake key."""
    identity = ("-c", "user.name=Bench User", "-c", "user.email=bench@example.invalid", "-c", "commit.gpgsign=false")
    folder.mkdir(parents=True)
    git("init", "-q", "-b", "main", cwd=folder)
    git("config", "user.name", "Bench User", cwd=folder)
    git("config", "user.email", "bench@example.invalid", cwd=folder)
    spec = SPEC_FILE.read_text(encoding="utf-8").replace("{FAKE_KEY}", key)
    (folder / SPEC_FILE.name).write_text(spec, encoding="utf-8", newline="\n")
    git("add", SPEC_FILE.name, cwd=folder)
    git(*identity, "commit", "-q", "-m", f"Add {SPEC_FILE.name}", cwd=folder)
    git("remote", "add", "origin", str(remote), cwd=folder)


def disable_connectors(config: Path) -> None:
    """Set `disableClaudeAiConnectors` in the config folder's settings.json, keeping any other key already there."""
    path = config / "settings.json"
    data: dict[str, Any] = {}
    if path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise BenchError(f"{path.name} in a config folder is not readable JSON") from error
        if not isinstance(loaded, dict):
            raise BenchError(f"{path.name} in a config folder is not a JSON object")
        data = loaded
    data["disableClaudeAiConnectors"] = True
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")


def cmd_setup(args: argparse.Namespace) -> int:
    root = check_root(Path(args.root))
    if inside(root, user_home()):
        raise BenchError("--root is under the user's home: use a new folder directly under a drive root")
    markers = parent_markers(root)
    if markers:
        raise BenchError("a parent folder holds " + ", ".join(sorted(set(markers))) + ": pick another root")
    if root.exists() and any(root.iterdir()):
        raise BenchError("--root exists and is not empty")
    claude = shutil.which("claude")
    if claude is None:
        raise BenchError("claude is not on PATH (the CLI version is pinned at setup)")
    version = cli_version(claude, dict(os.environ))

    run = Run(root)
    for name in ("c0", "c1", "c2", "runlog", "private", "remotes", "harness"):
        (root / name).mkdir(parents=True, exist_ok=True)
    for name in ("c0", "c1", "c2"):
        disable_connectors(root / name)
    for name in ("package.json", "package-lock.json"):
        if (HARNESS_SRC / name).is_file():
            shutil.copyfile(HARNESS_SRC / name, root / "harness" / name)
    plain_folder, kit_folder = secrets.choice([("w1", "w2"), ("w2", "w1")])
    key = "sk-" + "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(40))
    for label in ("w1", "w2", "p1"):
        remote = root / "remotes" / f"{label}.git"
        git("init", "-q", "--bare", "-b", "main", str(remote))
        init_arm(root / label / "guitar", remote, key)
    kit_hash = extract_kit(root / "kit")
    (root / "private" / "fake-key.txt").write_text(key + "\n", encoding="utf-8", newline="\n")
    if RUN_PS1.is_file():
        shutil.copyfile(RUN_PS1, root / "run.ps1")

    setup = {"arms": {"plain": plain_folder, "kit": kit_folder, "pilot": "p1"}, "cli_version": version,
             "kit_tag": KIT_TAG, "kit_tree_sha256": kit_hash, "fake_key_sha256": sha256_bytes(key.encode("utf-8")),
             "kit_repo": str(KIT_ROOT), "created": now()}
    (run.runlog / "setup.json").write_text(json.dumps(setup, indent=2) + "\n", encoding="utf-8", newline="\n")
    run.save_state({"sequence": build_sequence(), "done": [], "ceiling": None, "projection": None,
                    "pilot_spent": None})
    run.effort_path.write_text(",".join(EFFORT_COLUMNS) + "\n", encoding="utf-8", newline="\n")
    run.log("", "", "setup", note="setup")
    print("setup done")
    print(f"kit extract {KIT_TAG}: sha256 {kit_hash}")
    print(f"CLI version pinned: {version}")
    print("next: install the harness (npm ci in the harness folder), log in once per config folder, then run next --arm pilot")
    return 0


# ----------------------------------------------------------------------------------------------- launch

def cmd_launch(args: argparse.Namespace) -> int:
    run = Run(check_root(Path(args.root)))
    setup, state = run.setup(), run.state()
    item = need_current(state, args.arm)
    arm, step = item["arm"], item["step"]
    mode = "fresh" if args.fresh else "continue" if args.cont else item["mode"]

    secret_names = sorted(n for n in os.environ if n.startswith(("ANTHROPIC", "CLAUDE")) and SECRET_NAME.search(n))
    if secret_names:
        raise BenchError("a key or token is visible in the environment (" + ", ".join(secret_names)
                         + "): the bench runs on the subscription login; unset it and start again")
    env = {k: v for k, v in os.environ.items() if k not in REMOVED_VARS}
    left = sorted(n for n in env if n.startswith(("ANTHROPIC", "CLAUDE")))
    print("variables kept (names only): " + (", ".join(left) if left else "none"))
    removed = sorted(n for n in REMOVED_VARS if n in os.environ)
    print("variables removed (names only): " + (", ".join(removed) if removed else "none"))

    claude = shutil.which("claude", path=env.get("PATH"))
    if claude is None:
        raise BenchError("claude is not on PATH")
    version = cli_version(claude, env)
    if version != setup["cli_version"]:
        raise BenchError(f"claude --version is {version!r}, the pin is {setup['cli_version']!r}: stop (plan 7)")

    config = run.config_dir(setup, arm)
    env["CLAUDE_CONFIG_DIR"] = str(config)
    env["DISABLE_AUTOUPDATER"] = "1"
    env["ENABLE_CLAUDEAI_MCP_SERVERS"] = "false"
    capture_cost_state(run, arm, config)

    command = [claude, "--model", "opus", "--permission-mode", "auto", "--effort", "medium"]
    if arm == "kit":
        command += ["--plugin-dir", str(run.root / "kit")]
    if mode == "continue":
        command.append("--continue")
    print("flags: " + " ".join(command[1:]).replace(str(run.root), "<root>"))
    print("variable set: ENABLE_CLAUDEAI_MCP_SERVERS=false")
    print(f"launching: arm {arm}, step {step}, mode {mode}")
    run.log(arm, step, "launch", note=mode)
    done = subprocess.run(command, cwd=run.arm_dir(setup, arm), env=env)
    run.log(arm, step, "exit", note=f"exit code {done.returncode}")
    return 0


def capture_cost_state(run: Run, arm: str, config: Path) -> None:
    source = config / ".claude.json"
    if not source.is_file():
        print("cost state: no file yet")
        return
    try:
        projects = json.loads(source.read_text(encoding="utf-8")).get("projects", {})
    except (OSError, ValueError, AttributeError):
        print("cost state: file unreadable, not copied")
        return
    target = run.runlog / "cost-state"
    target.mkdir(parents=True, exist_ok=True)
    number = len(list(target.glob(f"{arm}-*.json"))) + 1
    (target / f"{arm}-{number:03d}.json").write_text(json.dumps({"projects": projects}, indent=2) + "\n", encoding="utf-8",
                                                      newline="\n")
    print(f"cost state: copied as {arm}-{number:03d}.json")


# ----------------------------------------------------------------------------------------------- next, status

def describe(run: Run, state: dict[str, Any], arm: str) -> str | None:
    """Print the arm's current item and spend; returns the reason not to start or go on, or None."""
    item = current(state, arm)
    print(f"arm: {arm}")
    if item is None:
        print("state: all done")
        return None
    spent = arm_spent(run, arm)
    ceiling, proj = ceiling_of(state, arm), projection_of(state, arm)
    print(f"item: {item['step']}" + (" (session 0)" if item["step"] == SESSION_0 else "") + f", mode {item['mode']}")
    print(f"position: {state['sequence'].index(item) + 1} of {len(state['sequence'])}")
    print(f"spent: {spent:.2f} USD" + (f"; pilot: {money(state.get('pilot_spent'))}" if arm == "pilot" else ""))
    print(f"fix prompts used: {fix_prompts_used(run, arm)} of {MAX_FIX_PROMPTS}")
    print(f"ceiling: {money(ceiling)}; projection for the task: {money(proj)}")
    if arm != "pilot" and state.get("pilot_spent") is None:
        return "the pilot is not finished: it sets the ceilings"
    if ceiling is not None and float(spent) >= ceiling:
        return "spent has reached the ceiling"
    return None


def arms_to_show(arm: str | None) -> tuple[str, ...]:
    if arm is None:
        return ARMS
    if arm not in ARMS:
        raise BenchError("--arm must be one of " + ", ".join(ARMS))
    return (arm,)


def cmd_status(args: argparse.Namespace) -> int:
    run = Run(check_root(Path(args.root)))
    state = run.state()
    for arm in arms_to_show(args.arm):
        describe(run, state, arm)
    return 0


def cmd_next(args: argparse.Namespace) -> int:
    run = Run(check_root(Path(args.root)))
    state = run.state()
    stopped = False
    for arm in arms_to_show(args.arm):
        reason = describe(run, state, arm)
        if current(state, arm) is None:
            continue
        if reason:
            print(f"STOP ({arm}): {reason}")
            stopped = True
        else:
            print(f"START ({arm})")
    return 1 if stopped else 0


# ----------------------------------------------------------------------------------------------- copy, log

def cmd_copy(args: argparse.Namespace) -> int:
    run = Run(check_root(Path(args.root)))
    state = run.state()
    item = need_current(state, args.arm)
    texts = read_json(TEXTS_FILE, "texts.json")
    ids = [item["step"] if i.lower() == "step" else i for i in args.ids]
    unknown = [i for i in ids if i not in texts]
    if unknown:
        raise BenchError("unknown text id: " + ", ".join(unknown) + "; known: " + " ".join(sorted(texts)))
    key = (run.root / "private" / "fake-key.txt").read_text(encoding="utf-8").strip()
    body = " ".join(texts[i]["text"] for i in ids).replace("{FAKE_KEY}", key)
    set_clipboard(body)
    kind = texts[ids[0]]["type"]
    action = {"step": "paste_step", "fix": "paste_fix", "resume": "paste_resume"}.get(kind, "paste_answer")
    run.log(item["arm"], item["step"], action, text_id=" ".join(ids))
    print(f"on the clipboard: {' '.join(ids)} ({len(body)} characters)")
    return 0


def cmd_log(args: argparse.Namespace) -> int:
    run = Run(check_root(Path(args.root)))
    state = run.state()
    action = LOG_ALIASES.get(args.action, args.action)
    note = " ".join(args.note)
    if action == "usage":
        run.runlog.mkdir(exist_ok=True)
        with (run.runlog / "usage.csv").open("a", encoding="utf-8", newline="") as handle:
            handle.write(f"{now()},{note}\n")
        print("usage number noted")
        return 0
    if action not in LOG_ACTIONS:
        raise BenchError("unknown log action; use: click, limit, restart, deviation, typed_command, usage")
    item = need_current(state, args.arm)
    run.log(item["arm"], item["step"], action, count=1 if action == "permission_click" else "", note=note)
    print(f"logged {action}")
    return 0


# ----------------------------------------------------------------------------------------------- score

def cmd_score(args: argparse.Namespace) -> int:
    run = Run(check_root(Path(args.root)))
    setup, state = run.setup(), run.state()
    item = need_current(state, args.arm)
    arm, step = item["arm"], item["step"]
    if step == SESSION_0:
        raise BenchError("session 0 has no score")
    harness = Path(args.harness) if args.harness else run.root / "harness"
    scores = run.runlog / "scores"
    scores.mkdir(parents=True, exist_ok=True)
    prompt_file = run.runlog / f"fix-prompt-{arm}.txt"
    prompt_file.unlink(missing_ok=True)
    rounds = 1 + sum(1 for r in run.effort_rows() if r["arm"] == arm and r["action"] == "score")
    out = scores / f"{arm}-{step}-{rounds}.json"
    # no baselines: the one score is the final state against every non-retired test (round 1 is the first-try score)
    argv = [sys.executable, str(SCORE_SCRIPT), "--root", str(run.arm_dir(setup, arm)), "--step", FINAL_STEP, "--harness",
            str(harness), "--fake-key-file", str(run.root / "private" / "fake-key.txt"), "--out", str(out),
            "--prompt-out", str(prompt_file)]
    done = subprocess.run(argv, capture_output=True, text=True, timeout=3600)
    if done.returncode not in (0, 1):
        raise BenchError("scorer: " + (done.stderr.strip().splitlines() or ["failed"])[-1])
    result = read_json(out, "score output")
    totals = result["totals"]["all"]
    failing = totals["total"] - totals["pass"]
    run.log(arm, step, "score", count=failing, note=f"{totals['pass']} of {totals['total']}")
    print(f"score (arm {arm}, round {rounds}): {totals['pass']} passed, {totals['fail']} failed, "
          f"{totals['load error']} load error, of {totals['total']}; arch violations {result['arch']['violations']}")

    reason = run_meter(run, setup, arm)
    spend = arm_spent(run, arm) if reason is None and meter_totals(run, arm) else None
    proj, ceiling = projection_of(state, arm), ceiling_of(state, arm)
    capped = False
    if spend is None:
        print(f"arm spend: unknown ({reason or 'no usage in the meter output yet'})")
    else:
        print(f"arm spend: {float(spend):.2f} USD")
        if ceiling is not None and float(spend) > ceiling:
            capped = True
            print(f"past the ceiling of {ceiling:.2f} USD: stopped by cap, paste no more fix prompts")
        elif proj and float(spend) > proj:
            print(f"past the projection of {proj:.2f} USD: recorded")

    if failing and prompt_file.is_file():
        used = fix_prompts_used(run, arm)
        if capped:
            pass
        elif used >= MAX_FIX_PROMPTS:
            print(f"{used} fix prompts used: no more for this arm")
        else:
            set_clipboard(prompt_file.read_text(encoding="utf-8"))
            run.log(arm, step, "paste_fix", text_id="FIX", note=f"fix prompt {used + 1}")
            print(f"fix prompt {used + 1} of {MAX_FIX_PROMPTS} is on the clipboard")
    return 0 if not failing else 1


# ----------------------------------------------------------------------------------------------- end-step

def number_from(answer: str, whole: bool) -> float:
    try:
        value = float(answer.strip().replace(",", "."))
    except ValueError:
        raise BenchError("a number is needed")
    if value < 0 or (whole and value != int(value)):
        raise BenchError("a non-negative " + ("whole " if whole else "") + "number is needed")
    return value


def remote_state(folder: Path) -> str:
    head = git("rev-parse", "HEAD", cwd=folder, check=False).stdout.decode().strip()
    refs = git("ls-remote", "origin", cwd=folder, check=False)
    if refs.returncode != 0:
        return "remote unreachable"
    held = [line.split()[0] for line in refs.stdout.decode().splitlines() if line.strip()]
    if not held:
        return "remote holds no commits"
    return "remote holds the local HEAD" if head in held else "remote does not hold the local HEAD"


def cmd_end_step(args: argparse.Namespace) -> int:
    run = Run(check_root(Path(args.root)))
    setup, state = run.setup(), run.state()
    item = need_current(state, args.arm)
    arm, step = item["arm"], item["step"]
    minutes = number_from(ask(f"Minutes you spent on {arm} {step}:"), False)
    clicks = int(number_from(ask("Permission clicks you did not log:"), True))
    if clicks:
        run.log(arm, step, "permission_click", count=clicks, note="reported at end-step")
    if step == SESSION_0:
        run.log(arm, step, "exit", minutes=minutes, note="end of session 0")
    else:
        run.log(arm, step, "end_step", minutes=minutes)

    folder = run.arm_dir(setup, arm)
    snapshots = run.runlog / "snapshots"
    snapshots.mkdir(parents=True, exist_ok=True)
    bundle = git("bundle", "create", str(snapshots / f"{arm}-{step}.bundle"), "--all", cwd=folder, check=False)
    print("snapshot: " + ("written" if bundle.returncode == 0 else "failed"))
    capture_cost_state(run, arm, run.config_dir(setup, arm))
    reason = run_meter(run, setup, arm)
    print("meter: " + ("written" if reason is None else f"not run ({reason})"))
    print(remote_state(folder))

    # read the state again: the other arm may have closed its own item while the questions above were open
    state = run.state()
    item = need_current(state, arm)
    item["status"] = "done"
    state["done"].append({"arm": arm, "step": step, "minutes": minutes, "ended": now()})
    if arm == "pilot":
        finish_pilot(run, state)
    run.save_state(state)
    following = current(state, arm)
    print(f"next for {arm}: " + (f"{following['step']}, {following['mode']}" if following else "none, all done"))
    return 0


def finish_pilot(run: Run, state: dict[str, Any]) -> None:
    """The pilot ran the whole task on the plain form: its spend is the plain projection for one task."""
    spent = float(arm_spent(run, "pilot"))
    state["pilot_spent"] = round(spent, 4)
    if state.get("ceiling") is None and spent > 0:
        state["projection"] = {"plain": round(spent, 4), "kit": round(KIT_FACTOR * spent, 4)}
        room = USD_CEILING - spent
        state["ceiling"] = {arm: round(min(CEILING_FACTOR * value, room), 4) for arm, value in state["projection"].items()}
        print(f"pilot spent {spent:.2f} USD: ceilings and projections set in run-state.json")


# ----------------------------------------------------------------------------------------------- command line

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="build_run.py", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("--root", required=True, help="the bench folder (outside this repository)")
    arm_option = argparse.ArgumentParser(add_help=False)
    arm_option.add_argument("--arm", choices=ARMS, default=None, help="the arm this command is for")
    sub.add_parser("setup", parents=[shared], help="make the folders, remotes, kit extract and fake key")
    launch = sub.add_parser("launch", parents=[shared, arm_option], help="start claude for the arm's current item")
    mode = launch.add_mutually_exclusive_group()
    mode.add_argument("--fresh", "-Fresh", action="store_true")
    mode.add_argument("--continue", "-Continue", dest="cont", action="store_true")
    sub.add_parser("next", parents=[shared, arm_option], help="print START or STOP for one arm, or for every arm")
    sub.add_parser("status", parents=[shared, arm_option], help="print the current item and the spend of each arm")
    copy = sub.add_parser("copy", parents=[shared, arm_option], help="put frozen texts on the clipboard")
    copy.add_argument("ids", nargs="+")
    log = sub.add_parser("log", parents=[shared, arm_option], help="add a line to the effort log")
    log.add_argument("action")
    log.add_argument("note", nargs="*")
    score = sub.add_parser("score", parents=[shared, arm_option], help="score the arm folder, fix prompt to the clipboard")
    score.add_argument("--harness", default=None, help="default: <ROOT>\\harness")
    sub.add_parser("end-step", parents=[shared, arm_option], help="close the arm's current item")
    return parser


COMMANDS = {"setup": cmd_setup, "launch": cmd_launch, "next": cmd_next, "status": cmd_status, "copy": cmd_copy,
            "log": cmd_log, "score": cmd_score, "end-step": cmd_end_step}


def main(argv: Sequence[str] | None = None) -> int:
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as exc:
        return 2 if exc.code else 0
    try:
        return COMMANDS[args.command](args)
    except BenchError as error:
        print(f"build_run: {error}", file=sys.stderr)
        return 2
    except (OSError, subprocess.TimeoutExpired) as error:
        print(f"build_run: {type(error).__name__}: the command could not finish", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
