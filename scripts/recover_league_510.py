"""Reconstruct TTScore 510's individual league offline. Output must be a new directory."""
import argparse
from collections import Counter
import csv
from itertools import combinations
import json
from pathlib import Path
import shutil

from audit_completeness import Cache, options, rows
from historical import game_score
from import_csv import DataError, ROOT, build
from ttscore import BASE, Importer, digest, schedule_rows

SCOPE = ROOT/'data/league-510.json'
PIN = '0f8d280169fe3cbb0fc2936afc6f2a82111283a5c25a90124bc43995a9517bc4'


def require(ok, message):
    if not ok:
        raise DataError(message)


def sources(cache_dir, spec, requests):
    cache = Cache(cache_dir)
    pages = {}
    for kind in ('nav','selector','standings','schedule','roster','day'):
        key = spec[kind]
        require(len(cache.index[key]) == 1, 'Expected one evidence copy for '+kind)
        meta = json.loads(cache.index[key][0].read_bytes())
        require(meta['sha256'] == spec['evidence'][key], 'Wrong evidence for '+kind)
        pages[kind] = cache.verify(key, meta).read()
        if kind == 'nav':
            require(requests[key]['sha256'] == meta['sha256'], 'Changed navigation')
        else:
            require(key not in requests, 'Already known source')
            requests[key] = meta
    require('tournament_groups_league.php?event=510&customer=24' in pages['nav'], 'League link missing')
    require(options(pages['selector'], 'agecategoryid_league') == {'291':'ΕΦΗΒΩΝ'}, 'Category changed')
    require('data-id="138690"' in pages['standings'] and 'refreshScheduleTable(0)' in pages['schedule'],
            'Wrong group or discipline')
    return pages


def fullname(p):
    return ' '.join((p['LastName']+' '+p['FirstName']).split())


def reconstruct(pages, spec, base):
    people = json.loads(pages['roster'])
    require(len(people)==len({p['AM'] for p in people})==len({p['ID'] for p in people})==5,
            'Roster changed')
    players = {p['id']:p for p in base['players']}
    clubs = {c['id'] for c in base['clubs']}
    held = {m['id'] for table in ('matches','fixtures','doubles') for m in base[table]}
    existing = {frozenset([m['player1_id'],m['player2_id']]) for m in base['matches'] if m['date']==spec['date']}
    roster = {}
    for p in people:
        require(p['EventID']==510 and p['CategoryID']==291 and not p['Team'] and int(p['AM'])>0, 'Wrong roster')
        pid = 'httf-'+str(p['AM'])
        q = players[pid]
        require(fullname(p) in [q['name'],*q['aliases'].split('|')], 'Unconfirmed name')
        require(Importer(None).club(p['clubname']) in clubs, 'Unknown club')
        roster[pid] = p
    entries = json.loads(pages['day'])['data']
    schedule = schedule_rows(pages['schedule'])
    require(Counter(i for i,v in schedule) == Counter(spec['matches']+spec['excluded_walkovers']),
            'Unexpected league schedule')
    require({i for i,v in schedule} == {z['games']['ID'] for z in entries if 'ttscore-game-'+z['games']['ID'] not in held},
            'Unexpected calendar difference')
    matches, seen, by_name = [], set(), {}
    wins, losses, defaults = Counter(), Counter(), Counter()
    for i, cells in schedule:
        ident = 'ttscore-game-'+i
        require(ident not in held, 'Already archived')
        rows_of_day = [z for z in entries if z['games']['ID'] == i]
        require(len(rows_of_day)==1,'Daily match is absent or ambiguous')
        z = rows_of_day[0]
        g = z['games']
        require(g['Date']==spec['date'] and g['Date'][2:]+' / '+g['Time']==cells[1]
                and g['Table']==cells[2] and str(g['AA'])==cells[0], 'Daily schedule differs')
        names = cells[3].split(' - ')
        require(len(names)==2, 'Expected two sides')
        sides, affiliations = [], []
        for field,short in zip(('homep','awayp'),names):
            pid = 'httf-'+str(z[field]['AM'])
            p = roster[pid]
            require(fullname(p)==fullname(z[field]) and fullname(p).startswith(short.rstrip('.')), 'Identity mismatch')
            label = short+' - '+p['clubname']
            require(by_name.setdefault(label,pid)==pid, 'Ambiguous name')
            sides.append(pid)
            affiliations.append(Importer(None).club(p['clubname']))
        pair = frozenset(sides)
        require(len(pair)==2 and pair not in seen and pair not in existing,'Duplicate pairing')
        seen.add(pair)
        is_default = cells[4]=='W.O'
        require(is_default == (i in spec['excluded_walkovers']), 'Walkover changed')
        if is_default:
            require(cells[5] in ('0 - 3','3 - 0'), 'Unexpected default score')
            defaults[sides[int(cells[5]=='3 - 0')]] += 1
            continue
        result = game_score(cells)
        require(result and result['date']==spec['date'] and result['best_of']=='5', 'Incomplete singles')
        winner = int(result['score1']<result['score2'])
        wins[sides[winner]]+=1
        losses[sides[1-winner]]+=1
        matches.append(dict(result, id=ident, event_id='ttscore-510', category='ΕΦΗΒΩΝ', phase='groups',
                            round=cells[0], player1_id=sides[0], player2_id=sides[1], winner_id=sides[winner],
                            club1_id=affiliations[0], club2_id=affiliations[1], source_id=spec['schedule'],
                            source_url=BASE+'/tournament_groups_league.php?group=138690&customer=24'))
    require(sorted(wins.keys()|losses.keys())==spec['players'] and len(matches)==6
            and seen=={frozenset(p) for p in combinations(roster,2)}
            and defaults=={'httf-25306':4}, 'Incomplete round robin')
    checked = set()
    for _, cells in rows(pages['standings']):
        if not cells:
            continue
        pid = by_name[cells[1]]
        require(pid not in checked and list(map(int,cells[2:])) ==
                [wins[pid],losses[pid],defaults[pid],2*wins[pid]+losses[pid]], 'League totals disagree')
        checked.add(pid)
    require(checked==set(roster), 'Missing league participant')
    return matches


def recover(base, capture, out):
    require(not out.exists() and not any(out.resolve().is_relative_to(p.resolve())
                                        for p in (base,capture,ROOT/'imports')), 'Use a new staging folder')
    blob = SCOPE.read_bytes()
    require(digest(blob)==PIN, 'Changed scope')
    spec = json.loads(blob)
    original = build(base,ROOT/'data/verified_events.json')
    manifest = original['meta']['provenance']
    c = manifest['coverage']
    event = c['events']['510']
    require(event['singles']==11 and event['groups_visited']==7 and '510' not in c['leagues']
            and not event.get('snapshot_date') and '510' not in c['reviewed_individual_leagues'],
            'Changed baseline')
    pages = sources(capture,spec,manifest['requests'])
    matches = reconstruct(pages,spec,original)
    event['singles'] += 6
    event['groups_visited'] += 1
    event['phases'] = ['league',*event['phases']]
    event['categories_discovered'] += 1
    event['categories_selected'] += 1
    c['reviewed_individual_leagues']['510'] = spec
    shutil.copytree(base,out)
    with (base/'matches.csv').open(encoding='utf-8',newline='') as source, (out/'matches.csv').open('w',encoding='utf-8',newline='') as target:
        reader = csv.DictReader(source)
        writer = csv.DictWriter(target,fieldnames=reader.fieldnames)
        writer.writeheader()
        writer.writerows(sorted([*reader,*matches],key=lambda m:m['id']))
    manifest['csv_sha256']['matches.csv'] = digest((out/'matches.csv').read_bytes())
    (out/'provenance.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')
    data = build(out,ROOT/'data/verified_events.json')
    require(len(data['matches'])==len(original['matches'])+6, 'Wrong count')
    print('Verified all ten league pairings, six singles and four defaults. Five standings reconcile.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('base','capture','out'):
        parser.add_argument('--'+key,type=Path,required=True)
    recover(**vars(parser.parse_args()))
