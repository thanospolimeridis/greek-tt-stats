# Independent offline audit

Run `scripts/audit_completeness.py` from the main checkout with Python 3.10 or later.
Choose the release's imports explicitly. For example, when the weekly checkout holds
the release you want to check, run the following command with a fresh output name.

```sh
python3 -B scripts/audit_completeness.py \
  --imports .claude/worktrees/versioning/imports \
  --capture capture \
  --out .qa/my-audit
```

The script uses the standard library, reads local files only and never calls the
importer or the weekly job. Keep reports private. The CSVs contain source IDs,
scores, and some source-supplied text. The output folder must be new and outside
the imports and capture trees. A successful exit means the report was written.
Findings are reported in the files. A manifest hash mismatch or missing, corrupt
or wrong-generation cited response stops the comparison and produces
`evidence_errors.json`. Malformed or unsupported inputs can also fail the run.

## How to read the report

* **summary.json** identifies the archive version, cutoff, manifest fingerprints,
  evidence counts and classifications. The three manifests can cite the same
  page. Adding their counts gives references, with some duplicates.
* **candidates.csv** lists the strongest omissions to investigate first. A
  `blocked_by_fixture` row has its own valid points, totals, declared winner and
  distinct participant IDs. Its parent fixture is absent. A
  `scored_without_identity` row has valid points but insufficient identity links.
  An `unexplained_missing` row has no matching import or documented row exclusion
  under the checks performed. None of these statuses authorizes an import.
  A blank `same_players_same_day` means no archived game had the same unordered
  set of source player IDs on that date. This check precedes identity corrections.
* **review.csv** also includes malformed, incomplete and conflicting records.
  Avoid adding parent fixture counts to individual match counts. A rejected
  fixture can contain several valid individual scores.
* **checks.csv** contains independent observations. One game can appear in both
  this file and the ledger. For example, `sheet_valid_scores_differ` compares the
  schedule against only individually validated rows, ignoring all rejected rows.
  A difference here does not establish that the schedule is wrong.
  `matrix_walkover_with_points` identifies a group matrix labelling a game as
  a walkover while its schedule contains point scores. Its detail column holds
  the matrix request key. Empty views can be legitimate.
* **events.csv** and **zero_results.csv** give per-event counts and the subset
  without archived singles, doubles or fixtures. Empty views and future events
  require separate interpretation.
* **ledger.csv** lists each distinct observed ID once, including unused lineup
  slots and byes. Team rubbers and other games use different ID namespaces.
  `matched` means agreement on the fields checked. `known_unlinked` means an
  archived result whose fixture link was intentionally omitted because TTScore
  gave both sides indistinguishable labels. Additional flags appear in checks.csv.

The source column contains the request key in the relevant provenance manifest.
Look up that key in the main, ranking-history or standings manifest to obtain the
request and the SHA-256 of the response. A team candidate also includes the
parent schedule key. The first collection is under capture/ttscore. Later
generations live under capture/refresh and capture/rankings. A request may have
several captures. Only an exact metadata and body match is accepted.

## Scope

The audit compares season and All listings, supported navigation, category
selectors, linked pagination and group schedules. It reads knockout positions
and their next-column scores when a detail schedule is absent. Detail tables
take precedence. It uses group matrices to distinguish duplicate abbreviations
where possible. Team sheets are read even when the parent fixture was rejected.
Comparisons include game IDs, event, date, scores, point sequences, category,
phase, participant or pair identity and links as available. Standings are
compared by group and draw slot. Ranking lists are checked by date, category and
registration number, including position, points and club, allowing documented
club exceptions. Each bundle resolves the latest option using its own selector.

The audit is scoped to the release's verified captures. Additional cached day
schedules only corroborate IDs. The audit cannot recover unseen pages, establish
the current live state, decide whether to count an overturned fixture, verify
unidentified pair members or certify historical completeness. Website rendering
and release processes are outside its scope.

## Staging the 14 December 2026 historical recovery

The scope is frozen in `data/reviewed-team-singles.json`. To replay against an
unmodified v1.20.2 baseline, choose a fresh destination outside the archive.
Use a private copy of the source cache for verification.

```sh
python3 scripts/recover_team_singles.py --base /path/to/v1.20.2/imports \
  --capture /path/to/cache-copy --out /path/to/new-stage/imports
```

The importer verifies the two response hashes per fixture, the continued
winner conflict, the exact approved IDs and the existing archive identities.
It validates each singles result, rejects possible duplicates and rebuilds
the manifest. The five source issues remain open. No automatic promotion
is performed. In the staged checkout, coverage.reviewed_team_singles must
match the review file. The build marks only those rows for club appearance
statistics and display. An offline audit of that checkout calls them
`reviewed_unlinked`. Check the status against the source sheet, event, match
ID and hash. An unreconciled change to a reviewed sheet requires fresh review.

## Event 506

This one-time recovery replays the reviewed 10 April 2022 individual round robin
from a clean v1.21.0 base. The four response hashes and six pairings are pinned
in `scripts/recover_local_singles.py`. Use a private capture copy with the two
additional response pairs (category 401 participants and the daily schedule)
under `ttscore/`. Retain both pairs in the private evidence store before release.
Never commit the raw responses, which include private registration fields.

```sh
python3 scripts/recover_local_singles.py --base /path/to/v1.21.0/imports \
  --capture /path/to/private-copy --out /path/to/new-stage/imports
```

The importer checks all ten game IDs, excludes the four walkovers and requires
the full daily names to identify unique roster entries in the approved order.
Each new player uses the source event and participant IDs. The roster has no
federation numbers. A matching name is insufficient to merge profiles.
The six results are group singles with no fixture. The original source issues
remain in the manifest. The independent audit reconstructs the identities from
the cited responses and checks the match rows against them. The site classifies
this reviewed event as individual even though TTScore uses a league view.

## Event 510 · Loutraki, 21 May 2022

The junior boys' round robin used a league view for individual singles.
The reviewed scope in `data/league-510.json` pins the event menu, category
selector, standings, match schedule, roster and daily schedule. Preserve
the six response pairs under the private capture's `ttscore/` directory.
The menu was already in the v1.23.0 evidence. Keep raw registration
responses out of Git and the public site.

Replay the recovery into an empty location from a clean v1.23.0 input.

```sh
python3 scripts/recover_league_510.py --base /path/to/v1.23.0/imports \
    --capture /private/capture --out /private/new-loutraki-imports
```

All ten pairings must reconcile with the five standings rows. Four are
walkovers for one absent player. Six singles use four existing federation
registrations. The audit checks each against the daily entries, roster and
known names or aliases. Event 510 increases from 11 to 17 singles.
The league does not contribute team fixtures or team standings.

## Historical corrections in v1.25.0

The preserved inventory includes 90,506 singles, 3,159 doubles and 8,947 team
fixtures. The release counts 90,469 singles, 3,159 doubles and 8,944 played
fixtures. The historical register holds 64 A2 results and 25 group walkovers.
Four separate references identify earlier scores and add no appearances.

### Walkovers

The build applies `data/reviewed-walkovers.json` after the A2 exclusions.
It checks the source hashes and a snapshot of the affected records. The
CSV files retain the scored rows. Both directions of the group matrix mark
25 singles as walkovers and the standings omit them. Their historical
entries preserve both links and the game scores.

One more was added on 30 December 2026 by the same rule: game 50543 of the 2018 final
106. Games 15040 (event 25) and 32893 (event 60) of 2017–18 meet it too; they are
published and counted, and stay so until the archive's owner decides.

Fixture 214350 on 31 March 2024 is an official 4–0 walkover. The attached
sheet repeats all four pairings and scores from fixture 195161 on 3 March.
The site retains the default and links each entry to the earlier one.
Only the earlier meeting counts as played. The reason for the repeated
sheet has not been confirmed.

### Score repairs

The private replay requires the exact 72 reviewed responses in a separate
capture directory under `ttscore/`. The output directory must be new.

```sh
python3 scripts/recover_score_gaps.py --base /path/to/v1.24.0/imports \
    --capture /private/reviewed-score-evidence --out /private/new-imports
```

The reviewed file `data/reviewed-score-gaps.json` retains both the original
sequence and the corrected row for 24 singles and one doubles match.
Each has one internal 0–0 placeholder. Removing it preserves every played
game, its order, the winner and the declared score. Eleven cases reconcile
with group records and fourteen with team sheets. The regular importer and
weekly update retain their scoring rules.

The independent auditor still returns a literal `mismatch` with detail
`invalid_points` for these 25 rows. Compare the exact IDs, source keys,
hashes and sequences to the review file. An additional mismatch or a
different score requires investigation. Raw responses remain private.

## Historical recovery in v1.26.0

This release adds 14 individual singles, one team playoff single and two
doubles from 16 competitions. The archive now preserves 90,521 singles,
3,161 doubles and 8,947 fixtures. The site counts 90,484 singles, 3,161
doubles and 8,944 fixtures. The historical register is unchanged.

Each source row contains a single internal 0–0 placeholder. Removing it
gives the only legal sequence consistent with the final score and keeps
every played game in order. Match 229182 keeps its final 0–11. Match 70957
has no assigned table or daily listing. The dated draw, result schedule
and both participant cards support it. The two doubles retain the source
pair labels and add no individual appearances. Match 109150 completes the
seven results of fixture 238569. The recorded 4–3 team result stands.

Replay the reviewed rows against a clean v1.25.0 import directory. Supply
the 66 reviewed response pairs in a private directory under `ttscore/`.
Use a fresh output directory.

```sh
python3 scripts/recover_draw_playoff_gaps.py --base /path/to/v1.25.0/imports \
    --capture /private/reviewed-evidence --out /private/new-imports
```

The independent audit compares the original source scores literally. The
17 new `mismatch` rows with detail `invalid_points` must match the IDs,
source hashes and sequences in `data/reviewed-draw-playoff-gaps.json`.
Together with the 25 earlier score repairs this accounts for 42 such
differences. The weekly importer and its validation rules are unchanged.

## Historical recovery in v1.27.0

The [completed review](COMPLETENESS.md) records the release decisions and links to the [84 unresolved source issues](unresolved-source-issues.csv). The archive holds 90,524 singles, 3,162 doubles and 8,947 fixtures. The site counts 90,487 singles, 3,162 doubles and 8,944 fixtures. The separate historical register still contains 89 results.

Replay the four decisions from v1.26.0 using the eight reviewed response pairs under the private evidence directory's `ttscore/` subdirectory and a new output directory.

```sh
python3 scripts/recover_team_results.py --base /path/to/v1.26.0/imports \
    --capture /private/reviewed-evidence --out /private/new-imports
```

The literal source comparison adds four `mismatch` rows to the existing 42. The details are `invalid_points` for 105517 and 112198, `duplicate_identity` for 99953 and `kind,missing_identity` for 109880. Verify each complete ID, source hash, participant list and score against [the four decisions](../data/reviewed-team-results.json). The remaining 136,976 ledger entries match the previous audit. These exceptions apply only to the reviewed IDs. The weekly importer and audit rules are unchanged.

## Undated results of 2017–18

The source holds complete scores for several competitions of 2017–18 without a
usable day beside them, so the collector refuses them. `data/reviewed-dates.json`
lists the 502 singles whose day the source gives somewhere else, with the basis:

| Basis | Competitions | Singles |
| --- | --- | ---: |
| The row prints the day; only its time is missing | 70 | 100 |
| Listed for one day, and its announcement names that day | 63, 64, 66, 72 | 143 |
| Listed for one day, and every dated result is of that day | 99, 100 | 80 |
| Listed for one day; nothing else names one | 101 | 121 |
| The announcement gives each category its own day | 65 | 58 |

No athlete of these results has a result in another competition on the same day.
In the archive before them, 54 of the 57 one-day competitions with results had
every one on the listed day.

`scripts/recover_undated_singles.py` has the collector read each competition again
from the cited pages, with the reviewed days in those rows, and merges what it finds
the way a refresh does. It stops unless exactly these results are added. The solved
source issues leave the manifest; the review stays in it as `reviewed_dates`. The
announcements are cited, and kept with the season's other pages in
`capture/refresh/earlier-seasons/cache`.

```sh
python3 scripts/recover_undated_singles.py --base /path/to/v1.31.1/imports \
    --capture /path/to/capture --out /path/to/new-imports
```

`audit_completeness.py` takes the day of these rows from the review and checks
everything else against the page.

### The four national finals

Competitions 77, 81, 89 and 106 lasted two or three days, and no result of theirs
names one. Their basis is `competition_dates`: each result carries the last day, by
which it had certainly been played, and the site shows the competition's dates in its
place. The script accepts this only when no result of the competition has a day and no
other result in the archive falls within its dates.

| Competition | Dates | Singles | Doubles | Team fixtures |
| --- | --- | ---: | ---: | ---: |
| 77, ΑΝΔΡΕΣ – ΓΥΝΑΙΚΕΣ | 3–4 March 2018 | 94 | 21 | |
| 81, ΕΦΗΒΟΙ – ΝΕΑΝΙΔΕΣ | 31 March – 2 April 2018 | 223 | 34 | 35 |
| 89, ΠΑΙΔΕΣ – ΚΟΡΑΣΙΔΕΣ | 13–15 April 2018 | 220 | 29 | 32 |
| 106, ΠΑΜΠΑΙΔΕΣ – ΠΑΓΚΟΡΑΣΙΔΕΣ | 26–28 May 2018 | 101 | 15 | |

The team sheets were first read on 30 December 2026; the review names each by its
hash. 255 of the singles and 18 of the doubles come from them. The eight singles
champions the site names are those at the end of the source's own brackets. Event 106
also lists 31 team fixtures without a score, some dated June 2019; they stay out, as do
three walkovers and one doubles match with an impossible game score (event 89).

### What is still missing

Still outside the archive, because the source gives no day or contradicts itself:

- Competition 71, 60 singles: listed for 24 February 2018, announced for the 25th.
- 75 singles missing a day inside the opens 12, 44, 51, 55, 60, 67 and 93.
