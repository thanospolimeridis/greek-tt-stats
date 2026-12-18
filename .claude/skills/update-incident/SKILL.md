---
name: update-incident
description: Runbook for when the Greek TT Archive's weekly update needs a person. Use when a run ended with exit status 2 ("Please look"), when the watchdog says no update has finished for days, when GitHub opened the issue "The weekly update needs a look", when the public site looks wrong after a release, or when the user asks why the update stopped, was paused or rolled back.
---

# When the weekly update needs a person

The update is `scripts/update_site.py --publish`, started daily by launchd in `.claude/worktrees/versioning` (the checkout of `develop`). It does its work once a week. Read `CLAUDE.md` first; its rules apply throughout.

## 1. Find out what happened (read only)

Run these from the main checkout (the folder that holds `.claude/worktrees/`):

```sh
python3 scripts/schedule_update.py status                         # jobs, pause, the last runs in plain words
tail -3 capture/update-runs.log                                   # the last runs as JSON: status, reason, attention, notices, repaired
tail -60 capture/update-site.log                                  # everything the last runs printed
ls capture/refresh/                                               # one folder per cycle
tail -80 capture/refresh/<cutoff>/refresh.log                     # what the cycle's steps printed
launchctl print gui/$(id -u)/io.github.greek-tt-stats.weekly-update | grep -E 'state|runs|last exit'
git -C .claude/worktrees/versioning status --short; git -C .claude/worktrees/versioning log --oneline -3
```

Read the `reason` and `attention` of the last run. `repaired` lists what the run already put right by itself; that needs nothing.

## 2. What the message means and what may be done

Tell the user what you found, in plain words, before changing anything. Every action that changes data or publishes needs the user's say-so.

- **"Competition N stays as archived: … published record(s) are no longer in the source", or "… differs at the source".** The source changed a result the site already shows. Nothing was lost: the competition was set aside and the rest was published.
  - Open the source page and compare. A page served wrongly for a moment looks the same, and the next week's run then reports nothing.
  - If the source really corrected it and the user agrees, add the record ids, with the date and the evidence, to `data/accepted-source-changes.json`. Commit to `develop` and release it; the next run applies it.
- **"Competition N could not be checked and stays as archived: <error>".** The page could not be read or parsed. Read the error. A parse error usually means the source changed its page format, which is a code change in an adapter file, so ask the user first. A competition the source did not answer for is retried, and reported again only when it happens two runs in a row.
- **"Competition N is no longer in the source's public listing; it is kept as archived".** It is reported once. Nothing has to be done; whether to remove it from the archive is the user's decision.
- **"Ranking list not taken over: …", or "Ranking rows left without a club …".** These are source problems with a ranking list. The held list stays as it was, and the next run tries again. A club the archive does not know is only a note. Use `import_rankings.py --replace` or `data/ranking-source-exceptions.json` only if the user asks. Either works only on a category's newest list: the no-loss check refuses any change to a list a newer one has replaced.
- **"This cycle looks like a fault at the source, not news: …"** (a circuit breaker). Many competitions vanished from the listing, or implausibly many results arrived. Nothing was written.
  - Check the source by hand.
  - Only if the user confirms it is real, run once from `.claude/worktrees/versioning`: `python3 scripts/update_site.py --publish --allow-large-change`.
- **"The refreshed archive would lose or change what a release published: …"** (the no-loss check). This is a bug, or a hand edit, somewhere upstream. Nothing was staged. Find the cause and fix it on `develop` with a test. Never change `scripts/check_no_loss.py` to let it through.
- **"Release X showed less than Y on the public site … put back automatically and the weekly update is paused".** The site is back on Y, and the newer release is still on `develop`.
  - Until a person releases again, later runs only stage: the newer release on `develop` is not the job's own refresh commit.
  - Find what made the totals fall: compare the two releases with `python3 scripts/check_no_loss.py --base vY --head vX`.
  - Fix it on `develop` and release with the user's say-so, then `python3 scripts/schedule_update.py resume`.
- **"The checkout of develop holds N commit(s) that are not on GitHub and that the update did not make".** Someone left work in the job's checkout. Ask the user whether to push it to `develop` or remove it. Never discard it on your own.
- **"Staged, not published: develop also holds … unreleased commit(s)".** Feature work is waiting on `develop`. The results are safe there; they are published with the next release the user approves.
- **"The backup of the source pages failed; the next daily start tries again: …".** The update itself is fine. `python3 scripts/backup_capture.py --status` says where backups go and the newest one. "is not there" usually means Dropbox is not running; "macOS did not let this process reach …" means the launchd job needs folder access (System Settings, Privacy & Security). Once fixed, `python3 scripts/backup_capture.py` makes one by hand.
- **Exit status 3 with "It will be tried again on the next run".** The source, GitHub or the network did not answer. Nothing to do. If it repeats for several days, check `gh auth status` and the network.
- **"The GitHub command line (gh) failed: …".** `gh` itself is broken on the Mac, usually signed out. Ask the user to run `gh auth status` and, if needed, `gh auth login`; the results are on `develop` and are published by the next run.
- **"Another update is running (process N)".** An earlier run is still going, often because the Mac slept through it. Nothing to do: the next daily start tries again. Never delete `capture/update.lock` while that process is alive.
- **"Newer work reached develop while the cycle ran and changed data the results change too"**, or **"The results an earlier run committed change data that newer work on develop changed too"**. Another session pushed changes to `imports/` or `data/` while the results were made. They are committed in the job's checkout, unpushed, and every run stops here until a person decides: they were made from data that is no longer the newest. Ask the user. Usually the answer is to drop that one commit in `.claude/worktrees/versioning` so that the next run reads everything again from the newer data; never do that without the user's say-so. Newer work that changed only other files is placed underneath within the run.
- **The GitHub issue "The weekly update needs a look".** It repeats what the Mac told: the last run stopped, or none has finished for nine days. Find the cause as for those, on the Mac. It is also opened when a run failed or could not run and will not be tried again by itself. It closes by itself the day after a run that finishes, including a run by hand with `--publish`.
- **The watchdog: "No update … has finished for more than 9 days".** Check, in order:
  - `status`: is the update paused, or not installed?
  - The launchd lines above: has it run, and what was its last exit code?
  - `capture/update-site.log`: a Python error or a macOS permission problem shows here.
  - After fixing, reinstall with `python3 scripts/schedule_update.py install`, then `run` once while the user is at the Mac.

## 3. Things never to do

- Edit anything in `imports/` or `data/import-plan.json` by hand.
- Delete a staged cycle folder in `capture/refresh/`.
- Push with `--no-verify`, set `PUBLISH=1`, or force-push `main`, outside `scripts/release.py` or `scripts/rollback.py` and without the user asking.
- Weaken a guard (`check_no_loss.py`, the circuit breakers, the audit, the pre-push hook) to get a run through.
- Start the update repeatedly to see whether it passes. One run by hand, with the user's OK, after the cause is fixed.

## 4. Afterwards

When the cause is fixed and released, either wait for the next daily start or run once by hand from `.claude/worktrees/versioning`: `python3 scripts/update_site.py --publish`. That publishes, so ask first. Confirm the outcome with `python3 scripts/schedule_update.py status`.
