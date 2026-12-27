# agentic-sdlc-kit

A Claude Code plugin for running software work with several AI agents. It gives fixed roles, a written task contract for each task, a scope guard on file writes, a review of every diff, a pre-push guard, and an independent audit role. A read-only MCP server gives access to the project's records.

Status: version 0.2.0, experimental, not maintained.

## Who did what

I set the rules, the roles and the approval steps. I decided what to build and what to measure, ran trials on my own projects, and approved each task. AI agents wrote the code, the tests and the text, including the bench tasks and their hidden tests.

This repository starts from one commit. The earlier development history is not public.

## Result against a plain prompt

On 6 tasks in one synthetic project, a plain prompt and the kit both passed 18 of 18 runs, scored by hidden tests. The kit cost 3.30 times the tokens, 2.42 times the time and 2.51 times the USD. The tasks were too easy to separate the two, so the result is "no difference in task results, at a higher cost". The rule for reading the result was fixed before the first scored run. The bench measured an earlier version of the kit; 0.2.0 was not measured. Tables and limits: `docs/bench-results.md`.

The MCP server was measured apart, on an earlier version: 30 questions about a small synthetic repository, 3 repeats, with and without the server. It did not raise accuracy. Sonnet answered 90 of 90 correctly in both conditions, at 0.785 USD with the server and 1.138 USD without. Haiku answered 83 of 90 with the server and 87 of 90 without. The records of this measurement are not in this repository.

## How a task runs

```mermaid
flowchart TD
    A[Go-ahead] --> B[Lead writes the contract]
    B --> C[Developer agent implements]
    C --> D[Scope guard checks each Edit and Write call against the contract]
    D --> E[Lead reviews the diff]
    E --> F[Approval]
    F --> G[Commit and push through the pre-push guard]
    G -.-> H[At a phase gate: auditor gives a verdict]
    H -.-> I[Second auditor re-verifies the fixes]
```

## What it ships

- `agents/`: 7 role files (`cto`, `developer`, `tech-writer`, `scout`, `scribe`, `auditor`, `auditor-mini`). Each has a model and an effort level.
- `skills/`: 5 commands: `init`, `contract`, `review`, `status`, `install-hooks`.
- `hooks/`: the scope guard on file writes, a session start hook and the pre-push guard, which rejects secrets and private patterns in the commits that no remote has yet.
- `server/`: a read-only MCP server with 10 tools for records, scope and guard events. Optional.
- `templates/`: the task contract, decision record, audit report and other templates.
- `tools/`: the guard scripts and record readers that the hooks, skills and server call.
- `bench/`: the sandbox project, the 7 tasks with hidden tests, and the result totals.

## Install and first steps

Requirements: Claude Code, git, Python 3.10 or newer as `python`, `python3` or `py -3` (the hook checks for it), and `sh` (on Windows, Git Bash). The hooks run through `sh`. All 7 roles use the model aliases `opus` or `sonnet`; no role runs on Haiku. The MCP server is optional and needs the `mcp` Python package: `python -m pip install "mcp>=2.3,<3"` (see below).

The tests run in CI on Windows (Python 3.10) and Linux (Python 3.10 and 3.14). The plugin itself was used on Windows only. Some Linux systems have no bare `python`, which the server needs, and some refuse `pip install` outside a virtual environment.

This repository is its own plugin marketplace. In a Claude Code session, add it and install the plugin:

```
/plugin marketplace add gokhansail/agentic-sdlc-kit
/plugin install sdlc-lead@agentic-sdlc-kit
```

The same from the shell. The default scope is `user`, which enables the plugin in every project; `--scope project` writes `.claude/settings.json` of the current project instead:

```
claude plugin marketplace add gokhansail/agentic-sdlc-kit
claude plugin install sdlc-lead@agentic-sdlc-kit [--scope user|project|local]
```

Users get an update only when the plugin version is raised.

From a clone, load the plugin for one session:

```
claude --plugin-dir <path to the clone>
```

A clone can also be added as a marketplace with `/plugin marketplace add ./path/to/clone` (a local path starts with `./` or `../`).

The server needs the `mcp` Python package. Install it with:

```
python -m pip install "mcp>=2.3,<3"
```

Without the package the server exits at start with that one install line. `/mcp` then shows `sdlc` as failed to connect, and the install line explains why. The guard, the skills and the roles work without it.

The server is started as bare `python`. Where that name is missing, or is another interpreter than the one that holds `mcp`, the server fails to start, or fails although the package is installed. The hooks try `python`, `python3` and `py -3`; the server does not.

Then, in the project you want to work on:

1. `/sdlc-lead:init` opts the project in. It writes `.sdlc/project.md`, which maps the kit's record names to the project's own. It runs only when you type it, and it asks before writing.
2. `/sdlc-lead:contract <task>` writes the active contract: the files in scope, the files out of scope and one test command, or `none`. The scope guard allows or denies each Edit and Write call against it. A write outside the contract is denied.
3. `/sdlc-lead:review` lists the files changed outside the contract and checks each acceptance line. It reads the working tree and runs the test command that the contract names.
4. `/sdlc-lead:status` reports the phase, the open task and the open questions from the project records.
5. `/sdlc-lead:install-hooks` installs the pre-push guard in the project's git repository. It runs only when you type it. `--refresh` replaces a stale copy and `--uninstall` restores the old hook folder.
6. `/sdlc-lead:contract close` shows the test command of the contract and asks you. After a yes, `tools/close_contract.py` runs that command and removes the contract only when it exits 0. A task with a failing test stays open. A task you drop is recorded as dropped. A contract that names `none` closes without a test run.

## Limits

- The scope guard checks the file-tool calls (Write, Edit, NotebookEdit) only. A write through the shell is outside its view; `/sdlc-lead:review` compares the working tree and is the step that catches it. In one trial on a real project the guard saw 1 of the 23 files the developer role wrote; the rest went through the shell. The record of that trial is not public.
- The guard checks against the contract that the lead session writes. It catches a mistake and is not a security boundary.
- The close script runs the command that the contract's `Tests` line names. No hook stops a session from deleting the contract file through the shell, or from rewriting that line before the close.
- Each role has its own tool list, and the lists of `cto`, `auditor` and `auditor-mini` are the same. Limits inside a tool, such as read-only use of the shell, are instructions.
- `cto`, `auditor` and `auditor-mini` list 6 record tools of the MCP server; the other 4 roles list none.
- A hook timeout lets the write through. Without Git Bash on Windows the hook does not run.
- A first push of existing history to a second remote is not scanned, because the commits another remote already has are skipped.
- 3 skills (`contract`, `review`, `install-hooks`) approve command patterns wider than the scripts they name.
- The bench used one synthetic project and one model, and ran on one Windows machine.
- The plugin was used on Windows only, with Claude Code versions 2.1.296 to 2.1.332. On Linux only the test suite was run, in CI.

## Tests and license

```
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

MIT license, see `LICENSE`.
