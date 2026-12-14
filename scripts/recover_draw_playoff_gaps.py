"""One-off offline importer for the reviewed 16 draw rows and one playoff single.

Requires a new output directory. Does not read or write the weekly capture.
"""
import argparse
import csv
import json
import re
import shutil
from collections import Counter
from copy import deepcopy
from pathlib import Path

from audit_completeness import bracket, rubbers
from historical import game_score
from import_csv import ROOT, build
from recover_score_gaps import omit_gap, only, require, sources
from ttscore import BASE, Importer, digest, schedule_rows, team_totals

REVIEW = ROOT / 'data/reviewed-draw-playoff-gaps.json'
SHA = 'cc3939a15560a052ccb12e9d9d9730cb70786218277a0b65e5bf92d8e29be562'


def pair_tokens(body, gid, labels, winner):
    # Drawn pairs have labels, without the numeric player links in singles draws.
    rounds = re.findall(r'<ul\b[^>]*\bkoround\b[^>]*>(.*?)</ul>', body, re.S)
    marker = 'data-gameid="' + gid + '"'
    j = only((j for j, r in enumerate(rounds) if marker in r), 'round')
    left, right = rounds[j].split(marker)
    title = r'data-original-title="([^"]*)"'
    pair = [re.findall(title, left)[-1], re.findall(title, right)[0]]
    require([' / '.join(v.strip() for v in x.lstrip('-').split('/', 2)[:2])
             for x in pair] == labels, 'Wrong pair labels')
    scores = re.findall(title + r'[^>]*>[^<]+<span class="score">([^<]+)', rounds[j+1])
    return only((s for t, s in scores if t == pair[winner]), 'advancing pair')


def draw(entry, pages):
    ref = entry['row']
    gid = ref['id'].removeprefix('ttscore-game-')
    source = entry['source_key']
    cells = only((r for i, r in schedule_rows(pages[source].read()) if i == gid), 'schedule')
    require(cells[4].replace('-', ':').replace(' ', '|') == entry['raw'], 'Changed raw score')
    score = tuple(map(int, cells[5].split('-')))
    games = omit_gap(entry['raw'], score)
    result = game_score([*cells[:4], ' '.join(f'{a}-{b}' for a, b in games), cells[5]])
    body = pages[entry['summary']].read()
    _, group, ids, w, tokens, bye, day = only((v for v in bracket(body) if v[0] == gid), 'draw')
    require(not bye and w == int(score[1] > score[0]) and day == cells[1][:8]
            and group == entry['group'] and list(ids) == entry['pair'], 'Draw disagreement')
    daily = [r for r in json.loads(pages[entry['day_key']].read())['data'] if r['games']['ID'] == gid]
    if gid == '70957':
        require(not cells[2] and not daily, 'Unexpected table assignment')
    else:
        d = only(daily, 'day listing')
        g = d['games']
        require((g['Date'], g['Table'], g['Time'], str(g['AA'])) ==
                (result['date'], cells[2], cells[1].split(' / ')[1], cells[0]), 'Calendar mismatch')
    row = dict(result, id=ref['id'], event_id='ttscore-'+entry['event'], category=ref['category'],
               phase=ref['phase'], round=cells[0], source_id=source,
               source_url=BASE+'/rounds_schedule2.php?group='+group+'&customer=24')
    roster = json.loads(pages[entry['roster']].read())
    if entry['kind'] == 'doubles':
        labels = cells[3].split(' - ')
        require(ids == ('', '') and labels == [d[k]['LastName'] for k in ('homep','awayp')],
                'Pair schedule mismatch')
        tokens = pair_tokens(body, gid, labels, w)
        row.update(side1_name=labels[0], side2_name=labels[1], winner_side=str(w+1),
                   identity_status='source_pair_labels_only')
    else:
        for j, pid in enumerate(ids):
            p = only((p for p in roster if str(p['ID']) == pid), 'registration')
            require(str(p['CategoryID']) == entry['category_id'] and str(p['EventID']) == entry['event']
                    and not int(p['Team']) and int(p['AM']) > 0, 'Wrong event registration')
            if daily:
                require(str(p['AM']) == str(d[('homep','awayp')[j]]['AM']), 'Daily registration mismatch')
            row[f'player{j+1}_id'] = 'httf-'+str(p['AM'])
            row[f'club{j+1}_id'] = Importer(None).club(p['clubname'])
        row['winner_id'] = row[f'player{w+1}_id']
    slots = [tuple(map(int, s.split(':'))) for s in entry['raw'].split('|')]
    # The compact score spans the first N slots, even if an empty one intervenes.
    require(tokens == ','.join(('' if p[w] > p[1-w] else '-') + str(min(p))
                              for p in slots[:sum(score)]), 'Draw points disagree')
    return row


def playoff(entry, pages, original):
    ref = entry['row']
    fixture = only((f for f in original['fixtures'] if f['id'] == 'ttscore-game-238569'), 'fixture')
    require(entry['fixture'] == '238569' and fixture['event_id'] == 'ttscore-754'
            and fixture['source_id'] == entry['summary'] and fixture['status'] == 'completed',
            'Unexpected fixture')
    schedule = schedule_rows(pages[entry['summary']].read())
    cells = only((c for i,c in schedule if i == '238569'), 'playoff schedule')
    sheet = json.loads(pages[entry['source_key']].read())['data']
    require(len(sheet) == 7 and 'W.O' not in cells[4] and cells[0] == ref['round']
            and [fixture['home_score'],fixture['away_score']] == team_totals(sheet)
            == list(map(int,cells[5].split('-'))) == [4,3], 'Wrong team score')
    # This playoff uses a different rotation from the printed slot numbers.
    # Pin all six ordered pairs and check every other row against its archived ID.
    pairs = [('14626','14623'), ('14627','14624'), ('14628','14625'),
             ('14627','14623'), ('14626','14625'), ('14628','14624')]
    require([(r['team_games']['Home'], r['team_games']['Away']) for r in sheet[:6]] == pairs,
            'Unreviewed rotation')
    siblings = {r['id']:r for t in ('matches','doubles') for r in original[t]
                if r.get('fixture_id') == fixture['id']}
    wins = Counter()
    for j,item in enumerate(sheet):
        t = deepcopy(item)
        g = t['team_games']
        ident = 'ttscore-team-game-'+g['ID']
        if j == 3:
            require(ident == 'ttscore-team-game-109150' and g['Winner'] == g['Home'], 'Wrong single')
            raw = [(g[f'{i}H'],g[f'{i}A']) for i in range(1,8)]
            require(raw[-2:] == [('0','0')]*2 and '|'.join(':'.join(s) for s in raw[:5])
                    == entry['raw'], 'Changed raw playoff score')
            pts = omit_gap(entry['raw'], tuple(map(int, g['Score'].split('-'))))
            for k,(a,b) in enumerate(pts+[(0,0)]*(7-len(pts)),1):
                g[f'{k}H'],g[f'{k}A'] = str(a),str(b)
            result = Importer(None).team_match(t, '754', fixture, entry['source_key'], ref['category'], ref['round'])
            result['phase'] = ref['phase']
        kind,state,fields = rubbers(t,'754')
        row = result if j == 3 else siblings.pop(ident)
        require(state == 'scored' and kind == ('singles' if j < 6 else 'doubles')
                and all(str(row[k]) == str(v) for k,v in fields.items() if k != 'games')
                and (row['games'] if j == 3 else '|'.join(f'{a}:{b}' for a,b in row['games'])) == fields['games']
                and (row['category'],row['phase'],row['round']) == (ref['category'],ref['phase'],ref['round']),
                'Fixture detail mismatch')
        wins[int(int(row['score2']) > int(row['score1']))] += 1
    require(not siblings and [wins[0],wins[1]] == [4,3], 'Incomplete fixture')
    return result


def recover(base, capture, out):
    require(not out.exists() and not any(out.resolve().is_relative_to(p.resolve())
            for p in (base,capture,ROOT/'imports')), 'Use a fresh staging directory')
    blob = REVIEW.read_bytes()
    require(digest(blob) == SHA, 'Review changed')
    review = json.loads(blob)
    original = build(base, ROOT/'data/verified_events.json')
    manifest = original['meta']['provenance']
    c = manifest['coverage']
    require('reviewed_draw_playoff_gaps' not in c, 'Already staged')
    pages = sources(capture, review, manifest['requests'])
    corrected = {r['from']:r['to'] for r in json.loads((ROOT/'data/identity-corrections.json').read_bytes())['players']}
    roster = {r['id'] for r in original['players']}
    def signature(r):
        members = frozenset(corrected.get(r[k],r[k]) for k in ('player1_id','player2_id','partner1_id','partner2_id') if r.get(k))
        if not members:
            return r['date'], r['event_id'], frozenset([r['side1_name'],r['side2_name']])
        return r['date'], members
    held = {r['id'] for t in ('matches','doubles','fixtures') for r in original[t]}
    played = {signature(r) for t in ('matches','doubles') for r in original[t]}
    adds = {'matches':[], 'doubles':[]}
    for ident,entry in review['entries'].items():
        e,kind = entry['event'],entry['kind']
        event = c['events'][e]
        is_team = entry['basis'] == 'team'
        table = 'matches' if kind == 'singles' else 'doubles'
        require(ident not in held and event.get('scope') != 'available_results'
                and not event.get('snapshot_date'), 'Existing row or open event')
        issue = only((r for r in c['issues'] if r['event'] == e and r.get('row' if is_team else 'game')
                     == ident.split('-')[-1] and r.get('source_id') == entry['source_key']), 'prior issue')
        require(issue['reason'] == ('noncontiguous_game_scores' if is_team else
                "historical: invalid completed game score '0:0'"), 'Different issue')
        row = playoff(entry,pages,original) if is_team else draw(entry,pages)
        require(row == entry['row'] and row['id'] == ident, 'Unreviewed result '+ident)
        sig = signature(row)
        require(sig not in played and len(sig[-1]) == 2, 'Duplicate')
        if kind == 'singles':
            require(sig[-1] <= roster and all(p.startswith('httf-') for p in sig[-1]), 'Registration missing')
        require(event[kind] == sum(m['event_id'] == row['event_id'] for m in original[table]+adds[table]), 'Stale coverage')
        if is_team:
            scope = c['team_tournaments'][e]
            require(scope['review_rows'] == 1 and scope['excluded_rows'] > 0, 'Unexpected playoff scope')
            scope['review_rows'] -= 1
            scope['excluded_rows'] -= 1
            scope['singles_imported'] += 1
        event[kind] += 1
        held.add(ident)
        played.add(sig)
        adds[table].append(row)
    require([len(adds[t]) for t in ('matches','doubles')] == [15,2], 'Wrong scope')
    c['reviewed_draw_playoff_gaps'] = review
    shutil.copytree(base,out)
    for table,new in adds.items():
        name = table+'.csv'
        with (base/name).open(encoding='utf-8',newline='') as src, (out/name).open('w',encoding='utf-8',newline='') as dst:
            reader = csv.DictReader(src)
            writer = csv.DictWriter(dst,fieldnames=reader.fieldnames)
            writer.writeheader()
            writer.writerows(sorted([*reader,*new],key=lambda r:r['id']))
        manifest['csv_sha256'][name] = digest((out/name).read_bytes())
    (out/'provenance.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')
    result = build(out,ROOT/'data/verified_events.json')
    for t,new in adds.items():
        require(len(result[t]) == len(original[t])+len(new), 'Wrong total')
    print('Verified 15 singles and two doubles in the private output.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('base','capture','out'):
        parser.add_argument('--'+name, type=Path, required=True)
    recover(**vars(parser.parse_args()))
