#!/usr/bin/env python3
"""Add the seasons 2016-17 and 2017-18, which the source lists under the federation's earlier accounts.

    python3 scripts/import_earlier_seasons.py collect    read the lists and collect the competitions; publishes nothing
    python3 scripts/import_earlier_seasons.py promote    audit, replay offline and write imports/, the plan and the README

The weekly refresh reads the public listing of the federation's present account
(customer 24), which starts in 2018-19. The two seasons before it are on the same
site, in the public listings of three earlier accounts of the federation. Their
competitions open under the present account as well, so the collector reads them with
the same requests as any other.

Everything after the listing is the ordinary archive route: a frozen plan,
batch_import.py, then the audit, offline replay and promotion of release_batch.py.
The scope is what those listings show and nothing else. The pages are kept in
capture/refresh/earlier-seasons/cache, where every later audit looks for published
evidence and the weekly backup copies them. Running a step again goes on where it
stopped. Once promoted, the seasons are closed: the refresh never asks for them again.
"""
import argparse
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile

import refresh
from batch_import import atomic_json, make_plan, plan_digest
from historical import History, restore_base
from import_csv import ROOT, DataError
from ttscore import Client, event_rows

SCRIPTS = ROOT/'scripts'
NAME = 'earlier-seasons'
# The federation's earlier accounts at the source: customer number, name there, season.
ACCOUNTS = (('1', 'Ε.Φ.Ο.Επ.Α. 2016-2017', '2016-17'),
            ('5', 'Ε.Φ.Ο.Επ.Α. 2017-2018', '2017-18'),
            ('11', 'Ε.Φ.Ο.Επ.Α', '2017-18'))
SEASON_DAYS = {'2016-17': ('2016-09-01', '2017-08-31'), '2017-18': ('2017-09-01', '2018-08-31')}


def listed(client):
    """The competitions the earlier accounts list, as rows of events.csv."""
    found = {}
    for account, _, season in ACCOUNTS:
        body, key = client.get('/customer_events.php', {'customer': account, 'season': '', 'getStats': '1'})
        # The same page opens under the present account, and that is the address the collector reads.
        rows = event_rows(body.replace(f'/customer/{account}/event/', '/customer/24/event/'), season, key)
        if not rows:
            raise DataError(f'Account {account} lists no competition')
        first, last = SEASON_DAYS[season]
        for row in rows:
            if not first <= row['start_date'] <= row['end_date'] <= last:
                raise DataError(f"{row['id']}: its dates are outside the season {season}")
            if row['id'] in found:
                raise DataError(f"{row['id']}: listed by two accounts")
            found[row['id']] = {**row, 'source_status': refresh.EARLIER_ACCOUNT}
    return found


def write_base(published, target, client):
    """The published archive with the earlier competitions listed, and nothing collected yet."""
    base = History(client)
    restore_base(base, published)
    rows = listed(client)
    known = sorted(set(rows) & set(base.data['events']))
    if known:
        raise DataError(f"Already in the archive: {', '.join(known)}")
    base.data['events'].update(rows)
    base.coverage['earlier_accounts'] = {
        'status': 'reconciled_public_listing', 'count': len(rows), 'seasons': sorted(SEASON_DAYS, reverse=True),
        'accounts': [{'customer': account, 'name': name, 'season': season} for account, name, season in ACCOUNTS],
        'scope': "Every competition in the public listings of the federation's earlier accounts; deleted/unlisted events unknown"}
    with contextlib.redirect_stdout(io.StringIO()):
        base.export(target)
    return sorted(rows)


def make(base, published, created_at, previous):
    """Queue the earlier competitions, at the cutoff the archive is already checked through."""
    as_of = json.loads((published/'provenance.json').read_text(encoding='utf-8'))['coverage']['batch']['as_of']
    plan = {**make_plan(base, as_of), 'kind': 'earlier_seasons', 'created_at': created_at,
            'previous_plan_sha256': plan_digest(previous)}
    strangers = [item['event'] for item in plan['queue'] if item['season'] not in SEASON_DAYS]
    if strangers or plan['deferred']:
        raise DataError(f"The archive has other unchecked competitions ({', '.join(strangers) or 'deferred listings'}); refresh it first")
    return plan


class Import:
    """Where the import keeps its work, and which published inputs it adds to."""

    def __init__(self, folder=None, destination=None, readme=None, plan_path=None, caches=None, clock=refresh.now_utc):
        self.folder = folder or refresh.CYCLES/NAME
        self.destination = destination or ROOT/'imports'
        self.readme = readme or ROOT/'README.md'
        self.plan_path = plan_path or ROOT/'data'/'import-plan.json'
        self.caches = caches
        self.clock = clock
        self.published, self.base, self.cache, self.staged = (self.folder/name for name in ('published', 'base', 'cache', 'staged'))
        self.plan, self.state = self.folder/'plan.json', self.folder/'state.json'
        self.log = self.folder/'import.log'

    run = refresh.Cycle.run

    def other_caches(self):
        if self.caches is not None:
            return self.caches
        return [*sorted((path for path in refresh.CYCLES.glob('*/cache') if path != self.cache), reverse=True), refresh.FIRST_CACHE]


def collect(work, offline=False):
    if not work.plan.exists():
        work.folder.mkdir(parents=True, exist_ok=True)
        created_at = work.clock()
        refresh.copy_bundle(work.destination, work.published)
        write_base(work.published, work.base, Client(work.cache, offline))
        previous = json.loads(work.plan_path.read_text(encoding='utf-8'))
        atomic_json(work.plan, make(work.base, work.published, created_at, previous))
    plan = json.loads(work.plan.read_text(encoding='utf-8'))
    work.run(SCRIPTS/'batch_import.py', '--base', work.base, '--output', work.staged, '--plan', work.plan, '--cache', work.cache,
             '--checkpoint-dir', work.folder/'checkpoints', '--state', work.state, '--as-of', plan['as_of'],
             '--stop-file', work.folder/'pause', *(['--offline'] if offline else []))
    coverage = json.loads(work.state.read_text(encoding='utf-8'))['coverage']
    return {'checked': coverage['attempted'], 'pending': coverage['pending']}


def promote(work):
    if not refresh.same_bundle(work.destination, work.published):
        raise DataError('The published archive has changed since the collection began; move the plan, base and staged folders aside and collect again')
    with tempfile.TemporaryDirectory(dir=work.folder) as tmp:
        write_base(work.published, Path(tmp)/'base', Client(work.cache, offline=True))
        if not refresh.same_bundle(Path(tmp)/'base', work.base):
            raise DataError('The earlier listings do not replay from their cached responses')
    output = work.run(SCRIPTS/'release_batch.py', '--input', work.staged, '--baseline', work.base, '--plan', work.plan,
                      '--cache', work.cache, *work.other_caches(), '--releases', work.folder/'releases',
                      '--destination', work.destination, '--readme', work.readme, '--promote')
    atomic_json(work.plan_path, json.loads(work.plan.read_text(encoding='utf-8')))
    return json.loads(output.strip().splitlines()[-1])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('step', choices=('collect', 'promote'))
    parser.add_argument('--offline', action='store_true', help='Collect from the cached pages only')
    args = parser.parse_args()
    work = Import()
    print(json.dumps(collect(work, args.offline) if args.step == 'collect' else promote(work), ensure_ascii=False))


if __name__ == '__main__':
    try:
        main()
    except DataError as exc:
        sys.exit(f'Refused: {exc}')
