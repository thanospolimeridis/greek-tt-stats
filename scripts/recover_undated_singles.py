"""Offline recovery of 502 singles whose rows at the source name no usable day. Writes only a new imports directory.

The results are whole but for the day, so the collector refuses them. data/reviewed-dates.json
names each one, its day and where the source gives that day:

    printed                     the row prints the day and only its time is missing
    listing_and_notice          the competition is listed for one day and its announcement names that day
    listing_and_dated_results   it is listed for one day and every dated result of it is of that day
    listing                     it is listed for one day; nothing else names one
    notice_by_category          its announcement gives each category its own day

The collector then reads the competition again from the published evidence, with the reviewed
days written into those rows and nothing else changed, and the refresh's own merge adds what
it finds. Identities, scores and winners therefore follow the ordinary rules, and the run
stops unless exactly the reviewed results are added and everything else stays as it was.
"""
import argparse
import contextlib
import datetime as dt
import html
import io
import json
from pathlib import Path
import re
import shutil
from types import SimpleNamespace

from audit_completeness import Cache
from batch_import import RESULT_KINDS, merge_event
from historical import History, restore_base
from import_csv import DataError, ROOT, build
from ttscore import BASE, SourceAccessError, clean, digest, schedule_rows

REVIEW = ROOT/'data'/'reviewed-dates.json'
SHA = '3bd531ca0030ff98c707cb873333e27c8eec8e8fe39bced8dbe78b9e7bc8bae5'
BASES = ('printed', 'listing_and_notice', 'listing_and_dated_results', 'listing', 'notice_by_category')
DAYS = ('Δευτέρα', 'Τρίτη', 'Τετάρτη', 'Πέμπτη', 'Παρασκευή', 'Σάββατο', 'Κυριακή')
# How an announcement names a category it gives a day to.
NAMED = {'ΕΦΗΒΟΙ': 'Έφηβοι', 'ΝΕΑΝΙΔΕΣ': 'Νεάνιδες'}
UNDATED = ('time data', 'unconverted data remains')


def require(ok, message):
    if not ok:
        raise DataError(message)


def dated(body, days):
    """The results page with the reviewed days in the rows that lack one."""
    before = dict(schedule_rows(body))
    for game in before.keys() & days.keys():
        day, shown = days[game][2:], before[game][1]
        require(re.fullmatch(r'/( \d\d:\d\d)?', shown) or shown == day+' /', f'Game {game} shows another day: {shown}')
        body, count = re.subn(rf'(<tr id="game-{game}"[^>]*>\s*<td[^>]*>[^<]*</td>\s*<td[^>]*>)[^<]*', rf'\g<1>{day}', body)
        require(count == 1, f'Game {game}: unreadable row')
        before[game][1] = day
    require(dict(schedule_rows(body)) == before, 'More than the day changed')
    return body


class Evidence:
    """The source pages the published archive cites, read from the capture folder and never from the network.

    What is wrong with a page is raised as a SourceAccessError: the collector files any other error as an open question and goes on.
    """

    def __init__(self, cache, requests, days):
        self.cache, self.requests, self.days, self.records = cache, requests, days, {}

    def get(self, path, form=None):
        request = {'url': BASE+path, 'method': 'GET' if form is None else 'POST', 'form': form}
        key = digest(json.dumps(request, sort_keys=True).encode())
        try:
            require(key in self.requests, f'Not published evidence: {path} {form}')
            body = self.cache.verify(key, self.requests[key]).read()
            if path.startswith('/rounds_schedule2.php?') and 'scheduleTable' in body:
                body = dated(body, self.days)
        except ValueError as exc:
            raise SourceAccessError(str(exc)) from exc
        self.records[key] = self.requests[key]
        return body, key


def notice_text(cache, meta, event, notice):
    require(meta['request']['url'] == f'{BASE}/admin/ajax/event_notices.php?event={event}&customer=24' and
            meta['sha256'] == notice['sha256'], f'Event {event}: another announcement')
    rows = json.loads(cache.verify(notice['source_id'], meta).read())['data']
    require(len(rows) == 1 and rows[0]['noticesboard']['EventID'] == event, f'Event {event}: expected one announcement')
    text = clean(html.unescape(re.sub('<[^>]+>', ' ', rows[0]['noticesboard']['Body'])))
    require(text == notice['text'] and rows[0]['noticesboard']['Date'] == notice['date'], f'Event {event}: the announcement says something else')
    return text


def names_day(text, day, listed=False):
    """Whether an announcement names a day: '11/2' with the weekday it really was, or the weekday alone in a one-day competition."""
    date = dt.date.fromisoformat(day)
    weekday, number = DAYS[date.weekday()], f'{date.day}/{date.month}'
    dates = re.findall(r'\d+/\d+', text)
    return weekday in text and (number in dates if dates else listed)


def check_basis(event, spec, row, matches, text):
    """The reviewed day of each result must be what its basis says the source gives."""
    basis = spec['basis']
    require(basis in BASES and ('notice' in spec) == (basis in ('listing_and_notice', 'notice_by_category')), f'Event {event}: unknown basis')
    days = {part['date'] for part in spec['days']}
    require(all(row['start_date'] <= day <= row['end_date'] for day in days), f'Event {event}: a day outside the competition')
    if basis == 'notice_by_category':
        for part in spec['days']:
            said = re.search(NAMED[part['category']]+r' : ([^:]*)', text)
            require(said and names_day(said[1], part['date']), f"Event {event}: no day announced for {part['category']}")
        return
    require(row['start_date'] == row['end_date'] and days == {row['start_date']}, f'Event {event}: not a one-day competition')
    if basis == 'listing_and_notice':
        require(names_day(text, row['start_date'], listed=True), f'Event {event}: the announcement names another day')
    if basis == 'listing_and_dated_results':
        held = {m['date'] for m in matches.values() if m['event_id'] == row['id']}
        require(held == days, f'Event {event}: its dated results are of other days')


def read_again(importer, evidence, event, as_of):
    """What the collector finds in one competition now, in the form merge_event takes."""
    row, record = dict(importer.data['events']['ttscore-'+event]), importer.coverage['events'][event]
    found = History(evidence)
    found.compact_brackets = record.get('retrieval_mode') in ('compact_brackets_v1', 'compact_brackets_v2')
    found.skip_bracket_byes = record.get('retrieval_mode') == 'compact_brackets_v2'
    found.data['events'] = {row['id']: row}
    found.event(event, as_of=as_of)
    return {'data': found.data, 'coverage': found.coverage, 'requests': evidence.records, 'adapter_sha256': record['adapter_sha256']}


def recover(base, capture, out):
    require(not out.exists() and not any(out.resolve().is_relative_to(p.resolve())
            for p in (base, capture, ROOT/'imports')), 'Use a new staging folder')
    blob = REVIEW.read_bytes()
    require(digest(blob) == SHA, 'Review changed')
    review = json.loads(blob)
    importer = History(SimpleNamespace(records={}))
    restore_base(importer, base)
    coverage, data, requests = importer.coverage, importer.data, importer.client.records
    require('reviewed_dates' not in coverage, 'Already recovered')
    before = {kind: {ident: dict(row) for ident, row in rows.items()} for kind, rows in data.items()}
    order, cache = list(coverage['batch'].get('processed_order', [])), Cache(capture)
    pairs = {(m['date'], frozenset((m['player1_id'], m['player2_id'])), m['games']) for m in data['matches'].values()}
    wanted = {}
    for event, spec in review['events'].items():
        text = ''
        if 'notice' in spec:
            key = spec['notice']['source_id']
            require(key not in requests and cache.index.get(key), f'Event {event}: the announcement is not in the capture folder')
            meta = json.loads(cache.index[key][0].read_bytes())
            text = notice_text(cache, meta, event, spec['notice'])
            requests[key] = meta
        check_basis(event, spec, data['events']['ttscore-'+event], before['matches'], text)
        days, categories = {}, {}
        for part in spec['days']:
            for game in part['games']:
                require(game not in days, f'Game {game} is reviewed twice')
                days[game], categories['ttscore-game-'+game] = part['date'], part['category']
                wanted['ttscore-game-'+game] = part['date']
        old, issues = dict(coverage['events'][event]), [i for i in coverage['issues'] if i['event'] == event]
        solved = [i for i in issues if i.get('game') in days]
        require(len(solved) == len(days) and all(i['reason'].startswith(UNDATED) for i in solved), f'Event {event}: a result was refused for another reason')
        merge_event(importer, read_again(importer, Evidence(cache, requests, days), event, coverage['batch']['as_of']), event)
        require([i for i in coverage['issues'] if i['event'] == event] == [i for i in issues if i not in solved], f'Event {event}: other open questions than before')
        require(coverage['events'][event] == {**old, 'singles': old['singles']+len(days), 'issues': old['issues']-len(days)}, f'Event {event}: more changed than the reviewed results')
        for ident, category in categories.items():
            row = data['matches'].get(ident)
            require(row and row['category'] == category and row['date'] == wanted[ident], f'{ident}: not read as reviewed')
            pair = (row['date'], frozenset((row['player1_id'], row['player2_id'])), row['games'])
            require(pair not in pairs, f'{ident}: held already under another number')
            pairs.add(pair)
    for kind in RESULT_KINDS:
        added = set(data[kind])-set(before[kind])
        require(added == (set(wanted) if kind == 'matches' else set()), f'{kind}: other results than the reviewed ones')
    for kind, rows in before.items():
        for ident, row in rows.items():
            now = dict(data[kind][ident])
            if kind == 'players':  # an older spelling may join the ones already known
                require(set(filter(None, row.get('aliases', '').split('|'))) <= set(filter(None, now.pop('aliases', '').split('|'))), f'{ident}: lost a name')
                row = {k: v for k, v in row.items() if k != 'aliases'}
            require({k: v for k, v in now.items() if v != ''} == row, f'{ident}: changed')
    coverage['batch']['processed_order'] = order  # that is the order of the last refresh, which this is not
    coverage['reviewed_dates'] = review
    shutil.copytree(base, out)
    with contextlib.redirect_stdout(io.StringIO()):
        importer.export(out)
    build(out, ROOT/'data'/'verified_events.json')
    print(f"Added {len(wanted)} singles, {len(data['players'])-len(before['players'])} athletes and {len(data['clubs'])-len(before['clubs'])} clubs.")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ('base', 'capture', 'out'):
        parser.add_argument('--'+name, type=Path, required=True)
    recover(**vars(parser.parse_args()))
