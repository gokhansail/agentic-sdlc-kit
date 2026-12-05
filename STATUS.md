# Status

What is this file? The current state of agentic-sdlc-kit on one page. A new session reads this first and resumes from here.

Last updated: 2026-12-06
Now: Project closed 2026-12-05 (DEC-091); post-close fixes T-85 to T-87 done; GitHub page set 2026-12-06 (description, 8 topics, release v0.1.1); nothing open · repository public · code written, last full run 1449 passed, 15 skipped.

## Phase

Phase 0 Setup closed: G0 passed 2026-10-29 (maintainer check in a fresh session; see LOG).

Phase 1 Playbook closed: G1 passed 2026-11-02 (`auditor` CONDITIONAL ACCEPT, fixes in T-15, `auditor-mini` ACCEPT; `audits/`).

Phase 2 Evidence closed: G2 passed 2026-11-04 (`auditor-mini` ACCEPT; candidates N-1 to N-4 fixed in T-24a, N-5 moved to G5; `audits/`).

Phase 3 Plugin closed: G3 passed 2026-11-07 (`auditor` CONDITIONAL ACCEPT, fix round T-34a, `auditor-mini` ACCEPT; `audits/`).

Phase 4 MCP server closed: G4 passed 2026-11-13 (`auditor` CONDITIONAL ACCEPT, fix round T-45a to T-45c, `auditor-mini` ACCEPT; `audits/`).

Phase 5 Release closed: G5 passed 2026-11-21 (DEC-081). Planned 2026-11-14 (`cto/2026-11-14_phase5-plan.md`); started 2026-11-14 (T-49, T-54a to T-54c, T-55, T-56a, T-56b, T-56c, T-58, T-59b, T-59a, T-59c to T-59f done; T-52a, T-57 and T-50a done 2026-11-17; T-53 done 2026-11-18; pilot, pre-registration, full run of 42 and T-60 done 2026-11-18 and 2026-11-19; T-50 README done 2026-11-19; T-61 and T-51 done 2026-11-19; T-52 gate G5 done 2026-11-20, T-52b and T-52c done 2026-11-20); bench of kit against plain prompt, 2 arms, 42 runs over 7 tasks (DEC-065, amended by DEC-072). G5 closed 2026-11-21 (install test, seat check with a limit, publish word); v0.1.0 tagged 2026-11-21.

Phase 6 closed 2026-12-05 by DEC-091 (build bench stopped before the build run; T-69, T-72 dropped). Started 2026-11-21, no gate. Build bench (DEC-082, DEC-083): plan `cto/2026-11-21_build-bench-plan.md`, tasks T-63 to T-72; shrunk 2026-11-26 (DEC-087). End fixed by DEC-090 (T-66, T-70, T-71 dropped).

## Done

- T-86 README top section (`tech-writer`, Sonnet, review rounds 2) and T-87 `docs/retrospective.md` (`tech-writer`, Sonnet, review rounds 2, 6 points in the maintainer's first person); re-verify `auditor-mini` (`audits/2026-12-06_post-close-reverify.md`): F1, F3, F4, F5, F7 CLOSED, F6 PARTIAL, CONDITIONAL ACCEPT; fix round checked by the TL; NOW NEXT 7,565 characters at 617e93f, 339 now; approved for push 2026-12-06.
- T-85 post-close fixes (`developer`, Haiku, review rounds 0; `tech-writer`, Sonnet, review round 1 of 2): hosted CI checkout `fetch-depth: 0` (tagless shallow clone 34 failed, clone with tags 36 passed); README status line, plugin command name, 3 limit lines and G5-F6 status in `docs/security.md` corrected; README build bench section (built, not run); full suite 1449 passed, 15 skipped; approved for push 2026-12-06.
- DEC-091 project closed 2026-12-05 at the customer's word: phase 6 closed, build bench stopped before the pilot rerun; T-69 and T-72 dropped; no results page; no kit-against-plain result (n = 0); parked at v0.1.1 plus unreleased build bench tools on `main`; no new tag.
- T-83 meter resume fix and effort log lock (`developer`, Sonnet, medium, review rounds 2): attachments are not span events; stored pilot rerun step 1 active 36.41 to 9.22 minutes, step 2 3.84 minutes, USD 2.610178 unchanged; `Run.log` takes an `O_EXCL` lock (10 s, BenchError on timeout), 8 threads x 25 rows give 200 rows; two-arm test 20 of 20 alone; full suite 1449 passed, 15 skipped; approved for push 2026-11-29.
- T-82 one large task (`developer`, Sonnet, high, review rounds 0): `bench/build/SPEC-full.md` 76 lines (`SPEC.md` plus steps 2 to 8 verbatim, 2 added sentences: a later section wins; the metronome tempo field follows the clamp rule); `texts.json` text `W` (18 ids); `tools/build_run.py` sequence pilot W, kit 0, plain W, kit W, `--arm` on every command, per-arm current item, fix prompts (3 per arm) and ceilings (min of 3 x projection and 65 USD minus pilot); launch drops `CLAUDE_CODE_LAUNCHED_BY_SESSION_IDS` and `CLAUDE_AGENT_SDK_VERSION`; no test retired, 3 eight-step tests replaced; TL checks: reference 140 of 140 (engine 76, browser 64), arch 0; folder with `SPEC-full.md` only 0 of 140, 0 load errors; full suite 1445 passed, 15 skipped; two arms side by side tested with a stub only; approved for push 2026-11-29.
- T-68 pilot, 8-step form, 2026-11-28: step 1 59 of 59, step 2 78 of 78 on the first try, 0 fix prompts, 2.61 USD (meter equal to the CLI state); harness browser build fixed during the run. DEC-089: one large task for both arms instead.
- T-81 meter types interrupt markers and host lines (`developer`, Sonnet, medium, review rounds 0): 3 new tests; full suite 1434 passed, 15 skipped; pushed 2026-11-28. Permission waits stay a stated limit.
- T-80 arm spend = larger of meter and CLI cost state (DEC-088; `developer`, Sonnet, medium, review rounds 0): 3 new tests; full suite 1431 passed, 15 skipped; pushed 2026-11-28. Pilot root set up the same day (CLI 2.1.332, kit extract hash equal to the dev test).
- T-79 meter reads the copied CLI cost state (`developer`, Sonnet, medium, review rounds 0): repeatable `--cost-state`, sessions merged by id, every copy passed by end-step; real kit copies: Opus CLI 1.0699 USD against meter 0.9839, Sonnet equal; full suite 1428 passed, 15 skipped; finding 7 closed; pushed 2026-11-28.
- Meter on the kit arm transcripts of T-67 part 2 (on copies): D12 sub-agent check passed; Opus main 8.0% under the CLI state.
- T-78 end-step copies the CLI cost state (`developer`, Sonnet, medium, review rounds 0): 1 line in `cmd_end_step`, 1 new test; full suite 1425 passed, 15 skipped; finding 5 closed; pushed 2026-11-28.
- T-67 dev test part 2 (maintainer's terminal, CLI 2.1.332, no download): D7, D8 kit half, D11, D13, D15, D16 passed (about 1.29 USD); D12 partial (CLI cost state 0.1165 USD, meter 0.1031 USD); finding 3 closed; finding 5 open, finding 6 recorded only; D9 and D10 not run; records pushed 2026-11-28.
- T-67 dev test part 1 (maintainer's terminal, CLI 2.1.332): setup, launch refusal, separate logins, model, push to bare remote, end-step, transcripts all passed; 4 findings, 3 fixed in T-77, finding 3 (PostToolUse tip text with no hook) open for part 2.

## Next

- None; the project is parked. A restart needs a new decision.

## Repository

- Public since 2026-11-21 (DEC-007: only the maintainer changes visibility).
- Every push goes through the pre-push guard. Do not use `--no-verify`.
- Tests: `python -m pip install -r requirements-dev.txt`, then `python -m pytest -q`.
- Language: English for every file (DEC-003, DEC-015).

## Open questions

- Parked at close 2026-12-05 (DEC-091), not decided.
- R-1 rule question and the 2 lines in `.sdlc/project.md` wait for the maintainer.
- T-53 findings (docs/dogfood-2.md) wait for triage.
- B7 blind review closed, not done (DEC-079).
- T-59 (B7, one large bench task, DEC-070 to DEC-072): checked and frozen at set v3 2026-11-16 (`auditor-mini` ACCEPT); 6 scored runs in `full-1-b7`; Low B7-4 to B7-7 open (README limit lines or G5).
- Bare-word candidate (Low, not triaged): `check-worktree` without dashes still falls to the guard's hook mode and writes 1 event line.
- v0.1.1: G5-F6 skill patterns, G5-F7 second remote, `skills/review/SKILL.md` read-only wording, G5 Low findings F-14 and F-15 partly open (re-verify).
