"""A small synthetic release for the offline audit: the collector's own tables, manifests and cached pages.

The archive is built by the real collector from invented pages, so the audit, which reads the
same pages with code of its own, has something true to agree with. Nothing here is a real person,
and nothing depends on what imports/ holds today: the weekly update runs these tests too.
"""
import contextlib
import csv
import io
import json
from pathlib import Path
import shutil

import import_standings
from historical import History
from ttscore import BASE, Client, digest
import test_historical
import test_standings

DAY = '2026-03-15'   # the day the release was checked through
LATEST, OLDER = '2026-02-01', '2026-01-01'
POST = {'customer': '24', 'getStats': '1'}


def write_csv(path, rows, columns=None):
    with path.open('w', encoding='utf-8', newline='') as target:
        writer = csv.DictWriter(target, fieldnames=columns or list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def read_rows(path):
    with path.open(encoding='utf-8', newline='') as source:
        return list(csv.DictReader(source))


class Pages(test_historical.Source):
    """That source with the parts of its pages the collector ignores and the audit reads."""

    def tournament(self, details=True):
        super().tournament(details)
        lines = ((1, 'Testopoulos A.', ('', '3-0', '3-1')), (2, 'Test B.', ('0-3', '', '')), (3, 'Test E.', ('1-3', '', '')))
        head = ''.join(f'<th data-playerid="{ident}">{ident}</th>' for ident, _, _ in lines)
        body = ''.join(f'<tr><td><a onclick="loadPlayer(24,1,{ident},0)">{label}</a></td>'
                       + ''.join(f'<td class="vs">{score}</td>' for score in scores)+'</tr>' for ident, label, scores in lines)
        self.put('/rounds_schedule2.php', f'<table class="groupTable"><caption><button onclick="loadSchedule(\'100\')">Results</button></caption>'
                 f'<tr>{head}</tr>{body}</table>', {'event': '1', **POST, 'agecategoryid_groups': '5'})

    def league(self):
        super().league()
        self.put('/tournament_groups_league.php', test_standings.table('88', [(1, 'Club A - Club A', 1, 0, 0, 2), (2, 'Club B - Club B', 0, 1, 0, 1)]),
                 {'event': '777', **POST, 'agecategoryid_league': '5'})
        self.put('/tournament_groups_league.php?group=88&customer=24', test_historical.schedule(2, ('201', '25-10-04', 'Club A - Club B', '', '2-0')))

    def rankings(self):
        self.put('/customer_ranking.php?customer=24', '<select name="agecategoryid"><option value="2">Men</option></select>'
                 f'<select name="select-date"><option value="0">{LATEST} Latest</option><option value="7">{OLDER}</option></select>')
        for chosen, points in (('0', '90'), ('7', '80')):
            self.put('/customer_ranking.php', ''.join(
                f'<tr><td>{rank}</td><td></td><td>{number}</td><td>{name}</td><td>{club}</td><td></td><td></td><td>{points}</td></tr>'
                for rank, number, name, club in ((1, 111, 'Testopoulos A', 'Club A'), (2, 112, 'Test B', 'Club B'))),
                {**POST, 'select-date': chosen, 'agecategoryid': '2'})


class Release:
    """root/release holds VERSION and imports/, root/capture the pages it cites."""

    def __init__(self, root):
        self.root = Path(root)
        self.capture, self.imports = self.root/'capture', self.root/'release'/'imports'
        self.cache = self.capture/'ttscore'

    @classmethod
    def build(cls, root, compact=False):
        """compact: read brackets the way the batch collector does, without a results page for each game."""
        release = cls(root)
        release.cache.mkdir(parents=True)
        pages = Pages(release.cache)
        pages.tournament(details=not compact)
        pages.league()
        pages.rankings()
        with contextlib.redirect_stdout(io.StringIO()):
            collector = History(Client(release.cache, offline=True))
            collector.compact_brackets = collector.skip_bracket_byes = compact
            collector.catalog()
            for event in ('1', '777'):
                collector.event(event, as_of=DAY)
            collector.ranking('2', 'latest')
            collector.coverage['batch'] = {'as_of': DAY, 'deferred': [{'event': '3'}]}
            collector.export(release.imports)
            release.bundles(collector)
        (release.root/'release'/'VERSION').write_text('9.9.9\n')
        return release

    def bundles(self, collector):
        """The two archives kept beside the main one: league tables and past ranking lists."""
        clubs = {row['id']: row['name'] for row in read_rows(self.imports/'clubs.csv')}
        client = Client(self.cache, offline=True)
        lines, tables, rejected = import_standings.collect(client, ['777'], clubs)
        self.bundle('standings', 'standings.csv', lines, client.records, {'standings': tables, 'standing_rejections': rejected})
        client = Client(self.cache, offline=True)
        past = History(client)
        past.ranking('2', '7')
        self.bundle('ranking-history', 'rankings-2026.csv', list(past.data['rankings'].values()),
                    {key: meta for key, meta in client.records.items() if 'customer_ranking' in meta['request']['url']},
                    {'source_exceptions': [], 'unknown_clubs': []})

    def bundle(self, name, table, rows, requests, coverage):
        folder = self.imports/name
        folder.mkdir()
        write_csv(folder/table, rows)
        (folder/'provenance.json').write_text(json.dumps({'coverage': coverage, 'requests': requests,
                                                          'csv_sha256': {table: digest((folder/table).read_bytes())}}))

    def copy(self, root):
        shutil.copytree(self.root, root)
        return Release(root)

    # What a test changes about the release. Every change keeps the manifest consistent, as a real one would be.

    def manifest(self, change, bundle='.'):
        path = self.imports/bundle/'provenance.json'
        manifest = json.loads(path.read_text())
        change(manifest)
        path.write_text(json.dumps(manifest))

    def table(self, name, change, bundle='.'):
        """Rewrite one table: change receives the rows and returns those to keep."""
        path = self.imports/bundle/name
        rows = read_rows(path)
        columns = list(rows[0])
        write_csv(path, change(rows), columns)
        self.manifest(lambda m: m['csv_sha256'].update({name: digest(path.read_bytes())}), bundle)

    def key(self, path, form=None):
        return test_historical.request_key(path, form)[0]

    def add_page(self, path, body, form=None, bundle='.'):
        """One more response, cited by the given archive (or by none: bundle=None)."""
        test_historical.store(self.cache, path, body, form)
        key = self.key(path, form)
        if bundle is not None:
            meta = json.loads((self.cache/f'{key}.json').read_text())
            self.manifest(lambda m: m['requests'].update({key: meta}), bundle)
        return key

    def forget_page(self, path, form=None, bundle='.'):
        """The archive never asked for this page."""
        key = self.key(path, form)
        self.manifest(lambda m: m['requests'].pop(key), bundle)

    def page(self, path, change, form=None):
        """The source had served this page differently: change maps the old body to the new one."""
        key = self.key(path, form)
        body = self.cache/f'{key}.body'
        new = change(body.read_text())
        assert new != body.read_text(), f'{path} is as it was'
        body.write_text(new)
        meta = json.loads((self.cache/f'{key}.json').read_text())
        meta.update(sha256=digest(new.encode()), bytes=len(new.encode()))
        (self.cache/f'{key}.json').write_text(json.dumps(meta))
        for bundle in ('.', 'standings', 'ranking-history'):
            self.manifest(lambda m: key in m['requests'] and m['requests'].update({key: meta}), bundle)
        return key
