---
description: Write the task contract into the tasks record and .sdlc/active-contract.md, or close it with the word close.
allowed-tools: Read, Write, Edit, Bash(python *tools/scope_guard.py*), Bash(python3 *tools/scope_guard.py*), Bash(py -3 *tools/scope_guard.py*)
---
# contract

Arguments: `$ARGUMENTS` (the task, or the word `close`). Needs `.sdlc/project.md`; if it is missing, say
`/sdlc-lead:init` comes first and stop.
Every write below uses Write or Edit, never a shell command: the scope guard sees file tools only.

## Open (default)
1. If `.sdlc/active-contract.md` exists: stop. Name its task ID. Say `/sdlc-lead:contract close` first.
2. Read `${CLAUDE_PLUGIN_ROOT}/templates/task-contract.md`. Fill the lines under its `##` heading from the
   customer's text: task ID and title (the task ID is capital letters, one dash, digits and an optional
   lower-case letter, for example `T-12` or `T-12a`; with no tasks record, number from `T-1`), Size, Goal, Files in, Files out, Acceptance, Tests,
   Design reference, Flag, Customer test. Ask once for anything missing, mainly Files in.
   Every path in Files in and Files out is in backticks. At most 15 lines.
   Tests is one command in backticks, or the word `none`. The command runs without a shell: no pipes,
   redirects, chaining or variables, and forward slashes in paths.
3. Tasks record (name in `.sdlc/project.md`): read it, then Edit it to append the contract as a
   `### [ ] <ID> [size] <title>` entry with the same lines.
4. Write `.sdlc/active-contract.md` with Write: one heading `## <ID> <title>` and the lines. Nothing else
   (no template preface, no Sources line).
5. Run `python "${CLAUDE_PLUGIN_ROOT}/tools/scope_guard.py" --check-contract --root .`
   (if `python` is not found, try `python3`, then `py -3`). Run it alone, no `; echo` or `&&` after it.
   Show its output. If it exits 1, fix the
   active file and run it again.

## Close
Only when `$ARGUMENTS` is `close`. Do not edit the tasks record. Never delete the contract file by hand.
1. Run `python "${CLAUDE_PLUGIN_ROOT}/tools/close_contract.py" --root .` (or `python3`, `py -3`).
   It runs nothing. Show the task ID and the command it names, or "no tests named".
2. Ask one question: "Run this command and remove the contract if it passes?" With no tests named:
   "No tests are named. Remove the contract?"
3. After a yes, run the same script with `--run` added. The script stops the command after `--timeout`
   seconds (default 540). Give the shell tool a longer limit: its default is 2 minutes, so set 600000 ms.
4. Exit 1: the task is not done. Say why and stop; the contract stays.
If the customer drops the task: ask, and after a yes run the script with `--drop` instead. Report it
as "dropped", never as "done".
