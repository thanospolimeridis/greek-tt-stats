"""Resolve a closed list of walkovers against the published rows at build time.

The regular imports retain every source row. Only the data passed to the statistics
and result partitions is filtered. A team sheet that repeats a previous meeting
is evidence about a fixture and creates no historical player appearances.
"""
import hashlib
import json

SHA256 = 'a95e1ddb9a85b7fe61739b61baf444d5343a23b34436a632b928133d2da3caf7'
DUPLICATE = 'ttscore-game-214350'
ORIGINAL = 'ttscore-game-195161'


def require(ok, label):
    if not ok:
        raise ValueError(f'Walkover review required for {label}')


def load(path, requests, events):
    if not path.is_file():
        require(not {'ttscore-672', 'ttscore-225'} & events, 'missing register')
        return
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == SHA256, 'changed scope')
    spec = json.loads(raw)
    for key, sha in spec['evidence'].items():
        require(requests.get(key, {}).get('sha256') == sha, key)
    return spec


def group_entry(m, row):
    require(m and m['event_id'] == row['event_id'] and not m.get('fixture_id') and
            m['status'] == 'completed' and m['phase'] == 'groups' and
            m['source_id'] == row['schedule'], row['id'])
    return dict(matrix_url=row['matrix_url'], **{k: m[k] for k in ('id', 'date', 'category', 'player1_id', 'player2_id',
                              'score1', 'score2', 'games', 'source_url')})


def duplicate_review(data, review, matches):
    fixtures = {f['id']: f for f in data['fixtures']}
    later, earlier = review['id'], review['original']
    require((later, earlier) == (DUPLICATE, ORIGINAL), 'fixture pair')
    fixture = fixtures.get(later)
    original = fixtures.get(earlier)
    require(fixture and original and fixture['event_id'] == 'ttscore-672' and
            original['event_id'] == 'ttscore-610' and fixture['date'] == '2024-03-31' and
            original['date'] == '2024-03-03', 'fixture dates')
    require(all(fixture[k] == original[k] for k in ('home_club_id', 'away_club_id',
                'home_score', 'away_score')) and (fixture['home_score'], fixture['away_score']) == (4, 0),
            'fixture scores or clubs')
    slots = review['references']
    require(len(slots) == 4, 'sheet size')
    for column, fid in enumerate((later, earlier)):
        held = {m['id'] for m in data['matches'] if m.get('fixture_id') == fid}
        require(held == {pair[column] for pair in slots} and len(held) == 4 and
                not any(m.get('fixture_id') == fid for m in data.get('doubles', [])), fid)
    links = []
    for mid, original_id in slots:
        a, b = matches[mid], matches[original_id]
        require(all(a[k] == b[k] for k in ('player1_id', 'player2_id', 'winner_id', 'club1_id',
                    'club2_id', 'score1', 'score2', 'games')), mid)
        for m, f in ((a, fixture), (b, original)):
            require(m['date'] == f['date'] and m['event_id'] == f['event_id'] and
                    m['status'] == 'completed' and m['winner_id'] == m['player1_id'] and
                    m['club1_id'] == f['home_club_id'] and m['club2_id'] == f['away_club_id'], m['id'])
        links.append({'id': mid, 'original_id': original_id})
    return dict(event_id=fixture['event_id'], reason='probable_duplicate', statistics=False,
                fixture_id=later, date=fixture['date'], clubs=[fixture['home_club_id'], fixture['away_club_id']],
                official=[fixture['home_score'], fixture['away_score']], schedule=fixture['source_url'],
                sheet=a['source_url'], original_sheet=b['source_url'], original_date=original['date'],
                original_event=original['event_id'], original_fixture=earlier, references=links)


def apply(data, spec):
    if not spec:
        return
    matches = {m['id']: m for m in data['matches']}
    reviewed = {}
    excluded = set()
    for r in spec['groups']:
        mid, event = r['id'], r['event_id']
        require(mid not in excluded and r['schedule'] in spec['evidence'] and
                r['matrix'] in spec['evidence'], mid)
        panel = reviewed.setdefault(event, dict(event_id=event, reason='group_walkover',
                                                statistics=False, results=[]))
        panel['results'].append(group_entry(matches.get(mid), r))
        excluded.add(mid)
    require(len(reviewed) == 18 and len(excluded) == 25, 'group coverage')
    duplicate = duplicate_review(data, spec['duplicate_fixture'], matches)
    require(duplicate['event_id'] not in reviewed, 'duplicate event')
    reviewed[duplicate['event_id']] = duplicate
    excluded.update(row['id'] for row in duplicate['references'])
    require(len(excluded) == 29, 'exclusion count')
    ids = excluded | {row['original_id'] for row in duplicate['references']}
    fixtures = {f['id']: f for f in data['fixtures']}
    snapshot = [matches[x] for x in sorted(ids)] + [fixtures[DUPLICATE], fixtures[ORIGINAL]]
    digest = hashlib.sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest()
    require(digest == spec['snapshot'], 'reviewed rows changed')
    data['walkovers'] = reviewed
    data['matches'] = [m for m in data['matches'] if m['id'] not in excluded]
    data['fixtures'] = [f for f in data['fixtures'] if f['id'] != duplicate['fixture_id']]
    data['meta']['verified_results'] = sum(m['status'] == 'completed' for m in data['matches'])


def counts(data):
    """Report preserved inventory, history and duplicate evidence separately."""
    if 'historical' not in data:
        return {}
    history = sum(len(f['results']) for f in data['historical']['fixtures'])
    reviews = data.get('walkovers', {}).values()
    history += sum(len(r.get('results', [])) for r in reviews)
    duplicates = sum(len(r.get('references', [])) for r in reviews)
    return {'historical_results': history, **({'duplicate_references': duplicates} if duplicates else {})}
