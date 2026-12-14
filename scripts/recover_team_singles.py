"""One reviewed historical recovery. Only writes a NEW, separate imports folder."""
import argparse
from collections import Counter
import csv
from datetime import datetime
import json
from pathlib import Path
import shutil
from urllib.parse import parse_qs, urlsplit

from audit_completeness import Cache
from import_csv import DataError, ROOT, build
from ttscore import BASE, Importer, digest, schedule_rows, team_totals

REVIEW = ROOT/'data/reviewed-team-singles.json'
REVIEW_SHA = 'dc7034c21ae650ba69a22383343f19be1fbed640f262c130bce7d86537f4858a'


def require(condition, message):
    if not condition:
        raise DataError(message)


def evidence(cache, requests, spec, kind):
    key = spec[kind]
    meta = requests[key]
    require(meta['sha256'] == spec[kind+'_sha256'], f'Changed {kind} for {spec["event"]}')
    return cache.verify(key, meta).read()


def checked_rows(entries, spec):
    """Do not change the default fixture decision or infer the missing winner."""
    try:
        team_totals(entries)
    except DataError as err:
        require(str(err) == spec['reason'] == 'fixture_winner_disagrees', 'Unexpected fixture issue')
    else:
        raise DataError('Fixture is no longer disputed')
    selected, conflicts = {}, []
    for entry in entries:
        game = entry['team_games']
        ident = 'ttscore-team-game-'+game['ID']
        if not game.get('Score') and game['Winner'] in ('-1', '0', None, ''):
            continue
        if game['ID'] == spec['excluded_row']:
            require(game['Winner'] not in (game['Home'], game['Away']), 'Dispute changed')
            conflicts.append(ident)
            continue
        require(ident in spec['matches'] and ident not in selected, f'Unexpected row {ident}')
        require(all(int(game.get(s+'_2') or 0) <= 0 for s in ('Home','Away')), 'Expected singles')
        selected[ident] = entry
    require(len(conflicts) == 1 and sorted(selected) == sorted(spec['matches']), 'Sheet scope changed')
    return selected


def recover(base, capture, out):
    require(not out.exists() and not any(out.resolve().is_relative_to(p.resolve())
                                        for p in (base, capture, ROOT/'imports')), 'Use a new staging folder')
    raw = REVIEW.read_bytes()
    require(digest(raw) == REVIEW_SHA, 'Review has changed')
    review = json.loads(raw)
    original = build(base, ROOT/'data/verified_events.json')
    manifest = original['meta']['provenance']
    coverage = manifest['coverage']
    require('reviewed_team_singles' not in coverage, 'Recovery already applied')
    requests = manifest['requests']
    players = {r['id']: r for r in original['players']}
    clubs = {r['name']: r['id'] for r in original['clubs']}
    held = {r['id'] for t in ('matches','doubles','fixtures') for r in original[t]}
    changes = json.loads((ROOT/'data/identity-corrections.json').read_bytes())
    corrected = {r['from']: r['to'] for r in changes['players']}

    def signature(row):
        return row['date'], tuple(sorted(corrected.get(i,i) for i in (row['player1_id'],row['player2_id'])))

    played = {signature(row) for row in original['matches']}
    standings = json.loads((base/'standings/provenance.json').read_bytes())['coverage']['standings']
    cache = Cache(capture)
    new = []
    for fid, spec in review.items():
        event = spec['event']
        require('ttscore-game-'+fid not in held and 'ttscore-team-game-'+spec['excluded_row'] not in held,
                f'Parent or disputed result already present for {fid}')
        require(any(i.get('event') == event and i.get('game') == fid and i.get('reason') == spec['reason']
                    and i.get('source_id') == spec['sheet'] for i in coverage['issues']), 'Missing fixture issue')
        require(requests[spec['sheet']]['request']['url'] == BASE+'/admin/ajax/team_games.php?game='+fid+'&customer=24',
                'Sheet is not for this fixture')
        schedule = evidence(cache, requests, spec, 'schedule')
        sheet = evidence(cache, requests, spec, 'sheet')
        group = parse_qs(urlsplit(requests[spec['schedule']]['request']['url']).query)['group'][0]
        category, = [s['category'] for s in standings if s['event']==event and s['group']==group]
        cells, = [cells for game,cells in schedule_rows(schedule) if game == fid]
        home, away = cells[3].split(' - ')
        fixture = dict(id='ttscore-game-'+fid, event_id='ttscore-'+event,
                       date=datetime.strptime(cells[1].split(' / ')[0],'%y-%m-%d').date().isoformat(),
                       home_club_id=clubs[home], away_club_id=clubs[away])
        require(home != away and 'W.O' not in cells[4], 'Ambiguous fixture')
        parser = Importer(None)
        selected = checked_rows(json.loads(sheet)['data'], spec)
        for ident, entry in selected.items():
            row = parser.team_match(entry, event, fixture, spec['sheet'], category, cells[0])
            require(row and row['id']==ident and 'winner_id' in row and ident not in held, f'Invalid {ident}')
            for pid in (row['player1_id'], row['player2_id']):
                require(pid.startswith('httf-') and pid in players, 'Unknown registration')
                require(parser.data['players'][pid]['name'] in [players[pid]['name'], *players[pid]['aliases'].split('|')],
                        'Identity mismatch')
            sig = signature(row)
            require(len(set(sig[1])) == 2 and sig not in played, f'Possible duplicate {ident}')
            played.add(sig)
            held.add(ident)
            del row['fixture_id']  # Source parent is documented separately, never a published fixture.
            new.append(row)
        counts = Counter(r['event_id'] for r in original['matches'])
        for collection, field in [('events','singles'), ('leagues','singles_imported')]:
            record = coverage[collection][event]
            require(record[field] == counts['ttscore-'+event], 'Stale coverage')
            record[field] += len(selected)
    require(len(new) == 22, 'Wrong recovery size')
    coverage['reviewed_team_singles'] = review
    shutil.copytree(base, out)
    with (base/'matches.csv').open(encoding='utf-8', newline='') as source, (
            out/'matches.csv').open('w', encoding='utf-8', newline='') as target:
        reader = csv.DictReader(source)
        writer = csv.DictWriter(target, fieldnames=reader.fieldnames)
        writer.writeheader()
        writer.writerows(sorted([*reader,*new], key=lambda r:r['id']))
    manifest['csv_sha256']['matches.csv'] = digest((out/'matches.csv').read_bytes())
    (out/'provenance.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2,sort_keys=True)+'\n',
                                       encoding='utf-8')
    result = build(out, ROOT/'data/verified_events.json')
    require(len(result['matches']) == len(original['matches'])+22, 'Unexpected total')
    print(f"Verified {len(new)} additions. Staged {len(result['matches'])} singles in {out}.")


if __name__ == '__main__':
    args = argparse.ArgumentParser(description=__doc__)
    for name in ('base','capture','out'):
        args.add_argument('--'+name, required=True, type=Path)
    opt = args.parse_args()
    recover(opt.base, opt.capture, opt.out)
