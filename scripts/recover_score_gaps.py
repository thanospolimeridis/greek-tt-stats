"""Private offline replay of closed competitions with a single internal 0–0 slot.

Read the signed-off list and source files. Write only to a new staging folder.
No change to the collector, the refresh process, or the original data.
"""
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import csv
import json
from pathlib import Path
import re
import shutil
from urllib.parse import parse_qs, urlsplit

from audit_completeness import Cache, PLAYER, clean, rows, valid_games
from historical import game_score
from import_csv import DataError, ROOT, build
from ttscore import BASE, Importer, digest, schedule_rows, team_totals

REVIEW = ROOT/'data/reviewed-score-gaps.json'
REVIEW_SHA = '3adb3676150d267aeebe94b474771695555e92b43858a00735ea335051e7cfe3'


def require(value, message):
    if not value:
        raise DataError(message)


def omit_gap(raw, score):
    """No truncation, substitutions, reordering or default scores."""
    require(re.fullmatch(r'\d+:\d+(?:\|\d+:\d+)+', raw), 'Unexpected point syntax')
    points = [tuple(map(int, game.split(':'))) for game in raw.split('|')]
    require(points.count((0, 0)) == 1 and (0, 0) in points[1:-1], 'Expected one internal 0–0')
    cleaned = [game for game in points if game != (0, 0)]
    require(valid_games(cleaned, score, 3), 'Score still invalid')
    require(any(min(game) > 0 for game in cleaned), 'Possible default')
    return cleaned


def only(values, label):
    values = list(values)
    require(len(values) == 1, 'Expected one '+label)
    return values[0]


def team(spec, pages, original):
    fid = spec['fixture']
    ref = spec['row']
    fixture = only((f for f in original['fixtures'] if f['id'] == 'ttscore-game-'+fid), 'fixture')
    require(fixture['source_id'] == spec['summary'] and fixture['event_id'] == ref['event_id']
            and fixture['status'] == 'completed', 'Fixture mismatch')
    schedule = pages[spec['summary']].read()
    cells = only((v for i, v in schedule_rows(schedule) if i == fid), 'schedule')
    require('W.O' not in cells[4] and cells[0] == ref['round'], 'Unexpected fixture')
    entries = json.loads(pages[spec['source_key']].read())['data']
    totals = team_totals(entries)
    require(totals == [fixture['home_score'], fixture['away_score']]
            and totals == list(map(int, cells[5].split('-'))), 'Official total mismatch')
    g_id = ref['id'].split('-')[-1]
    entry = deepcopy(only((e for e in entries if e['team_games']['ID'] == g_id), 'sheet row'))
    g = entry['team_games']
    raw = [(g[str(n)+'H'], g[str(n)+'A']) for n in range(1, 8)]
    while raw and raw[-1] == ('0', '0'):
        raw.pop()
    require('|'.join(':'.join(v) for v in raw) == spec['raw'], 'Changed raw team score')
    cleaned = omit_gap(spec['raw'], tuple(map(int, g['Score'].split('-'))))
    for n, (home, away) in enumerate(cleaned+[(0, 0)]*(7-len(cleaned)), 1):
        g[f'{n}H'], g[f'{n}A'] = str(home), str(away)
    slots = defaultdict(set)
    for e in entries:
        line = e['team_games']
        if not line['Score'] or line['Home_player'] == 'AD':
            continue
        for side in ('Home', 'Away'):
            slots[line[side+'_player']].add(line[side])
    require(all(len(ids) == 1 for ids in slots.values()), 'Position conflict')
    parser = Importer(None)
    row = parser.team_match(entry, spec['event'], fixture, spec['source_key'], ref['category'], ref['round'])
    if ref.get('phase'):
        row['phase'] = ref['phase']
    siblings = [x for t in ('matches', 'doubles') for x in original[t] if x.get('fixture_id') == fixture['id']]
    require({(s['category'], s['round'], s['phase']) for s in siblings} ==
            {(row['category'], row['round'], row.get('phase',''))}, 'Inconsistent team category')
    wins = Counter(int(int(m['score2']) > int(m['score1'])) for m in siblings+[row])
    require(totals == [wins[0], wins[1]], 'Sheet not reconciled')
    return row


def group(spec, pages):
    ref = spec['row']
    ident = ref['id'].split('-')[-1]
    cells = only((v for i, v in schedule_rows(pages[spec['source_key']].read()) if i == ident), 'group row')
    require(cells[4].replace('-', ':').replace(' ', '|') == spec['raw'], 'Changed group score')
    score = tuple(map(int, cells[5].split('-')))
    games = omit_gap(spec['raw'], score)
    result = game_score([*cells[:4], ' '.join(f'{a}-{b}' for a, b in games), cells[5]])
    mat = only((t for t in re.findall(r'<table\b.*?</table>', pages[spec['summary']].read(), re.S)
                if "loadSchedule('"+spec['group']+"'" in t), 'group table')
    columns = re.findall(r'data-playerid="(\d+)"', mat)
    labels = []
    for side, pid in enumerate(spec['pair']):
        line = only((t for t in re.findall(r'<tr\b.*?</tr>', mat, re.S)
                     if PLAYER.search(t) and PLAYER.search(t)[1] == pid), 'matrix player')
        labels.append(clean(only((a for a in re.findall(r'<a\b[^>]+>.*?</a>', line, re.S)
                                  if PLAYER.search(a)), 'matrix name')))
        vs = [clean(t) for t in re.findall(r'<td class="vs\b[^"]*"[^>]*>(.*?)</td>', line, re.S)]
        require(len(columns) == len(vs) and vs[columns.index(spec['pair'][1-side])] ==
                f'{score[side]}-{score[1-side]}', 'Matrix does not confirm result')
        played = [tuple(map(int, t.split('-'))) for t in vs if t and 'W.O' not in t]
        wins = sum(a > b for a, b in played)
        losses = sum(b > a for a, b in played)
        require(list(map(int, next(rows(line))[1][-4:-1])) == [wins, losses, wins*2+losses],
                'Group records do not reconcile')
    require(' - '.join(labels) == cells[3], 'Wrong group names')
    people = json.loads(pages[spec['roster']].read())
    day = json.loads(pages[spec['day_key']].read())['data']
    scheduled = only((z for z in day if z['games']['ID'] == ident), 'daily record')
    g = scheduled['games']
    require(g['Date'] == result['date'] and g['Table'] == cells[2] and str(g['AA']) == cells[0]
            and g['Time'] == cells[1].split(' / ')[1], 'Calendar mismatch')
    ids, clubs = [], []
    for side, local in zip(('homep', 'awayp'), spec['pair']):
        person = only((p for p in people if str(p['ID']) == local), 'participant')
        require(not int(person['Team']) and str(person['EventID']) == spec['event']
                and str(person['CategoryID']) == spec['category_id'] and int(person['AM']) > 0
                and str(person['AM']) == str(scheduled[side]['AM']), 'Registration mismatch')
        ids.append('httf-'+str(person['AM']))
        clubs.append(Importer(None).club(person['clubname']))
    return dict(result, id='ttscore-game-'+ident, event_id='ttscore-'+spec['event'],
                player1_id=ids[0], player2_id=ids[1], winner_id=ids[int(score[1] > score[0])],
                club1_id=clubs[0], club2_id=clubs[1], phase='groups', category=ref['category'],
                round=cells[0], source_id=spec['source_key'],
                source_url=BASE+'/rounds_schedule2.php?group='+spec['group']+'&customer=24')


def sources(capture, spec, requests):
    cache = Cache(capture)
    pages = {}
    days = {e['day_key'] for e in spec['entries'].values() if e['day_key']}
    for key, sha in spec['evidence'].items():
        meta = json.loads(only(cache.index[key], 'source copy').read_bytes())
        require(meta['sha256'] == sha, 'Changed live evidence')
        page = cache.verify(key, meta)
        if key in requests:
            require(requests[key]['sha256'] == sha, 'Original source no longer agrees')
        else:
            require(key in days and page.endpoint == 'event_schedule.php', 'Unrecognized new source')
            requests[key] = meta
        pages[key] = page
    return pages


def recover(base, capture, out):
    require(not out.exists() and not any(out.resolve().is_relative_to(p.resolve())
                                        for p in (base, capture, ROOT/'imports')), 'Use a new staging folder')
    blob = REVIEW.read_bytes()
    require(digest(blob) == REVIEW_SHA, 'Review changed')
    spec = json.loads(blob)
    original = build(base, ROOT/'data/verified_events.json')
    manifest = original['meta']['provenance']
    c = manifest['coverage']
    require('reviewed_score_gaps' not in c, 'Already applied')
    pages = sources(capture, spec, manifest['requests'])
    held = {r['id'] for t in ('matches', 'doubles', 'fixtures') for r in original[t]}
    changes = json.loads((ROOT/'data/identity-corrections.json').read_bytes())
    corrected = {r['from']: r['to'] for r in changes['players']}
    roster = {r['id'] for r in original['players']}

    def signature(r):
        members = frozenset(corrected.get(r[k], r[k]) for k in ('player1_id','player2_id','partner1_id','partner2_id')
                            if r.get(k))
        return r['date'], members

    played = {signature(m) for t in ('matches','doubles') for m in original[t]}
    additions = {'matches': [], 'doubles': []}
    for ident, entry in spec['entries'].items():
        ev = entry['event']
        kind = entry['kind']
        table = 'matches' if kind == 'singles' else 'doubles'
        event = c['events'][ev]
        require(event.get('scope') != 'available_results' and not event.get('snapshot_date'), 'Open event')
        require(ident not in held, 'Already present')
        is_team = entry['basis'] == 'team'
        issue_id = ident.split('-')[-1]
        issue = only((i for i in c['issues'] if i.get('event') == ev and
                      i.get('row' if is_team else 'game') == issue_id and
                      i.get('source_id') == entry['source_key']), 'prior issue')
        require(issue['reason'] == ('noncontiguous_game_scores' if is_team else
                "historical: invalid completed game score '0:0'"), 'Different issue')
        row = team(entry, pages, original) if is_team else group(entry, pages)
        require(row == entry['row'] and row['id'] == ident, 'Unreviewed result')
        sig = signature(row)
        require(sig not in played and len(sig[1]) == (2 if kind == 'singles' else 4)
                and sig[1] <= roster and all(p.startswith('httf-') for p in sig[1]), 'Possible duplicate or unknown identity')
        require(event[kind] == sum(m['event_id'] == row['event_id'] for m in original[table]), 'Stale coverage')
        if is_team:
            scope = c['team_tournaments'].get(ev) or c['leagues'][ev]
            scope[kind+'_imported'] += 1
            require(scope['excluded_rows'] > 0 and scope['review_rows'] > 0, 'No team exclusion')
            scope['excluded_rows'] -= 1
            scope['review_rows'] -= 1
        event[kind] += 1
        held.add(ident)
        played.add(sig)
        additions[table].append(row)
    require([len(additions[t]) for t in ('matches','doubles')] == [24,1], 'Wrong scope')
    c['reviewed_score_gaps'] = spec
    shutil.copytree(base, out)
    for table, new in additions.items():
        name = table+'.csv'
        with (base/name).open(encoding='utf-8', newline='') as source, (out/name).open('w', encoding='utf-8', newline='') as target:
            reader = csv.DictReader(source)
            writer = csv.DictWriter(target, fieldnames=reader.fieldnames)
            writer.writeheader()
            writer.writerows(sorted([*reader,*new], key=lambda r:r['id']))
        manifest['csv_sha256'][name] = digest((out/name).read_bytes())
    (out/'provenance.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2,sort_keys=True)+'\n', encoding='utf-8')
    result = build(out, ROOT/'data/verified_events.json')
    for table, new in additions.items():
        require(len(result[table]) == len(original[table])+len(new), 'Wrong total')
    print('Verified 24 additional singles and one doubles result in a new staging folder.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('base', 'capture', 'out'):
        parser.add_argument('--'+key, type=Path, required=True)
    recover(**vars(parser.parse_args()))
