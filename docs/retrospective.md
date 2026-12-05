# Retrospective

What is this file? My retrospective as the maintainer, written after the project closed on 2026-12-05. It lists what I would do differently. Each point names a record that holds the facts.

## Scale the ceremony to the task from the start

For the first part of the project, every small task got the full contract, the records and the review. On 2026-11-11 three small record updates took three separate `scribe` calls, and 34 of 54 decisions had an empty outcome field. I changed the rule only after the external reviews. I would grade tasks by size on the first day and keep the full loop for medium and high tasks. [DEC-058]

## Hook the shell in the scope guard

The scope guard sees only the file tools. In the rehearsal before the first trial, the kit's own commands wrote through a Bash heredoc, and a developer agent changed those 2 commands to the file tools. In the second trial the guard saw 1 of 23 files the developer wrote. A scan of past runs found a shell-write candidate in 39 of 50 of the kit's own developer runs. That gap is not fixed. I would have hooked the shell from the start, or at least checked the working tree after every task. [T-30b]

## Pick bench tasks with a pilot, then freeze the set

The pilot of 4 runs showed both arms at 100% before the scored runs began. I kept the rule that had been fixed in writing beforehand, so the result is "no difference": 18 of 18 passes in each arm. The rule was right. The task set was too easy to separate the arms. I would run a pilot on candidate tasks, drop the ones that plain passes at 100%, and freeze the set after that. [DEC-078]

## Write the finish line of the second bench on day one

The build bench was planned on 2026-11-21. I set a finish line on 2026-11-29 and stopped on 2026-12-05, 14 days after the plan. In that time the decision record counts 7 fix tasks (T-77 to T-83). The changelog shows 6 of them fixing the measuring tools: the meter, the cost state and the launch settings. The bench has no kit-against-plain result. I would have written the end of the work, a list of tasks and a date, before the first task started. [DEC-091]

## Read the hosted CI after each push

Hosted CI failed on 13 pushes from 2026-11-26 to 2026-12-05, each time on the same 34 tests. The local suite was green every time. New tests ran `git archive v0.1.0`, and the hosted checkout had no tags. My push checklist named the local run only. I would read the hosted result after every push and try a test that needs git history on a shallow clone. [T-85]

## What I would keep

- I had the bench rule fixed in writing before the first scored run (2026-11-18). Because of it, I could publish a result that did not favour the kit. [DEC-078]
- Probes on one task before the bench found a defect in the guard's deny text. 2 of 3 probe runs stopped at 2 of 7 hidden tests. It was fixed before the scored runs. [DEC-068]
- The audit at gate 4 found a High security finding (S-1), reproduced in 2 repository layouts. It was fixed before release. [DEC-061]
- Before the repository went public, the 80 commits had 0 private-pattern hits. [DEC-080]
