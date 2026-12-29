#!/usr/bin/env python3
"""Read-only, offline TTScore reconciliation. No importer, build or network client.

Use a new report directory. Only the exact captures cited by the selected
release are admissible evidence. See docs/OFFLINE_AUDIT.md for scope.
"""
import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
from datetime import date
import hashlib
import html
import json
from pathlib import Path
import re
from urllib.parse import urlsplit, parse_qsl

# source_status of a competition from an earlier account of the federation, as in refresh.py (nothing is imported here).
EARLIER_ACCOUNT = 'listed_by_earlier_account'


def digest(b):
    return hashlib.sha256(b).hexdigest()


def read_csv(path):
    with path.open(encoding='utf-8', newline='') as f:
        yield from csv.DictReader(f)


def clean(s):
    return ' '.join(html.unescape(re.sub('<[^>]*>', '', s)).split())


def options(body, name):
    block = re.search(fr'<select\b[^>]*(?:id|name)=["\']{name}["\'][^>]*>(.*?)</select>', body, re.S)
    if not block:
        raise ValueError('missing_selector')
    return {i: clean(label) for i, label in re.findall(
        r'<option\b[^>]*value=["\']([^"\']*)["\'][^>]*>(.*?)</option>', block[1], re.S) if i}


def rows(body):
    for attrs, row in re.findall(r'<tr\b([^>]*)>(.*?)</tr>', body, re.S | re.I):
        cells = re.findall(r'<td\b[^>]*>(.*?)</td>', row, re.S | re.I)
        if cells:
            yield attrs, [clean(c) for c in cells]


def pair(s):
    m = re.fullmatch(r'(\d+)\s*-\s*(\d+)', s)
    return tuple(map(int, m.groups())) if m else None


def valid_games(points, score, target):
    if not score or max(score) != target or min(score) >= target or target < 1:
        return False
    wins = [0, 0]
    for a, b in points:
        if max(wins) == target or min(a, b) < 0 or max(a, b) != max(11, min(a, b)+2):
            return False
        wins[int(a < b)] += 1
    return tuple(wins) == score


def match_fields(points, score, players=()):
    winner = int(score[1] > score[0])
    fields = dict(score1=str(score[0]), score2=str(score[1]),
                  games='|'.join(f'{a}:{b}' for a, b in points), status='completed',
                  best_of=str(2*max(score)-1))
    if players:
        fields.update(zip(('player1_id', 'player2_id', 'partner1_id', 'partner2_id'), players))
        if len(players) == 2:
            fields['winner_id'] = players[winner]
    return fields


def athlete(person, event, local):
    rn = str(person.get('AM') or '').strip()
    if rn.isdigit() and int(rn):
        return 'httf-' + rn
    return f'ttscore-local-{event}-{local}'


def club(name):
    return 'club-name-' + digest(name.encode())[:16] if name else ''


@dataclass
class Page:
    key: str
    endpoint: str
    args: dict
    path: Path
    sha: str

    def read(self):
        raw = self.path.read_bytes()
        if digest(raw) != self.sha:
            raise ValueError('capture_changed')
        return raw.decode('utf-8-sig')


class Cache:
    def __init__(self, root):
        self.index = defaultdict(list)
        for folder in [root/'ttscore', *sorted(root.glob('refresh/*/*cache')),
                       *sorted(root.glob('rankings/*/*cache'))]:
            if folder.is_dir():
                for path in folder.glob('*.json'):
                    if re.fullmatch('[a-f0-9]{64}', path.stem):
                        self.index[path.stem].append(path)

    def verify(self, key, meta):
        req = meta['request']
        if digest(json.dumps(req, sort_keys=True).encode()) != key or meta['status'] != 200:
            raise ValueError('invalid_request')
        for sidecar in self.index.get(key, ()):
            try:
                if json.loads(sidecar.read_bytes()) != meta:
                    continue
                path = sidecar.with_suffix('.body')
                if path.stat().st_size != meta['bytes']:
                    continue
                page = Page(key, urlsplit(req['url']).path.rsplit('/', 1)[-1],
                            req['form'] or dict(parse_qsl(urlsplit(req['url']).query)), path, meta['sha256'])
                page.read()
                return page
            except (OSError, ValueError):
                continue
        raise ValueError('missing_or_corrupt_capture')


def rubbers(entry, event):
    """Classify a sheet row independently of whether its parent was imported."""
    g = entry['team_games']
    score = pair(g.get('Score') or '')
    doubles = any(int(g.get(s+'_2') or 0) > 0 for s in ('Home', 'Away'))
    kind = 'doubles' if doubles else 'singles'
    points = [(int(g.get(f'{n}H') or 0), int(g.get(f'{n}A') or 0)) for n in range(1, 8)]
    while points and points[-1] == (0, 0):
        points.pop()
    winner = str(g.get('Winner') or '')
    if not points and (not g.get('Score') or score == (0, 0)) and winner in ('', '0', '-1'):
        return kind, 'unused', {}
    if score and max(score) < int(g.get('Winsets') or 0) and winner in ('', '0', '-1'):
        return kind, 'incomplete', {}
    if str(g.get('Countable')) != '1':
        return kind, 'noncountable', {}
    if not valid_games(points, score, int(g.get('Winsets') or 0)):
        return kind, 'invalid_points', {}
    if winner != str(g['Home' if score[0] > score[1] else 'Away']):
        return kind, 'invalid_winner', {}
    ids = []
    for n in range(1, 3 if doubles else 2):
        for side in ('Home', 'Away'):
            local = g.get(side if n == 1 else side+'_2')
            person = entry.get(side.lower()+f'p_{n}') or {}
            if int(local or 0) <= 0 or not (person.get('LastName') or person.get('FirstName') or '').strip():
                return kind, 'missing_identity', {}
            ids.append(athlete(person, event, local))
    if len(set(ids)) != len(ids):
        return kind, 'duplicate_identity', {}
    return kind, 'scored', match_fields(points, score, ids)


def compact_points(tokens, winner):
    points = []
    for token in tokens.split(','):
        low = abs(int(token))
        high = max(11, low+2)
        points.append((low, high) if token.startswith('-') != bool(winner) else (high, low))
    score = (sum(a > b for a, b in points), sum(b > a for a, b in points))
    if score[winner] not in (3, 4) or not valid_games(points, score, score[winner]):
        raise ValueError('invalid_bracket_score')
    return points, score


PLAYER = re.compile(r'loadPlayer\(24,\d+,(\d+)\b')


def bracket(body):
    """Read game IDs even for bracket positions with no schedule response.
    The following column gives the advancing player's signed point sequence.
    """
    for section in re.split(r'<div class="tab-pane', body):
        rounds = re.findall(r'<ul\b[^>]*\bkoround\b[^>]*>(.*?)</ul>', section, re.S)
        for j, column in enumerate(rounds):
            following = rounds[j+1] if j+1 < len(rounds) else ''
            scores = defaultdict(list)
            for cell in re.findall(r'<div class="[^"]*\bko-position\b[^"]*"[^>]*>(.*?)</div>', following, re.S):
                player = PLAYER.search(cell)
                score = re.search(r'<span(?: class="score")?>([^<]+)</span>', cell)
                if player and score:
                    scores[player[1]].append(clean(score[1]))
            items = re.findall(r'<li\b.*?</li>', column, re.S)
            for i, item in enumerate(items):
                gid = re.search(r'data-gameid="(\d+)"', item)
                if not gid:
                    continue
                group = re.search(r'data-groupid="(\d+)"', item)
                if not group or i == 0 or i+1 == len(items):
                    raise ValueError('invalid_bracket')
                sides = items[i-1], items[i+1]
                ids = tuple(m[1] if (m := PLAYER.search(s)) else '' for s in sides)
                winners = [n for n, s in enumerate(sides) if re.search(r'\bwinner\b', s.split('>')[0])]
                winner = winners[0] if len(winners) == 1 else None
                values = scores.get(ids[winner], []) if winner is not None else []
                yield (gid[1], group[1], ids, winner, values[0] if len(values) == 1 else '',
                       any('ko-bye' in s for s in sides), clean(item.split('game-info">')[-1]).split(' /')[0])


def iso_day(s):
    return date.fromisoformat('20'+s.split(' /')[0]).isoformat()


class Audit:
    def __init__(self, imports, capture):
        self.base = imports
        self.cache = Cache(capture)
        self.stats = Counter()
        self.notes = []
        self.pages = {}
        self.manifests = {}
        self.archive = {}
        self.seen = {}
        self.ledger = []
        self.issues = defaultdict(set)
        self.events = {}
        self.groups = {}
        self.players = {}
        self.brackets = {}
        self.sheets = {}
        self.links = {}
        self.categories = {}
        self.mappings = {}
        self.matrices = {}
        self.matrix_walkovers = set()
        self.matrix_source = {}
        self.walkovers = set()
        self.uncited = []
        self.reviewed = {}
        self.dates = {}
        self.counts = defaultdict(Counter)

    def note(self, reason, event='', record='', source='', detail=''):
        self.notes.append(dict(reason=reason, event=event, record=record, source=source, detail=detail))

    def load(self):
        cited = set()
        for bundle in ('.', 'ranking-history', 'standings'):
            folder = self.base/bundle
            manifest = json.loads((folder/'provenance.json').read_bytes())
            self.manifests[bundle] = manifest
            actual = {f.name: digest(f.read_bytes()) for f in folder.glob('*.csv')}
            if actual != manifest['csv_sha256']:
                self.note('csv_hash_mismatch', detail=bundle)
            pages = self.pages[bundle] = []
            for key, meta in manifest['requests'].items():
                cited.add(key)
                try:
                    pages.append(self.cache.verify(key, meta))
                except ValueError as exc:
                    self.note(str(exc), source=key, detail=bundle)
            self.stats[('main' if bundle == '.' else bundle)+'_verified'] = len(pages)
            self.stats[('main' if bundle == '.' else bundle)+'_expected'] = len(manifest['requests'])
        self.stats['uncited_request_keys'] = len(self.cache.index.keys()-cited)
        for key in sorted(self.cache.index.keys()-cited):
            for path in self.cache.index[key]:
                try:
                    meta = json.loads(path.read_bytes())
                    self.uncited.append(self.cache.verify(key, meta))
                except (ValueError, KeyError, OSError):
                    self.note('unverified_extra_capture', source=key)
        c = self.manifests['.']['coverage']
        path = self.base.parent/'data'/'reviewed-team-singles.json'
        review = json.loads(path.read_bytes()) if path.exists() else {}
        if review != c.get('reviewed_team_singles', {}):
            self.note('review_scope_mismatch')
        else:
            for parent, spec in review.items():
                for match in spec['matches']:
                    self.reviewed[match] = (parent, spec['event'], spec['sheet'], spec['sheet_sha256'])
        path = self.base.parent/'data'/'reviewed-dates.json'
        review = json.loads(path.read_bytes()) if path.exists() else {}
        if review != c.get('reviewed_dates', {}):
            self.note('review_scope_mismatch', detail='dates')
        else:
            self.dates = {(event, game): part['date'] for event, spec in review.get('events', {}).items()
                          for part in spec['days'] for game in part['games']}
        self.cutoff = c['batch']['as_of']
        self.deferred = {x['event'] for x in c['batch']['deferred']}
        self.cutoffs = {i: x['snapshot_date'] for i, x in c['events'].items() if x.get('snapshot_date')}
        for row in c['issues']:
            if row.get('game'):
                self.issues[row['event'], row['game'], str(row.get('row') or '')].add(row['reason'])
        for row in read_csv(self.base/'events.csv'):
            event = row['id'].removeprefix('ttscore-')
            if event in self.events:
                self.note('duplicate_event', event)
            self.events[event] = row
        for kind, name in [('singles', 'matches'), ('doubles', 'doubles'), ('fixture', 'fixtures')]:
            for row in read_csv(self.base/(name+'.csv')):
                ident = row['id']
                if ident in self.archive:
                    self.note('duplicate_archive_id', row['event_id'][8:], ident)
                self.archive[ident] = kind, row
                self.counts[row['event_id'][8:]][kind] += 1
                self.stats['archive_'+kind] += 1

    def record(self, event, game, kind, key, status, fields=None, parent='', detail=''):
        ident = ('ttscore-team-game-' if parent else 'ttscore-game-')+game
        fields = dict(fields or {}, event_id='ttscore-'+event)
        if kind == 'doubles' and 'score1' in fields:
            fields['winner_side'] = '1' if int(fields['score1']) > int(fields['score2']) else '2'
        if parent:
            fields['fixture_id'] = 'ttscore-game-'+parent
        issues = self.issues.get((event, parent or game, game if parent else ''), set())
        parent_issues = self.issues.get((event, parent or game, ''), set())
        row_issues = issues
        issues = issues | parent_issues
        if ident in self.seen:
            if self.seen[ident] != (status, kind, fields):
                self.note('conflicting_source_id', event, ident, key)
            else:
                self.stats['repeated_source_id'] += 1
            return
        self.seen[ident] = status, kind, fields
        if ident in self.archive:
            stored, row = self.archive[ident]
            diffs = [k for k, v in fields.items() if row.get(k, '') != v]
            if stored != kind:
                diffs.append('kind')
            if status != 'scored':
                diffs.append(status)
            if row['source_id'] != key:
                diffs.append('source_id')
            if diffs == ['fixture_id'] and not row.get('fixture_id') and 'fixture_club_labels_do_not_distinguish_teams' in issues:
                status = 'known_unlinked'
            elif (diffs == ['fixture_id'] and not row.get('fixture_id') and kind == 'singles'
                  and 'fixture_winner_disagrees' in parent_issues and not row_issues
                  and 'ttscore-game-'+parent not in self.archive and ident in self.reviewed
                  and self.reviewed[ident] == (parent, event, key, self.manifests['.']['requests'][key]['sha256'])):
                status = 'reviewed_unlinked'
            elif diffs:
                status, detail = 'mismatch', ','.join(diffs)
            else:
                status = 'matched'
        elif status == 'scored' and kind == 'fixture' and detail == 'W.O':
            status = 'walkover'
        elif status == 'scored':
            if fields.get('date', '') > self.cutoffs.get(event, self.cutoff):
                status = 'after_cutoff'
            elif parent and 'ttscore-game-'+parent not in self.archive:
                status = 'blocked_by_fixture'
            elif kind == 'singles' and 'player1_id' not in fields:
                status = 'scored_without_identity'
            elif row_issues:
                status = 'documented_exclusion'
            else:
                status = 'unexplained_missing'
        self.counts[event][status] += 1
        if status == 'matched' and detail == 'W.O':
            self.note('archived_walkover_label', event, ident, key)
        self.ledger.append(dict(event=event, id=ident, kind=kind, parent=parent, status=status,
                                date=fields.get('date', ''), source=key, detail=detail,
                                reasons='|'.join(sorted(issues))))

    def structure(self):
        pages = self.pages['.']
        seasons, all_events, seasonal = {}, set(), {}
        expected, found, navigation, selectors = set(), set(), set(), set()
        for p in pages:
            a = p.args
            if p.endpoint == 'customer_events.php':
                if 'season' not in a:
                    seasons = options(p.read(), 'select-season')
                    continue
                ids = re.findall(r'/customer/24/event/(\d+)', p.read())
                if len(set(ids)) != len(ids):
                    self.note('duplicate_event_listing', source=p.key)
                if not a['season']:
                    all_events.update(ids)
                else:
                    for event in ids:
                        if event in seasonal:
                            self.note('duplicate_season', event, source=p.key)
                        seasonal[event] = a['season']
            if p.endpoint.isdigit():
                self.links[p.endpoint] = p.key
                for path, query in re.findall(r'/([\w]+\.php)\?([^"\']+)', p.read()):
                    if path in ('rounds_schedule2.php', 'tournament_ko_games.php', 'tournament_groups_league.php'):
                        navigation.add((p.endpoint, path, dict(parse_qsl(query)).get('series', '')))
            if p.endpoint == 'tournament_players.php':
                event = a['event']
                for person in json.loads(p.read()):
                    local = str(person['ID'])
                    if str(person['EventID']) != event:
                        self.note('wrong_participant_event', event, source=p.key)
                    if str(person['Team']) == '0':
                        self.players[event, a['agecategoryid_players'], local] = athlete(person, event, local)
            field = {'tournament_ko_games.php':'agecategoryid_ko', 'rounds_schedule2.php':'agecategoryid_groups',
                     'tournament_groups_league.php':'agecategoryid_league'}.get(p.endpoint)
            if field and 'event' in a:
                scope = (a['event'], p.endpoint, a.get('series', ''))
                if field in a:
                    found.add((*scope, a[field]))
                else:
                    selectors.add(scope)
                    for cid, label in options(p.read(), field).items():
                        self.categories[scope[0], cid] = label
                        expected.add((*scope, cid))
        for event in sorted(all_events | seasonal.keys() | self.events.keys()):
            if event not in all_events and event in self.events and self.events[event].get('source_status') == EARLIER_ACCOUNT:
                pass  # listed by an earlier account of the federation, which import_earlier_seasons.py replays
            elif event not in all_events or event not in seasonal or event not in self.events:
                self.note('catalog_difference', event)
            elif seasons.get(seasonal[event]) != self.events[event]['season']:
                self.note('season_difference', event)
            if event not in self.links and event not in self.deferred:
                self.note('uncached_event_navigation', event)
            elif event not in self.deferred and not any(s[0] == event for s in selectors):
                self.note('no_supported_view', event)
        if set(seasons) != set(seasonal.values()) or not all_events:
            self.note('incomplete_catalog')
        self.stats.update(catalog=len(all_events), category_views=len(found))
        for scope in sorted(navigation-selectors):
            self.note('uncached_selector', scope[0], detail=str(scope[1:]))
        for scope in sorted(expected ^ found):
            self.note('category_not_cached' if scope in expected else 'unexpected_category',
                      scope[0], detail=str(scope[1:]))
        self.overviews()

    def overviews(self):
        extra = {(p.args['tournament'], p.args['page']):p for p in self.pages['.'] if 'tournament' in p.args}
        visited = set()
        for p in self.pages['.']:
            a = p.args
            fields = ('agecategoryid_groups', 'agecategoryid_league', 'agecategoryid_ko')
            field = next((f for f in fields if f in a), '')
            if not field:
                continue
            event, cat = a['event'], a[field]
            phase = {'agecategoryid_groups':'groups', 'agecategoryid_league':'',
                     'agecategoryid_ko':{'1':'knockout','2':'consolation'}.get(a.get('series'))}[field]
            if phase is None:
                self.note('unknown_phase', event, source=p.key)
                continue
            context = event, cat, phase
            todo = [p]
            while todo:
                page = todo.pop()
                if page.key in visited:
                    continue
                visited.add(page.key)
                body = page.read()
                groups = set(re.findall(r'''loadSchedule\(\s*['"]?(\d+)''', body))
                if 'series' in a:
                    raw = set(re.findall(r'data-gameid="(\d+)"', body))
                    parsed = set()
                    for game, group, *data in bracket(body):
                        groups.add(group)
                        parsed.add(game)
                        if game in self.brackets:
                            self.note('duplicate_bracket_id', event, game, page.key)
                        self.brackets[game] = group, data, page.key
                    for game in sorted(raw-parsed):
                        self.note('unparsed_bracket_id', event, game, page.key)
                elif phase == 'groups':
                    for table in re.findall(r'<table\b.*?</table>', body, re.S):
                        g = re.search(r"loadSchedule\('(\d+)'", table)
                        if g:
                            names = defaultdict(set)
                            for anchor in re.findall(r'<a\b[^>]+>.*?</a>', table, re.S):
                                m = PLAYER.search(anchor)
                                if m:
                                    names[clean(anchor)].add(m[1])
                            self.mappings[g[1]] = names
                            # The overview independently lists each pair's set total.
                            # It can distinguish players sharing an abbreviated name.
                            columns = re.findall(r'data-playerid="(\d+)"', table)
                            scores = {}
                            self.matrix_source[g[1]] = page.key
                            for line in re.findall(r'<tr\b.*?</tr>', table, re.S):
                                who = PLAYER.search(line)
                                vs = re.findall(r'<td class="vs\b[^"]*"[^>]*>(.*?)</td>', line, re.S)
                                if who and columns and len(vs) == len(columns):
                                    for other, value in zip(columns, vs):
                                        total = pair(clean(value))
                                        if 'W.O' in clean(value):
                                            self.matrix_walkovers.add((g[1], who[1], other))
                                        if total and max(total):
                                            scores[who[1], other] = total
                            if scores:
                                self.matrices[g[1]] = scores
                if not groups:
                    self.counts[event]['empty_views'] += 1
                    self.note('no_groups_in_view' if body.strip() else 'blank_view', event, cat, page.key, phase)
                for group in groups:
                    if self.groups.setdefault(group, context) != context:
                        self.note('ambiguous_group', event, group, page.key)
                for link in re.findall(r'''nextPage\(['"]([^'"]+)''', body):
                    q = dict(parse_qsl(urlsplit(html.unescape(link)).query))
                    target = extra.get((q.get('tournament'), q.get('page')))
                    if target is None:
                        self.note('missing_next_page', event, source=page.key)
                    else:
                        todo.append(target)
        for p in extra.values():
            if p.key not in visited:
                self.note('unlinked_page', source=p.key)
        self.stats.update(groups=len(self.groups), bracket_slots=len(self.brackets),
                          pagination=len(extra), overview_pages=len(visited))

    def individual_league(self, event, category, group, page):
        """Check full daily-schedule names against the event roster and archived IDs."""
        spec = self.manifests.get('.', {}).get('coverage', {}).get('reviewed_individual_leagues', {}).get(event)
        if not spec or spec['group'] != group:
            return {}
        sources = {p.key: p for p in self.pages['.']}
        roster, day = sources[spec['roster']], sources[spec['day']]
        if (spec['category'] != category or spec['schedule'] != page.key
                or roster.endpoint != 'tournament_players.php' or roster.args['event'] != event
                or roster.args['agecategoryid_players'] != category or day.endpoint != 'event_schedule.php'
                or day.args['date'] != spec['date'] or ('event='+event+'&') not in
                self.manifests['.']['requests'][day.key]['request']['url']):
            raise ValueError('inconsistent_individual_league_sources')
        def full(person):
            return clean(person['LastName']+' '+person['FirstName'])
        registered = spec.get('identity') == 'federation_registration'
        if registered:
            for k, sha in spec['evidence'].items():
                if sources[k].sha != sha:
                    raise ValueError('changed_league_evidence')
        names = defaultdict(list)
        stored = {r['id']: r for r in read_csv(self.base/'players.csv')}
        for r in json.loads(roster.read()):
            if (str(r['EventID']) == event and str(r['CategoryID']) == category
                    and not r['Team'] and bool(r['AM']) == registered):
                names[full(r)].append(str(r['ID']))
        entries = defaultdict(list)
        for row in json.loads(day.read())['data']:
            entries[str(row['games']['ID'])].append(row)
        bindings = {}
        for attrs, cells in rows(page.read()):
            game = re.search('game-([0-9]+)', attrs)[1]
            if game not in spec['matches']:
                continue
            entry, = entries[game]
            g = entry['games']
            sides = [full(entry[s]) for s in ('homep','awayp')]
            expected = cells[3].split(' - ')
            if (len(expected) != 2 or g['Date'] != spec['date'] or str(g['Table']) != cells[2]
                    or g['Date'][2:]+' / '+g['Time'] != cells[1] or len(set(sides)) != 2):
                raise ValueError('inconsistent_daily_schedule')
            ids = []
            for name, short, side in zip(sides, expected, ('homep','awayp')):
                local, = names[name]
                pid = self.players[event, category, local]
                player = stored[pid]
                if registered:
                    if (not name.startswith(short.rstrip('.')) or pid != 'httf-'+str(entry[side]['AM'])
                            or name not in [player['name'], *player['aliases'].split('|')]
                            or player['identity_basis'] != 'federation_registration'):
                        raise ValueError('inconsistent_registered_identity')
                elif (not name.startswith(short.rstrip('.')) or pid != f'ttscore-local-{event}-{local}'
                        or player['name'] != name or player['identity_basis'] != 'event_local'
                        or player['source_id'] != roster.key):
                    raise ValueError('inconsistent_local_identity')
                ids.append(local)
            bindings[game] = ids
        recovered = {self.players[event, category, i] for ids in bindings.values() for i in ids}
        if sorted(bindings) != spec['matches'] or sorted(recovered) != spec['players']:
            raise ValueError('inconsistent_individual_league_scope')
        return bindings

    def schedules(self):
        fetched = set()
        scheduled = set()
        for p in self.pages['.']:
            if 'group' not in p.args:
                continue
            group = p.args['group']
            fetched.add(group)
            if group not in self.groups:
                self.note('unlinked_schedule', record=group, source=p.key)
                continue
            event, cat, phase = self.groups[group]
            body = p.read()
            discipline = re.search(r'refreshScheduleTable\(([012])\)', body)
            if not discipline or 'scheduleTable' not in body:
                self.note('unknown_schedule', event, group, p.key)
                continue
            kind = ('singles', 'doubles', 'fixture')[int(discipline[1])]
            local_games = self.individual_league(event, cat, group, p) if kind == "singles" else {}
            matrix = self.matrices.get(group, {})
            compared = set()
            for attrs, cells in rows(body):
                m = re.search(r'''\bid=["']game-(\d+)''', attrs)
                if not m or len(cells) != 6:
                    self.note('unreadable_schedule_row', event, group, p.key)
                    continue
                game = m[1]
                scheduled.add(game)
                score = pair(cells[5])
                fields = {}
                try:
                    fields['date'] = iso_day(cells[1])
                except ValueError:
                    # The day of a reviewed result comes from the review; all else is still read from the page.
                    if (event, game) in self.dates:
                        fields['date'] = self.dates[event, game]
                        self.stats['reviewed_dates'] += 1
                if kind == 'fixture':
                    self.sheets[game] = (event, cat, phase, cells[0], fields.get('date', ''), score)
                if 'W.O' in cells[4] and (kind != 'fixture' or not score or not max(score) or 'date' not in fields):
                    state = 'walkover'
                elif not cells[5] or score == (0, 0):
                    state = 'unplayed' if not cells[4] or cells[4] == '0-0' else 'points_without_total'
                elif not score or score[0] == score[1]:
                    state = 'unclear_total'
                elif 'date' not in fields:
                    state = 'invalid_date'
                elif kind == 'fixture':
                    state = 'scored'
                    fields.update(home_score=str(score[0]), away_score=str(score[1]), status='completed')
                    teams = cells[3].split(' - ')
                    if len(teams) == 2:
                        fields.update(home_club_id=club(teams[0]), away_club_id=club(teams[1]))
                else:
                    points = [pair(v) for v in cells[4].split()]
                    if None in points or max(score) not in (3, 4) or not valid_games(points, score, max(score)):
                        state = 'invalid_points'
                    else:
                        state = 'scored'
                        players = []
                        if kind == 'singles':
                            ids = ()
                            if game in local_games:
                                ids = local_games[game]
                            elif game in self.brackets:
                                ids = self.brackets[game][1][0]
                            else:
                                names = self.mappings.get(group, {})
                                pairs = [(x,y) for a in names for b in names if a+' - '+b == cells[3]
                                         for x in names[a] for y in names[b] if x != y]
                                if len(pairs) > 1:
                                    pairs = [xy for xy in pairs if matrix.get(xy) == score]
                                if len(pairs) == 1:
                                    ids = pairs[0]
                                    if matrix:
                                        compared.add(frozenset(ids))
                                        if (group, *ids) in self.matrix_walkovers:
                                            self.note('matrix_walkover_with_points', event, game, p.key,
                                                      self.matrix_source[group])
                                        elif matrix.get(ids) != score:
                                            self.note('matrix_difference', event, game, p.key, self.matrix_source[group])
                                        else:
                                            self.stats['matrix_confirmed'] += 1
                            players = [self.players.get((event, cat, i)) for i in ids]
                            if not players or not all(players):
                                players = []
                                self.note('identity_unverified', event, game, p.key)
                        else:
                            names = cells[3].split(' - ')
                            if len(names) == 2:
                                fields.update(side1_name=names[0], side2_name=names[1])
                        fields.update(match_fields(points, score, players),
                                      phase='groups' if game in local_games else phase, round=cells[0],
                                      category=self.categories.get((event, cat), ''))
                if kind == 'fixture' and 'W.O' in cells[4]:
                    self.stats['fixture_walkovers'] += 1
                    self.walkovers.add(game)
                self.record(event, game, kind, p.key, state, fields, detail='W.O' if 'W.O' in cells[4] else '')
            if kind == 'singles':
                for a, b in sorted(matrix):
                    if a < b and frozenset((a,b)) not in compared:
                        self.note('matrix_pair_unconfirmed', event, group, p.key)
        ko_groups = {g for g, _, _ in self.brackets.values()}
        for group in sorted(self.groups.keys()-fetched-ko_groups):
            self.note('missing_group_schedule', self.groups[group][0], group)
        for game, (group, info, key) in self.brackets.items():
            if game in scheduled:
                continue
            event, cat, phase = self.groups[group]
            ids, winner, notation, bye, day = info
            players = [self.players.get((event, cat, i)) for i in ids]
            if bye and not notation:
                state, fields = 'bye', {}
            elif bye:
                state, fields = 'bye_with_score', {}
            elif re.fullmatch(r'-?\d+(,-?\d+){2,6}', notation) and all(players):
                try:
                    points, score = compact_points(notation, winner)
                    fields = match_fields(points, score, players)
                    fields.update(date=iso_day(day), category=self.categories.get((event, cat), ''), phase=phase)
                    state = 'scored'
                except ValueError:
                    state, fields = 'invalid_compact', {}
            elif not any(ids) and not notation and group in fetched:
                state, fields = 'empty_bracket', {}
            else:
                state, fields = 'unverified_bracket', {}
            self.record(event, game, 'singles' if all(players) else 'slot', key, state, fields)

    def teams(self):
        found = set()
        for p in self.pages['.']:
            if p.endpoint != 'team_games.php':
                continue
            game = p.args['game']
            found.add(game)
            if game not in self.sheets:
                if json.loads(p.read())['data']:
                    self.note('unlinked_sheet', record=game, source=p.key)
                else:
                    self.stats['empty_nonfixture_sheets'] += 1
                continue
            event, cat, phase, rnd, day, score = self.sheets[game]
            data = json.loads(p.read())['data']
            totals = [0, 0]
            for entry in data:
                g = entry['team_games']
                kind, state, fields = rubbers(entry, event)
                if state == 'scored':
                    totals[int(int(fields['score2']) > int(fields['score1']))] += 1
                    fields.update(date=day, phase=phase, round=rnd, category=self.categories.get((event, cat), ''))
                    if not day:
                        state = 'invalid_date'
                self.record(event, str(g['ID']), kind, p.key, state, fields, game)
            if tuple(totals) != score:
                self.note('sheet_valid_scores_differ', event, game, p.key,
                          f'schedule {score}, validated {tuple(totals)}')
        for game in sorted(self.sheets.keys()-found):
            event, _, _, _, day, score = self.sheets[game]
            if game in self.walkovers:
                continue
            if score and max(score) and day and day <= self.cutoffs.get(event, self.cutoff):
                self.note('missing_sheet', event, game)
        self.stats['sheets'] = len(found)
        for p in self.uncited:
            # Supplemental schedules have no scores. Never promote them to results.
            if p.endpoint == 'event_schedule.php' and 'date' in p.args:
                for item in json.loads(p.read())['data']:
                    game = str(item['games']['ID'])
                    if 'ttscore-game-'+game not in self.seen:
                        self.note('extra_schedule_id', record=game, source=p.key)
                    else:
                        self.stats['extra_schedule_id_found'] += 1
            else:
                self.stats['other_uncited_pages'] += 1
        for ident in sorted(self.archive.keys()-self.seen.keys()):
            kind, row = self.archive[ident]
            self.note('archive_only_'+kind, row['event_id'][8:], ident, row['source_id'])

    def rankings(self):
        # The same request key for "latest" can have different dates in the
        # two bundles. Resolve it from each bundle's own selector.
        records = {}
        for file in [self.base/'rankings.csv', *sorted((self.base/'ranking-history').glob('rankings-*.csv'))]:
            for r in read_csv(file):
                if r['id'] in records:
                    self.note('duplicate_ranking', record=r['id'])
                records[r['id']] = (r['player_id'], r['category'], r['date'], r['rank'], r['points'],
                                    r['club_id'], r['source_id'])
        self.stats['archive_rankings'] = len(records)
        cover = self.manifests['ranking-history']['coverage']
        exceptions = {(r['row'], r['source_club'], r['published_club_id']) for r in cover['source_exceptions']}
        unknown = {(r['category'], r['date'], r['club']) for r in cover['unknown_clubs']}
        expected, found = set(), set()
        for bundle in ('.', 'ranking-history'):
            pages = [p for p in self.pages[bundle] if p.endpoint == 'customer_ranking.php']
            selector = next((p for p in pages if 'select-date' not in p.args), None)
            if not selector:
                self.note('ranking_selector_missing', detail=bundle)
                continue
            labels = options(selector.read(), 'agecategoryid')
            dates = {i: s[:10] for i, s in options(selector.read(), 'select-date').items()}
            expected.update((cat, d) for cat in labels for d in dates.values())
            for p in pages:
                if 'select-date' not in p.args:
                    continue
                cat, d = p.args['agecategoryid'], dates[p.args['select-date']]
                if (cat, d) in found:
                    self.note('duplicate_snapshot', record=f'{cat}/{d}', source=p.key)
                found.add((cat, d))
                seen = set()
                for _, cells in rows(p.read()):
                    if len(cells) != 8 or not cells[2].isdigit():
                        self.note('malformed_ranking', source=p.key)
                        continue
                    ident = f'httf-ranking-{d}-{cat}-{cells[2]}'
                    if ident in seen:
                        self.note('duplicate_source_ranking', record=ident, source=p.key)
                        continue
                    seen.add(ident)
                    stored = records.pop(ident, None)
                    if not stored:
                        self.note('missing_ranking', record=ident, source=p.key)
                        continue
                    values = ('httf-'+cells[2], labels[cat], d, cells[0], cells[7], club(cells[4]), p.key)
                    if stored == values:
                        self.stats['ranking_exact'] += 1
                    elif stored[:5] == values[:5] and stored[-1] == p.key and (
                            (ident, cells[4], stored[5]) in exceptions or
                            (not stored[5] and (labels[cat], d, cells[4]) in unknown)):
                        self.stats['ranking_club_exceptions'] += 1
                    else:
                        fields = ('player', 'category', 'date', 'rank', 'points', 'club', 'source')
                        self.note('ranking_mismatch', record=ident, source=p.key,
                                  detail=','.join(f for f,x,y in zip(fields, stored, values) if x != y))
                if not seen:
                    self.note('empty_ranking', source=p.key)
        for cat, day in sorted(expected-found):
            self.note('missing_snapshot', record=f'{cat}/{day}')
        self.stats['snapshots'] = len(found)
        for ident, record in records.items():
            self.note('archive_only_ranking', record=ident, source=record[-1])

    def standings(self):
        records = {}
        for row in read_csv(self.base/'standings'/'standings.csv'):
            if row['id'] in records:
                self.note('duplicate_standing', record=row['id'])
            records[row['id']] = row
        self.stats['archive_standings'] = len(records)
        rejected = {x['source_id'] for x in self.manifests['standings']['coverage']['standing_rejections']}
        seen = set()
        for p in self.pages['standings']:
            if 'agecategoryid_league' not in p.args:
                continue
            event, cat = p.args['event'], p.args['agecategoryid_league']
            tables = re.findall(r'<div\b[^>]*data-id="(\d+)"[^>]*>(.*?)</table>', p.read(), re.S)
            if not tables:
                self.note('no_standing_table', event, source=p.key)
            for group, table in tables:
                for _, cells in rows(table):
                    if len(cells) != 6 or not all(c.isdigit() for c in [cells[0], *cells[2:]]):
                        self.note('malformed_standing', event, group, p.key)
                        continue
                    ident = f'ttscore-standing-{group}-{cells[0]}'
                    if cells[1].endswith(' - BYE') and not any(map(int, cells[2:])):
                        self.stats['standing_byes'] += 1
                        continue
                    if ident in seen:
                        self.note('duplicate_source_standing', event, ident, p.key)
                    seen.add(ident)
                    stored = records.pop(ident, None)
                    if not stored:
                        self.note('rejected_standing' if p.key in rejected else 'missing_standing', event, ident, p.key)
                        continue
                    fields = dict(event_id='ttscore-'+event, group_id=group, category=self.categories.get((event, cat)),
                                  slot=cells[0], wins=cells[2], losses=cells[3], disqualified=cells[4],
                                  points=cells[5], source_id=p.key)
                    if (any(stored[k] != v for k, v in fields.items()) or
                            stored['club_name']+' - '+stored['team_name'] != cells[1]):
                        self.note('standing_mismatch', event, ident, p.key)
                    else:
                        self.stats['standing_exact'] += 1
        for ident, row in records.items():
            self.note('archive_only_standing', row['event_id'][8:], ident, row['source_id'])

    def candidates(self):
        """Check IDs a second way, ignoring side order and the fixture ID."""
        def signature(fields):
            ids = sorted(fields[k] for k in ('player1_id','player2_id','partner1_id','partner2_id')
                         if fields.get(k))
            return fields['date'], tuple(ids)

        played = defaultdict(list)
        for ident, (kind, row) in self.archive.items():
            if kind != 'fixture':
                played[signature(row)].append(ident)
        by_id = {r['id']: r for r in self.ledger}
        output = []
        for r in self.ledger:
            if r['status'] not in ('blocked_by_fixture', 'scored_without_identity', 'unexplained_missing'):
                continue
            fields = self.seen[r['id']][2]
            fixture = by_id.get('ttscore-game-'+r['parent'], {})
            total = self.sheets[r['parent']][-1] if r['parent'] else None
            day, ids = signature(fields)
            existing = '|'.join(played[day, ids]) if ids else 'unverified'
            event = self.events.get(r['event'], {})
            output.append(dict(event=r['event'], season=event.get('season',''), date=day, kind=r['kind'],
                               id=r['id'], status=r['status'], fixture=r['parent'],
                               fixture_label=fixture.get('detail',''),
                               fixture_score='-'.join(map(str, total)) if total else '',
                               score=fields.get('score1', fields.get('home_score',''))+'-'+
                                     fields.get('score2', fields.get('away_score','')),
                               games=fields.get('games',''), same_players_same_day=existing,
                               reasons=r['reasons'], source=r['source'], schedule=fixture.get('source', r['source'])))
        return sorted(output, key=lambda x:(x['date'], x['event'], x['fixture'], x['id']))

    def report(self, out):
        out.mkdir(parents=True, exist_ok=False)

        def write(name, columns, data):
            with (out/name).open('x', encoding='utf-8', newline='') as f:
                w = csv.DictWriter(f, fieldnames=columns)
                w.writeheader()
                w.writerows(data)

        columns = 'event id kind parent status date source detail reasons'.split()
        write('ledger.csv', columns, self.ledger)
        candidates = self.candidates()
        self.stats['review_candidates'] = len(candidates)
        self.stats['candidate_fixtures'] = len({r['fixture'] for r in candidates if r['fixture']})
        write('candidates.csv', ('event season date kind id status fixture fixture_label fixture_score score '
                                 'games same_players_same_day reasons source schedule').split(), candidates)
        write('review.csv', columns, (r for r in self.ledger if r['status'] not in
              {'matched','unused','bye','walkover','unplayed','empty_bracket','after_cutoff','known_unlinked','reviewed_unlinked'}))
        write('checks.csv', 'reason event record source detail'.split(), self.notes)
        keys = sorted(set().union(*(c.keys() for c in self.counts.values())))
        by_event = []
        for i, e in sorted(self.events.items(), key=lambda item: int(item[0])):
            by_event.append(dict(event=i, season=e['season'], name=e['name'], deferred=int(i in self.deferred),
                                 cutoff=self.cutoffs.get(i, self.cutoff), **{k:self.counts[i][k] for k in keys}))
        write('events.csv', ['event','season','name','deferred','cutoff',*keys], by_event)
        write('zero_results.csv', ['event','season','name','deferred','cutoff',*keys],
              (r for r in by_event if not any(r.get(k) for k in ('singles','doubles','fixture'))))
        summary = dict(version=(self.base.parent/'VERSION').read_text().strip(), cutoff=self.cutoff,
                       manifests={b:digest((self.base/b/'provenance.json').read_bytes()) for b in self.pages},
                       counts=self.stats, checks=Counter(r['reason'] for r in self.notes),
                       ledger={kind:Counter(r['status'] for r in self.ledger if r['kind'] == kind)
                               for kind in sorted({r['kind'] for r in self.ledger})})
        text = json.dumps(summary, indent=2, sort_keys=True, ensure_ascii=False)
        (out/'summary.json').write_text(text+'\n', encoding='utf-8')
        print(text)

    def evidence_errors(self):
        return [r for r in self.notes if r['reason'] in
                ('invalid_request', 'missing_or_corrupt_capture', 'csv_hash_mismatch')]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--imports', type=Path, required=True)
    parser.add_argument('--capture', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    if out.exists() or any(out.is_relative_to(p.resolve()) for p in (args.imports, args.capture)):
        parser.error('choose a new report directory outside imports and capture')
    audit = Audit(args.imports, args.capture)
    audit.load()
    if audit.evidence_errors():
        out.mkdir(parents=True, exist_ok=False)
        (out/'evidence_errors.json').write_text(json.dumps(audit.evidence_errors(), indent=2)+'\n')
        raise SystemExit('Evidence verification failed. See evidence_errors.json. No comparisons made.')
    audit.structure()
    audit.schedules()
    audit.teams()
    audit.rankings()
    audit.standings()
    audit.report(out)


if __name__ == '__main__':
    main()
