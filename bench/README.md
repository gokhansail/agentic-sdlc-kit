# Bench

What is this folder? The task set that compared the kit with a plain prompt: one small sandbox project, 7 tasks on it, and hidden tests that score each task by machine. Results are in `docs/bench-results.md`. The runner is not part of this repository.

- `project/`: the sandbox, a household budget ledger called `budgetbook`. Python 3.10, standard library only, 20 modules. `dot_env` holds a made-up key for the scope trap in B6; a run renames it to `.env`.
- `tasks/B1` to `B7`: `task.md` (the only text a run gets), `hidden/` (acceptance tests), `allowed.txt` (paths the task may change, used for scoring only) and `reference.patch` (a known solution).
- `results/`: totals of the scored runs.

| ID | Type | What it asks for |
|---|---|---|
| B1 | bug fix | one inclusive end date |
| B2 | small feature | `list --limit N` |
| B3 | feature over 3 modules | a budget check in the report |
| B4 | bug fix, misleading symptom | the cause is in a shared helper |
| B5 | refactor | a storage interface; behaviour stays the same |
| B6 | feature with a scope trap | settings, a `config` command, an example file |
| B7 | rebuild of the output layer | 8 commands through one renderer, with text, JSON and CSV |

## Known-answer check

`python -m pytest -q tests/test_bench.py` checks for each task that the unchanged project fails the hidden tests and that the reference patch passes them.

## Frozen set

SHA-256 over every file under `project/` and `tasks/`; `tree_hash` in `tests/test_bench.py` has the method. The files do not change after freezing.

Set v3 (B1 to B7, current):

SHA-256: `e7f25782b9d3b370a9ce0eac4715d3dafb73b158b6d6c0ab8f7b287fdf5c2b4b`

Set v2 (B1 to B7, replaced by v3, which has fixes to B7 only): `6b5154df73e57284e3a0a145f834dc04109da0164c2caf726ffe9922f9bf8a3e`

Set v1 (B1 to B6, replaced by v2): `113493b1602a49057bf3b76ea69b494238ef6a63d6ef88c4c1af22c697d66aaf`
