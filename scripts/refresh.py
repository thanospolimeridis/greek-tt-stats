#!/usr/bin/env python3
"""Refresh the archive: check again the competitions that were still open and add new ones.

The archive collector checks each competition once. A refresh is one more cycle on
top of it. The public listing is read again; competitions that were in progress at
their last check, ones that finished lately, and newly listed ones that have started,
are queued in a new frozen plan; and their pages are fetched into the cycle's own
cache folder, so earlier source evidence is never overwritten. The usual release audit
and offline replay then run, with the plan naming the only things a refresh may change.
Official rankings and league standings are refreshed in the same pass, and the result is staged on
`develop`. Publishing stays a separate, deliberate release (README, "Releases and
versions"); scripts/update_site.py runs a cycle and, when asked to, that release.

A cycle that finds nothing new writes nothing: no result, table, listing or ranking
differs from what is published, so the plan is put back and the cycle is dropped.
An open league costs little when nothing was played: the sheets of its published
fixtures are carried forward.

One item that cannot be taken over never holds the rest back. A competition that
cannot be read, or whose published result the source changed, stays exactly as
archived; so does a ranking list or a league table that cannot be read, and a
competition that left the public listing. Each is reported at the end of the cycle.

    python3 scripts/refresh.py                 what a refresh would queue; makes no requests
    python3 scripts/refresh.py run             one cycle through yesterday, staged on develop
    python3 scripts/refresh.py run --as-of 2026-11-29 --no-stage
    python3 scripts/refresh.py run --always    stage the cycle even when nothing is new
    python3 scripts/refresh.py rehearse        a whole cycle offline in a scratch folder; changes nothing

A cycle lives in capture/refresh/<cutoff>/. Stopping is safe at any point: run the
same command again and it resumes. This file is outside batch_import.adapter_hash().
"""
import argparse
import contextlib
import csv
import datetime as dt
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from zoneinfo import ZoneInfo

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
from batch_import import atomic_json, batch_coverage, catalog_fingerprint, plan_digest  # noqa: E402
from historical import History, restore_base  # noqa: E402
from import_csv import ROOT, TYPES, DataError  # noqa: E402
from ttscore import BASE, Client, Importer, digest, options  # noqa: E402


def capture_root():
    """Where the raw source responses live: capture/ of the main checkout.

    The folder is Git-ignored and far too large to copy, so a worktree uses the one
    of the checkout it belongs to. GREEK_TT_CAPTURE names another place.
    """
    named = os.environ.get('GREEK_TT_CAPTURE')
    if named:
        return Path(named)
    if not (ROOT/'capture').exists():
        common = subprocess.run(['git', 'rev-parse', '--path-format=absolute', '--git-common-dir'],
                                cwd=ROOT, text=True, capture_output=True)
        shared = Path(common.stdout.strip()).parent/'capture' if common.returncode == 0 and common.stdout.strip() else None
        if shared and shared.exists():
            return shared
    return ROOT/'capture'


CAPTURE = capture_root()
CYCLES = CAPTURE/'refresh'
FIRST_CACHE = CAPTURE/'ttscore'
REMOTE = 'https://github.com/thanospolimeridis/greek-tt-stats.git'
STAGING_BRANCH = 'develop'
VALIDATION = 'Validate archive'
BUNDLE = tuple(f'{kind}.csv' for kind in TYPES)+('provenance.json',)
# More than this in one cycle looks like a fault at the source, not news: the cycle stops before
# anything is written, and a person decides (refresh.py run --allow-large-change if it is real).
MAX_DELISTED = 3        # competitions gone from the public listing at once
MAX_NEW_RESULTS = 5000  # new singles, doubles and team fixtures together (the busiest week so far added 806)
# A finished competition is checked again until this many days after its last day: results can go up late.
RECHECK_DAYS = 28
# Coverage scope of a finished competition that is due another check. A complete check replaces it.
RECHECK_DUE = 'recheck_due'
# source_status of a competition listed by one of the federation's earlier accounts (scripts/import_earlier_seasons.py).
# The present account never listed it, so its absence there is not news.
EARLIER_ACCOUNT = 'listed_by_earlier_account'
LABELS = {'matches': 'singles', 'doubles': 'doubles', 'fixtures': 'team fixtures', 'players': 'athletes', 'clubs': 'clubs', 'events': 'competitions'}
LISTING_FIELDS = ('name', 'season', 'start_date', 'end_date', 'region', 'source_url', 'source_id', 'source_status')
# What a refresh may change in the repository; anything else stops the staging step.
STAGED_PATHS = ('README.md', 'data/import-plan.json', 'imports/provenance.json', *(f'imports/{kind}.csv' for kind in TYPES))
STAGED_FOLDERS = ('imports/ranking-history/', 'imports/standings/')


def number(ident):
    return int(ident.removeprefix('ttscore-'))


def now_utc():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')


def yesterday():
    """Default cutoff: results entered during a match day can still be incomplete."""
    return (dt.datetime.now(ZoneInfo('Europe/Athens')).date()-dt.timedelta(days=1)).isoformat()


def say(text):
    print(text, flush=True)


class SourceUnavailable(DataError):
    """The source or the network did not answer: nothing is wrong with the data, and a later try may work."""


def shown(path):
    """A path as messages name it: from the checkout when it is inside it, else in full.

    The capture folder of a worktree belongs to its main checkout, outside the worktree.
    """
    try:
        return path.relative_to(ROOT)
    except ValueError:
        return path


def copy_bundle(source, target):
    target.mkdir(parents=True, exist_ok=True)
    for name in BUNDLE:
        shutil.copyfile(source/name, target/name)


def same_bundle(first, second):
    return all((first/name).read_bytes() == (second/name).read_bytes() for name in BUNDLE)


def recheck_due(row, record, as_of, current):
    """Whether a competition already checked as finished is checked again, because results can go up late.

    It is while its last day is at most RECHECK_DAYS before the cutoff. One that showed no
    result at all is asked for the rest of its season. So is one whose listed dates moved
    since, so that it is under way again.
    """
    end, start = row.get('end_date') or '', row.get('start_date') or ''
    if not end or start > as_of:
        return False
    if (dt.date.fromisoformat(as_of)-dt.date.fromisoformat(end)).days <= RECHECK_DAYS:
        return True
    return row['season'] == current and not any(record.get(field) for field in ('singles', 'doubles', 'fixtures'))


def apply_catalog(baseline, target, client, as_of):
    """Write the baseline with the public listing as it is now; return what the listing changed.

    New competitions are added and changed listing fields are taken over, each recorded
    for the plan. A competition that is no longer listed is kept exactly as archived and
    recorded as delisted: what becomes of it is a person's decision, and the rest of the
    refresh does not wait for it. One that came from an earlier account of the federation
    was never in this listing, and is left alone.

    The coverage record of a finished competition that is due another check is marked
    (RECHECK_DUE): the collector, the audit and the replay take a record without a scope
    as checked, and would pass over it. A complete check writes a new record; one that is
    set aside keeps the mark, and is asked for again by the next cycle.
    """
    base = History(client)
    restore_base(base, baseline)
    listing = Importer(client)
    listing.catalog()
    known, listed = base.data['events'], listing.data['events']
    changes = {'added': [], 'changed': []}
    missing = sorted((ident for ident in set(known)-set(listed) if known[ident].get('source_status') != EARLIER_ACCOUNT), key=number)
    if missing:
        changes['delisted'] = [str(number(ident)) for ident in missing]
    for ident in sorted(listed, key=number):
        row = {field: value for field, value in listed[ident].items() if value != ''}
        if ident not in known:
            known[ident] = row
            changes['added'].append(str(number(ident)))
            continue
        for field in LISTING_FIELDS:
            old, new = known[ident].get(field, ''), row.get(field, '')
            if old != new:
                changes['changed'].append({'event': str(number(ident)), 'field': field, 'from': old, 'to': new})
                if new:
                    known[ident][field] = new
                else:
                    del known[ident][field]
    base.coverage['event_catalog'] = listing.coverage['event_catalog']
    current = max(row['season'] for row in known.values())
    for ident, record in base.coverage.get('events', {}).items():
        if 'scope' not in record and 'ttscore-'+ident not in missing and recheck_due(known['ttscore-'+ident], record, as_of, current):
            record['scope'] = RECHECK_DUE
    with contextlib.redirect_stdout(io.StringIO()):
        base.export(target)
    return changes


def accepted_changes(path):
    """Result records a reviewer has let follow the source, from data/accepted-source-changes.json.

    A cycle sets aside a competition whose published result the source changed or no
    longer shows. The ids listed here are put into every cycle's plan, where the
    collector and the audit let exactly those records be replaced or removed.
    """
    if not path.exists():
        return []
    spec = json.loads(path.read_text(encoding='utf-8'))
    records = spec.get('records') if isinstance(spec, dict) else None
    if spec.get('version') != 1 or not isinstance(records, list) or not all(isinstance(r, dict) and r.get('id') for r in records):
        raise DataError(f'{path.name}: expected version 1 and a list of records, each with an id')
    return sorted({r['id'] for r in records})


def refresh_plan(base, as_of, created_at, changes, previous=None, accepted=()):
    """Queue what a refresh has to look at, from the listing and the archive's own coverage.

    - never checked and finished: a normal, complete check;
    - never checked, started and still running (or undated): the results available so far;
    - checked while open: checked again, complete if it has finished since. An undated
      listing from an earlier season is left alone, as nothing new is expected there;
    - checked as finished: checked again while results may still go up late (recheck_due),
      then never again;
    - not started by the cutoff: deferred, with the reason.
    """
    with (base/'events.csv').open(encoding='utf-8', newline='') as source:
        rows = list(csv.DictReader(source))
    coverage = json.loads((base/'provenance.json').read_text(encoding='utf-8'))['coverage']
    records = coverage.get('events', {})
    legacy = set(coverage.get('leagues', {}))-set(records)  # the first league, imported before batches existed
    current = max(row['season'] for row in rows)
    delisted = set(changes.get('delisted') or [])
    queue, deferred = [], []
    for row in sorted(rows, key=lambda r: (r.get('end_date') or '9999', number(r['id']))):
        ident = str(number(row['id']))
        end, start = row.get('end_date') or '', row.get('start_date') or ''
        item = {'event': ident, 'season': row['season'], 'end_date': end}
        if ident in delisted:
            # Its pages may be gone with the listing: nothing is asked of it until a person has looked.
            if records.get(ident, {}).get('scope') in ('available_results', RECHECK_DUE) or (ident not in records and ident not in legacy):
                deferred.append({**item, 'reason': 'no_longer_listed'})
            continue
        finished = bool(end) and end < as_of
        partial = {**item, 'scope': 'available_results', 'date_status': 'ongoing' if end else 'undated'}
        record = records.get(ident)
        if record is None:
            if ident in legacy:
                continue
            if finished:
                queue.append(item)
            elif not start or start <= as_of:
                queue.append(partial)
            else:
                deferred.append({**item, 'reason': 'not_started_by_cutoff'})
        elif record.get('scope') == 'available_results':
            if finished:
                queue.append({**item, 'recheck': True})
            elif end or row['season'] == current:
                queue.append({**partial, 'recheck': True})
        elif record.get('scope') == RECHECK_DUE or recheck_due(row, record, as_of, current):
            queue.append({**(item if finished else partial), 'recheck': True, 'late': True})
    return {'schema_version': 3, 'kind': 'refresh', 'as_of': as_of, 'created_at': created_at,
            'catalog_sha256': catalog_fingerprint(base/'events.csv'),
            'previous_plan_sha256': plan_digest(previous) if previous else None,
            'catalog_changes': changes, 'accepted_source_changes': list(accepted),
            'queue': queue, 'deferred': deferred, 'include_available_results': True, 'historical_complete': False}


def request_key(path, form=None):
    request = {'url': BASE+path, 'method': 'POST' if form is not None else 'GET', 'form': form}
    return digest(json.dumps(request, sort_keys=True).encode())


def sheet_key(game):
    return request_key(f'/admin/ajax/team_games.php?game={game}&customer=24')


def detail_key(game):
    return request_key(f'/game-team.php?game={game}&customer=24')


def survey(plan, base, client):
    """Read the pages of every league that is checked again, before the collector does.

    These are the pages the collector reads first anyway: a league's categories, each
    category's table and each group's fixture list. The collector then finds them in
    the cycle's cache. Each one is compared with the response the archive publishes
    for the same request, which tells two things without a further request:

    - quiet: the games of leagues in which every fixture list is byte for byte what it
      was. No fixture was added, played, rescheduled or corrected there, so the league
      asks for no new sheet, and the page that shows its sheets are public can be
      carried forward (see seed_sheets);
    - tables: the leagues with a table that changed, whose standings need reading again.
    """
    manifest = json.loads((base/'provenance.json').read_text(encoding='utf-8'))
    published, leagues = manifest['requests'], manifest['coverage'].get('leagues', {})
    same = lambda key: published.get(key, {}).get('sha256') == client.records[key]['sha256']  # noqa: E731
    found = {'leagues': 0, 'lists': 0, 'changed_lists': 0, 'quiet': [], 'tables': []}
    for item in plan['queue']:
        event = item['event']
        if not item.get('recheck') or event not in leagues:
            continue
        lists, changed_table = [], False
        try:
            page, _ = client.get(f'/tournament_groups_league.php?event={event}&customer=24')
            for category, _ in options(page, 'agecategoryid_league'):
                table, key = client.get('/tournament_groups_league.php',
                                        {'event': event, 'customer': '24', 'getStats': '1', 'agecategoryid_league': category})
                changed_table = changed_table or not same(key)
                for group in sorted(set(re.findall(r"loadSchedule\('(\d+)'", table))):
                    body, key = client.get(f'/tournament_groups_league.php?group={group}&customer=24')
                    lists.append((same(key), re.findall(r'id="game-(\d+)"', body)))
        except (DataError, OSError):
            # A league whose pages cannot be read gets no shortcut. The collector meets the
            # same page and sets the league aside, without holding up the others.
            continue
        found['leagues'] += 1
        if changed_table:
            found['tables'].append(event)
        found['lists'] += len(lists)
        found['changed_lists'] += sum(not unchanged for unchanged, _ in lists)
        if lists and all(unchanged for unchanged, _ in lists):
            found['quiet'] += [game for _, games in lists for game in games]
    return found


def seed_sheets(plan, base, cache, older, quiet=()):
    """Carry forward the match sheets that cannot have changed.

    A competition checked again asks for every fixture's sheet. Copied into this cycle's
    cache with their original retrieval record, so that only the listing pages and new
    fixtures cost a request, are:

    - the sheets behind fixtures the archive already publishes;
    - for a league in which no fixture list changed (quiet, from survey), the page that
      shows its sheets are public.

    The sheet of a fixture that is listed as played and not published is always read
    again: it may have been half entered the last time. A correction the source makes
    later to a published sheet, without touching the fixture list, is not seen this
    way; --recheck-sheets fetches them all again.
    """
    rechecked = {'ttscore-'+item['event'] for item in plan['queue'] if item.get('recheck')}
    published = json.loads((base/'provenance.json').read_text(encoding='utf-8'))['requests']
    cache.mkdir(parents=True, exist_ok=True)
    wanted = []
    with (base/'fixtures.csv').open(encoding='utf-8', newline='') as source:
        for row in csv.DictReader(source):
            if row['event_id'] in rechecked:
                wanted.append(sheet_key(row['id'].removeprefix('ttscore-game-')))
    wanted += [detail_key(game) for game in quiet]
    copied = 0
    for key in dict.fromkeys(wanted):
        if key not in published or (cache/f'{key}.json').exists():
            continue
        for folder in older:
            record = folder/f'{key}.json'
            if record.exists() and json.loads(record.read_text()) == published[key]:
                shutil.copyfile(folder/f'{key}.body', cache/f'{key}.body')
                shutil.copyfile(record, cache/f'{key}.json')
                copied += 1
                break
    return copied


class Cycle:
    """Where one refresh keeps its work, and which published inputs it updates."""

    def __init__(self, as_of, *, folder=None, destination=None, readme=None, plan_path=None, releases=None,
                 first_cache=None, cycles=None, pause=None, clock=now_utc):
        self.as_of = as_of
        self.cycles = cycles or CYCLES
        self.folder = folder or self.cycles/as_of
        self.destination = destination or ROOT/'imports'
        self.readme = readme or ROOT/'README.md'
        self.plan_path = plan_path or ROOT/'data'/'import-plan.json'
        self.releases = releases or self.folder/'releases'
        self.first_cache = first_cache or FIRST_CACHE
        self.pause = pause or CAPTURE/'pause-import'  # the collector stops before its next competition while this exists
        self.accepted = (destination.parent if destination else ROOT)/'data'/'accepted-source-changes.json'
        self.clock = clock
        self.baseline, self.base, self.cache, self.staged, self.checkpoints = (
            self.folder/name for name in ('baseline', 'base', 'cache', 'staged', 'checkpoints'))
        self.state, self.note, self.log = self.folder/'state.json', self.folder/'cycle.json', self.folder/'refresh.log'
        self.earlier_plan = self.folder/'earlier-plan.json'  # what the plan file held before this cycle replaced it
        self.found = None  # what survey() saw, once collect() has run
        self.set_aside = []  # competitions the collector left as archived: {'event', 'reason'}

    def older_caches(self):
        """Every other cache folder: the archive's first one and those of earlier cycles."""
        others = sorted(path for path in self.cycles.glob('*/cache') if path != self.cache)
        return [*reversed(others), self.first_cache]

    def run(self, *command):
        """Run a project script, appending its output to the cycle log; return what it printed."""
        with self.log.open('a') as log:
            log.write(f"\n$ {' '.join(str(part) for part in command)}\n")
            log.flush()
            result = subprocess.run([sys.executable, *map(str, command)], cwd=ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            log.write(result.stderr)
            log.write(result.stdout)
        if result.returncode:
            # The last line a failed step printed is its reason; the whole output is in the log.
            said = [line for line in (result.stderr+result.stdout).strip().splitlines() if line.strip()]
            raise DataError(f"{Path(str(command[0])).name} failed: {(said[-1] if said else 'no message')[:300]} (see {self.log})")
        return result.stdout


def prepare(cycle, offline=False):
    """Freeze the baseline, read the listing again and write the cycle's plan. Returns the plan."""
    if cycle.note.exists():
        note = json.loads(cycle.note.read_text())
    else:
        published = json.loads((cycle.destination/'provenance.json').read_text(encoding='utf-8'))['coverage']
        checked_through = published.get('batch', {}).get('as_of', '')
        if cycle.as_of <= checked_through:
            raise DataError(f'The archive is already checked through {checked_through}; choose a later --as-of')
        cycle.folder.mkdir(parents=True, exist_ok=True)
        if cycle.plan_path.exists():
            shutil.copyfile(cycle.plan_path, cycle.earlier_plan)
        copy_bundle(cycle.destination, cycle.baseline)
        note = {'as_of': cycle.as_of, 'created_at': cycle.clock()}
        atomic_json(cycle.note, note)
    if not (cycle.base/'provenance.json').exists():
        with tempfile.TemporaryDirectory(dir=cycle.folder) as tmp:
            note['catalog_changes'] = apply_catalog(cycle.baseline, Path(tmp)/'base', Client(cycle.cache, offline), cycle.as_of)
            (Path(tmp)/'base').rename(cycle.base)
        atomic_json(cycle.note, note)
    plan = json.loads(cycle.plan_path.read_text(encoding='utf-8')) if cycle.plan_path.exists() else None
    # The plan is this cycle's own when it has the cycle's start and cutoff: a start alone has whole seconds, and the
    # cycle before may have made its plan in the same second.
    if not (plan and plan.get('kind') == 'refresh' and plan.get('created_at') == note['created_at'] and plan.get('as_of') == cycle.as_of):
        plan = refresh_plan(cycle.base, cycle.as_of, note['created_at'], note['catalog_changes'], plan, accepted_changes(cycle.accepted))
        atomic_json(cycle.plan_path, plan)
    return plan


def verify_base(cycle):
    """The listing step must reproduce from the cycle's cache alone, like every other step."""
    with tempfile.TemporaryDirectory(dir=cycle.folder) as tmp:
        apply_catalog(cycle.baseline, Path(tmp)/'base', Client(cycle.cache, offline=True), cycle.as_of)
        if not same_bundle(Path(tmp)/'base', cycle.base):
            raise DataError('The refreshed listing does not replay from its cached responses')


def collect(cycle, plan, *, offline=False, recheck_sheets=False, retries=3, retry_wait=10):
    """Check every queued competition. Returns how many published match sheets were carried forward."""
    from continue_archive import transient_failure
    seeded = 0
    if not recheck_sheets:
        cycle.found = survey(plan, cycle.base, Client(cycle.cache, offline))
        seeded = seed_sheets(plan, cycle.base, cycle.cache, cycle.older_caches(), cycle.found['quiet'])
    if not plan['queue']:
        # Nothing open and nothing new: the archive with the refreshed listing is the result.
        archive = History(Client(cycle.cache, offline=True))
        restore_base(archive, cycle.base)
        batch_coverage(archive, plan)
        with contextlib.redirect_stdout(io.StringIO()):
            archive.export(cycle.staged)
        return seeded
    command = [SCRIPTS/'batch_import.py', '--base', cycle.base, '--output', cycle.staged, '--plan', cycle.plan_path,
               '--cache', cycle.cache, '--checkpoint-dir', cycle.checkpoints, '--state', cycle.state, '--as-of', cycle.as_of,
               '--stop-file', cycle.pause, '--keep-going']
    if offline:
        command.append('--offline')
    aside = []
    for attempt in range(retries+1):
        offset = cycle.log.stat().st_size if cycle.log.exists() else 0
        with cycle.log.open('a') as log:
            code = subprocess.run([sys.executable, *map(str, command)], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT).returncode
        if code:
            with cycle.log.open('rb') as log:
                log.seek(offset)
                text = log.read().decode('utf-8', 'replace')
            if attempt == retries or not transient_failure(text):
                raise DataError(f'The collector stopped; completed competitions are kept. See {cycle.log}')
        else:
            # One competition that cannot be read or merged does not hold up the others: the
            # collector leaves it as archived and says why. Those the source merely did not
            # answer for are asked again; a competition that is checked is never asked twice.
            aside = json.loads(cycle.state.read_text()).get('set_aside', [])
            if attempt == retries or not any(transient_failure(item.get('detail', '')) for item in aside):
                break
        say(f'  The source did not answer; trying again in {retry_wait:g} minutes ({attempt+1}/{retries}).')
        time.sleep(retry_wait*60)
    state = json.loads(cycle.state.read_text())
    if state['state'] != 'batch_finished' or state['coverage']['pending'] != len(aside):
        raise DataError(f"The collector stopped with {state['coverage']['pending']} competition(s) still queued "
                        '(a pause file?); run the refresh again to continue')
    unanswered = [item for item in aside if transient_failure(item.get('detail', ''))]
    if aside and len(unanswered) == len(plan['queue']):
        raise SourceUnavailable(f'The source did not answer for any of the {len(aside)} queued competition(s)')
    cycle.set_aside = [{'event': item['event'], 'reason': 'the source did not answer' if item in unanswered
                        else (item.get('detail') or '').strip().splitlines()[-1][:200] if item['reason'] == 'could not be read' and item.get('detail')
                        else item['reason']} for item in aside]
    return seeded


def tidy(cycle):
    """Drop the bulky working copies of a finished cycle; keep its evidence.

    The cache (the source responses), the plan, the audit report and the log stay. The
    baseline, the staged archive and the checkpoints are copies that Git history and an
    offline replay can produce again.
    """
    shutil.copyfile(cycle.plan_path, cycle.folder/'plan.json')
    cycle.earlier_plan.unlink(missing_ok=True)
    for report in cycle.releases.glob('*/audit.json'):
        shutil.copyfile(report, cycle.folder/'audit.json')
    for folder in (cycle.baseline, cycle.base, cycle.staged, cycle.checkpoints, cycle.releases):
        shutil.rmtree(folder, ignore_errors=True)


def fetched(cycle):
    """Responses retrieved during this cycle (carried-forward sheets keep their earlier date)."""
    started = json.loads(cycle.note.read_text())['created_at']
    return sum(json.loads(path.read_text())['retrieved_at'] >= started for path in cycle.cache.glob('*.json'))


def release(cycle):
    """Audit and replay the staged archive offline, then promote it into the published inputs."""
    verify_base(cycle)
    output = cycle.run(SCRIPTS/'release_batch.py', '--input', cycle.staged, '--baseline', cycle.base, '--plan', cycle.plan_path,
                       '--cache', cycle.cache, *cycle.older_caches(), '--releases', cycle.releases,
                       '--destination', cycle.destination, '--readme', cycle.readme, '--promote',
                       *(['--allow-pending'] if cycle.set_aside else []))
    return json.loads(output.strip().splitlines()[-1])


def refresh_rankings(cycle, offline=False, check=False):
    """Bring the official rankings up to date; with check, only work out what would change.

    New dates are added. The source's newest list is a live view, so the one the
    archive holds is read again and replaced when it differs, and its dated version
    is taken over once a newer date exists (import_rankings.py --follow-latest).
    Returns the importer's summary. A check and the import that follows it read the
    same cached responses, so the source is asked once.
    """
    history = cycle.destination/'ranking-history'
    manifest = json.loads((history/'provenance.json').read_text(encoding='utf-8'))
    categories = sorted({r['request']['form']['agecategoryid'] for r in manifest['requests'].values()
                         if (r['request'].get('form') or {}).get('agecategoryid')}, key=int)
    latest = max(s['date'] for s in manifest['coverage']['rankings'])
    command = [SCRIPTS/'import_rankings.py', '--imports', cycle.destination, '--history', history,
               '--cache', cycle.folder/'rankings-cache', '--since', latest, '--follow-latest']
    for category in categories:
        command += ['--category', category]
    if check:
        command.append('--check')
    if offline:
        command.append('--offline')
    return json.loads(cycle.run(*command).strip().splitlines()[-1])


def ranking_text(result):
    text = f"{result['snapshots_added']} new list(s)"
    if result.get('updated'):
        text += f", {len(result['updated'])} held list(s) updated from the source"
    if result['rejected']:
        text += f", {result['rejected']} REJECTED"
    if result.get('unknown_clubs'):
        text += f"; club(s) the archive does not know: {', '.join(result['unknown_clubs'])}"
    return text


def refresh_standings(cycle, plan, folder=None):
    """Read the league tables again from the pages this cycle already fetched. No requests.

    Returns how many leagues were read and the tables that could not be (league,
    category and reason); such a table keeps the rows it had.
    """
    leagues = json.loads((cycle.destination/'provenance.json').read_text(encoding='utf-8'))['coverage'].get('leagues', {})
    aside = {item['event'] for item in cycle.set_aside}
    events = [item['event'] for item in plan['queue'] if item['event'] in leagues and item['event'] not in aside]
    if not events:
        return 0, []
    command = [SCRIPTS/'import_standings.py', '--imports', cycle.destination, '--output', folder or cycle.destination/'standings',
               '--cache', cycle.cache, '--offline', '--update']
    for event in events:
        command += ['--event', event]
    result = json.loads(cycle.run(*command).strip().splitlines()[-1])
    return len(events), result.get('rejected_tables', [])


def unusual(cycle, plan):
    """What makes this cycle look like a fault at the source rather than news, in sentences; empty when nothing does."""
    found = []
    delisted = (plan.get('catalog_changes') or {}).get('delisted') or []
    if len(delisted) > MAX_DELISTED:
        found.append(f"{len(delisted)} competitions left the source's public listing at once (first {delisted[0]})")
    added = 0
    for kind in ('matches', 'doubles', 'fixtures'):
        if (cycle.base/f'{kind}.csv').read_bytes() != (cycle.staged/f'{kind}.csv').read_bytes():
            added += len(set(table_rows(cycle.staged/f'{kind}.csv'))-set(table_rows(cycle.base/f'{kind}.csv')))
    if added > MAX_NEW_RESULTS:
        found.append(f'{added} new results in one cycle')
    return found


def table_rows(path):
    """A table by row id, without empty cells: a column that is empty throughout may be left out of a file."""
    with path.open(encoding='utf-8', newline='') as source:
        return {row['id']: {field: value for field, value in row.items() if value != ''} for row in csv.DictReader(source)}


def whats_new(cycle, plan, ranking=None):
    """What this cycle found that the published archive does not show yet, in words; empty for nothing.

    Results are compared as the collector left them with the archive it started from,
    row by row in every table, so "nothing new" is exact and not inferred from page
    changes.
    """
    news = []
    changes = plan.get('catalog_changes') or {}
    if changes.get('added'):
        news.append(f"{len(changes['added'])} new listing(s)")
    if changes.get('changed'):
        news.append(f"{len(changes['changed'])} changed listing field(s)")
    for kind in ('matches', 'doubles', 'fixtures', 'players', 'clubs', 'events'):
        if (cycle.base/f'{kind}.csv').read_bytes() == (cycle.staged/f'{kind}.csv').read_bytes():
            continue
        before, after = table_rows(cycle.base/f'{kind}.csv'), table_rows(cycle.staged/f'{kind}.csv')
        if before != after:
            added = len(set(after)-set(before))
            news.append(f'{added} new {LABELS[kind]}' if added else f'changed {LABELS[kind]}')
    # A competition that finished since its last check is settled by a complete check. One checked
    # as finished before is only news when it brings results, which the tables above show.
    completed = [item for item in plan['queue'] if item.get('recheck') and not item.get('late') and item.get('scope') != 'available_results']
    if completed:
        news.append(f'{len(completed)} competition(s) finished')
    tables = (cycle.found or {}).get('tables') or []
    if tables:
        news.append(f'standings of {len(tables)} league(s)')
    if ranking and ranking.get('snapshots_added'):
        news.append(f"{ranking['snapshots_added']} new official ranking list(s)")
    if ranking and ranking.get('updated'):
        news.append(f"{len(ranking['updated'])} official ranking list(s) updated at the source")
    return news


def abandon(cycle, checked):
    """Drop a cycle that found nothing: the plan file is put back and no working copy stays.

    One line in capture/refresh/checks.log records that the source was checked.
    """
    if cycle.earlier_plan.exists():
        shutil.copyfile(cycle.earlier_plan, cycle.plan_path)
    with (cycle.cycles/'checks.log').open('a', encoding='utf-8') as log:
        log.write(json.dumps({'as_of': cycle.as_of, 'checked_at': cycle.clock(), **checked}, ensure_ascii=False, sort_keys=True)+'\n')
    shutil.rmtree(cycle.folder)


# Seconds a Git command may take. A fetch or push that stalls must not hold the run, and its lock, for ever;
# one that runs out says "timed out", which the update counts as trouble with the network and tries again.
GIT_TIMEOUT = 600
GH_TIMEOUT = 120
# What gh prints when it is itself broken and only a person can mend it: signed out, or its sign-in refused.
# Anything else it says (GitHub or the network not answering, a message not seen before) is asked again later.
GH_BROKEN = re.compile(r'gh auth login|gh auth status|HTTP 401|Bad credentials|not logged in|authentication required|'
                       r'token (?:has )?(?:expired|is invalid)', re.I)
gh_said = ''  # what gh last said when it failed, for a run that gives up waiting
# What git push prints when the branch moved on GitHub since this checkout last fetched it.
MOVED = re.compile(r'\[rejected\]|non-fast-forward|fetch first|stale info')


def git(*args, timeout=GIT_TIMEOUT):
    try:
        result = subprocess.run(['git', *args], cwd=ROOT, text=True, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise DataError(f"git {' '.join(args)} failed: timed out after {timeout:g} seconds") from None
    if result.returncode:
        raise DataError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    # Only trailing whitespace: a `git status --porcelain` line for an unstaged change starts with a space.
    return result.stdout.rstrip()


def github_runs(commit, limit=20):
    """GitHub's workflow runs for a commit (dicts), or None when GitHub or the network did not answer this time.

    gh that is itself broken (not installed, signed out, refused) raises DataError, so that a run says so
    instead of waiting as if GitHub were only slow.
    """
    global gh_said
    command = ['gh', 'run', 'list', '--commit', commit, '--limit', str(limit), '--json', 'databaseId,name,status,conclusion']
    try:
        listing = subprocess.run(command, cwd=ROOT, text=True, capture_output=True, timeout=GH_TIMEOUT)
    except subprocess.TimeoutExpired:
        gh_said = f'no answer within {GH_TIMEOUT} seconds'
        return None
    except OSError as exc:
        raise DataError(f'The GitHub command line (gh) could not be started: {exc}') from None
    if listing.returncode:
        said = ((listing.stderr or '').strip().splitlines() or ['no message'])[-1]
        if GH_BROKEN.search(listing.stderr or ''):
            raise DataError(f'The GitHub command line (gh) failed: {said}. Check "gh auth status" on the Mac')
        gh_said = said
        return None
    try:
        runs = json.loads(listing.stdout or '[]')
    except ValueError:
        gh_said = 'an answer that is not JSON'
        return None
    gh_said = ''
    return runs if isinstance(runs, list) else None


def last_gh_said():
    """What gh last said when it failed, as a clause for a message; empty when it did not fail."""
    return f' (gh last said: {gh_said})' if gh_said else ''


def data_paths(paths):
    return {path for path in paths if path.startswith(('imports/', 'data/'))}


def shared_data(mine, base, upstream):
    """The data files (imports/, data/) that the results change and that newer work changed too since their base.

    Newer work on those may have changed the very data a cycle started from: the results are not placed on top
    of it, now or by a later run, and a person decides. Other files are left to Git, which stops on a conflict.
    """
    theirs = set(filter(None, git('diff', '--name-only', base, upstream).splitlines()))
    return sorted(data_paths(mine) & theirs)


def push_staged(paths, tries=3):
    """Push the results commit to the staging branch. Returns the commit that reached it.

    Another session may push to the branch while a cycle runs. The results are then placed on top of
    that work and pushed again, unless it changed data the results change too (shared_data).
    """
    upstream = f'origin/{STAGING_BRANCH}'
    for attempt in range(1, tries+1):
        try:
            git('push', 'origin', f'HEAD:{STAGING_BRANCH}')
            return git('rev-parse', 'HEAD')
        except DataError as exc:
            if not MOVED.search(str(exc)) or attempt == tries:
                raise
        git('fetch', 'origin', STAGING_BRANCH)
        try:
            git('merge-base', '--is-ancestor', 'HEAD~1', upstream)
        except DataError:
            raise DataError(f'{STAGING_BRANCH} on GitHub was rewritten while the cycle ran; the results are committed here, unpushed') from None
        both = shared_data(paths, 'HEAD~1', upstream)
        if both:
            raise DataError(f'Newer work reached {STAGING_BRANCH} while the cycle ran and changed data the results change too, '
                            f'first {both[0]}; the results are committed here, unpushed')
        say(f'  {STAGING_BRANCH} moved on GitHub while the cycle ran; the results are placed on top of the newer work.')
        try:
            git('rebase', upstream)
        except DataError:
            subprocess.run(['git', 'rebase', '--abort'], cwd=ROOT, capture_output=True)
            raise


def changed_paths():
    return [line[3:] for line in git('status', '--porcelain', '--untracked-files=all').splitlines()]


def unexpected(paths):
    return sorted(p for p in paths if p not in STAGED_PATHS and not p.startswith(STAGED_FOLDERS))


def check_checkout(resuming):
    """A refresh starts from the staging branch exactly, with nothing else in the working tree."""
    if git('remote', 'get-url', 'origin') != REMOTE:
        raise DataError('Remote changed')
    git('fetch', 'origin', STAGING_BRANCH)
    if git('rev-parse', 'HEAD') != git('rev-parse', f'origin/{STAGING_BRANCH}'):
        raise DataError(f'Run the refresh from a checkout at origin/{STAGING_BRANCH}, so its commit can be staged there')
    stray = unexpected(changed_paths()) if resuming else changed_paths()
    if stray:
        raise DataError(f'The working tree has other changes, first {stray[0]}; commit or set them aside before refreshing')


def stage(cycle, summary, wait_minutes=30):
    """Commit the refreshed inputs and push them to the staging branch. Nothing is published."""
    paths = changed_paths()
    if unexpected(paths):
        raise DataError(f'Unexpected paths changed, first {unexpected(paths)[0]}; nothing was committed')
    if not paths:
        say('  Nothing changed; no commit needed.')
        return None
    git('add', '--', *paths)
    git('commit', '-m', f"Refresh results through {cycle.as_of}: {summary['counts']['matches']} singles, "
                        f"{summary['checked']} competitions checked")
    commit = push_staged(paths)
    say(f'  Pushed {commit[:7]} to {STAGING_BRANCH}; waiting for "{VALIDATION}".')
    deadline = time.monotonic()+wait_minutes*60
    while time.monotonic() < deadline:
        runs = [r for r in github_runs(commit, 10) or [] if r.get('name') == VALIDATION]
        if any(r['status'] == 'completed' for r in runs):
            if any(r['conclusion'] != 'success' for r in runs):
                raise DataError(f'"{VALIDATION}" failed for {commit[:7]}; the commit is on {STAGING_BRANCH} and needs review')
            return commit
        time.sleep(20)
    # The commit is on the staging branch; only GitHub's answer is missing, and a later run can ask again.
    raise SourceUnavailable(f'GitHub did not finish "{VALIDATION}" for {commit[:7]} within {wait_minutes:g} minutes{last_gh_said()}')


def describe(plan):
    recheck = [x for x in plan['queue'] if x.get('recheck') and not x.get('late')]
    late = [x for x in plan['queue'] if x.get('late')]
    fresh = [x for x in plan['queue'] if not x.get('recheck')]
    waiting = [x for x in plan['deferred'] if x.get('reason') != 'no_longer_listed']
    lines = [f"  {len(recheck)} competition(s) checked before and still open at that time",
             f"  {len(late)} finished competition(s) checked again for late results",
             f"  {len(fresh)} competition(s) not checked yet",
             f"  {len(waiting)} listing(s) deferred: not started by {plan['as_of']}"]
    changes = plan.get('catalog_changes') or {}
    if changes.get('delisted'):
        lines.append(f"  No longer in the public listing, kept as archived: {', '.join(changes['delisted'])}")
    if changes.get('added'):
        lines.append(f"  New in the public listing: {', '.join(changes['added'])}")
    for change in changes.get('changed', []):
        lines.append(f"  Listing changed: {change['event']} {change['field']}: {change['from'] or '(empty)'} -> {change['to'] or '(empty)'}")
    return '\n'.join(lines)


def status(as_of):
    """What a refresh would queue from the listing as archived; reads nothing from the source."""
    imports = ROOT/'imports'
    coverage = json.loads((imports/'provenance.json').read_text(encoding='utf-8'))['coverage']
    plan = refresh_plan(imports, as_of, now_utc(), {'added': [], 'changed': []})
    checked = coverage.get('batch', {}).get('as_of', '')
    say(f"The archive is checked through {checked or 'an unknown date'}.")
    if as_of <= checked:
        say(f'The cutoff {as_of} is not later than that, so a refresh has nothing new to ask for yet. Still open:')
    else:
        say(f'A refresh through {as_of} would look at (before reading the public listing again):')
    say(describe(plan))
    cycles = sorted(path.name for path in CYCLES.glob('*') if (path/'cycle.json').exists())
    if cycles:
        say(f"Cycles on disk: {', '.join(cycles)}")


def restore_inputs():
    """Put the published inputs back as committed before a cycle that was cut short goes on.

    Whatever the earlier attempt left half written (a promotion, a ranking import, a
    temporary file) is undone, and every step after collecting is done again from the
    cycle's own folder. The plan file is left alone: a reviewer may have edited it.
    """
    git('checkout', 'HEAD', '--', 'README.md', 'imports')
    git('clean', '-fdq', '--', 'imports')


def no_loss(cycle):
    """What the promoted inputs lost or changed compared with the last release (scripts/check_no_loss.py).

    The same check CI makes, made here before anything is committed. It covers the
    published inputs of this checkout only; a cycle that promotes elsewhere (a test,
    a rehearsal) is checked by its own audit.
    """
    if cycle.destination != ROOT/'imports':
        return []
    import check_no_loss
    try:
        base = check_no_loss.last_release(root=ROOT, own=True)
    except check_no_loss.Unavailable:
        return []  # a checkout without release tags: CI makes the check before anything is published
    return check_no_loss.compare(check_no_loss.State(base, ROOT), check_no_loss.State(None, ROOT))


def issues(cycle, plan, rankings=None, problems=()):
    """What a person may need to know about this cycle; none of it held the refresh back.

    Each issue has a sentence, a key that stays the same from one cycle to the next,
    and a level: 'act' for what needs a person every time, 'once' for what needs telling
    the first time only, 'retry' for what matters only if it happens again, and 'info'.
    scripts/update_site.py decides from the level how loudly to report it.
    """
    found = []
    for item in cycle.set_aside:
        event, reason = item['event'], item['reason']
        if reason == 'the source did not answer':
            found.append({'key': f'unanswered:{event}', 'level': 'retry',
                          'text': f'Competition {event} could not be checked, because the source did not answer; it stays as archived.'})
        elif 'accepted_source_changes' in reason:
            found.append({'key': f'changed:{event}', 'level': 'act',
                          'text': f'Competition {event} stays as archived: {reason} Compare the records with the source first; to let '
                                  'them follow it, list their ids in data/accepted-source-changes.json, and the next run applies them.'})
        else:
            found.append({'key': f'unreadable:{event}', 'level': 'act',
                          'text': f'Competition {event} could not be checked and stays as archived: {reason}'})
    for event in (plan.get('catalog_changes') or {}).get('delisted') or []:
        found.append({'key': f'delisted:{event}', 'level': 'once',
                      'text': f"Competition {event} is no longer in the source's public listing; it is kept as archived."})
    for item in (rankings or {}).get('rejected_snapshots') or []:
        found.append({'key': f"ranking:{item['category']}:{item['date']}", 'level': 'once',
                      'text': f"Ranking list not taken over: {item['category']} {item['date']} ({item['reason']})."})
    for name, rows in ((rankings or {}).get('unknown_clubs') or {}).items():
        found.append({'key': f'club:{name}', 'level': 'info',
                      'text': f'Ranking rows left without a club, because the archive does not know the club {name} ({rows} row(s)).'})
    found.extend(problems)
    return found


def problem(key, text, level='act'):
    return {'key': key, 'level': level, 'text': text}


def run(args):
    cycle = Cycle(args.as_of)
    resuming = cycle.note.exists()
    if resuming and json.loads(cycle.note.read_text()).get('staged'):
        say(f'The refresh through {cycle.as_of} is already staged; choose a later --as-of for a new one.')
        return {'result': 'already_staged', 'as_of': cycle.as_of}
    if not args.no_stage:
        check_checkout(resuming)
        if resuming:
            restore_inputs()
    say(f"{'Resuming' if resuming else 'Starting'} the refresh through {cycle.as_of} in {shown(cycle.folder)}")
    plan = prepare(cycle, args.offline)
    say(describe(plan))
    collect(cycle, plan, offline=args.offline, recheck_sheets=args.recheck_sheets,
            retries=args.retries, retry_wait=args.retry_wait)
    requests = fetched(cycle)
    carried = sum(1 for _ in cycle.cache.glob('*.json'))-requests
    if cycle.found and cycle.found['leagues']:
        say(f"  {cycle.found['lists']} fixture list(s) of {cycle.found['leagues']} league(s) read: "
            f"{cycle.found['changed_lists']} changed since the last check.")
    say(f'  Results collected: {requests} source requests in this cycle, {carried} match sheets carried forward.')
    for item in cycle.set_aside:
        say(f"  Set aside, left as archived: competition {item['event']} ({item['reason']}).")
    # A step that fails for the rankings or the league tables is reported and tried again
    # next time; it never holds back results that are ready.
    rankings, problems = None, []
    if not args.no_rankings:
        try:
            rankings = refresh_rankings(cycle, args.offline, check=True)
        except DataError as exc:
            problems.append(problem('step:rankings', f'The official rankings could not be checked: {exc}'))
    news = whats_new(cycle, plan, rankings)
    odd = [] if getattr(args, 'allow_large_change', False) else unusual(cycle, plan)
    if odd:
        raise DataError('This cycle looks like a fault at the source, not news: '+'; '.join(odd)
                        + '. Nothing was written. If it is real, run: python3 scripts/refresh.py run --allow-large-change')
    promoted = (cycle.destination/'provenance.json').read_bytes() != (cycle.baseline/'provenance.json').read_bytes()
    if not news and not args.always and not promoted:
        found = issues(cycle, plan, rankings, problems)
        abandon(cycle, {'requests': requests, 'result': 'nothing new'})
        say(f'Nothing new at the source through {cycle.as_of}. Nothing was written; the archive stays as published.')
        return {'result': 'nothing_new', 'as_of': cycle.as_of, 'requests': requests, 'issues': found}
    say('  New: '+('; '.join(news) if news else 'nothing (staged because --always was given)')+'.')
    summary = release(cycle)
    counts = summary['counts']
    say(f"  Audited, replayed and promoted: {counts['matches']} singles, {counts['doubles']} doubles, {counts['fixtures']} fixtures.")
    if not args.no_rankings and not problems:
        try:
            rankings = refresh_rankings(cycle, args.offline)
            say('  Rankings: '+ranking_text(rankings))
        except DataError as exc:  # the importer writes nothing unless the whole folder validates
            problems.append(problem('step:rankings', f'The official rankings were left as they are: {exc}'))
    if not args.no_standings:
        try:
            leagues, rejected_tables = refresh_standings(cycle, plan)
            say(f'  Standings read again for {leagues} league(s).')
            problems += [problem(f"table:{r['event']}:{r['category']}", f"League table kept as it was: competition {r['event']}, "
                                 f"{r['category']} ({r['reason']}).", 'once') for r in rejected_tables]
        except DataError as exc:
            problems.append(problem('step:standings', f'The league tables were left as they are: {exc}'))
    say('  Rebuilding the site and running every check.')
    cycle.run(SCRIPTS/'check_reproducible_build.py')
    cycle.run('-m', 'unittest', 'discover', '-s', 'tests')
    with cycle.log.open('a') as log:
        if subprocess.run(['node', 'tests/smoke.js'], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT).returncode:
            raise DataError(f'The frontend checks failed; see {cycle.log}')
    lost = no_loss(cycle)
    if lost:
        raise DataError(f'The refreshed archive would lose or change what a release published: {lost[0]}'
                        + (f' (and {len(lost)-1} more)' if len(lost) > 1 else '')+'; nothing was staged')
    found = issues(cycle, plan, rankings, problems)
    if args.no_stage:
        say('Done. Nothing was committed (--no-stage).')
        return {'result': 'not_staged', 'as_of': cycle.as_of, 'requests': requests, 'news': news, 'issues': found}
    commit = stage(cycle, summary)
    atomic_json(cycle.note, {**json.loads(cycle.note.read_text()), 'staged': commit or 'unchanged'})
    tidy(cycle)
    say(f"Done. {'Staged on '+STAGING_BRANCH+' as '+commit[:7] if commit else 'Nothing to stage'}. "
        'Publishing is a separate release: python3 scripts/release.py')
    return {'result': 'staged' if commit else 'unchanged', 'as_of': cycle.as_of, 'requests': requests, 'news': news,
            'commit': commit, 'counts': counts, 'issues': found}


def link_latest(cycle):
    """Fill a rehearsal cache with the newest cached response to every request, as links."""
    cycle.cache.mkdir(parents=True, exist_ok=True)
    for folder in reversed(cycle.older_caches()):  # oldest first, so later cycles win
        for path in folder.iterdir():
            if path.suffix in ('.json', '.body'):
                target = cycle.cache/path.name
                target.unlink(missing_ok=True)
                try:
                    target.hardlink_to(path)
                except OSError:
                    shutil.copyfile(path, target)


def rehearse(args):
    """Run a whole cycle offline in a scratch folder and compare it with the published archive.

    The source is not contacted: the newest cached responses stand in for it, so the
    refreshed archive must hold exactly the published results. Nothing in the
    repository changes. Use it after touching the refresh or collector code.
    """
    published = ROOT/'imports'
    checked = json.loads((published/'provenance.json').read_text(encoding='utf-8'))['coverage']['batch']['as_of']
    as_of = (dt.date.fromisoformat(checked)+dt.timedelta(days=1)).isoformat()
    folder = CAPTURE/'refresh-rehearsal'
    if folder.exists():
        shutil.rmtree(folder)
    cycle = Cycle(as_of, folder=folder, destination=folder/'published', readme=folder/'README.md',
                  plan_path=folder/'plan.json', releases=folder/'releases')
    folder.mkdir(parents=True)
    copy_bundle(published, cycle.destination)
    shutil.copyfile(ROOT/'README.md', cycle.readme)
    shutil.copyfile(ROOT/'data'/'import-plan.json', cycle.plan_path)
    say(f'Rehearsing a refresh through {as_of} in {shown(folder)}, offline.')
    link_latest(cycle)
    plan = prepare(cycle, offline=True)
    say(describe(plan))
    collect(cycle, plan, offline=True, recheck_sheets=True)
    summary = release(cycle)
    different = [name for name in BUNDLE[:-1] if (published/name).read_bytes() != (cycle.destination/name).read_bytes()]
    say(f"  Audited and replayed {summary['checked']} competition(s) offline.")
    if different:
        raise DataError(f"The rehearsal changed {', '.join(different)}; compare {shown(cycle.destination)} with imports/")
    shutil.rmtree(folder)
    say('Rehearsal passed: all seven tables are byte for byte the published ones.')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('command', nargs='?', choices=['run', 'rehearse'], help='omit to see what a refresh would queue')
    parser.add_argument('--as-of', default=yesterday(), help='Result cutoff, YYYY-MM-DD (default: yesterday in Athens)')
    parser.add_argument('--recheck-sheets', action='store_true', help='Fetch every match sheet again instead of carrying published ones forward')
    parser.add_argument('--offline', action='store_true', help='Use only responses already in the cycle cache')
    parser.add_argument('--no-rankings', action='store_true')
    parser.add_argument('--no-standings', action='store_true')
    parser.add_argument('--no-stage', action='store_true', help='Stop after rebuilding and testing; commit and push nothing')
    parser.add_argument('--always', action='store_true', help='Stage the cycle even when it found nothing new')
    parser.add_argument('--allow-large-change', action='store_true',
                        help=f'Accept a cycle that looks like a fault at the source: more than {MAX_DELISTED} competitions delisted, '
                             f'or more than {MAX_NEW_RESULTS} new results')
    parser.add_argument('--retries', type=int, default=3, help='Retries after a source or network outage (default 3)')
    parser.add_argument('--retry-wait', type=float, default=10, help='Minutes between those retries (default 10)')
    args = parser.parse_args()
    try:
        dt.date.fromisoformat(args.as_of)
    except ValueError:
        parser.error('--as-of must be a date, YYYY-MM-DD')
    try:
        if args.command == 'run':
            run(args)
        elif args.command == 'rehearse':
            rehearse(args)
        else:
            status(args.as_of)
    except DataError as exc:
        raise SystemExit(f'Refresh stopped: {exc}')


if __name__ == '__main__':
    main()
