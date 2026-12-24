# Resumable competition imports

`data/import-plan.json` freezes the public inventory and a **2026-11-20 result cutoff**. It queues **502 additional competitions**, alternating seasons: the original 481 past-dated competitions, 19 active leagues, and two undated listings requiring inspection. Eleven competitions had already been processed. Five future competitions remain deferred. The original scope is retained in `data/import-plan-finished-2026-11-20.json`, and the new plan records its hash. No previously queued event has been dropped. The legacy seed listing absent from TTScore's current catalog is not silently added to this queue.

The public catalog covers nine seasons, 2018–19 through 2026–27. Past dates establish eligibility for inspection, not proof that results are complete or that an event actually took place.

Active and undated events use the explicit `available_results` scope. Only results with valid source dates on or before the cutoff can enter the archive. Future fixtures are excluded before retrieving their match sheets, future individual results are excluded, and missing or inconsistent scores remain review records. These event snapshots always stay partial and retain the cutoff and whether the event was ongoing or undated. Undated event metadata is never replaced with an invented date. A new plan can opt into this scope with `--include-available`; that option refuses to silently alter an existing plan.

## Run or resume

```sh
# Process up to 18 new competitions, with a validated export after each event.
python3 scripts/batch_import.py --limit 18

# Continue the entire remaining queue.
python3 scripts/batch_import.py

# Prioritize an existing eligible competition, then continue the same full queue.
python3 scripts/batch_import.py --priority 782

# Re-normalize from the local source cache, without network access.
python3 scripts/batch_import.py --offline
```

The default reviewed baseline is `imports/`; the evolving validated bundle is `capture/batch-imports/`. Current status is in `capture/batch-state.json`. A fresh worker handles each event, validates its normalized records, and writes an adapter-versioned checkpoint to `capture/batch-checkpoints/`. The parent merges identities and validates the whole archive before replacing the prior staged export. Failed events are not marked imported; already completed exports survive an interruption.

A checkpoint may be reused only with the same adapter fingerprint. A changed adapter is replayed from cached source responses before its results are reused. Offline runs always re-normalize event source data; they do not rely on normalized checkpoints. Request throttling carries across worker restarts, and the collector remains sequential with at least one second between request starts.

Worker checkpoints also bind the cutoff and available-results scope. Release replay repeats those options, and the audit rejects future results or new rows in a still-deferred competition.

New competitions use `compact_brackets_v2`: valid singles scores are read directly from the public knockout/consolation bracket, and explicit singles byes can avoid empty detail pages. Existing competitions retain their recorded retrieval mode (`details` or `compact_brackets_v1`) and original per-record source evidence. The mode is saved in event coverage and worker checkpoints and repeated during offline replay. Adapter refreshes do not consume the `--limit` allowance for new competitions.

`--priority` changes processing order without changing the frozen eligible scope or dropping other competitions. It can be repeated. Coverage records the actual merge order, and release replay uses that order to preserve athlete names, aliases and source identity evidence exactly. Stop the existing collector at an event boundary before restarting with priorities; run only one online collector against a cache at a time.

For a graceful stop after the active event:

```sh
touch capture/pause-import
# Wait for capture/batch-state.json to report batch_finished.
# Remove that stop file when ready to continue, then repeat the command.
```

Interrupting earlier loses only normalization work for the current event; completed raw responses and validated events remain cached. Do not publish raw capture folders: participant responses may include unnecessary personal fields. Only allowlisted competition identity fields enter normalized CSVs.

The inventory fingerprint excludes inferred event type, so discovering a league does not invalidate the plan. Changes to public event identities, dates or names require review and a new plan. New source retrieval snapshots should use a separate cache; do not splice mutable responses into an old replay snapshot.

## Supported results and explicit gaps

- Event navigation selects individual group, knockout/consolation, league, or team-tournament adapters.
- Team tournament groups and brackets use their linked fixture score tables and the same publicly exposed team sheets as leagues. Aggregate fixture scores must agree with declared rubber winners.
- Individual records require consistent point scores, final set totals, source participant identities and legal match termination. Duplicate game IDs cannot change score, winner, event, or doubles membership.
- Identical group abbreviations can be resolved from the already captured group matrix only when explicit participant IDs, reciprocal final scores, standings win/loss totals and the complete single-round-robin schedule establish one unique assignment of every game to a distinct pair. Every point score and date must validate, registrations must be distinct, and all pairs must occur exactly once. Partial groups, repeated pairings, walkovers, conflicting matrices and remaining ties retain the identity-review gap. `matrix_identity_resolutions` counts recovered records; no fuzzy name matching or extra source requests are used.
- Walkovers, noncountable rubbers, unresolved identities, unknown layouts, missing results, and inconsistent scores remain explicit source issues. The importer never supplies fictional scores to fill them.
- A fixture whose two club labels are identical is kept as an identity-review gap until distinct team identities can be established from public evidence. Its independently valid player results are still imported when registration IDs, point scores and the aggregate sheet agree, retaining their source link without a fabricated fixture relationship. The coverage issue counts those recovered results. No invented club suffixes are created.
- The schedule-wide JSON feed was inspected but contains scheduling information rather than score evidence. Valid singles bracket scores use the compact adapter described below; other results retain explicit game-score tables.

`coverage.batch` records attempted and pending counts, pending event IDs, and deferred reasons. Each competition retains phase/category traversal, result counts, and issue counts. “Checked” does not mean a complete historical record. A competition with zero usable results stays visible in the coverage report.

## Fewer public requests

TTScore places a winning player's previous-match point scores in the next bracket column. Positive numbers give the loser's points in games won by that player; negative numbers give that player's points in games they lost. Both identities, the current match's winner flag, the next-column participant, a valid date and a legal completed match must agree. Deuce points and negative zero are preserved. Every decoded result passes the same point-score, set-total and termination validator as an explicit score table.

The score adapter only skips a detail request for a unique single-game group with two resolved singles participants. Team matches, doubles, walkovers, missing dates, conflicting bindings, malformed scores and unknown layouts fall back to the existing detail importer. Compact results cite the original bracket response hash and public bracket URL; no synthetic source response is generated. `compact_bracket_matches` records how many detail requests were avoided, without changing any completeness claim.

Version 2 also skips a unique singles group explicitly marked `ko-bye`, with exactly one identified advancing player and no contradictory identity or winner flag on the bye side. It creates no match, win, loss or fictional score. Blank positions, double byes, team/doubles entries and ambiguous brackets retain detail retrieval. `explicit_bracket_byes` records these exclusions against the captured bracket evidence. In an offline comparison, all 1,900 conservatively identified bye groups had empty detail tables; no contradictory results were found.

The initial offline comparison covered 403 bracket pages: 7,214 decoded results exactly matched their cached detail records, including dates and every point score. Two invalid compact results correctly required fallback. This would avoid about 52% of the 13,860 captured source requests in that sample before the bye optimization; actual speed depends on competition format. Full-event comparisons for events 462, 551 and 898 preserved all normalized identities, scores and review issues. Event 898 needed 114 requests instead of 328 with version 1, and 87 with version 2. The one-request-per-second limit is unchanged.

Repeat the comparison against available private cache evidence:

```sh
python3 scripts/benchmark_brackets.py --input capture/batch-imports/provenance.json
```

The benchmark is offline and fails on differences. A public all-seasons export has not been found; an authorized federation/TTScore export could remove more requests and help establish coverage of unlisted events.

## Validate and stage a release

```sh
python3 scripts/import_csv.py --input capture/batch-imports --output /tmp/ttscore-batch-catalog.json
python3 scripts/validate_batch.py --cache capture/ttscore --replay --output capture/release-audit.json
python3 -m unittest discover -s tests -v
node tests/smoke.js
```

The release audit rejects lost or changed baseline records, incomplete queue traversal, misleading event totals, and changed source evidence. `--replay` normalizes source responses again in offline workers and requires byte-identical CSVs and full provenance. It merges once at the end, avoiding repeated large archive writes during release checks. Use `--allow-pending` only to inspect or publish an explicitly partial checkpoint. Preserve the original baseline when promoting a release, and pass it with `--baseline PATH` to repeat preservation and replay checks afterward.

Review preservation of the existing archive and source issues before copying staged CSVs and `provenance.json` into `imports/`. Rebuild with `scripts/import_csv.py` and `scripts/build.py`, then commit and push to `develop`; the public site changes only with a release. Neither GitHub Actions nor ordinary site builds contact TTScore.

For repeated updates while collection is running, use the release helper with the original baseline:

```sh
python3 scripts/release_batch.py --baseline capture/batch-baseline --allow-pending --promote
python3 scripts/import_csv.py
python3 scripts/build.py
python3 -m unittest discover -s tests -v
node tests/smoke.js
```

The helper freezes one complete checkpoint under `capture/releases/`, checking CSV hashes and rejecting a mixed export if collection advances during the copy. It verifies the original baseline, every referenced raw response, and a fresh offline replay before updating `imports/` and README coverage. Omitting `--promote` performs the audit without changing published inputs. Only the seven normalized CSVs and provenance are copied; unrelated files and raw responses cannot enter a release. Rebuild, test, commit and push to `develop` after promotion, then check the validation workflow. Keep the original baseline unchanged throughout the batch. This helper makes no network requests and does not schedule future work.

## Earlier seasons

The listing of customer 24 starts in 2018–19. TTScore holds the two seasons before it in the public listings of three earlier accounts of the federation: customer 1 (2016–17), customer 5 (the 2017–18 opens) and customer 11 (the 2017–18 qualifiers and championships). `scripts/import_earlier_seasons.py` adds them once:

```sh
python3 scripts/import_earlier_seasons.py collect    # reads the listings and the competitions; publishes nothing
python3 scripts/import_earlier_seasons.py promote    # audit, offline replay, then imports/, data/import-plan.json and README
```

- **Scope.** Exactly the competitions those listings show, 36 on 24 December 2026. Event numbers that open but are in no listing (demos, a second copy of the 2016–17 final) are not imported, nor are the events of other organisers.
- **Route.** The unchanged collector, audit, replay and promotion. The plan has `kind: earlier_seasons` and keeps the archive's cutoff, so the next refresh goes on from the same day.
- **Evidence.** The pages stay in `capture/refresh/earlier-seasons/cache`, where every later audit looks for published evidence and the weekly backup copies them. The folder holds no `cycle.json`, so the weekly job never takes it for an unfinished cycle. Never delete it.
- **Afterwards.** Their rows in `events.csv` carry `source_status: listed_by_earlier_account`. A refresh does not report them as delisted, and never checks them again. `coverage.earlier_accounts` in the provenance records the accounts and the count.

## Refresh cycles

The archive plan above checks every competition once. While a season is running, `scripts/refresh.py` adds a cycle on top of it:

```sh
python3 scripts/refresh.py                       # what a refresh would queue; makes no requests
python3 scripts/refresh.py run                   # one cycle through yesterday, staged on develop
python3 scripts/refresh.py run --as-of 2026-11-29 --no-stage
python3 scripts/refresh.py rehearse              # the whole cycle offline in a scratch folder
```

One cycle, in order:

1. **Listing.** The public catalog is read again. New competitions are added and changed listing fields (dates, names) are taken over; both are recorded in the plan as `catalog_changes`. A competition that is no longer listed is kept exactly as archived, recorded there as `delisted`, left out of the queue and reported: what becomes of it is a person's decision.
2. **Plan.** `data/import-plan.json` is replaced by a refresh plan (`kind: refresh`, `schema_version: 3`) that records the hash of the plan before it. It queues competitions that were open at their last check and ones never checked that have started. One that has finished since gets a complete check in place of its partial snapshot. Results can go up late, so a competition already checked as finished is checked again until 28 days after its last day, or for the rest of its season when it showed no result at all; after that it is never queued again. While such a check is due, the cycle's working copy of its coverage record carries the scope `recheck_due`. A complete check writes a new record without it. A competition that is set aside keeps it, and the next cycle asks again. An undated listing from an earlier season is left alone. Listings that have not started are deferred. The ids in `data/accepted-source-changes.json` become the plan's `accepted_source_changes`.
3. **Results.** The pages of every league that is checked again are read first (see [Fewer requests](#fewer-requests)). The queue is then collected by `batch_import.py --keep-going` into the cycle's own cache folder, `capture/refresh/<cutoff>/cache`. The first cache, `capture/ttscore`, and the caches of earlier cycles are never written to, so a page fetched again does not overwrite the response that earlier results cite. A competition that cannot be read, or whose published result the source changed or no longer shows, is set aside: it stays exactly as archived, pending in the batch record, and the others go on. Competitions the source merely did not answer for are asked again after a wait.
4. **Anything new?** The collected tables are compared with the archive the cycle started from, row by row, and the ranking importer works out, without writing, whether a list is new or changed. If no result, athlete, club or listing differs, no league table changed, no open competition finished and no ranking list is new or changed, the cycle ends here: the plan file is put back, the cycle folder is removed and one line is added to `capture/refresh/checks.log`. Nothing is committed. `--always` stages such a cycle anyway.
5. **Audit and replay.** The release helper runs as for any batch, with every cache folder listed, and with `--allow-pending` when a competition was set aside. It replays the cycle's competitions offline and requires byte-identical CSVs and provenance. The listing step is replayed from the cycle cache as well.
6. **Rankings and standings.** The ranking history in `imports/ranking-history/` is brought up to date with `import_rankings.py --follow-latest`. New dates are added. The source's newest list is a live view (under one date it keeps gaining newly registered athletes and following club changes), so the list the archive holds from the "latest" request is read again and replaced whole when it differs; when a newer date exists, its dated version is taken over as final. A list that fails validation is left out, or left as held, and listed with its reason. A club the archive does not know leaves that row without a club and is recorded under `unknown_clubs`. The standings of the leagues the cycle checked are read again from the pages it already fetched (`import_standings.py --update`), so tables and fixtures show the same day and no extra requests are made; a table that cannot be read keeps the rows it had. Neither step can stop the cycle: a failure is reported and the results are staged without it.
7. **Staging.** The site is rebuilt twice for the determinism check, both test suites run, and the changed inputs are committed and pushed to `develop` as `HEAD:develop`. The cycle then waits for the validation workflow. Nothing is published; that is a release (README, "Releases and versions").

Whatever needed a person (a competition set aside, a delisted one, a ranking list or league table not taken over) is returned by the cycle as sentences and reported once the rest is staged.

The default cutoff is yesterday in Athens. Results entered during a match day can still be incomplete at the source, and a half-entered team fixture can look like a finished one.

### What a refresh may change

Nothing published may be lost or altered. The audit allows three exceptions, each named by the frozen plan:

- **Listing fields** in `catalog_changes`.
- **Source evidence retrieved again during the cycle.** A request made again replaces its earlier record only when the request is identical and its retrieval time is not before the plan's `created_at`.
- **Results a reviewer let follow the source**, listed by record ID under `accepted_source_changes`.

Two further checks stand behind the audit, independent of the code that collects and promotes:

- **No loss.** `scripts/check_no_loss.py` compares the promoted inputs with the last release before anything is committed. CI repeats it on every push and before every deploy. Beyond the bundle it covers the ranking history (no list disappears, a list a newer one replaced never changes, a category's newest list loses at most a tenth of its athletes) and the league tables (none disappears).
- **Circuit breakers.** More than 3 competitions leaving the listing at once, or more than 5,000 new results in one cycle, stop the cycle before anything is written, as a likely fault at the source. `--allow-large-change` lets a person through when it is real. The ranking importer likewise refuses a list with more than a tenth fewer athletes than the list held for its category.

If the source has changed a published result, or no longer shows one, the collector sets that competition aside and names the records; everything else in the cycle goes on. Compare them with the source: a page the source served wrongly for a moment looks the same, and the next cycle then finds nothing to report. To accept the source's version, add the record ids to `data/accepted-source-changes.json` with the date and what was checked. Every later cycle carries them in its plan: the listed records are replaced or removed, and the audit lets exactly those through. Remove an entry only once a release shows the accepted version: the no-loss check compares with the last release and needs the entry until then.

### Fewer requests

A competition checked again asks for the sheet of every fixture. Before the collector runs, the refresh reads each open league's own pages (its categories, each category's table and each group's fixture list) and compares them with the responses the archive publishes for the same requests. Copied into the cycle's cache with their original retrieval record are:

- the sheets behind fixtures the archive already publishes;
- for a league in which no fixture list changed, the page that shows its sheets are public.

The sheet of a fixture that is listed as played and not published is always read again: it may have been half entered the last time. A refresh therefore costs the listing, the pages of the open leagues, those few sheets and the sheets of new fixtures. A correction the source makes later to a published sheet, without touching the fixture list, is not seen this way; `--recheck-sheets` fetches every sheet again, and `update_site.py --deep` runs the cycle that way.

### One command

`scripts/update_site.py` wraps a cycle for unattended use. It allows one run at a time (`capture/update.lock`) and ends with a one-line JSON summary, also appended with its time to `capture/update-runs.log`. One run, in order:

1. **Network.** It waits up to ten minutes for GitHub to answer: a job started as the Mac wakes can run before the network is up.
2. **Repairs.** What an earlier run left unfinished is put right before anything else.
   - A cycle that was cut short is dropped, together with whatever it had begun to write into the published inputs. It is not taken up again: a response it cached may be what stopped it, and its cutoff is no longer the current one. A checkout that holds other changes is left exactly as it is.
   - Files a release cut left written and uncommitted are put back.
   - A release the job cut and could not push is dropped, with its tag; it is cut again when the results are published.
   - Results commits the job made and could not push are pushed, on top of whatever reached `develop` meanwhile.
   - A commit in the checkout that the job did not make is never pushed or dropped: the run stops.
3. **Current scripts.** In the checkout of `develop` it fast-forwards to `origin/develop` and starts again if that changed the scripts.
4. **One cycle** for yesterday, from the start. When the source or the network does not answer, it is tried again twice, ten minutes apart, and then left to the next run.
5. **Publishing** (`--publish`, from the checkout of `develop`). Every results commit of the job that is on `develop` and not on `main` is published as one patch release: what this run staged, and what an earlier run staged and could not publish. The release is cut with `scripts/release.py` only after the validation workflow has passed for that commit; the run then pushes it, waits for the deploy workflow and checks that the public `version.json` reports the new version. While `develop` holds unreleased commits that are not the job's own, nothing is published: those wait for a deliberate release, and the results wait with them. When nothing is waiting and the public site reports an older version than `main`, the deploy is started again.
6. **Report.** What needs a person is reported last, after everything else is staged and published.

After the deploy is confirmed, the run compares the totals in the public `version.json` (competitions, athletes, clubs, singles, doubles, team fixtures, ranking rows) with those the site showed before the release. If one fell further than a release may let it (results by the records accepted in this release at most, athletes and ranking rows by 2%), the earlier release is put back with `scripts/rollback.py`'s own step, the weekly update is paused and the run stops for review. While `capture/pause-update` exists (`schedule_update.py pause` and `resume`), a scheduled run does nothing but log that it is paused.

The source pages exist only in the Git-ignored `capture/` on this Mac, and the published provenance cites them. With a backup folder set (`scripts/backup_capture.py --to FOLDER`, remembered in the heartbeat folder, outside the project), a run that did work copies them there afterwards: the first collection's pages once (`pages-first-collection-*.tar.gz`, again only if they change), and a weekly archive of every cycle's pages, plan and audit, the ranking-history pages and the run logs (`weekly-*.tar.gz`, the newest 8 kept). Each archive is read back in full before it takes its name. A backup that fails is a note in the notification and is made on the next daily start; it never fails the run. To restore, unpack the first-collection archive and then the newest weekly one into `capture/`.

Exit status 0 means the site is up to date, 2 that a person should look at something, 3 that the run could not run or failed; the summary's `retry` says when the next run will simply try again. `--notify` shows the outcome as a macOS notification and, when a person is needed, as a dialog that stays until it is dismissed. Every run also leaves a heartbeat outside the project (`~/Library/Application Support/greek-tt-stats/`).

`scripts/schedule_update.py` installs two launchd agents. The update job starts every day at the chosen time and runs `update_site.py --publish --notify --weekly N` under `caffeinate`; `--weekly` makes a start do nothing once a run has finished since that weekday began, so the update runs once a week and is tried again on the following days when it could not finish. The watchdog is a shell line with no part in the project; it shows a dialog when the heartbeat says that no update has finished for nine days. `status` lists both jobs and the last runs.

### Resuming and disk use

Run `refresh.py run` again with the same cutoff to resume a cycle by hand: the published inputs are first put back as committed, finished competitions are kept, and every later step is done again from the cycle's own folder. `touch capture/pause-import` stops the collector before its next competition. Source or network outages are retried (`--retries`, `--retry-wait`). `update_site.py` does not resume: it drops a cycle that was cut short and starts one at the current cutoff.

A staged cycle keeps its evidence in `capture/refresh/<cutoff>/`: the cache, the plan, the audit report and the log. The baseline, the staged archive and the checkpoints are deleted, since Git history and an offline replay can produce them again.

`rehearse` runs a whole cycle offline in `capture/refresh-rehearsal/`, with the newest cached responses standing in for the source, and compares the result with `imports/`: all seven tables must come out byte for byte the same. It changes nothing in the repository. Run it after touching the refresh or the collector.

## Unattended collection

`scripts/continue_archive.py` runs a large archive queue unattended; for the weekly refresh use the cycle above. It collects a batch of competitions, stops at an event boundary, and stages that batch with the release helper above. Staging includes the rebuild, both test suites, a determinism check, the commit, the push to `develop` and a wait for the validation workflow. It then starts the next batch. It starts only from a checkout that is exactly at `origin/develop`, and it never publishes.

```sh
python3 scripts/continue_archive.py --batch 50 --detach   # background, under caffeinate
tail -f capture/supervisor.log capture/batch-progress.log
touch capture/pause-import       # stop after the current competition
```

How it handles problems:

- **Outages:** TTScore outages and network failures (HTTP 429/5xx, timeouts, dropped connections) are retried after `--retry-wait` minutes. It stops after `--max-retries` consecutive failures that make no progress. Validated events from an interrupted batch are staged at the next clean batch boundary.
- **Everything else stops for review:** validation errors, corrupt cache entries, robots.txt or redirect refusals and a failed validation workflow. Status is in `capture/supervisor-state.json`.
- **No double runs:** it adopts a collector that is already running instead of starting a second one, and it refuses to run beside another supervisor.

Restarting after `pause-import` stages any validated competitions that are not yet staged, then continues. The supervisor is not part of the adapter fingerprint, so editing it never re-normalizes checked events. Edits to the six adapter files do. Make those only at a release boundary.

The website paginates long player histories and coverage tables. Hosted detail views load content-addressed static JSON for the selected event, player, or club; H2H uses the complete selected player's history. Missing downloads show a retry message, never an empty-history claim. Detailed request provenance is downloadable as `provenance.json`; `coverage.json` exposes coverage and exclusions. The complete portable page remains available as `index.html` in local builds and `offline.html` on the hosted site. It retains coverage, source links, and all statistical records without duplicating the full request log.

Hosted pages check a small static release marker every five minutes and offer “Load update” when a newer archive is published. They preserve the current page until the visitor chooses to load it. The portable HTML remains self-contained.
