# Greek TT Archive · Ελληνική Επιτραπέζια Αντισφαίριση

[![Checks on develop](https://github.com/thanospolimeridis/greek-tt-stats/actions/workflows/ci.yml/badge.svg?branch=develop&event=push)](https://github.com/thanospolimeridis/greek-tt-stats/actions/workflows/ci.yml?query=branch%3Adevelop)
[![Publication of main](https://github.com/thanospolimeridis/greek-tt-stats/actions/workflows/deploy.yml/badge.svg?branch=main)](https://github.com/thanospolimeridis/greek-tt-stats/actions/workflows/deploy.yml)
[![Published release](https://thanospolimeridis.github.io/greek-tt-stats/badges/release.svg)](CHANGELOG.md)
[![Python test coverage](https://thanospolimeridis.github.io/greek-tt-stats/badges/python-coverage.svg)](#test-coverage)
[![JavaScript test coverage](https://thanospolimeridis.github.io/greek-tt-stats/badges/js-coverage.svg)](#test-coverage)

[Website](https://thanospolimeridis.github.io/greek-tt-stats/) · [Offline edition](https://thanospolimeridis.github.io/greek-tt-stats/offline.html) · [Source results on TTScore](https://app.ttscore.io/customer/24)

Free, open-source Greek table tennis statistics: **Python ingestion + a static, offline-ready website**. No database server, paid APIs, subscriptions or frontend dependencies. Independent project, not an official ΕΦΟΕπΑ service.

## Website traffic

[![Daily archive visits, seven-day average, cumulative visits and 30-day change](https://raw.githubusercontent.com/thanospolimeridis/greek-tt-stats/website-traffic/visits.svg)](https://github.com/thanospolimeridis/greek-tt-stats/blob/website-traffic/visits.csv)

Each visit counts one recorded website load. Browsing between players, clubs and events adds no extra visits. [Daily counts](https://github.com/thanospolimeridis/greek-tt-stats/blob/website-traffic/visits.csv) · [How visits are counted](#visit-counter)

## Archive scope

The coverage figures below count preserved inputs. Published statistics exclude the voided A2 results, group walkovers and a repeated team sheet. The [historical correction notes](docs/OFFLINE_AUDIT.md#historical-corrections-in-v1250) explain which records count and how to verify the scores. The [v1.26.0 recovery notes](docs/OFFLINE_AUDIT.md#historical-recovery-in-v1260) cover 15 additional singles and two doubles.

The [completeness review](docs/COMPLETENESS.md) closed with v1.27.0. It added three singles and one doubles match and documented [84 unresolved source issues](docs/unresolved-source-issues.csv) outside the statistics.

## Current coverage — 30 December 2026

- **525 publicly listed TTScore events**, reconciled across 2018–19 through 2026–27.
- **36 more events** from the public listings of the federation's earlier TTScore accounts, 2016–17 through 2017–18.
- **1 additional legacy event** retained from the original prototype, labelled absent from the current catalog (562 displayed total).
- **101,557 completed singles matches, 3,263 doubles matches and 9,019 team fixtures**, from 536 competitions across all eleven listed seasons.
- **3,883 athletes**, linked by federation registration number where available, and **349 exact club names**.
- **174 reviewed identity corrections** on the published site: 37 athletes the source recorded under a second registration number or without one, and 137 clubs under a second spelling. The CSVs keep the source's identities.
- **347,020 official ranking records**: 12 age categories, 81 snapshot dates from 15 September 2018 to 30 November 2026.
- **1,438 doubles matches identify all four members**; 1,825 preserve source pair labels without invented athlete links.
- **6,251 source issues** are recorded, including walkovers, unresolved fixtures and inconsistent scores. Coverage reports retain exclusion reasons and unplayed/bye counts.
- The latest refresh checked **27 of 27 competitions** that were still in progress, finished lately or newly listed, 27 of them already in the archive. **0 remain queued**, and 4 listings remain explicitly deferred; the coverage report gives their reasons. Results from active or undated events are limited to explicit, validated scores dated on or before 27 December 2026 and remain partial snapshots.

**Historical results are incomplete.** The eligible competition queue has been checked; source gaps and deferred listings remain. The season-by-season table on About shows the exact scope. No results are invented. Validation checks source consistency, not independent historical truth. The About page exposes scope and exclusions, with downloadable coverage and provenance reports.

## Use and build

Build from the committed CSVs, then open `index.html` directly or serve the folder with `python3 -m http.server 8000`. The generated portable site works offline; source links require Internet access. A ready-built portable copy is also available as [offline.html](https://thanospolimeridis.github.io/greek-tt-stats/offline.html).

```sh
python3 scripts/import_csv.py
python3 scripts/build.py
python3 -m unittest discover -s tests -v
node tests/smoke.js
node tests/every_page.js
```

Python 3.10+ is sufficient for ingestion/build. Node is only needed for the zero-dependency frontend tests (CI uses Python 3.12 and Node 22). Builds do not contact TTScore. `scripts/check_all.sh` runs every check CI runs, in one command; see [Test coverage](#test-coverage) for what it can also measure.

League results grid: the Team fixtures tab of a competition opens with a results grid for each of the source's groups that has three or more clubs (the group number in a fixture's address, as on club pages; a tie of two clubs gets none). A row is the club the source names first (home), a column the club it names second (away) under the number of that club's row, and a cell holds every fixture the archive has for that pairing. Each score links to the source's page for the group, which is where a fixture's detail is shown today. The page draws the grid from the competition's own result file (`matrixGroups`, `matrixTable` and `matrixForm` in `src/app.js`); the build adds no data for it. The archive records a fixture's clubs, not its teams, so a club that entered two teams in a group has one row and its cells can hold several fixtures: they are listed by date and never numbered, because the order within a day is not known, and the page says so where the source's own table lists a club twice. An empty cell means the archive holds no such fixture, not that it was not played. Under each grid, each club's form is its five most recent fixture days in that group, a day being a count of the fixtures won, drawn and lost (`W`, `2W`, `1W 1L`), again because one day's fixtures have no order. Nothing is totalled or ranked: rows are in name order, and a league's table remains the one the source publishes. The grid is a table with row and column headers that scrolls inside its own frame with the club column pinned; column heads show the rows' numbers and carry the club names for screen readers.

Implemented views: Greek/English navigation, accent-insensitive Greek and transliterated/alias search, one competitions list for tournaments and leagues (type taken from the source's own result views, never guessed from names), competition pages with per-player summaries, match cards, phase/category filters, doubles and team fixtures, league standings as the source publishes them (wins, losses, Disq and points per team; teams level on points share a position because the source gives no tie-break order), player profiles split by individual/team competitions with per-season tables, a match breakdown (score lines, final-game record, record by the opponent's official ranking position on the match day, best wins, most-played opponents), official ranking points over time across age categories, game-by-game histories, head to head by athlete search with a shareable address (`#h2h/<first>/<second>`), ranking snapshot selection, and club pages by season (league positions as the source publishes them, who played team matches for the club, fixtures from the club's side, and the athletes the ranking lists name with the club, in official ranking order). Original names and category labels retain their source language. An athlete's club label is the club the source showed on a ranking list when that list was collected. It is neither a membership record nor inferred current membership, and the list's date does not date it, because the source shows a list with the club it holds for the athlete when the list is asked for (see the journey panel below). The page takes the label from the athlete's rows on each category's newest ranking list when those name one club the archive knows (`listedClub` in `src/app.js`, the rule of the journey panel's "newest ranking list" line), so every place that shows an athlete's club shows the same one and it follows new lists. Otherwise the club kept with the athlete stands, with the date of the list it was read from (`club_id` and `club_as_of` in `imports/players.csv`, which do not follow later lists); that is the case when the newest lists name no known club or more than one, and an athlete held without a club is given none by a list. The three places that set the label beside a date or a season say what it is: the profile header names the ranking list the label comes from and has a line on what the label is; a club page heads its athletes as those listed with the club on ranking lists and notes that the list is no roster of the season chosen; and a past list on the Athletes page notes that its clubs are those shown when it was collected, not those of its date. The Rankings page shows no club. The home page and About say how fresh the archive is: the date of the newest result, of the last check of the source and of the ranking in force. A profile's breakdown opens with the athlete's form: the wins and defeats of each of the ten most recent match days, the record over those days, and the runs of match days in a row without a defeat (the one standing at the latest match and the longest in the archive, each with the wins it holds; a run is listed once it holds two wins). Form is counted in whole match days because the source gives a match's date but not its time, and neither its numbering nor the knockout draws, which play out every placing, tell the order of one day's matches; a day with a defeat therefore ends a run whatever else was won on it, and no run of defeats is shown. Athlete and club pages carry a star to follow them, and the home page then opens with a strip of those followed: for an athlete the club, the position in the latest official ranking with its move, and the wins and defeats of the most recent match day; for a club the fixtures won and lost on the most recent day it played. The list is kept in the visitor's browser (`localStorage`, key `tt_follow`) and nowhere else, and no request is made because of it: the build carries every athlete's and club's latest day in the page (`latest_days` in `scripts/build.py`, about 150 KiB in the hosted page), because asking the host for a followed athlete's own file would tell it who is followed. The list is read again for every use, so stars set in two open tabs add up; a stored id that was since merged away is read as the profile it became, and one the archive does not know is passed over and left stored. The home page opens with the latest week of play, the seven days up to the newest singles match: the two best wins over a higher-ranked opponent in each ranking list (the opponent shown as a position only), the matches decided in the longest final game, and the athletes with the most wins. A game recorded with more than 50 points a side is taken for a typing error at the source and is not put forward. The build chooses the week and the rows from the data alone (`weekly_digest` in `scripts/build.py`), so a build never depends on the day it runs. The ranking panel beside it names each senior list's biggest climbers in the top 100 since the previous list. Each page sets its own title, and the footer and About page link to the route for corrections and removal requests. A feedback form (`#feedback`) is linked from the same two places once it is switched on (see [Feedback form](#feedback-form)).

A profile's match breakdown closes with the athlete's doubles partners: for each pair the matches played together and its wins–defeats, the pair with the most matches first and pairs level on matches in name order, never by the result, each partner linked to their own profile. Only a doubles match whose four members are all identified tells who played with whom, so the panel counts those alone and says so (Current coverage above says how many there are); a match the source gives as pair labels alone is left out, and so is a row that does not fit (not completed, a member missing or named twice, no winning side). The count is made in the page (`doublesPartners` in `src/app.js`) from the doubles in the athlete's own result file, which the profile already loads: the hosted site makes no further request and the build adds no file. The panel follows the profile's competition filter like the rest of the breakdown and, being part of it, is shown for an athlete with a completed singles match in that filter.

An athlete's profile has a journey panel under the ranking history (`journeyPanel` in `src/app.js`). It is computed in the page from the athlete's own records, so the build adds no data for it, and it counts the whole archive whatever kind of competition is selected below it. It shows the earliest ranking list, singles match and doubles match the archive holds; each ranking category the athlete has been listed in, as the source names it, with its number of lists and their first and last dates; the clubs the athlete is listed with; and milestones (the 50th, 100th, 250th, 500th, 750th and 1,000th singles match and singles win). "First" always means the earliest record held here, because the archive is incomplete, and no age is stated or worked out. Clubs are read from the match sheets and grouped by season: seasons in a row with the same clubs make one line, a season without a sheet ends the line, and a season whose sheets name two clubs lists both, with no order between them. They are "listed with" observations, not a membership record. Ranking lists do not date a club: the archive's past lists were collected after the fact and carry the club the source showed then (nearly every ranked athlete has one club on every list since 2018), so of the lists only each category's newest adds a line, and only when those agree on the club. A milestone is the match day on which the count of matches or of wins reached the number, because the order within a day is unknown; nothing counts defeats, and a completed match without a date leaves the counts open, so then no first match and no milestone is named.

The records page (`#records`, and `#records/<season>` for one season) lists the best and the most among the completed singles in the archive: the most singles wins in a season, the most match days in a row without a defeat, the most wins in matches that went to the final game, and the most best-of-five matches won from 0–2 down in games. Every list is of athletes and of what they won: no opponent is named and nothing counts defeats, and the page says that it covers the archive, which does not hold every match ever played. The runs are each athlete's longest run exactly as their profile gives it (whole match days, listed once it holds two wins); a run can span seasons, so a season's page lists none. The final-game count uses the profile's rule too, so every number on the page can be checked against a profile. Athletes level on a record share its place, and a list holds whole ties only: it takes the first ten places and ends before a tie that would carry it past twenty rows, so nobody is left out by an order that means nothing. The build makes the lists (`record_tables` in `scripts/build.py`), because the hosted page holds no matches: it writes them to one file under `dist/records/` that every records route loads, the same for every visitor, and the portable page carries them inline. The profile's day rules therefore exist twice, in `src/app.js` and in the build; `tests/form-days.json` holds one set of matches and what both must make of it, and the frontend checks also compare the built lists with the holders' own profiles. Two things were left out on purpose. The longest single game is not listed, because the top of such a list is where the source's typing slips collect (the archive holds games recorded as 42–40 and 49–47 that pass every consistency rule) and nothing in the data tells a slip from a real score. There is no men/women filter, because the source gives no such field and the official ranking lists, which could stand in for it, name only about seven in ten of the athletes with results.

Winners of individual tournaments are worked out by the build (`draw_winners` in `scripts/build.py`), because the archive keeps no round and no placing for a knockout match. A draw is one competition's completed knockout singles in one category, without the singles of team sheets, and a winner is named only where the results leave no other reading: exactly one athlete in the draw has no defeat; that athlete has the most wins of the draw and played on its last day; the draw holds at least one match fewer than it has athletes; the competition was over at the last source check; and the athlete has at least two played wins there. The last rule covers what the archive cannot see: it holds played results only, so a finalist who got there on a bye and a walkover is not in the draw at all. Every other case names nobody, so the lists are not complete and say so. On 19 December 2026 the rule named 637 winners; 633 could be compared with the first place on the source's own bracket page saved at collection, and all 633 agreed. With one win enough, two draws had named a finalist whose final was never played, which is why two are required. Release 1.29.0 asked for three wins where the source records a walkover or a fault in the competition's knockout; that held 55 winners back, and in none of them did the record touch the title (49 were in another category's draw, 5 in the team event, 1 in a match for third place), so 1.29.1 dropped it. The build carries the rows as `meta.winners` (`[competition, category, athlete, club]`, the club being the one on the winner's own match sheets in that draw) in both pages. They are shown on the competition page (one line per category that has a winner), the athlete's profile, the club page (the titles its athletes won under its name in the season shown) and the records page (most titles, the optional key `titles`, for the whole archive only). Runners-up and other placings are not derived: placing matches make them unreadable from results alone.

Search (`searchHit` in `src/app.js`, used by every search box and list filter): a row is found when it holds what was typed as it stands, or when every word typed starts a word of the row, in any order, in Greek or Latin letters and without regard to accents. So the first name before the surname, or two parts of words, find the athlete, and a surname with the first letter of a first name still narrows the list. A button in the header of every page but the home page, which has its own box in view, opens a panel with one box for athletes, competitions and clubs; Enter opens the first result and Escape closes the panel. Typing there redraws the results alone, never the page under the panel.

An athlete's page opens with a row of shortcuts to its sections (buttons, since a link's `#` is the page's own address; a shortcut scrolls its section to just under the header). On a phone (700 px and narrower) its long lists start with their first rows and a "show all" button: 5 titles, 8 competitions, 15 of the page's matches and 6 doubles. Every row is in the page either way and the stylesheet hides the rest (`.clip [data-extra]` in `src/style.css`), so a wider screen shows what it always did. Which lists are open is kept in `state.profileAll` and saved with the page's place, so a redraw does not close them and Back finds them as they were left.

Presentation: the page follows the visitor's light or dark system setting unless they choose one with the button beside the language switch, which steps through automatic, light and dark. The choice is written on the root element as `data-theme`, kept in the browser under `tt_theme` (automatic removes it), and applied by a one-line script in the head of `src/template.html` before the first paint, because `src/app.js` runs only after the inline data. The dark theme is a block of colour tokens in `src/style.css`, written twice, once for the system's choice and once for the visitor's; a frontend check keeps the two the same, value for value, and makes sure that every colour of the light theme has a dark one. On a phone the menu scrolls sideways under the brand and the language switch; the current page's item is brought into view and a fade marks each side that holds more. The source's venue field often carries the registration deadline as well ("… ΛΗΞΗ ΔΗΛΩΣΕΩΝ 4/3"): the page cuts it there for display (`venueParts` in `src/app.js`), shows the venue wherever the competition appears and the note only on the page of a competition that has not started; the stored field keeps the source's text and search reads all of it. A competition page's third tile (doubles or team fixtures) and a type filter on Competitions are left out when they have nothing to count, and a competition that has not started shows no tiles (and, while the archive holds nothing of it, no tabs, filter or count either), because an empty count in the archive does not mean that nothing took place. A link to the site shared on social media or a messenger shows `share-image.png`, drawn from `src/share-image.html` (the command is in that file) and copied into `dist/` by the build; it names no athlete and carries no figure that goes out of date. Following a link saves the page's filters and scroll position in its own history entry (`placeSave` in `src/app.js`; the Athletes page has done so since it learned to grow in place), so Back returns to a list on the season, page and row it was left on. A page opened any other way starts fresh, at the top. A scheduled competition's label follows its own dates and the visitor's clock, read as the date in Greece (`plannedKey`): scheduled before its first day, scheduled for today from its first day to its last, results awaited after that. Where it is listed still depends only on the last source check. Competitions that share a name within a season, such as the regional rounds of one championship (220 of the 521 competitions), show where each is held beside the name in lists (`eventWhere`), when that venue is theirs alone. Every page has one top-level heading: its visible title, or on Competitions and Athletes, which open with their search box, a title only a screen reader meets. An address with no page behind it says that the page was not found.

## Reviewed historical singles

[22 reviewed singles](data/reviewed-team-singles.json) have individually verified results on five incomplete team sheets. The source fixture ID remains visible on each result. The disputed games and team outcomes remain excluded. See [the offline audit and recovery instructions](docs/OFFLINE_AUDIT.md).

The [event 506 recovery](docs/OFFLINE_AUDIT.md#event-506) adds six singles from the individual round robin. Its four players have event-local identifiers. A matching name alone never joins these profiles to a federation registration.

[502 reviewed singles](data/reviewed-dates.json) of nine 2017–18 qualifiers have a complete result at the source but no usable day in their own row. They carry the day the source prints without a time, lists for the one-day competition, or announced for their category, and the competition's page says so. See the [recovery notes](docs/OFFLINE_AUDIT.md#undated-results-of-201718).

The four national finals of 2017–18 have no day beside any result: 638 singles, 99 doubles and 67 team fixtures. In the data they carry the competition's last day; the basis `competition_dates` in the same file marks them. The site shows the competition's dates instead (`playday` in `src/app.js`) and counts such a competition as one match day in form and streaks.

## Data pipeline

```text
Public TTScore UI requests → ignored raw response cache
                           → validated imports/*.csv + provenance.json
                           → data/catalog.json → portable index.html
                                               → dist/index.html + static result JSON
                           → GitHub Pages
```

Reproduce the original catalog/league/ranking scope in a **separate output directory** (the base collector replaces its output; it does not merge historical tournaments):

```sh
python3 scripts/ttscore.py --output /tmp/ttscore-base --league 777 \
  --ranking 15:2026-08-01 --ranking 10:2026-08-01 \
  --ranking 15:latest --ranking 10:latest
```

Add `--offline` to replay cached responses without network access. Use a **new `--cache` directory** for fresh retrievals. Output replaces the selected scope; repeat all desired league/ranking selections. Use `--output /tmp/ttscore-review` to stage new work. The importer refuses to overwrite manual CSV directories without its manifest.

Refresh the archive while a season is running. One command reads the public listing again, checks again the competitions that were still open at their last check or ended in the last four weeks (and new ones that have started), adds any new official ranking snapshot, re-reads the standings of the leagues it checked, rebuilds, tests and stages the result on `develop`:

```sh
python3 scripts/refresh.py              # what a refresh would queue; makes no requests
python3 scripts/refresh.py run          # one cycle through yesterday, staged on develop
python3 scripts/refresh.py rehearse     # a whole cycle offline in a scratch folder; changes nothing
```

A cycle that finds nothing new writes nothing: when no result, table, listing or ranking differs from what is published, the plan is put back and the cycle is dropped. A league where nothing was played costs only its own few pages, because the sheets of its published fixtures are carried forward.

One item that cannot be taken over never holds the rest back. A competition whose pages cannot be read, or whose published result the source has changed, is left exactly as archived; so is a ranking list or a league table that cannot be read, and a competition that is no longer in the source's listing. Each is reported when the cycle ends. To let a published result follow the source, list its id in `data/accepted-source-changes.json`.

The source's newest ranking list is a live view: under one date it keeps gaining newly registered athletes and following club changes. The refresh reads it again every time and replaces the held copy when it differs; once a newer date is published, the dated, final version is taken over.

Run it from a checkout at `origin/develop` with a clean working tree. The raw cache lives in the Git-ignored `capture/` folder of the main checkout, and a worktree of it uses that folder. The refresh never publishes: the public site changes only with a release.

To go from "is anything new?" to an updated site in one command:

```sh
python3 scripts/update_site.py            # check; if anything is new, refresh and stage it on develop
python3 scripts/update_site.py --publish  # ... and publish it as a patch release
python3 scripts/update_site.py --deep     # the slower pass: every match sheet is read again
```

Each run first puts right what an earlier run left unfinished. A cycle that was cut short is dropped and everything is read again; a results commit that could not be pushed is pushed; a release that could not be pushed is cut again. With `--publish` (from the checkout of `develop`) it then publishes every results commit of its own that is on `develop` and not yet public, as one patch release, waits for the deploy and confirms that the public site reports the new version. Other unreleased work on `develop` is never published this way: while there is some, the results wait with it. When the source or the network does not answer, the run tries again after a wait and otherwise leaves the work to the next run.

Exit status 0 means the site is up to date, 2 that a person should look at something (reported after everything else is published), 3 that the run could not run or failed.

Guard rails, each enforced by code:

- **Nothing published is lost.** `scripts/check_no_loss.py` compares the published inputs with the last release. Results, athletes, clubs, competitions, ranking lists and league tables may not disappear or change, except records a person accepted in `data/accepted-source-changes.json` and each category's newest, live ranking list. It runs in every refresh before anything is committed, and in CI on every push and before every deploy.
- **A fault at the source is not news.** A cycle in which more than 3 competitions leave the listing, or that brings more than 5,000 new results, stops before anything is written. So does a ranking list far smaller than the one held. A person who finds it real lets it through with `--allow-large-change`.
- **The public site never shows less.** After publishing, the run compares the site's totals with those before the release, and puts the earlier release back automatically, pausing the weekly update, if they fell.
- **The recovery is tested end to end.** `tests/test_update_recovery.py` runs the update twice in a throwaway copy of the project, a fault in the first run and none in the second, for each way a run has been seen to fail.
- **Rules for people and Claude sessions** are in `CLAUDE.md`. The runbook for when the update needs a person is the `update-incident` skill in `.claude/skills/`.

To have it run every week with nobody starting or watching it (macOS):

```sh
python3 scripts/schedule_update.py install   # background jobs: the update on Mondays at 07:30 (--weekday, --hour, --minute)
python3 scripts/schedule_update.py run       # start it once now, and answer the macOS question about folder access
python3 scripts/schedule_update.py status    # whether they are installed, and the last runs
python3 scripts/schedule_update.py pause     # the scheduled update does nothing until resume
python3 scripts/backup_capture.py --to FOLDER   # after each weekly run, copy the source pages to FOLDER (e.g. one Dropbox syncs)
python3 scripts/schedule_update.py remove
```

The update job starts every day and does its work once a week (`update_site.py --publish --notify --weekly 1`, in the checkout of `develop`): on the chosen weekday, or on the first day after it that it can, so a week is not lost when the Mac was off or the network was down. Each run shows a desktop notification, adds a line to `capture/update-runs.log` and writes its output to `capture/update-site.log`; when a person is needed, a dialog stays on the screen until it is dismissed. A second job, the watchdog, uses nothing of the project and shows a dialog when no update has finished for nine days, which is what happens if the update job cannot even start. Because both only show on the Mac, each scheduled run also leaves its status in the repository variable `WEEKLY_UPDATE_STATUS`, and a daily GitHub workflow (`.github/workflows/update-watch.yml`, `scripts/update_watch.py`) opens an issue, which GitHub e-mails to the owner, whenever the Mac would show its dialog or no run has finished for nine days; it closes the issue once a later run has finished. The run asks macOS to stay awake while it lasts (`caffeinate -i -s`; `-s` counts only on power). On battery with the lid shut macOS sleeps anyway and the run only moves in the moments it wakes, so leave the Mac open and on power on the update's morning, or schedule a wake with `sudo pmset repeat wakeorpoweron M 07:25:00`.

The archive itself was built from a frozen queue of every eligible competition, in resumable batches:

```sh
python3 scripts/batch_import.py --limit 9
# Or process every remaining eligible competition:
python3 scripts/batch_import.py
```

The default output is `capture/batch-imports/`; completed competitions and raw responses are checkpointed separately. Use `--offline` to repeat normalization without network access. Review staged CSVs and coverage before promoting them to `imports/` and rebuilding. See [Resumable competition imports](docs/BATCH_IMPORT.md) for the frozen scope, pause/resume commands, and release checks; [Historical backfill](docs/HISTORICAL_IMPORT.md), [the audit](docs/AUDIT.md), and [TTScore extraction guide](docs/TTSCORE.md) document the original exploration and source contracts.

## Validation and provenance

`imports/provenance.json` retains request URL/method/form, retrieval UTC time, response SHA-256, CSV hashes, coverage and review records. Individual source IDs join to that manifest. Raw responses stay in Git-ignored `capture/`; birth years, nationality, contact information and registration notes are not emitted into normalized player records.

The validator rejects duplicate IDs/snapshots, missing references, malformed CSVs, unsafe source URLs, invalid dates, impossible completed game scores, score/winner disagreement, games after a match ends, and changed CSVs with stale provenance. The source importer also reconciles team scores with match sheets. `best_of` defaults to 5; set it explicitly for other match formats. Only `completed` singles count in H2H and win rates; noncompleted CSV records remain visible in histories.

Code changes preserve stable dataset bytes when data are unchanged. CI runs `python3 scripts/check_reproducible_build.py`, building twice from the committed CSVs and requiring byte-identical canonical JSON, portable HTML, hosted result files, coverage, provenance and release markers. Generated `data/catalog.json`, `index.html` and `dist/` stay out of Git to avoid storing growing duplicate copies of the archive. GitHub Pages builds and publishes them from the versioned source inputs. To correct source-derived records, update the adapter/source evidence and regenerate the manifest, rather than silently editing generated CSVs.

## Manual/authorized imports

Templates in `imports/*.csv.template` document the supported tables. For separate authorized CSVs use a separate directory and `python3 scripts/import_csv.py --input PATH`. Events, players, clubs, singles matches, doubles matches, official rankings and team fixtures are separate tables. Matches can reference `fixture_id` and historical `club1_id`/`club2_id`. Every match and fixture requires a source URL. No synthetic/test records belong in production CSVs.

Names alone never justify merging athletes. Club IDs based on names remain provisional until official club identity data are available. Maintain correction evidence and review renames explicitly.

## Identity corrections

`data/identity-corrections.json` lists source identities that were reviewed and found to be one athlete or one club, each with its evidence. `scripts/build.py` applies it to the published site; the CSVs, the collector and its replay are untouched. A corrected profile says which source identities it includes, links to a merged identity open the kept one, and the file is published as `identity-corrections.json`.

Most entries follow two strict rules. An athlete entry needs a registration number that cannot be real (above the highest number in any official ranking, or the same number with a leading zero), the same name, the same club, and no appearance in any ranking snapshot. A club entry needs names that are identical once punctuation, spacing and accents are removed, and no fixture between the two. The entries that go further, for the seasons 2016–17 and 2017–18, were approved as one list by the archive's owner on 24 December 2026, and each says so in its evidence: 92 club spellings that are abbreviations or full forms of a held name, and 30 athletes whom the source listed without a registration number in the placement draws of the 2017 final. Four more club abbreviations, from the team sheets of the 2018 finals, were approved on 30 December 2026. The same file lists same-name athletes at the same club who were reviewed and are different people, so they can never be merged by mistake.

The build refuses an entry that the data contradicts: the two athletes meet or share a doubles match, the merged-away number holds an official ranking, the two clubs meet in a fixture, or a recorded name no longer matches. Add an entry only with evidence of this kind, never for a matching name alone.

## GitHub and free deployment

[Source repository](https://github.com/thanospolimeridis/greek-tt-stats) · [Configured website](https://thanospolimeridis.github.io/greek-tt-stats/)

The repository includes PR validation and a Pages deployment workflow. Pushes to `main` validate the committed source data, build `dist/`, and deploy. No TTScore secrets or service credentials are required by Actions.

New work is staged on `develop`. Commit and push there: the validation workflow runs, and nothing is published. `main` is the public site, so it moves only when a release is wanted, and only to a numbered release (see [Releases and versions](#releases-and-versions)):

```
python3 scripts/release.py patch
PUBLISH=1 git push --atomic origin develop develop:main vX.Y.Z
```

The first command cuts the release on `develop` and prints the second, which fast-forwards `main` to it, sends its tag and starts the deployment. If Git rejects the push as non-fast-forward, `main` holds commits that `develop` lacks; the release script checks for that before it tags anything.

`scripts/hooks/pre-push` guards this. It refuses any push to `main` that is not made with `PUBLISH=1`, and any push whose commit is not a release: the tag `vX.Y.Z` named by that commit's `VERSION` has to point at it, and has to be in the push or already on the remote. A hook is local to a clone, so install it once per clone (its worktrees share it):

```
cp scripts/hooks/pre-push "$(git rev-parse --git-common-dir)/hooks/pre-push"
```

The unattended collector (`scripts/continue_archive.py`) and the refresh (`scripts/refresh.py`) follow the same rule: each commits its validated batch and pushes it to `develop` as `HEAD:develop`, waits for the validation workflow, and stops there. Both refuse to start unless the checkout is exactly at `origin/develop`.

GitHub Pages supports public repositories on GitHub Free: [official documentation](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages). Use the default `github.io` address; no purchased domain is required. The application has no hosted backend. Its two optional outside services are the form-to-email relay behind the feedback form and the visit counter; nothing else on the site depends on either.

## Feedback form

`#feedback` lets a visitor send a message about the site: a topic, the text and, if they want a reply, an email address. The page they came from, the site version and the language are sent along, and the form says so. A static site cannot receive a message itself, so the browser posts it to [Web3Forms](https://web3forms.com), which forwards it by email to the address the access key was created for. Corrections and removal requests keep their own route.

`FEEDBACK_KEY` in `src/app.js` holds the Web3Forms access key. With an empty key the form is off: the page, the footer link and the About panel are absent. The key is public by design; it only lets a sender reach the inbox it belongs to. The hosted page and the offline copy share the same form, and a message that cannot be sent leaves the text in place with a note to try again.

## Visit counter

GitHub Pages reports no visitor numbers (the repository's Traffic graph covers the repository page, not the site), so the published page can report each opening to [GoatCounter](https://www.goatcounter.com), whose dashboard then shows visits per day, referring sites, countries and browsers.

`VISITS_CODE` in `src/app.js` holds the GoatCounter site code: the subdomain of the dashboard, `CODE` in `https://CODE.goatcounter.com`. With an empty code the counter is off, nothing is sent, and the privacy notice on the About page says the site keeps no visit statistics. With a code, the notice gains a paragraph on what is sent and what GoatCounter keeps.

The page loads no outside script. Once per page load it requests `https://CODE.goatcounter.com/count?p=/` as an image. The path is always `/`: the route is never sent, so the counter cannot tell which athlete, club or competition was opened, and moving through the site sends nothing more. If the visitor came from another site, that page's address is passed on without its query or fragment. No request is made from the offline copy, from any host other than `VISITS_HOST` (local previews, forks), or from a browser that sends Do Not Track or Global Privacy Control.

`VISITS_SINCE` holds the day counting began. While it is set, the same pages that report a visit also read the number counted so far from `https://CODE.goatcounter.com/counter/%2F.json`, and the footer shows it as "12.345 επισκέψεις από 5 Δεκ 2026". GoatCounter serves that number only while "Allow adding visitor counts on your website" is on in its settings; it can be up to four hours old. When the number cannot be read (the setting is off, an ad blocker, no network) the footer shows no count. An empty `VISITS_SINCE` switches the footer count off, and the privacy notice then leaves out the sentence about it.

The notice describes GoatCounter as its privacy policy does, and says that figures are kept as totals. That holds while the account's setting to collect individual page views stays off, as it is when an account is created. Ad blockers commonly block the request, so the figures are a lower bound.

The [traffic workflow](.github/workflows/traffic.yml) updates the chart daily at 05:23 UTC using the same public counter, without an API key. The separate `website-traffic` branch holds the daily CSV and SVG. These updates leave website releases and the weekly results job untouched.

The bars show up to 90 completed UTC days. The line starts after seven days and includes the six days before the first visible bar when available. The inset shows cumulative visits since 5 December 2026. Once two full 30-day periods exist, their percentage change replaces the busiest day. A zero baseline is labelled separately. The footer can include today's visits.

## Releases and versions

Every public state of the site is a numbered release. `VERSION` holds the number as `MAJOR.MINOR.PATCH` and is the only place it is set. The build stamps it into both pages and into `version.json`; the footer shows it, linked to [`CHANGELOG.md`](CHANGELOG.md); and a copy of the site left open names the newer release once one is published. The number identifies a release of the site. It says nothing about how complete the data are, and `dataset_sha256` remains the identity of the data.

| Part | Raised for |
| --- | --- |
| `patch` | Fixes, wording, and refreshes of data that were already covered |
| `minor` | New features, and newly covered competitions, seasons or tables |
| `major` | Redesigns, and changes that break saved links or the published file formats |

Branches and commits on `develop` leave `VERSION` and `CHANGELOG.md` alone, so parallel work never conflicts over them. A release is cut on `develop` when one is wanted:

```sh
python3 scripts/release.py          # the current version and the commits waiting since the last release
python3 scripts/release.py minor    # or patch, major, or a version named outright such as 1.0.0
```

The script refuses unless the checkout is on `develop`, has no uncommitted changes and already contains `origin/develop` and `origin/main`. It then raises `VERSION`, adds a `CHANGELOG.md` section listing the subject of every commit since the previous release, commits the two files as `Release X.Y.Z` and tags that commit `vX.Y.Z`. Nothing is pushed: it prints the publishing command and stops. Until that command is run the release can be withdrawn by deleting the tag and the commit.

Because every release is tagged, an earlier one can be put back on the public site. Run `python3 scripts/rollback.py`: with no option it shows the public release and the ones it can go back to, and `--to VERSION` redeploys that release's own commit, confirms that the site shows it and pauses the weekly update. Nothing on `develop` changes. By hand, the same is this push, which the guard allows because the commit is a release:

```sh
PUBLISH=1 git push --force origin 'vX.Y.Z^{commit}:main'
```

`develop` keeps the later work, and the next release moves `main` forward again.

## Test coverage

`scripts/check_all.sh` runs every check: the Python tests, the import and build from the committed CSVs, the Node suites and the reproducibility rebuild. `COVERAGE=.qa/coverage scripts/check_all.sh` runs the same checks while recording which code they execute into that folder, then prints the share per file (`scripts/code_coverage.py`). Recording needs [coverage.py](https://coverage.readthedocs.io) (`pip install coverage`); the checks themselves still need only Python and Node. Both workflows run the checks this way and show the tables in the run summary. Python is measured by coverage.py, in executable statements of `scripts/`; a script that no check imports counts in full as not run. JavaScript comes from V8's block coverage of `src/*.js`, counted the way c8 counts lines: every line of a file counts, and a line is missed when it lies wholly inside a block that never ran. The two figures are not added up.

"Validate archive" fails when either figure is below 95%, the minimum set in `.github/workflows/ci.yml`; `python3 scripts/code_coverage.py .qa/coverage --minimum 95` asks the same of a recording made here. The step is left out for the weekly update's own commits ("Refresh results through …"), which bring results and no code, and the deploy workflow does not have it, so the minimum never holds back new results.

Every page: `tests/smoke.js` checks how the pages behave, on samples; `tests/every_page.js` draws every page of the build that was just made and fails when one has a fault, so that a record that breaks the page it appears on is caught before it is published. A page here is an address in the view it opens with: what a visitor reaches by a choice on the page is not drawn (the other tabs of a competition, the other categories and past lists of the rankings, whose files are only checked to be there, a club's other seasons, a search, a filter). It draws both published forms, the hosted page reading its result files from `dist/records` and the portable page: the fixed pages and every competition, club and athlete in Greek, one page in seven in English as well, and each season's records. A page has a fault when drawing it throws, when it comes out as "not found" or stays on "loading", when it does not have exactly one top-level heading, when its markup holds a value the code never filled in (`undefined`, `NaN`, `null`, `[object Object]`, `Invalid Date`, unless the word is part of the archive's own text), when it links to a page that does not exist, or when it asks for a file the build lacks. Comparisons (`#h2h/…`, `#curves/…`) link on to further comparisons without end, so a link to one is checked by its athletes and one in ten is drawn. The check first proves on a made-up site that it reports each of these faults. Each form is drawn in a process of its own with a memory and a time limit, so a page that hangs ends as a failure with a message. Each walk also collects unused memory after every hundred pages; without that the portable form grew to 26 GB. It takes about a minute on a laptop and two on GitHub's runner, fetches nothing and writes nothing, and its runs are left out of the JavaScript coverage figure, because drawing a page asserts nothing about its lines. Because GitHub runs it on every push, the weekly update, which waits for those checks before it publishes, holds back a refresh that breaks a page and asks for a person.

The badges at the top of this page need no badge service. GitHub Actions draws two: "Validate archive" is green when every check passed on the latest push to `develop`, and "Validate and publish static archive" when the latest release passed them and was deployed. The deploy workflow draws the other three (`scripts/badges.py`) and serves them with the site under `badges/`, so they describe the published release: its number, and its Python and JavaScript test coverage, bright green at 100%, green from 90%, yellow-green from 80% and yellow below. "Coverage" here means the code the checks run; how much of the source is imported is reported under "Current coverage" above, on the About page and in `coverage.json`.

## Project structure

| Path | Purpose |
| --- | --- |
| `scripts/ttscore.py` | Public request collector, source parsers and offline replay |
| `scripts/historical.py` | Resumable group, knockout, consolation and doubles imports |
| `scripts/batch_import.py` | Season-balanced queue, event checkpoints and validated staged exports |
| `scripts/validate_batch.py` | Baseline preservation, coverage reconciliation and source-cache audit |
| `scripts/release_batch.py` | Consistent checkpoint snapshots, offline release audits and promotion |
| `scripts/refresh.py` | One refresh cycle: listing, a new plan for open and new competitions, results, rankings, standings, staged on `develop`; writes nothing when nothing is new |
| `scripts/recover_undated_singles.py` | Added the results of 2017–18 whose rows name no day: 502 singles whose day is given elsewhere at the source, and the four national finals |
| `scripts/import_earlier_seasons.py` | Added the seasons 2016–17 and 2017–18 from the federation's earlier TTScore accounts, once |
| `scripts/update_site.py` | One command from check to site: a refresh cycle and, with `--publish`, its patch release and deploy check |
| `scripts/schedule_update.py` | Installs, starts, pauses, shows or removes the macOS background jobs: the weekly update and its watchdog |
| `scripts/update_watch.py` | Run daily on GitHub: opens an issue for the owner when the weekly update needs a person or has not finished for nine days |
| `scripts/check_no_loss.py` | Refuses a state of the archive that lost or changed what an earlier release published |
| `scripts/rollback.py` | Puts an earlier release back on the public site and pauses the weekly update |
| `scripts/backup_capture.py` | Copies the source pages in the Git-ignored `capture/` to a backup folder as checked archives; the weekly update runs it |
| `scripts/continue_archive.py` | Unattended supervisor for a large archive queue; stages each validated batch on `develop` |
| `data/import-plan.json` | Frozen remaining competition queue and deferred listings |
| `data/backfill-plan.json` | Reviewed tournament selection across all nine listed seasons |
| `scripts/import_csv.py` | Validation and deterministic canonical dataset |
| `scripts/build.py` | Portable HTML plus hosted pages with static result files |
| `scripts/check_all.sh` | Every check CI runs, in one command; with `COVERAGE=<folder>` also records which code the checks run |
| `scripts/code_coverage.py` | Test coverage report from such a recording: Python statements and JavaScript lines the checks ran |
| `scripts/badges.py` | Draws the release and test coverage badges that the deploy workflow serves under `badges/` |
| `src/` | Greek/English static application |
| `imports/` | Normalized source CSVs and provenance manifest |
| `imports/ranking-history/` | Official ranking snapshots (yearly CSV shards) with their own provenance; never read or written by the batch collector |
| `scripts/import_rankings.py` | Adds ranking snapshots to `imports/ranking-history/` (`--offline` replays the cache) |
| `scripts/ranking_history.py` | Validates the ranking history and merges it at build time |
| `imports/standings/` | League standings as TTScore publishes them, with their own provenance; never read or written by the batch collector |
| `scripts/import_standings.py` | Rebuilds `imports/standings/` from the league overview pages (`--offline` replays a cache) |
| `scripts/standings.py` | Reads the source's standings tables, validates the folder and adds it at build time |
| `data/identity-corrections.json` | Reviewed identity corrections with their evidence; never read by the batch collector |
| `scripts/identity_corrections.py` | Validates the corrections against the catalog and applies them at build time |
| `data/verified_events.json` | Original prototype's seed listings; not evidence of complete coverage |
| `tests/` | Synthetic parser/validation regressions, frontend behavior checks (`smoke.js`) and the walk over every page of the build (`every_page.js`) |
| `docs/` | Audit, observed source schema and remaining work |
| `.github/workflows/` | Validation and free static deployment |
| `scripts/hooks/pre-push` | Local guard that refuses pushes to `main` made without `PUBLISH=1` or of a commit that is not a tagged release |
| `VERSION`, `CHANGELOG.md` | The site's release number and what each release changed; written only by `scripts/release.py` |
| `scripts/release.py` | Cuts a release on `develop`: raises `VERSION`, extends `CHANGELOG.md`, commits and tags |

The hosted site loads result files for the selected player, competition, or club. Whole-archive totals remain visible, and failed downloads are explicitly distinguished from empty histories. Player histories and coverage tables are paginated; the full request manifest is downloaded separately. The build also produces a complete, self-contained `index.html` for offline use, published as `offline.html` from the About page. No server or frontend dependency is needed for either version. Ranking rows are stored compactly in the site (snapshot date, category and source once per snapshot); each player's file carries their ranking history and each past snapshot date has its own file. The hosted page leaves out audit fields it never shows (the list of source issues, request hashes per athlete and event); `coverage.json`, `provenance.json` and the offline copy keep them. Remaining work includes unchecked competitions, unresolved source issues, richer nonplayed outcomes and resolved tournament-doubles identities. Do not label those gaps complete.

Ranking curves (`#curves/<athlete>/<athlete>/…`) put the official rankings of up to five athletes on one chart; a profile's ranking chart and a head-to-head pair both link to it, and the address holds the whole comparison, so it can be shared and nothing is stored in the browser. The chart shows points by default, the one value an athlete has on a date in every list that holds them; `?list=<category>` at the end of the address compares positions in that one list instead, and an athlete who was never in it is said not to be. A line joins consecutive published lists only: where an athlete is missing from a list that came out, the line stops and the next point stands alone, so nothing is drawn across a gap. Lines are told apart by dash pattern and marker as well as colour (five colours checked for colour-blind separation on every pair), a table under the chart gives each athlete's lists, latest value and best value in the archive, and a second table gives every plotted value, which is also the way in by keyboard and screen reader. The build adds nothing for this page: on the hosted site it loads each chosen athlete's own result file, the one their profile loads, because that is where an athlete's ranking history lives, and reads the published dates of each category from the page.

## Licence

Site code is MIT licensed. This grants **no licence to third-party TTScore/federation data**. Public accessibility does not itself settle bulk republication rights. Retain attribution and honor corrections/removal requests. No exact birth dates, birth years, contact details, or unnecessary personal fields are published by this importer.
