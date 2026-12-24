# Rules for working in this repository

The weekly update is the most important part of this project. It runs with no one watching: a macOS launchd job starts `scripts/update_site.py --publish` in the checkout of `develop` (`.claude/worktrees/versioning`) and publishes what it finds. These rules keep it safe. Several are also enforced by code; never weaken that code to get a change through.

## Published data

- **Never edit published inputs by hand.** That covers `imports/` (the seven CSV tables, `provenance.json`, `ranking-history/`, `standings/`) and `data/import-plan.json`. They change only through the refresh (`scripts/refresh.py`, run by `scripts/update_site.py`) or the documented importers.
- **Nothing published is removed or altered.** `scripts/check_no_loss.py` enforces this against the last release in CI, before every deploy and inside each refresh. Never change its rules to make a change pass.
- **A published result may follow the source only with the user's say-so.** Compare the records with the source first. Then add their ids, with the date and what was checked, to `data/accepted-source-changes.json`. The next run applies them.
- **A ranking list or a club that the source shows wrongly** is handled with `data/ranking-source-exceptions.json` or `import_rankings.py --replace`, never by editing rows. Both need the user's say-so.
  - Only a category's newest list can change this way. Once a newer list has replaced it, the no-loss check freezes it; how to correct an older list is the user's decision.

## Guards

- Never use `git push --no-verify`.
- Never set `PUBLISH=1` or push `--force` to `main`, except through `scripts/release.py` (a release the user asked for) or `scripts/rollback.py` (a rollback the user asked for).
- Never pass `--allow-large-change` without the user's say-so. It overrides the circuit breakers that stop a cycle looking like a fault at the source.
- Never delete `capture/refresh/earlier-seasons`, or a folder under `capture/refresh/` whose cycle is marked staged: the published provenance cites its cache. `capture/` is Git-ignored and exists only on this Mac.
  - Its source pages are copied to a backup folder by `scripts/backup_capture.py` after each weekly run (`--status` says where). Never delete or edit the archives there, and never run `git clean -x` in a checkout: it deletes `capture/`.
- Avoid editing the files in `batch_import.adapter_hash()`: `batch_import.py`, `historical.py`, `compact_brackets.py`, `group_identities.py`, `ttscore.py` and `import_csv.py`. Any change re-normalizes every checked competition.

## Releases and develop

- Work goes to `develop`, never to `main`. The public site changes only with a tagged release: `scripts/release.py` on `develop`, then the push it prints. Release only on the user's say-so.
- The one exception is the weekly job's own data refreshes, which publish themselves.
- The weekly job publishes only when `develop` holds nothing but its own refresh commits. **Release feature work before Monday**, or that week's results are only staged.
- Do not remove, move or switch the branch of `.claude/worktrees/versioning`; the job runs there. The main checkout is shared by several sessions, so do not switch its branch either.

## When the update needs a person

- **Exit status 2**, a "Please look" dialog or notification, or a GitHub issue "The weekly update needs a look", means a person decides. Report it to the user and follow the `update-incident` skill (`.claude/skills/update-incident/SKILL.md`). Do not work around the check that stopped it.
- **Exit status 3 with `retry`** needs nothing: the next daily start tries again.
- Useful commands:
  - `python3 scripts/schedule_update.py status` shows the jobs and the last runs.
  - `python3 scripts/schedule_update.py pause` and `resume` hold the scheduled update back and let it go again.
  - `python3 scripts/rollback.py` shows the public release; `--to VERSION` puts an earlier one back.

## Changing the update code

This means `scripts/update_site.py`, `refresh.py`, `batch_import.py`, `import_rankings.py`, `import_standings.py`, `release_batch.py`, `check_no_loss.py`, `schedule_update.py`, `rollback.py` or `release.py`.

- Run `scripts/check_all.sh` before staging. It runs every Python test, including the end-to-end recovery scenarios in `tests/test_update_recovery.py`, then the no-loss check, the build and the frontend checks.
- Add a test for every new way a run can fail, and a recovery scenario when the failure spans two runs.
- After landing a change, reinstall the jobs if their definition changed: `python3 scripts/schedule_update.py install`, then `run` once while the user is at the Mac.

## Tests and experiments

- Tests and scratch runs must never reach the network, the real `capture/` or the real heartbeat folder. Set `GREEK_TT_CAPTURE` and `GREEK_TT_STATE` to scratch folders, and refuse network connections.
- Never run `update_site.py`, `refresh.py run`, `release.py` or `rollback.py` against the real repository just to try something. They fetch from the source, commit, push and publish.
