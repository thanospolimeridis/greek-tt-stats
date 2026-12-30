# Changelog

What each public release of the site changed, newest first. `scripts/release.py`
adds a section when a release is cut, one line per commit since the release
before it. See "Releases and versions" in the README.

## 1.33.0 — 2026-12-30

- Add the four national finals of 2017-18, showing each competition's dates where no day is known
- Keep a walkover of the 2018 final 106 as history, by the rule of the reviewed walkovers
- Join four club abbreviations of the 2018 finals with their clubs, as approved

## 1.32.0 — 2026-12-30

- Recover 502 singles of 2017-18 whose day the source gives outside their own row

## 1.31.1 — 2026-12-28

- Refresh results through 2026-12-27: 100417 singles, 27 competitions checked

## 1.31.0 — 2026-12-24

- Import the seasons 2016-17 and 2017-18 from the federation's earlier TTScore accounts
- Import the 2016-17 and 2017-18 seasons: 36 competitions, 9,118 singles matches
- Join 39 club spellings of 2016-18 that differ from another only in punctuation
- Join the club spellings and athletes of 2016-18 that were reviewed and approved

## 1.30.5 — 2026-12-24

- Fail "Validate archive" when Python or JavaScript test coverage falls below 95%
- Check finished competitions again for four weeks, so results entered late are picked up

## 1.30.4 — 2026-12-24

- Remove capture_ttscore.py, an early page-inspection tool nothing uses

## 1.30.3 — 2026-12-24

- Test the offline audit on a whole synthetic release, one fault at a time
- Test the six one-off recoveries end to end on synthetic archives, and what each refuses

## 1.30.2 — 2026-12-24

- Test that the weekly run stops before staging when a published result would be lost

## 1.30.1 — 2026-12-23

- Detect missing backups for the current source pages and fit long head-to-head names on phones

## 1.30.0 — 2026-12-21

- Show daily website visits and trends in the README

## 1.29.2 — 2026-12-21

- Refresh results through 2026-12-20: 91246 singles, 24 competitions checked

## 1.29.1 — 2026-12-19

- Name a draw's winner after two played wins everywhere

## 1.29.0 — 2026-12-19

- Name the winner of each individual knockout draw where the results leave no other reading
- Find athletes by words in any order, and search from the header of every page
- Shorten athlete pages on a phone and add shortcuts to their sections
- Keep the cursor in the header's search box when the page is drawn again under it

## 1.28.1 — 2026-12-18

- Stub the heartbeat, the desktop and GitHub in the restart test, so that a run gone wrong reaches none of them

## 1.28.0 — 2026-12-18

- Harden the weekly update: live-run lock, time limits, broken gh, mid-run pushes, GitHub watch
- Test end to end: gh signed out then back, a feature pushed mid-run, data changed mid-run
- Never report to GitHub from a test or a trial run, which has its own capture or state folder

## 1.27.0 — 2026-12-15

- Recover three singles and one doubles match and close the review with 84 unresolved source issues

## 1.26.0 — 2026-12-14

- Recover 15 singles and two doubles from 16 historical competitions

## 1.25.0 — 2026-12-14

- Exclude 29 walkover singles from played totals and repair 25 historical scores

## 1.24.0 — 2026-12-14

- Recover six junior boys' singles from the 21 May 2022 Loutraki individual league

## 1.23.0 — 2026-12-14

- Preserve 64 A2 men's results from 2025–26 as historical records and exclude them from calculated statistics

## 1.22.0 — 2026-12-14

- Recover six singles from the 2022 independent players championship with four event-local identities

## 1.21.0 — 2026-12-14

- Recover 22 verified singles from five incomplete team sheets in 2018–19 and 2023–24

## 1.20.2 — 2026-12-14

- Refresh results through 2026-12-13: 90448 singles, 25 competitions checked

## 1.20.1 — 2026-12-12

- Give every page one top-level heading: the page title, or a hidden one on Competitions and Athletes
- Say that the page was not found when an address leads nowhere, instead of that results are awaited
- Darken the text of the grey tags in the light theme, so that "Scheduled" is easier to read
- Draw every page of each build and stop on one that throws, is not found, shows an unfilled value or links nowhere
- Say how long the every-page check takes on GitHub's runner: two minutes, not one

## 1.20.0 — 2026-12-12

- Return to the same place and filters with Back, and open a new page at the top at once
- Say that a scheduled competition is on today, or awaits results, once its dates arrive
- Show where a competition is held beside its name when others of its season share that name
- Let the visitor choose light or dark with a button beside the language switch
- In the dark theme, give the selected side of a two-way switch a lighter fill and the home search box an outline
- Go to the top at once when an athlete is picked on a competition page

## 1.19.1 — 2026-12-12

- Show no tabs, filter or count of zero on a competition that has not started

## 1.19.0 — 2026-12-12

- Keep the language switch in view on phones and show that the menu scrolls sideways
- Show the profile's season table and its competitions one above the other
- Show a competition's venue without the registration note the source adds to it, and leave out counts of nothing
- Move the notes on sources and how the site is built from the home page to About
- Follow the visitor's light or dark system setting
- Show a picture when a link to the site is shared
- Describe the dark theme, the phone menu, venues, empty counts and the share picture in the README
- Cut the abbreviated registration note from a venue too
- Name no address for the share card

## 1.18.0 — 2026-12-11

- Add most singles wins in the archive and unbeaten seasons to the records page
- List unbeaten league campaigns on the records page
- Add the archive in numbers to the records page
- Add reigns at number one to the records page
- Prefix the unbeaten-campaign test helpers so they cannot shadow others
- Say on the records page that its lists now draw on the ranking lists and league tables too

## 1.17.0 — 2026-12-11

- Group athletes and clubs under one menu item with a switch on their pages

## 1.16.0 — 2026-12-11

- Show the four soonest scheduled competitions on the home page

## 1.15.0 — 2026-12-11

- List scheduled competitions above the season's list on Competitions

## 1.14.3 — 2026-12-11

- Open the About page's coverage list on the current season and drop "All seasons" from its picker

## 1.14.2 — 2026-12-11

- Open the Competitions list on the current season and drop "All seasons" from its picker

## 1.14.1 — 2026-12-10

- Show one ranking category at a time, and stop repeating a chosen tab's category and date on every Athletes row

## 1.14.0 — 2026-12-10

- Show each athlete's club and wins–losses on the Rankings page, and name the category once instead of on every row
- Let the no-matches note wrap in a stacked ranking row

## 1.13.1 — 2026-12-10

- Name the date of the ranking lists once, in the Rankings page's date picker, and drop the date and the source link from every row

## 1.13.0 — 2026-12-10

- Add the official ranking lists of 30 November 2026 and take over those of 30 October as final

## 1.12.2 — 2026-12-10

- Show an athlete's club as the newest ranking list names it: the profile, the club pages and every other place the club appears now agree with each other and follow new lists

## 1.12.1 — 2026-12-10

- Say what an athlete's club label rests on: the profile names the ranking list it was read from, a club's athletes are no longer headed as a roster, and a past ranking list notes that its clubs are not those of its date

## 1.12.0 — 2026-12-10

- Show the athletes list as one long list: 200 at first, then "Load more" or "Show all", and Back from a profile returns to the same place
- Show a results grid on league pages: each club's home and away scores in one table, with its form on its latest fixture days
- Show an athlete's doubles partners on the profile: each pair's matches together and its wins–defeats, from the doubles whose four athletes are all identified
- Show an athlete's journey on the profile: the earliest records in the archive, the ranking categories and the clubs the athlete is listed with, and milestones such as the 100th singles match
- Compare ranking curves: the official rankings of up to five athletes on one chart, opened from a profile or from head to head and shared as a link
- Show the archive's records on a page of their own: most singles wins in a season, longest runs of match days without a defeat, most wins in matches that went to the final game and most wins from 0–2 down

## 1.11.1 — 2026-12-10

- Keep the keyboard in the list of those you follow: stopping from a row moves focus to the next row instead of the top of the page

## 1.11.0 — 2026-12-10

- Follow athletes and clubs: a star on their pages and a strip of their latest results on the home page, kept in your browser only

## 1.10.0 — 2026-12-10

- Show an athlete's form on the profile: the latest match days and the runs of days without a defeat

## 1.9.0 — 2026-12-10

- Open the home page with the latest week of play and each ranking list's biggest climbers

## 1.8.2 — 2026-12-07

- Refresh results through 2026-12-06: 89663 singles, 19 competitions checked

## 1.8.1 — 2026-12-05

- Back up the source pages after each weekly run, as checked archives in a chosen folder
- Document the backup of the source pages

## 1.8.0 — 2026-12-05

- Refuse any state that lost or changed what a release published
- Stop a cycle that looks like a fault at the source instead of publishing it
- Add a pause switch for the scheduled update
- Put a release back automatically when the public site shows less after it
- Test the weekly update's recovery end to end, offline
- Add the project's rules for working on it and a runbook for update incidents
- Document the update's guard rails, the pause switch and rollback.py
- Name the release that first carries totals correctly
- Show the cycle's log and state when a recovery scenario fails
- Tell a cycle's plan from the last one's when both start in the same second
- Test the automatic rollback end to end: put back, paused, then held for a release
- Say which ranking lists can still be corrected and when an accepted change may go

## 1.7.1 — 2026-12-05

- Follow the source's live latest ranking list instead of treating it as final
- Make the unattended update recover by itself and isolate what fails
- Finish a committed cycle instead of dropping it, and keep alarms for what needs a person
- Give the watchdog a heartbeat to read from the moment it is installed

## 1.7.0 — 2026-12-05

- Keep a visit-counter check from failing by chance
- Show the number of visits in the footer

## 1.6.0 — 2026-12-05

- Count visits to the published site with GoatCounter

## 1.5.8 — 2026-12-04

- End the unattended update as stopped for review when a ranking list was rejected

## 1.5.7 — 2026-12-04

- Stop a ranking import when the source cannot be read, and list a rejected snapshot once
- Refuse a standings update without a named league before any league is read
- Treat a cached response that cannot be read as missing evidence instead of failing with a file error
- Record a bracket link without a series number as an issue instead of failing the whole competition

## 1.5.6 — 2026-12-04

- Link the website, the offline edition and the TTScore source at the top of the README
- Raise Python test coverage from 71% to 97% with tests for the collector, the importers and the release tooling

## 1.5.5 — 2026-12-04

- Measure test coverage in the checks and show it on README badges

## 1.5.4 — 2026-12-02

- Refresh results through 2026-12-01: 89663 singles, 20 competitions checked

## 1.5.3 — 2026-12-02

- Name the capture folder in full when it lies outside the checkout

## 1.5.2 — 2026-12-02

- Let the weekly update run and report without anyone starting it
- Make sure an unattended update always runs the current scripts

## 1.5.1 — 2026-11-30

- Check for new results cheaply and update the site in one command
- Refresh results through 2026-11-29: 89663 singles, 20 competitions checked

## 1.5.0 — 2026-11-26

- Show how far each athlete moved since the previous ranking list

## 1.4.0 — 2026-11-26

- Publish reviewed source errors in ranking lists without the wrong club
- Add the 30 October 2026 rankings for the six women's categories
- Choose the athlete list by category tab and by year and month

## 1.3.2 — 2026-11-26

- Let the ranking import replace a snapshot the source has corrected
- Take over the source's correction of the 30 October men's ranking

## 1.3.1 — 2026-11-24

- Move older rankings off the "latest" request before asking for it again
- Add the 30 October 2026 official rankings for six categories

## 1.3.0 — 2026-11-23

- Add refresh cycles for competitions still in progress
- Add a privacy notice to About that covers the feedback form
- Keep the leading space of git status lines when staging a refresh
- Refresh results through 2026-11-22: 88916 singles, 19 competitions checked

## 1.2.0 — 2026-11-23

- Add a feedback form that emails visitors' suggestions

## 1.1.0 — 2026-11-21

- Merge reviewed duplicate identities and make head to head searchable
- Open Players on the men's list and order all athletes by ranking

## 1.0.0 — 2026-11-21

- First versioned release.
