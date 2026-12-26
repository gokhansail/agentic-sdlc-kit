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
3. Tasks record (name in `.sdlc/project.md`): read it, then Edit it to append the contract as a
   `### [ ] <ID> [size] <title>` entry with the same lines.
4. Write `.sdlc/active-contract.md` with Write: one heading `## <ID> <title>` and the lines. Nothing else
   (no template preface, no Sources line).
5. Run `python "${CLAUDE_PLUGIN_ROOT}/tools/scope_guard.py" --check-contract --root .`
   (if `python` is not found, try `python3`, then `py -3`). Run it alone, no `; echo` or `&&` after it.
   Show its output. If it exits 1, fix the
   active file and run it again.

## Close
Only when `$ARGUMENTS` is `close`. Do not edit the tasks record.
1. Read `.sdlc/active-contract.md`. Run the test command its Tests line names, now, and show the summary line.
2. A test fails, or the command cannot run: the task is not done. Say why and stop; the contract stays.
   The Tests line names no command: say "no tests named" and go on.
3. Ask: "Remove the active contract?" After a yes, delete the file with a shell command (no file tool deletes).
If the customer drops the task, skip steps 1 and 2 and report it as "dropped", never as "done".
