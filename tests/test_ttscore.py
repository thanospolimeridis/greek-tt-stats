"""Synthetic fixtures only: never included in the published archive."""
import contextlib
import csv
import email.message
import io
import json
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import ttscore
from ttscore import Client, Importer, event_rows, options, schedule_rows, DataError, SourceAccessError, digest, team_totals
from ttscore import BASE, VERSION, SameOriginRedirect
from import_csv import TYPES

class SourceTests(unittest.TestCase):
    def test_ambiguous_teams_do_not_discard_verified_individual_results(self):
        for doubles in (False,True):
            entry,_=self.sample()
            if doubles:
                entry['team_games'].update(Home_2='13',Away_2='14')
                entry['homep_2']={'AM':'113','FirstName':'C','LastName':'Test'}
                entry['awayp_2']={'AM':'114','FirstName':'D','LastName':'Test'}
            class Client:
                def get(self,path,*args):
                    return ('/admin/ajax/team_games.php?game=2','sheet') if path.startswith('/game-team') else (json.dumps({'data':[entry]}),'results')
            imp=Importer(Client());summary={'fixtures_discovered':0,'fixtures_imported':0,'singles_imported':0}
            cells=['1','26-10-04 / 12:00','1','Club A - Club A','','1-0']
            imp.fixture('1','2',cells,'schedule','https://app.ttscore.io/test','Men',summary)
            kind='doubles' if doubles else 'matches';row=next(iter(imp.data[kind].values()))
            self.assertEqual(imp.data['fixtures'],{})
            self.assertNotIn('fixture_id',row)
            self.assertEqual(row['source_url'],'https://app.ttscore.io/game-team.php?game=2&customer=24')
            self.assertEqual(imp.coverage['issues'][0]['individual_results_imported'],1)
            self.assertEqual(len(imp.data['clubs']),1)
            # A repeated group/knockout reference must not duplicate results or gaps.
            imp.fixture('1','2',cells,'schedule','https://app.ttscore.io/test','Men',summary)
            self.assertEqual(len(imp.data[kind]),1)
            self.assertEqual(len(imp.coverage['issues']),1)
            with self.assertRaisesRegex(DataError,'conflicting_duplicate_fixture'):
                imp.fixture('1','2',[*cells[:5],'4-0'],'schedule','https://app.ttscore.io/test','Men',summary)
    def test_future_fixture_does_not_fetch_or_publish_results(self):
        class Client:
            def get(self,*args):raise AssertionError('Future fixture must not fetch a score sheet')
        imp=Importer(Client());imp.result_cutoff='2026-11-20'
        summary={'fixtures_discovered':0}
        imp.fixture('1','2',['1','26-11-21 / 12:00','1','Club A - Club B','','4-0'],
                    'schedule','https://app.ttscore.io/test','Men',summary)
        self.assertEqual(imp.data['fixtures'],{})
        self.assertEqual(imp.data['matches'],{})
        self.assertEqual(summary['future_fixtures_excluded'],1)
        self.assertEqual(imp.coverage['issues'][0]['reason'],'fixture_after_snapshot_cutoff')
    def test_request_throttle_survives_worker_restart(self):
        clock=[100.0];starts=[]
        class Response:
            status=200
            def __init__(self,url):self.url=url
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def geturl(self):return self.url
            def read(self,*args):return b''
        def open_request(self,request,**kwargs):
            starts.append(clock[0]);return Response(request.full_url)
        with tempfile.TemporaryDirectory() as tmp,patch('ttscore.time.monotonic',side_effect=lambda:clock[0]),patch('ttscore.time.sleep',side_effect=lambda delay:clock.__setitem__(0,clock[0]+delay)),patch('urllib.request.OpenerDirector.open',open_request):
            Client(Path(tmp)).get('/robots.txt')
            clock[0]+=0.2
            Client(Path(tmp)).get('/customer/24')
        self.assertEqual(starts,[100.0,101.0])
    def test_event_epoch_is_unknown_and_source_retained(self):
        body='<div class="grid"><a href="https://app.ttscore.io/customer/24/event/123"><h4>A &amp; B</h4><h6>01/01/70-01/01/70</h6><h6>Unknown</h6></a></div>'
        row=event_rows(body,'2020-21','hash')[0]
        self.assertEqual(row['start_date'],'')
        self.assertEqual(row['name'],'A & B')
        self.assertEqual(row['source_id'],'hash')
    def test_changed_catalog_rejected(self):
        with self.assertRaises(DataError):event_rows('<h1>Sign in</h1>','2020-21','hash')
    def test_options(self):
        self.assertEqual(options('<select id="season"><option value="1"> 2020-21 </option></select>','season'),[('1','2020-21')])
        with self.assertRaises(DataError):options('','season')
    def test_schedule_schema_change(self):
        with self.assertRaises(DataError):schedule_rows('<tr id="game-1"><td>1</td></tr>')
    def test_offline_never_uses_network(self):
        with tempfile.TemporaryDirectory() as tmp, patch('urllib.request.OpenerDirector.open',side_effect=AssertionError('network')):
            with self.assertRaisesRegex(DataError,'Offline cache miss'):
                Client(Path(tmp),offline=True).get('/customer/24')
    def test_cache_hash_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache=Path(tmp)
            req={'url':'https://app.ttscore.io/robots.txt','method':'GET','form':None}
            key=digest(json.dumps(req,sort_keys=True).encode())
            (cache/f'{key}.body').write_bytes(b'tampered')
            (cache/f'{key}.json').write_text(json.dumps({'request':req,'sha256':digest(b'original')}))
            with self.assertRaisesRegex(DataError,'Corrupt cache'):Client(cache,offline=True).get('/robots.txt')
    def test_unsupported_and_write_requests_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            client=Client(Path(tmp),offline=True)
            with self.assertRaises(DataError):client.get('/admin/delete.php')
            with self.assertRaises(DataError):client.get('/game-team.php',{'game':'1'})
    def test_malformed_cache_aborts_as_access_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache=Path(tmp)
            req={'url':'https://app.ttscore.io/robots.txt','method':'GET','form':None}
            key=digest(json.dumps(req,sort_keys=True).encode())
            (cache/f'{key}.body').write_bytes(b'User-agent: *')
            for metadata in ('{broken','{}','[]'):
                (cache/f'{key}.json').write_text(metadata)
                with self.subTest(metadata=metadata),self.assertRaises(SourceAccessError):
                    Client(cache,offline=True).get('/robots.txt')
    def test_identity_uses_registration_not_names(self):
        importer=Importer(None)
        a=importer.player('123','Same Name','event1','hash')
        b=importer.player('456','Same Name','event2','hash')
        self.assertNotEqual(a,b)
        self.assertEqual(a,importer.player('123','Other Spelling','event2','hash'))
        self.assertIn('Other Spelling',importer.data['players'][a]['aliases'])
        self.assertNotEqual(importer.player('','Name','e1-1','hash'),importer.player('','Name','e2-1','hash'))
    def sample(self):
        game={'ID':'1','Home':'11','Away':'12','Home_2':'-1','Away_2':'-1','Score':'3-0','Winner':'11','Countable':'1','Winsets':'3'}
        for i in range(1,8):game.update({f'{i}H':'11' if i<=3 else '0',f'{i}A':'5' if i<=3 else '0'})
        entry={'team_games':game,'homep_1':{'AM':'111','FirstName':'A','LastName':'Test'},'awayp_1':{'AM':'112','FirstName':'B','LastName':'Test'}}
        fixture={'id':'ttscore-game-2','date':'2025-01-01','home_club_id':'c1','away_club_id':'c2'}
        return entry,fixture
    def test_fixture_totals_include_doubles(self):
        entry,_=self.sample()
        double=json.loads(json.dumps(entry));double['team_games']['Home_2']='13'
        self.assertEqual(team_totals([entry,double]),[2,0])
    def test_fixture_declared_winner_must_match(self):
        entry,_=self.sample();entry['team_games']['Winner']='12'
        with self.assertRaisesRegex(DataError,'fixture_winner'):team_totals([entry])
    def test_completed_team_match(self):
        entry,fixture=self.sample()
        row=Importer(None).team_match(entry,'1',fixture,'hash','Men','1')
        self.assertEqual(row['winner_id'],'httf-111')
        self.assertEqual(row['games'],'11:5|11:5|11:5')
        self.assertEqual(row['fixture_id'],'ttscore-game-2')
    def test_walkover_not_counted_as_played(self):
        entry,fixture=self.sample();entry['team_games']['Countable']='0'
        with self.assertRaisesRegex(DataError,'noncountable'):Importer(None).team_match(entry,'1',fixture,'hash','Men','1')
    def test_doubles_not_misrepresented_as_singles(self):
        entry,fixture=self.sample();entry['team_games']['Home_2']='13'
        with self.assertRaisesRegex(DataError,'doubles'):Importer(None).team_match(entry,'1',fixture,'hash','Men','1')
    def test_unused_lineup_not_a_result(self):
        entry,fixture=self.sample();entry['team_games']['Winner']='0'
        self.assertIsNone(Importer(None).team_match(entry,'1',fixture,'hash','Men','1'))
    def test_inconsistent_winner_rejected(self):
        entry,fixture=self.sample();entry['team_games']['Winner']='12'
        with self.assertRaisesRegex(DataError,'winner_disagrees'):Importer(None).team_match(entry,'1',fixture,'hash','Men','1')


# A synthetic source for the tests below: pages written into a cache folder and replayed offline.

def store(cache, path, body, form=None):
    """Write one response into a cache folder the way Client records it; returns its key."""
    request = {'url': BASE+path, 'method': 'POST' if form is not None else 'GET', 'form': form}
    key = digest(json.dumps(request, sort_keys=True).encode())
    data = body if isinstance(body, bytes) else body.encode('utf-8')
    cache.mkdir(parents=True, exist_ok=True)
    (cache/f'{key}.body').write_bytes(data)
    (cache/f'{key}.json').write_text(json.dumps({'request': request, 'retrieved_at': '2026-11-20T07:00:00+00:00',
                                                 'sha256': digest(data), 'bytes': len(data), 'status': 200}))
    return key


def grid(*events):
    """The event search answer: one card per (id, name, dates)."""
    cards = ''.join(f'<a href="{BASE}/customer/24/event/{ident}"><h4>{name}</h4><h6>{dates}</h6><h6>Hall</h6></a>'
                    for ident, name, dates in events)
    return f'<div class="grid">{cards}</div>'


SEASONS = {'9': ('2026-27', [('31', 'Synthetic League', '03/10/26-28/02/27')]),
           '8': ('2025-26', [('32', 'Undated Cup', '01/01/70-01/01/70')])}


def listing(cache, everything=None, home='<a href="customer_events.php?customer=24">Events</a>'):
    """Cache robots.txt and the public event search; everything replaces the all-seasons answer."""
    store(cache, '/robots.txt', 'User-agent: *\nAllow: /\n')
    store(cache, '/customer/24', home)
    choices = ''.join(f'<option value="{value}">{label}</option>' for value, (label, _) in SEASONS.items())
    store(cache, '/customer_events.php?customer=24', f'<select id="select-season"><option value="">All</option>{choices}</select>')
    if everything is None:
        everything = [event for _, events in SEASONS.values() for event in events]
    store(cache, '/customer_events.php', grid(*everything), {'customer': '24', 'season': '', 'getStats': '1'})
    for value, (_, events) in SEASONS.items():
        store(cache, '/customer_events.php', grid(*events), {'customer': '24', 'season': value, 'getStats': '1'})


def sheet_row(ident='1', home_wins=True, **changes):
    """One played singles row of a team match sheet, won in three straight games; changes overwrite its fields."""
    game = {'ID': ident, 'Home': '11', 'Away': '12', 'Home_2': '-1', 'Away_2': '-1', 'Countable': '1', 'Winsets': '3',
            'Score': '3-0' if home_wins else '0-3', 'Winner': '11' if home_wins else '12'}
    for i in range(1, 8):
        game[f'{i}H'] = ('11' if home_wins else '5') if i <= 3 else '0'
        game[f'{i}A'] = ('5' if home_wins else '11') if i <= 3 else '0'
    game.update(changes)
    return {'team_games': game, 'homep_1': {'AM': '111', 'FirstName': 'A', 'LastName': 'Test'},
            'awayp_1': {'AM': '112', 'FirstName': 'B', 'LastName': 'Test'}}


def league(cache):
    """Cache league 31: Men play in group 300, Women have no group yet. Returns the keys that results and gaps cite."""
    store(cache, '/tournament_groups_league.php?event=31&customer=24',
          '<select name="agecategoryid_league"><option value="5">Men</option><option value="6">Women</option></select>')
    search = {'event': '31', 'customer': '24', 'getStats': '1'}
    store(cache, '/tournament_groups_league.php', "<button onclick=\"loadSchedule('300', '1')\">Results</button>",
          {**search, 'agecategoryid_league': '5'})
    store(cache, '/tournament_groups_league.php', '<p>No groups yet</p>', {**search, 'agecategoryid_league': '6'})
    fixtures = [('500', '26-10-03', '1-0'),  # its page does not link a match sheet
                ('501', '26-10-03', '2-1'),  # played: two sound singles, one inconsistent row, one unused slot
                ('502', '26-10-10', '0-0'),  # not played yet; no sheet is cached for it
                ('503', '26-10-10', '1-0'),  # its sheet has no rows to read
                ('504', '26-10-17', '4-0')]  # its sheet shows one win, not four
    rows = ''.join(f'<tr id="game-{game}"><td>1</td><td>{day} / 12:00</td><td>1</td><td>Club A - Club B</td><td></td><td>{score}</td></tr>'
                   for game, day, score in fixtures)
    keys = {'schedule': store(cache, '/tournament_groups_league.php?group=300&customer=24', f'<table class="scheduleTable">{rows}</table>')}
    store(cache, '/game-team.php?game=500&customer=24', '<h1>Team match</h1>')
    store(cache, '/game-team.php?game=501&customer=24', '<a href="/admin/ajax/team_games.php?game=501">sheet</a>')
    sheets = {'501': [sheet_row('1001'), sheet_row('1002', home_wins=False), sheet_row('1003', **{'3H': '0', '3A': '0'}),
                      sheet_row('1004', Winner='0')],
              '503': None, '504': [sheet_row('1005')]}
    for game, data in sheets.items():
        keys[game] = store(cache, f'/admin/ajax/team_games.php?game={game}&customer=24', json.dumps({'data': data}))
    return keys


def ranking_table(*athletes):
    """A ranking answer: a heading row, then one row per (rank, number, name, club, points)."""
    body = ''.join(f'<tr><td>{rank}</td><td></td><td>{number}</td><td>{name}</td><td>{club}</td><td></td><td></td><td>{points}</td></tr>'
                   for rank, number, name, club, points in athletes)
    return f'<table><tr><th>Rank</th><th>Athlete</th></tr>{body}</table>'


def ranking_search(date):
    return {'customer': '24', 'getStats': '1', 'select-date': date, 'agecategoryid': '15'}


def rankings(cache):
    """Cache the Men's ranking: a latest snapshot of two athletes and an older one without rows. Returns the latest's key."""
    store(cache, '/customer_ranking.php?customer=24',
          '<select name="agecategoryid"><option value="15">Men</option></select><select name="select-date">'
          '<option value="0">2026-11-01 Latest</option><option value="2026-10-01">2026-10-01</option></select>')
    store(cache, '/customer_ranking.php', ranking_table(), ranking_search('2026-10-01'))
    return {'ranking': store(cache, '/customer_ranking.php', ranking_table(('1', '111', 'Test A', 'Club A', '900.5'),
                                                                           ('2', '112', 'Test B', 'Club B', '800')), ranking_search('0'))}


def exported(folder, kind):
    with (folder/f'{kind}.csv').open(encoding='utf-8', newline='') as source:
        return {row['id']: row for row in csv.DictReader(source)}


class Guarded(unittest.TestCase):
    """Tests below run in a folder of their own, with the network and every wait replaced by a failure."""

    def setUp(self):
        for target in ('urllib.request.urlopen', 'urllib.request.OpenerDirector.open',
                       'urllib.robotparser.RobotFileParser.read', 'time.sleep'):
            guard = patch(target, side_effect=AssertionError(target+' must not be reached'))
            guard.start()
            self.addCleanup(guard.stop)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name)


class Reply:
    """What the scripted network answers: a body, served from a final address."""
    status = 200

    def __init__(self, url, body=b''):
        self.url, self.body = url, body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def geturl(self):
        return self.url

    def read(self, limit):
        return self.body[:limit]


class Network:
    """Stands in for the opener: plays the planned answers to one address in order and fails on any other request."""

    def __init__(self, url, *answers):
        self.url, self.answers = url, list(answers)

    def open(self, request, timeout=None):
        if request.full_url != self.url or not self.answers:
            raise AssertionError('Unplanned request: '+request.full_url)
        answer = self.answers.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return answer


def refusal(code, retry_after=None):
    """The error the opener raises when the server answers with an HTTP error status."""
    headers = email.message.Message()
    if retry_after is not None:
        headers['Retry-After'] = retry_after
    return urllib.error.HTTPError(BASE+'/robots.txt', code, 'refused', headers, io.BytesIO())


class RetrievalTests(Guarded):
    """The online path, against a scripted network and a clock that moves only when the client waits."""
    URL = BASE+'/robots.txt'
    PAGE = b'User-agent: *\nAllow: /\n'

    def fetch(self, *answers):
        self.waits, clock = [], [100.0]

        def wait(seconds):
            self.waits.append(seconds)
            clock[0] += seconds
        with patch('ttscore.time.monotonic', side_effect=lambda: clock[0]), patch('ttscore.time.sleep', side_effect=wait):
            client = Client(self.tmp)
            client.opener = Network(self.URL, *answers)
            return client.get('/robots.txt')

    def kept(self):
        return sorted(path.suffix for path in self.tmp.iterdir() if path.suffix in ('.body', '.json'))

    def test_a_busy_server_is_asked_again_after_the_pause_it_names_or_a_doubling_one(self):
        body, key = self.fetch(refusal(503, '7'), refusal(429), Reply(self.URL, self.PAGE))
        self.assertEqual(body, self.PAGE.decode())
        self.assertEqual(self.waits, [0, 7, 0, 4, 0])  # the throttle before each attempt; between them the 7 s asked for, then 4 s
        self.assertEqual(Client(self.tmp, offline=True).get('/robots.txt'), (body, key))  # the answer was kept for replay

    def test_a_server_asking_for_more_than_a_minute_stops_the_run_instead_of_waiting(self):
        with self.assertRaisesRegex(SourceAccessError, 'longer pause'):
            self.fetch(refusal(503, '61'))
        self.assertEqual((self.waits, self.kept()), ([0], []))

    def test_a_page_the_server_refuses_outright_is_not_asked_for_again(self):
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self.fetch(refusal(404))
        self.assertEqual((caught.exception.code, self.waits, self.kept()), (404, [0], []))

    def test_a_server_still_busy_on_the_third_attempt_fails_the_request(self):
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self.fetch(refusal(503), refusal(503), refusal(503))
        self.assertEqual((caught.exception.code, self.waits, self.kept()), (503, [0, 2, 0, 4, 0], []))

    def test_a_dropped_connection_is_retried_and_the_page_still_arrives(self):
        body, _ = self.fetch(urllib.error.URLError('unreachable'), TimeoutError('timed out'), Reply(self.URL, self.PAGE))
        self.assertEqual((body, self.waits, self.kept()), (self.PAGE.decode(), [0, 2, 0, 4, 0], ['.body', '.json']))

    def test_a_network_that_stays_down_is_an_access_failure_after_three_attempts(self):
        with self.assertRaisesRegex(SourceAccessError, 'Network retrieval failed: /robots.txt'):
            self.fetch(urllib.error.URLError('unreachable'), ConnectionResetError('reset'), TimeoutError('timed out'))
        self.assertEqual((self.waits, self.kept()), ([0, 2, 0, 4, 0], []))

    def test_an_answer_from_another_address_is_refused_and_not_kept(self):
        with self.assertRaisesRegex(SourceAccessError, 'Unexpected redirect: /robots.txt'):
            self.fetch(Reply(BASE+'/login.php', b'<h1>Sign in</h1>'))
        self.assertEqual(self.kept(), [])

    def test_an_answer_over_five_megabytes_is_refused_and_not_kept(self):
        with self.assertRaisesRegex(SourceAccessError, 'exceeds 5 MB'):
            self.fetch(Reply(self.URL, bytes(5_000_001)))
        self.assertEqual(self.kept(), [])

    def test_a_redirect_is_followed_only_within_the_source_site(self):
        handler, asked = SameOriginRedirect(), urllib.request.Request(BASE+'/customer/24')
        followed = handler.redirect_request(asked, io.BytesIO(), 302, 'Found', email.message.Message(), BASE+'/customer/24/')
        self.assertEqual(followed.full_url, BASE+'/customer/24/')
        with self.assertRaisesRegex(SourceAccessError, 'cross-origin'):
            handler.redirect_request(asked, io.BytesIO(), 302, 'Found', email.message.Message(), 'https://example.org/customer/24')


class CacheTests(Guarded):
    def test_a_page_robots_txt_disallows_is_refused_even_when_it_is_cached(self):
        store(self.tmp, '/robots.txt', 'User-agent: *\nDisallow: /customer_ranking.php\n')
        store(self.tmp, '/customer_ranking.php?customer=24', 'ranking')
        store(self.tmp, '/customer/24', 'home')
        client = Client(self.tmp, offline=True)
        with self.assertRaisesRegex(SourceAccessError, r'robots.txt disallows /customer_ranking.php\?customer=24'):
            client.get('/customer_ranking.php?customer=24')
        self.assertEqual(client.get('/customer/24')[0], 'home')

    def test_a_cached_page_that_is_not_utf8_is_an_access_failure(self):
        key = store(self.tmp, '/robots.txt', b'\xff\xfe not text')
        with self.assertRaisesRegex(SourceAccessError, 'Invalid response encoding: '+key):
            Client(self.tmp, offline=True).get('/robots.txt')

    def test_a_byte_order_mark_is_not_part_of_the_page(self):
        store(self.tmp, '/robots.txt', b'\xef\xbb\xbfUser-agent: *')
        self.assertEqual(Client(self.tmp, offline=True).get('/robots.txt')[0], 'User-agent: *')


class PageTests(unittest.TestCase):
    def test_only_event_cards_are_read_from_the_listing(self):
        body = grid(('7', 'Cup', '03/10/26-04/10/26')).replace('<a ', f'<a href="{BASE}/customer/24">Home</a><a>More</a><a ', 1)
        self.assertEqual([(row['id'], row['start_date'], row['end_date'], row['region']) for row in event_rows(body, '2026-27', 'hash')],
                         [('ttscore-7', '2026-10-03', '2026-10-04', 'Hall')])

    def test_an_event_card_without_one_title_and_a_venue_is_a_schema_change(self):
        card = grid(('7', 'Cup', '03/10/26-04/10/26'))
        for changed in (card.replace('<h4>Cup</h4>', ''), card.replace('<h4>Cup</h4>', '<h4>Cup</h4><h4>Final</h4>'),
                        card.replace('<h6>Hall</h6>', '')):
            with self.subTest(card=changed), self.assertRaisesRegex(DataError, 'Event card schema changed'):
                event_rows(changed, '2026-27', 'hash')

    def test_an_event_card_without_a_first_and_last_day_is_a_schema_change(self):
        for dates in ('03/10/26', '03/10/26-04/10/26-05/10/26'):
            with self.subTest(dates=dates), self.assertRaisesRegex(DataError, 'Event dates schema changed'):
                event_rows(grid(('7', 'Cup', dates)), '2026-27', 'hash')

    def test_a_page_without_a_schedule_table_is_not_an_empty_schedule(self):
        self.assertEqual(schedule_rows('<table id="scheduleTable"><tr id="heading"><td>Round</td></tr></table>'), [])
        with self.assertRaisesRegex(DataError, 'Missing source schedule table'):
            schedule_rows('<h1>Sign in</h1>')


class FixtureTotalTests(unittest.TestCase):
    def test_rows_without_a_result_do_not_count_towards_the_fixture_total(self):
        unplayed = [sheet_row(Score=''), sheet_row(Winner='0'), sheet_row(Winner='-1'), sheet_row(Winner=None)]
        self.assertEqual(team_totals([sheet_row(), *unplayed, sheet_row(home_wins=False)]), [1, 1])

    def test_a_walkover_or_unreadable_row_sends_the_fixture_to_review(self):
        for changes in ({'Score': 'W.O'}, {'Countable': '0'}):
            with self.subTest(changes), self.assertRaisesRegex(DataError, 'fixture_nonstandard_result_requires_review'):
                team_totals([sheet_row(**changes)])

    def test_an_unfinished_row_sends_the_fixture_to_review(self):
        for score in ('2-1', '3-3', '4-0'):
            with self.subTest(score), self.assertRaisesRegex(DataError, 'fixture_unfinished_result_requires_review'):
                team_totals([sheet_row(Score=score)])


class TeamSheetRowTests(unittest.TestCase):
    FIXTURE = {'id': 'ttscore-game-2', 'date': '2025-01-01', 'home_club_id': 'c1', 'away_club_id': 'c2'}

    def read(self, entry):
        return Importer(None).team_match(entry, '1', self.FIXTURE, 'hash', 'Men', '1')

    def test_a_slot_without_two_players_is_not_a_result(self):
        for side in ('Home', 'Away'):
            for unset in ('0', '-1', ''):
                with self.subTest(side=side, unset=unset):
                    self.assertIsNone(self.read(sheet_row(**{side: unset})))

    def test_a_score_that_is_not_a_count_of_games_is_refused(self):
        with self.assertRaisesRegex(DataError, 'invalid_team_match_score'):
            self.read(sheet_row(Score='W.O'))

    def test_a_score_that_does_not_end_at_the_winning_games_is_refused(self):
        for score in ('2-0', '3-3', '4-0'):
            with self.subTest(score), self.assertRaisesRegex(DataError, 'unfinished_or_invalid_score'):
                self.read(sheet_row(Score=score))

    def test_points_recorded_after_a_blank_game_are_refused(self):
        with self.assertRaisesRegex(DataError, 'noncontiguous_game_scores'):
            self.read(sheet_row(**{'2H': '0', '2A': '0'}))

    def test_games_that_do_not_add_up_to_the_score_are_refused(self):
        with self.assertRaisesRegex(DataError, 'set_totals_disagree'):
            self.read(sheet_row(**{'3H': '0', '3A': '0'}))

    def test_a_player_without_a_name_is_refused(self):
        entry = sheet_row()
        entry['awayp_1'] = {'AM': '112', 'FirstName': None, 'LastName': ' '}
        with self.assertRaisesRegex(DataError, 'missing_player_name'):
            self.read(entry)


class FixtureTests(unittest.TestCase):
    CELLS = ['1', '26-10-04 / 12:00', '1', 'Club A - Club B', '', '1-0']

    def test_a_fixture_without_two_teams_or_a_played_score_is_listed_without_reading_a_sheet(self):
        class Source:
            def get(self, *args):
                raise AssertionError('An unresolved fixture must not fetch a score sheet')
        for teams, score in (('Club A - Club B', '0-0'), ('Club A - Club B', ''), ('Club A - Club B', 'W.O'),
                             ('Club A', '4-0'), ('Club A - Club B - Club C', '4-0')):
            with self.subTest(teams=teams, score=score):
                importer, summary = Importer(Source()), {'fixtures_discovered': 0}
                importer.fixture('1', '2', [*self.CELLS[:3], teams, '', score], 'schedule', BASE+'/test', 'Men', summary)
                self.assertEqual(importer.coverage['issues'], [{'event': '1', 'game': '2', 'reason': 'unresolved_or_unplayed_fixture'}])
                self.assertEqual((importer.data['fixtures'], summary), ({}, {'fixtures_discovered': 1}))

    def test_a_sheet_with_a_walkover_row_keeps_the_whole_fixture_out(self):
        class Source:
            def get(self, path, *args):
                if path.startswith('/game-team'):
                    return '/admin/ajax/team_games.php?game=2', 'page'
                return json.dumps({'data': [sheet_row(Countable='0')]}), 'sheet'
        importer = Importer(Source())
        importer.fixture('1', '2', self.CELLS, 'schedule', BASE+'/test', 'Men', {'fixtures_discovered': 0})
        self.assertEqual(importer.coverage['issues'], [{'event': '1', 'game': '2', 'source_id': 'sheet',
                                                        'reason': 'fixture_nonstandard_result_requires_review'}])
        self.assertEqual((importer.data['fixtures'], importer.data['matches']), ({}, {}))


class ArchiveRowTests(unittest.TestCase):
    def test_an_id_seen_again_with_other_content_is_refused(self):
        importer, row = Importer(None), {'id': 'e1', 'name': 'Cup'}
        importer.put('events', row)
        importer.put('events', dict(row))
        with self.assertRaisesRegex(DataError, 'Conflicting events ID e1'):
            importer.put('events', {'id': 'e1', 'name': 'Another cup'})
        self.assertEqual(importer.data['events'], {'e1': row})

    def test_a_blank_club_name_creates_no_club(self):
        importer = Importer(None)
        self.assertEqual((importer.club(''), importer.club('  '), importer.club(None)), ('', '', ''))
        self.assertEqual(importer.data['clubs'], {})
        self.assertEqual(importer.club(' Club  A '), importer.club('Club A'))
        self.assertEqual([club['name'] for club in importer.data['clubs'].values()], ['Club A'])


class CatalogTests(Guarded):
    def test_a_customer_page_that_no_longer_links_the_event_search_stops_the_catalog(self):
        listing(self.tmp, home='<h1>Sign in</h1>')
        importer = Importer(Client(self.tmp, offline=True))
        with self.assertRaisesRegex(DataError, 'no longer links event search'):
            importer.catalog()
        self.assertEqual((importer.data['events'], importer.coverage['event_catalog']), ({}, 'not_requested'))

    def test_an_event_listed_under_no_season_leaves_the_catalog_unreconciled(self):
        listing(self.tmp, everything=[('31', 'Synthetic League', '03/10/26-28/02/27'), ('32', 'Undated Cup', '01/01/70-01/01/70'),
                                      ('33', 'Unfiled Cup', '05/12/26-06/12/26')])
        importer = Importer(Client(self.tmp, offline=True))
        with self.assertRaisesRegex(DataError, 'All-seasons listing disagrees'):
            importer.catalog()
        self.assertEqual(importer.coverage['event_catalog'], 'not_requested')


class LeagueTests(Guarded):
    """League 31 read from the cache: what is imported, and how each kind of gap is recorded."""

    def setUp(self):
        super().setUp()
        listing(self.tmp)
        self.keys = league(self.tmp)
        self.importer = Importer(Client(self.tmp, offline=True))
        self.importer.catalog()

    def read(self):
        self.importer.league('31')
        return self.importer.coverage['leagues']['31']

    def test_a_league_outside_the_retrieved_catalog_is_refused(self):
        with self.assertRaisesRegex(DataError, 'must be in retrieved public catalog'):
            self.importer.league('99')
        self.assertEqual(self.importer.coverage['leagues'], {})

    def test_a_played_fixture_is_imported_with_its_singles_and_their_category(self):
        summary, data = self.read(), self.importer.data
        self.assertEqual(data['events']['ttscore-31']['type'], 'league')
        self.assertEqual({key: (row['date'], row['home_score'], row['away_score'], row['source_id']) for key, row in data['fixtures'].items()},
                         {'ttscore-game-501': ('2026-10-03', '2', '1', self.keys['schedule'])})
        self.assertEqual({key: (row['winner_id'], row['category'], row['fixture_id'], row['source_id']) for key, row in data['matches'].items()},
                         {'ttscore-team-game-1001': ('httf-111', 'Men', 'ttscore-game-501', self.keys['501']),
                          'ttscore-team-game-1002': ('httf-112', 'Men', 'ttscore-game-501', self.keys['501'])})
        self.assertEqual((summary['status'], summary['fixtures_discovered'], summary['fixtures_imported'], summary['singles_imported']),
                         ('retrieved_public_league_rows', 5, 1, 2))

    def test_sheet_rows_that_are_unused_or_inconsistent_are_left_out_and_counted_apart(self):
        summary = self.read()
        self.assertEqual((summary['excluded_rows'], summary['unused_rows']), (2, 1))
        self.assertIn({'event': '31', 'game': '501', 'row': '1003', 'reason': 'set_totals_disagree', 'source_id': self.keys['501']},
                      self.importer.coverage['issues'])

    def test_a_fixture_that_cannot_be_checked_against_a_sheet_is_counted_for_review(self):
        summary = self.read()
        issues = {issue.get('game'): issue for issue in self.importer.coverage['issues']}
        self.assertEqual(summary['review_rows'], 3)  # fixtures 500 and 503, and the inconsistent row of 501
        self.assertEqual(issues['500'], {'event': '31', 'game': '500', 'reason': 'Missing public team results link',
                                         'source_id': self.keys['schedule']})
        self.assertEqual(issues['503'], {'event': '31', 'game': '503', 'reason': 'Missing team games data array',
                                         'source_id': self.keys['schedule']})

    def test_an_unplayed_fixture_is_listed_as_a_gap_without_reading_a_sheet(self):
        self.read()  # no sheet is cached for fixture 502: asking for one would stop the run
        self.assertIn({'event': '31', 'game': '502', 'reason': 'unresolved_or_unplayed_fixture'}, self.importer.coverage['issues'])

    def test_a_sheet_total_that_disagrees_with_the_fixture_score_imports_nothing_from_it(self):
        self.read()
        self.assertIn({'event': '31', 'game': '504', 'reason': 'fixture_total_disagrees_with_match_sheet', 'source_id': self.keys['504']},
                      self.importer.coverage['issues'])
        self.assertNotIn('ttscore-game-504', self.importer.data['fixtures'])
        self.assertNotIn('ttscore-team-game-1005', self.importer.data['matches'])

    def test_a_category_without_groups_is_listed_as_a_gap(self):
        self.read()
        self.assertIn({'event': '31', 'reason': 'no_league_groups', 'category': 'Women'}, self.importer.coverage['issues'])

    def test_a_sheet_missing_from_the_cache_stops_the_league_instead_of_becoming_a_gap(self):
        (self.tmp/(self.keys['504']+'.body')).unlink()
        with self.assertRaisesRegex(SourceAccessError, 'Offline cache miss'):
            self.importer.league('31')
        self.assertEqual(self.importer.coverage['leagues']['31']['status'], 'partial')
        self.assertNotIn('504', [issue.get('game') for issue in self.importer.coverage['issues']])


class RankingTests(Guarded):
    def setUp(self):
        super().setUp()
        store(self.tmp, '/robots.txt', 'User-agent: *\nAllow: /\n')
        self.keys = rankings(self.tmp)
        self.importer = Importer(Client(self.tmp, offline=True))

    def test_heading_rows_are_skipped_and_every_athlete_row_becomes_a_ranking(self):
        self.importer.ranking('15', 'latest')
        self.assertEqual({row['player_id']: (row['rank'], row['points'], row['date'], row['category'])
                          for row in self.importer.data['rankings'].values()},
                         {'httf-111': ('1', '900.5', '2026-11-01', 'Men'), 'httf-112': ('2', '800', '2026-11-01', 'Men')})
        self.assertEqual(self.importer.coverage['rankings'],
                         [{'category': 'Men', 'date': '2026-11-01', 'rows': 2, 'source_id': self.keys['ranking']}])

    def test_a_category_the_source_does_not_offer_is_refused(self):
        with self.assertRaisesRegex(DataError, 'Ranking category not present in selector'):
            self.importer.ranking('99', 'latest')
        self.assertEqual(self.importer.data['rankings'], {})

    def test_a_date_the_source_does_not_offer_is_refused(self):
        with self.assertRaisesRegex(DataError, 'Ranking date not present in selector'):
            self.importer.ranking('15', '2020-01-01')
        self.assertEqual(self.importer.data['rankings'], {})

    def test_a_snapshot_without_athlete_rows_is_refused(self):
        with self.assertRaisesRegex(DataError, 'Empty ranking snapshot'):
            self.importer.ranking('15', '2026-10-01')
        self.assertEqual(self.importer.coverage['rankings'], [])

    def test_a_row_that_is_not_a_rank_a_number_and_a_name_rejects_the_snapshot(self):
        sound = ('1', '111', 'Test A', 'Club A', '900.5')
        for broken in (('2', '', 'Test B', 'Club B', '800'), ('-', '112', 'Test B', 'Club B', '800'), ('2', '112', '', 'Club B', '800')):
            with self.subTest(row=broken):
                store(self.tmp, '/customer_ranking.php', ranking_table(sound, broken), ranking_search('0'))
                importer = Importer(Client(self.tmp, offline=True))
                with self.assertRaisesRegex(DataError, 'Malformed ranking row; snapshot rejected'):
                    importer.ranking('15', 'latest')
                self.assertEqual(importer.coverage['rankings'], [])


class ExportTests(Guarded):
    def test_a_folder_of_csv_files_without_a_manifest_is_never_overwritten(self):
        out = self.tmp/'imports'
        out.mkdir()
        (out/'events.csv').write_text('id,name,season,source_url\n')
        with self.assertRaisesRegex(DataError, 'Refusing to overwrite manually maintained CSV imports'):
            Importer(Client(self.tmp/'cache', offline=True)).export(out)
        self.assertEqual({path.name: path.read_text() for path in out.iterdir()}, {'events.csv': 'id,name,season,source_url\n'})


class CommandTests(Guarded):
    """main() with every path given explicitly and inside the test's own folder."""

    def run_main(self, *options):
        printed = io.StringIO()
        arguments = ['ttscore.py', '--cache', str(self.tmp/'cache'), '--output', str(self.tmp/'imports'), '--offline', *options]
        with patch.object(sys, 'argv', arguments), contextlib.redirect_stdout(printed):
            ttscore.main()
        return printed.getvalue().splitlines()

    def test_a_cached_league_and_ranking_are_replayed_into_a_validated_export(self):
        cache, out = self.tmp/'cache', self.tmp/'imports'
        listing(cache)
        keys = {**league(cache), **rankings(cache)}
        lines = self.run_main('--league', '31', '--ranking', '15:latest')
        self.assertEqual((lines[0], lines[2]), ('Catalog: 2', 'Ranking: 15:latest'))
        self.assertTrue(lines[1].startswith("League: 31 {'status': 'retrieved_public_league_rows'"), lines[1])
        self.assertEqual(json.loads(lines[3]), {'events': 2, 'players': 2, 'clubs': 2, 'matches': 2, 'rankings': 2, 'fixtures': 1, 'doubles': 0})
        self.assertEqual(sorted(path.name for path in out.iterdir()), sorted([f'{kind}.csv' for kind in TYPES]+['provenance.json']))
        manifest = json.loads((out/'provenance.json').read_text())
        self.assertEqual((manifest['adapter'], manifest['coverage']['event_catalog']['status'], manifest['coverage']['event_catalog']['seasons']),
                         (VERSION, 'reconciled_public_listing', ['2026-27', '2025-26']))
        self.assertEqual(manifest['coverage']['rankings'], [{'category': 'Men', 'date': '2026-11-01', 'rows': 2, 'source_id': keys['ranking']}])
        self.assertEqual(manifest['csv_sha256'], {path.name: digest(path.read_bytes()) for path in out.glob('*.csv')})
        events, players, matches = exported(out, 'events'), exported(out, 'players'), exported(out, 'matches')
        self.assertEqual({key: (row['season'], row['start_date'], row['type']) for key, row in events.items()},
                         {'ttscore-31': ('2026-27', '2026-10-03', 'league'), 'ttscore-32': ('2025-26', '', '')})
        self.assertEqual(players['httf-111']['club_as_of'], '2026-11-01')  # the ranking supplies the athlete's club and its date
        self.assertEqual({row['source_id'] for row in matches.values()}, {keys['501']})
        self.assertIn(keys['501'], manifest['requests'])

    def test_a_league_that_is_not_listed_stops_the_command_before_anything_is_exported(self):
        listing(self.tmp/'cache')
        with self.assertRaisesRegex(DataError, 'must be in retrieved public catalog'):
            self.run_main('--league', '99')
        self.assertFalse((self.tmp/'imports').exists())

if __name__=='__main__':unittest.main()
