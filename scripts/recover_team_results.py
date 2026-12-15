"""One-off offline reconstruction of four reviewed team results in a new directory."""
import argparse
import csv
import json
import shutil
from copy import deepcopy
from itertools import combinations
from pathlib import Path

from audit_completeness import Cache, rubbers, valid_games
from import_csv import ROOT, build
from recover_score_gaps import only, require
from ttscore import Importer, digest, schedule_rows, team_totals

REVIEW = ROOT / 'data/reviewed-team-results.json'
SHA = '19ce8d578ed95a0b2de53eb04afdd8f45c638771248bc861ddec0073cf0cb2b4'
MARKER = 'reviewed_team_results'
ISSUES = {'105517': 'invalid_points', '112198': 'invalid_points',
          '109880': 'missing_identity', '99953': 'duplicate_identity'}


def sources(capture, spec, requests):
    cache = Cache(capture)
    pages = {}
    for key, sha in spec['evidence'].items():
        meta = json.loads(only(cache.index[key], 'source copy').read_bytes())
        require(meta['sha256'] == sha == requests[key]['sha256'], 'Source changed')
        pages[key] = cache.verify(key, meta)
    return pages


def corrected(entry, sheet):
    """Change one in-memory sheet row, keeping the complete source intact."""
    ident = entry['row']['id'].removeprefix('ttscore-team-game-')
    require(ident in ISSUES, 'Unreviewed ID')
    data = sheet['data']
    j = only((j for j, t in enumerate(data) if t['team_games']['ID'] == ident), 'target')
    item = deepcopy(data[j])
    g = item['team_games']
    raw = [(int(g[f'{p}H']), int(g[f'{p}A'])) for p in range(1, 8)]
    while raw and raw[-1] == (0, 0):
        raw.pop()
    require('|'.join(f'{a}:{b}' for a, b in raw) == entry['raw']
            and g['Score'] == entry['declared'] and g['Winner'] == g['Home']
            and rubbers(item, entry['event'])[1] == ISSUES[ident], 'Changed source result')
    if ident == '105517':
        choices = [s for s in combinations(raw, 3) if valid_games(s, (3, 0), 3)]
        require(choices == [tuple(raw[:3])] and raw[3:] == [(0, 11)], 'Ambiguous surplus')
        g['4H'] = g['4A'] = '0'
    elif ident == '99953':
        options = {o['value'] for o in sheet['options']['team_games.Home'] if o['value']}
        require(j == 2 and g['Home_player'] == 'AD' and options == {'12353', '12354'}
                and g['Home'] == g['Home_2'] == data[1]['team_games']['Home'] == '12354'
                and data[0]['team_games']['Home'] == '12353'
                and str(data[0]['homep_1']['AM']) == '27684', 'Ambiguous partner')
        g['Home_2'] = '12353'
        item['homep_2'] = deepcopy(data[0]['homep_1'])
    elif ident == '109880':
        require(j == 5 and len(data) == 7 and (g['Home_player'], g['Away_player']) == ('A2', 'B3')
                and g['Home'] == data[1]['team_games']['Home']
                and g['Away'] == data[2]['team_games']['Away']
                and g['Home_2'] == data[6]['team_games']['Home'] == '15340'
                and g['Away_2'] == '-1' and data[6]['team_games']['ID'] == '109881'
                and rubbers(data[6], entry['event'])[:2] == ('doubles', 'scored'), 'Unexpected rotation')
        g['Home_2'] = '-1'
        item['homep_2'] = {}
    else:
        require(j == 3 and g['Score'] == '3-1' and raw[1] == (14, 12) and len(raw) == 5
                and entry['report'].startswith('https://www.novasports.gr/'), 'Report conflict')
        g['2H'], g['2A'] = g['2A'], g['2H']
        g['Score'] = '3-2'
    require(rubbers(item, entry['event'])[:2] == (entry['kind'], 'scored'), 'Invalid repair')
    return j, item


def reconstruct(entry, pages, original):
    ref = entry['row']
    fid = entry['fixture']
    fixture = only((f for f in original['fixtures'] if f['id'] == 'ttscore-game-'+fid), 'fixture')
    require(fixture['source_id'] == entry['summary'] and fixture['event_id'] == ref['event_id']
            and fixture['status'] == 'completed' and fixture['date'] == ref['date'], 'Fixture changed')
    schedule = schedule_rows(pages[entry['summary']].read())
    cells = only((c for i, c in schedule if i == fid), 'fixture schedule')
    sheet = json.loads(pages[entry['source_key']].read())
    total = [fixture['home_score'], fixture['away_score']]
    require('W.O' not in cells[4] and cells[0] == ref['round'] and cells[1][:8] == ref['date'][2:]
            and list(map(int, cells[5].split('-'))) == team_totals(sheet['data']) == total,
            'Fixture schedule or total changed')
    j, item = corrected(entry, sheet)
    result = Importer(None).team_match(item, entry['event'], fixture, entry['source_key'],
                                      ref['category'], ref['round'])
    result['phase'] = ref['phase']
    require(result == ref, 'Unreviewed result')
    siblings = {r['id']: r for table in ('matches', 'doubles') for r in original[table]
                if r.get('fixture_id') == fixture['id']}
    replay = list(sheet['data'])
    replay[j] = item
    for p, t in enumerate(replay):
        kind, state, fields = rubbers(t, entry['event'])
        if state == 'unused':
            continue
        key = 'ttscore-team-game-' + t['team_games']['ID']
        row = result if p == j else siblings.pop(key, None)
        require(state == 'scored' and row and row['id'] == key
                and (kind == 'doubles') == ('winner_side' in row)
                and all(str(row[k]) == str(v) for k, v in fields.items() if k != 'games')
                and (row['games'] if p == j else '|'.join(f'{a}:{b}' for a, b in row['games'])) == fields['games']
                and all(row.get(k, '') == ref[k] for k in ('date','round','phase','category','source_id')),
                'Sibling or score disagreement')
    require(not siblings and team_totals(replay) == total, 'Incomplete fixture')
    return result


def recover(base, capture, out):
    require(not out.exists() and not any(out.resolve().is_relative_to(p.resolve())
            for p in (base, capture, ROOT/'imports')), 'Use a fresh staging directory')
    blob = REVIEW.read_bytes()
    require(digest(blob) == SHA, 'Review changed')
    spec = json.loads(blob)
    original = build(base, ROOT/'data/verified_events.json')
    manifest = original['meta']['provenance']
    c = manifest['coverage']
    require(MARKER not in c, 'Already staged')
    pages = sources(capture, spec, manifest['requests'])
    aliases = {r['from']: r['to'] for r in json.loads((ROOT/'data/identity-corrections.json').read_bytes())['players']}
    roster = {r['id'] for r in original['players']}

    def signature(r):
        members = frozenset(aliases.get(r[k], r[k]) for k in
                            ('player1_id','player2_id','partner1_id','partner2_id') if r.get(k))
        return r['date'], members

    held = {r['id'] for t in ('matches','doubles','fixtures') for r in original[t]}
    played = {signature(r) for t in ('matches','doubles') for r in original[t]}
    adds = {'matches': [], 'doubles': []}
    for ident, entry in spec['entries'].items():
        e, kind = entry['event'], entry['kind']
        event = c['events'][e]
        table = 'matches' if kind == 'singles' else 'doubles'
        require(ident not in held and event.get('scope') != 'available_results'
                and not event.get('snapshot_date'), 'Existing row or open event')
        issue = only((r for r in c['issues'] if r['event'] == e and r.get('row') == ident.split('-')[-1]
                      and r.get('source_id') == entry['source_key']), 'prior issue')
        require(issue['reason'] == entry['issue'] and issue['game'] == entry['fixture'], 'Different issue')
        row = reconstruct(entry, pages, original)
        sig = signature(row)
        require(row['id'] == ident and sig not in played and len(sig[1]) == (2 if kind == 'singles' else 4)
                and sig[1] <= roster and all(p.startswith('httf-') for p in sig[1]), 'Duplicate or unknown athlete')
        require(event[kind] == sum(m['event_id'] == row['event_id'] for m in original[table]), 'Stale coverage')
        scope = c['leagues' if e == '701' else 'team_tournaments'][e]
        require(scope['review_rows'] > 0 and scope['excluded_rows'] > 0, 'Invalid scope')
        scope['review_rows'] -= 1
        scope['excluded_rows'] -= 1
        scope[kind+'_imported'] += 1
        event[kind] += 1
        held.add(ident)
        played.add(sig)
        adds[table].append(row)
    require([len(adds[t]) for t in ('matches', 'doubles')] == [3, 1], 'Wrong scope')
    c[MARKER] = spec
    shutil.copytree(base, out)
    for table, new in adds.items():
        name = table+'.csv'
        with (base/name).open(encoding='utf-8', newline='') as src, (out/name).open('w', encoding='utf-8', newline='') as dst:
            reader = csv.DictReader(src)
            writer = csv.DictWriter(dst, fieldnames=reader.fieldnames)
            writer.writeheader()
            writer.writerows(sorted([*reader, *new], key=lambda r: r['id']))
        manifest['csv_sha256'][name] = digest((out/name).read_bytes())
    (out/'provenance.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True)+'\n', encoding='utf-8')
    result = build(out, ROOT/'data/verified_events.json')
    for t, new in adds.items():
        require(len(result[t]) == len(original[t])+len(new), 'Wrong total')
    print('Verified three singles and one doubles in the private output.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('base', 'capture', 'out'):
        parser.add_argument('--'+name, type=Path, required=True)
    recover(**vars(parser.parse_args()))
