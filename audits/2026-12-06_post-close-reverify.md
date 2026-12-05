# Re-verification after the post-close fix round (T-85 to T-87)

What is this file? The `auditor-mini` re-verification of 6 findings from the lead's review of the public repository (2026-12-06), for the push of T-86 and T-87.

- Model: Opus 5.5 (`auditor-mini`).
- Scope: commit 5f930b0 (T-85, pushed) and the working tree on top of it (T-86, T-87, uncommitted). Baseline for the README: 617e93f.
- Method: file reads, `git diff`, `git show`, the hosted CI run list, a byte comparison and a pattern scan. The test suite was not run: the change is text only and no test reads the root `README.md` or `docs/retrospective.md` (grep over `tests/`).

## Findings

| Finding | Claim | Evidence | Status |
|---|---|---|---|
| F1 Hosted CI red on 13 runs | CI checkout fetches tags | `.github/workflows/tests.yml:15-17` `fetch-depth: 0` (added in 5f930b0). Run list: 5f930b0 success (2026-12-05T21:44Z); 13 failures before it, 28e9a3c (2026-11-26) to 617e93f (2026-12-05); last success before them 9fe0f98 (2026-11-25). | CLOSED |
| F3 Stale README and security note | Closed state stated; command name current; 3 limits say "not fixed" | `README.md:5` closed 2026-12-05, not maintained. `grep "/sdlc:"` over `README.md`, `docs/security.md`, `PLAYBOOK.md`: 0 hits. `README.md:121,124,125` say "This is not fixed" / "were not narrowed"; `docs/security.md:59` "was not narrowed in version 0.1.1". Confirmed not made: `CHANGELOG.md` [0.1.1] has no line on shell writes, second-remote push or pattern narrowing; `skills/contract/SKILL.md:3`, `skills/review/SKILL.md:3`, `skills/install-hooks/SKILL.md:4` still hold `Bash(python *tools/<script>.py*)`; `tools/pre_push_guard.py:173` still `rev-list ... --not --remotes`. | CLOSED |
| F4 Build bench not explained | README section "Build bench (built, not run)" | `README.md:115-117`. 140 hidden tests, engine 76, browser 64, reference 140 of 140, spec-only folder 0 of 140: `LOG.md:38`. Pilot steps 1 and 2 at 59 of 59 and 78 of 78 on the first try, 2.61 USD, design changed to one large task: `DECISIONS.md` DEC-089 (line 752), `LOG.md:49` (2.610178 USD). Closed 2026-12-05 before the rerun pilot: DEC-090 outcome (line 765), DEC-091. One login per arm, up to 65 USD: DEC-091 question line. No kit-against-plain result: DEC-091 consequences. | CLOSED |
| F5 README first screen | Findings first, a real example, a diagram, fewer IDs, plain "Who did what" | Numbers in `README.md:9-11` match: 18 of 18, 3.30, 2.42, 2.51, 2 of 18 (`docs/bench-results.md:36-37,60-66`); pilot of 4 runs at 100% (DEC-078 pilot line); 1 of 23 (`docs/dogfood-2.md:67`); 32 of 40, 8 wrong runs with no server call, 40 of 40 (`docs/eval-results.md:52-59`). Example `README.md:34-39`: each of the 6 lines is byte-identical to `TASKS.md:351,354,355,356,357,359` (exact byte match per line). Mermaid `README.md:19-29`: `flowchart TD`, 9 nodes with `[text]`, `-->` and `-.->` edges, no reserved characters inside labels; valid by inspection, not rendered here. Limits: 15 lines at 617e93f and 15 now; the 3 F3 lines reworded, none removed. Decision IDs in prose: 10 at 617e93f, 5 now (`README.md:107,129,133`), none on the first screen outside the quoted contract. "Who did what" `README.md:43-47`: 2 paragraphs; DEC-054, DEC-067, DEC-070 and `docs/review-items.md` (12 "no record" rows) support each sentence. | CLOSED |
| F6 No retrospective | `docs/retrospective.md`, sourced, honest on authorship, linked | Exists, 30 lines, linked at `README.md:13`. Checked true: DEC-058 facts (line 7); 1 of 23 and 39 of 50 (line 11, `docs/dogfood-2.md:67`); pilot and 18 of 18 (line 15); 2026-11-21 plan, 2026-11-29 finish line, 2026-12-05 stop, 14 days, 7 fix tasks T-77 to T-83 (DEC-082, DEC-090, DEC-091), 6 of them on the measuring tools (`CHANGELOG.md` Unreleased: T-77, T-78, T-79, T-80, T-81, T-83); 13 runs and 34 tests (run list, `LESSONS.md:66`); DEC-068, DEC-061, DEC-080 lines 28-30. Two lines fail: (a) line 15 "I kept the rule I had written beforehand": the pre-registration was written in the decision record from CTO plan 3.6 (DEC-078 question line), not by the maintainer; line 27 of the same page says it correctly ("I had the bench rule fixed in writing"). This fails the authorship criterion. (b) line 11 "In the first trial, the kit's own commands wrote through a Bash heredoc": that was found in the rehearsal before the first trial, in a throwaway clone (`docs/dogfood-1.md:5,31`; `TASKS.md:223-224`). | PARTIAL |
| F7 NOW NEXT about 10,000 characters | Cut to a short paragraph | `TASKS.md:6`: 339 characters now; 7,565 at 617e93f (measured; the review's estimate was about 10,000); 342 at 5f930b0. | CLOSED |

## Cross checks

- Banned-word list and exclamation marks over the added lines of `README.md`, `TASKS.md`, `docs/security.md` since 617e93f and over `docs/retrospective.md`: 0 hits. Em dashes: 0.
- Private-pattern file (7 patterns) over `README.md`, `docs/retrospective.md`, `TASKS.md`: 0 hits.
- `git status --short`: `M README.md`, `M TASKS.md`, `?? docs/retrospective.md`. Nothing else changed since 5f930b0.

## Minor notes, not blocking

- `README.md:40` lists the left-out contract lines as "Result, Size, Limits, Tests, Design reference and Flag"; the "Customer test" line (`TASKS.md:363`) is also left out.
- `README.md:11` "When the prompt names the server tools, the result was 40 of 40": true for the `use-tools` variant, but the `files-are` variant, which does not name the tools, also gave 40 of 40 (`docs/eval-results.md:53,57`). `README.md:109` states both.
- `TASKS.md:6` still says "Open: T-86" while T-86 is `[x]` and T-87 `[ ]`; `STATUS.md:6` says "README top section next". Records to bring up to date at close.
- New finding candidate: `README.md:150` says the other documents use words, not IDs, while the README itself keeps 5 decision IDs (pre-existing).

## VERDICT

CONDITIONAL ACCEPT for pushing T-86 and T-87.

Open before the push: F6 (a), retrospective line 15 claims the maintainer wrote the bench rule; F6 (b), retrospective line 11 places the heredoc finding in the first trial instead of its rehearsal. Both are one-line text changes; no re-verification is needed beyond a diff check by the lead.
