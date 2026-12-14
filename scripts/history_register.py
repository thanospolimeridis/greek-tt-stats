"""Reviewed A2 sheets live outside the statistical tables and the collector."""
import hashlib
import json

EVENT = 'ttscore-779'
FILIA = 'club-name-e29648b0622e337d'
REFERENCED = {'ttscore-game-244113', 'ttscore-game-244151'}
# Freeze the reviewed scope, including the 56 new results and every source key.
SHA256 = '7fda4edc31976f57f84aadcdb1733bc476ef607b1eccbf605a13649e3d2eddc6'


def require(ok, label):
    if not ok:
        raise ValueError(f'Check A2 historical register: {label}')


def tally(games):
    score = [0, 0]
    for a, b in games:
        require(max(score) < 3 and min(a, b) >= 0 and max(a, b) == max(11, min(a, b)+2), 'game')
        score[int(b > a)] += 1
    require(max(score) == 3, 'unfinished singles or doubles')
    return score


def apply(data, path):
    """Resolve the eight existing matches once, before computing any site statistics."""
    if not path.exists():
        require(not any(e['id'] == EVENT for e in data.get('events', [])), 'missing register')
        return
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == SHA256, 'unreviewed data')
    spec = json.loads(raw)
    require(spec['event_id'] == EVENT and spec['statistics'] is False, 'scope')
    players = {p['id'] for p in data['players']}
    clubs = {c['id'] for c in data['clubs']}
    fixtures = {f['id'] for f in data['fixtures']}
    matches = {m['id']: m for m in data['matches']}
    occupied = matches.keys() | {m['id'] for m in data['doubles']}
    standings = [s for s in data['standings'] if s['event_id'] == EVENT and
                 s['group_id'] == spec['group'] and s['club_id'] == FILIA]
    require(len(standings) == 1 and standings[0]['disqualified'] == 14 and
            standings[0]['points'] == 0 and standings[0]['source_id'] == spec['standings'], 'table')
    refs, seen, parents = set(), set(), set()
    history = []
    for f in spec['fixtures']:
        fid = f['id']
        teams = [f['home_club_id'], f['away_club_id']]
        require(fid not in parents and set(teams) <= clubs and FILIA in teams and
                f['official'][teams.index(FILIA)] == 0 and sum(f['official']) == 4, fid)
        parents.add(fid)
        results, wins = [], [0, 0]
        for row in f['results']:
            mid = row.get('ref') or row['id']
            require(mid not in seen and max(wins) < 4, mid)
            seen.add(mid)
            if 'ref' in row:
                m = matches.get(mid)
                require(m and fid in REFERENCED and m['fixture_id'] == fid and
                        m['status'] == 'completed' and m['source_id'] == f['sheet'] and
                        m['event_id'] == EVENT and m['date'] == f['date'] and
                        [m['club1_id'], m['club2_id']] == teams, mid)
                sides = [[m['player1_id']], [m['player2_id']]]
                games = m['games']
                refs.add(mid)
            else:
                require(mid not in occupied and fid not in REFERENCED, mid)
                sides, games = row['sides'], row['games']
            ids = set(sides[0]+sides[1])
            require(len(sides[0]) == len(sides[1]) in (1, 2) and
                    len(ids) == 2*len(sides[0]) and ids <= players, mid)
            score = tally(games)
            winner = score.index(3)
            if mid in refs:
                require(score == [m['score1'], m['score2']] and m['winner_id'] in sides[winner], mid)
            wins[winner] += 1
            results.append(dict(id=mid, sides=sides, games=games, score=score, winner_side=winner+1,
                                kind='singles' if len(ids) == 2 else 'doubles'))
        require((not results and f['played'] is None) or (wins == f['played'] and max(wins) == 4), fid)
        history.append(dict(id=fid, date=f['date'], clubs=teams, played=f['played'], official=f['official'],
                            disposition='W.O', results=results,
                            url='https://app.ttscore.io/game-team.php?game='+fid.split('-')[-1]+'&customer=24'))
    require(len(parents) == 14 and len(seen) == 64 and len(refs) == 8, 'scope changed')
    require(fixtures & parents == REFERENCED, 'fixture overlap')
    for f in data['fixtures']:
        if f['id'] in parents:
            source = next(r for r in spec['fixtures'] if r['id'] == f['id'])
            require(f['event_id'] == EVENT and f['source_id'] == spec['schedule'] and
                    all(f[k] == source[k] for k in ('date','home_club_id','away_club_id')) and
                    [f['home_score'], f['away_score']] == source['official'], f['id'])
    for kind in ('matches', 'doubles'):
        require({m['id'] for m in data[kind] if m.get('fixture_id') in parents} ==
                (refs if kind == 'matches' else set()), 'unexpected fixture contents')
    data['historical'] = dict(event_id=EVENT, reason=spec['reason'], statistics=False,
                              reviewed=spec['reviewed'], fixtures=history,
                              schedule='https://app.ttscore.io/tournament_groups_league.php?group=214223&customer=24')
    data['matches'] = [m for m in data['matches'] if m['id'] not in refs]
    data['fixtures'] = [f for f in data['fixtures'] if f['id'] not in REFERENCED]
    data['meta']['verified_results'] = sum(m['status'] == 'completed' for m in data['matches'])
