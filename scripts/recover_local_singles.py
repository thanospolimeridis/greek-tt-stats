"""Offline recovery of six singles in event 506. Writes only a new imports directory."""
import argparse
from collections import Counter
import json
from pathlib import Path
import shutil
from types import SimpleNamespace

from audit_completeness import Cache
from historical import game_score, restore_base
from import_csv import DataError, ROOT, build
from ttscore import Importer, clean, schedule_rows

# Frozen request keys and SHA-256 values from the 14 December 2026 review.
SOURCES = {
    'schedule': ('a17dd269ff7e7d7cc5b901660e8262156ca22a0fa8c0352da014c7a3fbdd2257',
                 '1a36d7b6c96dd4cb66434ce299f8134e649c9072dfd4c09fcd2b5be403464c9c'),
    'standings': ('e6bc68463bcb592df53194fa98de2ae232b080d4373ee25babe54ef6b03b0318',
                  'c374789ac7af9dbe7be2f09eb17fb5a7eead8cbdd2de211912489995b744a9ee'),
    'roster': ('7c639dcef1bd2902f4f253c52653e2699fbd6c02dd29e50f1b1e11a7c25c9b89',
               'fa2c5363eb5128ec02954690d91d7b679e9b5be94024dd9c93aff1b95bb00fed'),
    'day': ('489f534657f9027edd7a7276d3368497cda33cd1fdef8eb4d007436897644e17',
            '16a4e43cd1d0e6a02ad5af7c25304e890f0a5085100374f907e65309cc6735ff'),
}
# Home and away are participant numbers within event 506, never federation numbers.
PAIRS = {'152242': (29608, 29495), '152244': (29577, 29608), '152247': (29608, 29631),
         '152248': (29495, 29577), '152250': (29631, 29495), '152254': (29577, 29631)}
WALKOVERS = {'152241', '152245', '152251', '152253'}
DAY = '2022-04-10'
CATEGORY = 'ΑΝΔΡΕΣ -49'


def require(ok, message):
    if not ok:
        raise DataError(message)


def evidence(capture, records):
    cache = Cache(capture)
    pages = {}
    for kind, (key, sha) in SOURCES.items():
        if kind in ('roster', 'day'):
            require(key not in records, 'Supplement already cited')
            records[key] = json.loads((capture/'ttscore'/f'{key}.json').read_bytes())
        require(records[key]['sha256'] == sha, f'Changed evidence for {kind}')
        pages[kind] = cache.verify(key, records[key]).read()
    return pages


def name(person):
    return clean(person['LastName']+' '+person['FirstName'])


def participants(roster):
    result = {}
    for p in roster:
        require((p['EventID'], p['CategoryID'], p['catname'], p['Team'], p['AM']) ==
                (506, 401, CATEGORY, 0, ''), 'Unexpected participant scope or registration')
        require(name(p) and name(p) not in result, 'Ambiguous name')
        result[name(p)] = p
    require(len(result) == 5 and {p['ID'] for p in result.values()} ==
            {29495, 29496, 29577, 29608, 29631}, 'Unexpected roster')
    return result


def bind(game, cells, day, roster):
    rows = [r for r in day if r['games']['ID'] == game]
    require(len(rows) == 1, 'Expected exactly one daily schedule entry')
    row = rows[0]
    info = row['games']
    require(info['Date'] == DAY and info['Table'] == cells[2] and
            cells[1] == DAY[2:]+' / '+info['Time'], 'Conflicting date, time or table')
    labels = cells[3].split(' - ')
    require(len(labels) == 2, 'Expected two sides')
    sides = []
    for side, label in zip(('homep', 'awayp'), labels):
        full = name(row[side])
        require(not row[side]['AM'] and full in roster and label.endswith('.') and
                full.startswith(label[:-1]), 'Unverified participant')
        sides.append(roster[full])
    require(tuple(p['ID'] for p in sides) == PAIRS[game], 'Changed pairing')
    return sides


def recover(base, capture, out):
    require(not out.exists() and not any(out.resolve().is_relative_to(p.resolve())
            for p in (base, capture, ROOT/'imports')), 'Use a new staging folder')
    importer = Importer(SimpleNamespace(records={}))
    restore_base(importer, base)
    coverage = importer.coverage
    data = importer.data
    require('506' not in coverage.get('reviewed_individual_leagues', {}), 'Already recovered')
    require(coverage['events']['506']['singles'] == 15 and
            coverage['leagues']['506']['singles_imported'] == 0 and
            sum(r['event_id'] == 'ttscore-506' for r in data['matches'].values()) == 15 and
            not any(r['event_id'] == 'ttscore-506' for r in data['fixtures'].values()), 'Unexpected baseline')
    records = importer.client.records
    pages = evidence(capture, records)
    require('data-id="133014"' in pages['standings'] and 'refreshScheduleTable(0)' in pages['schedule'],
            'Wrong group or discipline')
    roster = participants(json.loads(pages['roster']))
    day = json.loads(pages['day'])['data']
    rows = schedule_rows(pages['schedule'])
    require(Counter(g for g, _ in rows) == Counter(set(PAIRS) | WALKOVERS), 'Unexpected schedule')
    require(all((c[4] == 'W.O') == (g in WALKOVERS) for g, c in rows), 'Changed walkover')
    held = set().union(*(data[k] for k in ('matches', 'fixtures', 'doubles')))
    prior = set(data['players'])
    clubs = set(data['clubs'])
    opponents = set()
    for game, cells in rows:
        ident = 'ttscore-game-'+game
        require(ident not in held, 'Already archived')
        if game in WALKOVERS:
            continue
        result = game_score(cells)
        require(result and result['date'] == DAY and result['best_of'] == '5', 'Incomplete result')
        sides = bind(game, cells, day, roster)
        ids = [importer.player('', name(p), '506-'+str(p['ID']), SOURCES['roster'][0]) for p in sides]
        pair = frozenset(ids)
        require(len(pair) == 2 and not pair & prior and pair not in opponents, 'Identity or pairing conflict')
        opponents.add(pair)
        team = [importer.club(p['clubname'] or '') for p in sides]
        require(set(data['clubs']) == clubs, 'Unknown affiliation')
        importer.put('matches', dict(result, id=ident, event_id='ttscore-506', category=CATEGORY,
            phase='groups', round=cells[0], player1_id=ids[0], player2_id=ids[1],
            winner_id=ids[int(result['score2'] > result['score1'])], club1_id=team[0], club2_id=team[1],
            source_id=SOURCES['schedule'][0], source_url=records[SOURCES['schedule'][0]]['request']['url']))
    require(len(opponents) == 6 and len(set(data['players'])-prior) == 4, 'Wrong recovery size')
    coverage['events']['506']['singles'] += 6
    coverage['leagues']['506']['singles_imported'] += 6
    coverage.setdefault('reviewed_individual_leagues', {})['506'] = dict(
        category='401', group='133014', date=DAY, reviewed='2026-12-14',
        matches=sorted(PAIRS), excluded_walkovers=sorted(WALKOVERS),
        players=sorted(set(data['players'])-prior),
        **{role: key for role, (key, _) in SOURCES.items()})
    shutil.copytree(base, out)
    importer.export(out)
    build(out, ROOT/'data'/'verified_events.json')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('base', 'capture', 'out'):
        parser.add_argument('--'+key, type=Path, required=True)
    recover(**vars(parser.parse_args()))
