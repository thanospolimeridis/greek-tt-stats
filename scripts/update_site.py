#!/usr/bin/env python3
"""Check the source for anything new and bring the site up to date, in one command.

    python3 scripts/update_site.py              check; if anything is new, refresh and stage it on develop
    python3 scripts/update_site.py --publish    ... and publish it as a patch release
    python3 scripts/update_site.py --deep       the slower pass: every match sheet and the latest rankings are read again
    python3 scripts/update_site.py --publish --notify    as a scheduled job runs it (scripts/schedule_update.py)

One run does this, and stops at the first step that has nothing to do:

1. Only one run at a time; a cycle that was interrupted earlier is finished first.
   In the checkout of develop the run first brings the checkout up to date, and
   starts again if that changed the scripts, so it always runs the current ones.
2. One refresh cycle (scripts/refresh.py). When the source shows nothing new, nothing
   is written and the run ends.
3. With --publish, the refresh is published as a patch release, but only when develop
   held nothing unreleased before this run, so a refresh never carries other work to
   the public site. The run then waits for the deploy and confirms that the public
   site reports the new version.

A result the source changed or a failed check stops the run for review before
anything is staged; whatever was already published stays as it is. A ranking list
that was rejected is left out and reported once the rest of the refresh is staged
and published, and the run then ends as stopped for review. --deep reports ranking
lists the source revised after the archive imported them in the same way.

Exit status: 0 the site is up to date (updated, or nothing new); 2 stopped for review;
3 could not run or failed. The last line printed is a one-line JSON summary, which is also
appended with its time to capture/update-runs.log. --notify shows the outcome as a
desktop notification, so a run needs nobody to start it or to watch it.
"""
import argparse
import contextlib
import datetime as dt
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.request

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import import_rankings  # noqa: E402
import ranking_history  # noqa: E402
import refresh  # noqa: E402
from build import read_version  # noqa: E402
from import_csv import ROOT, DataError  # noqa: E402
from ttscore import Client, options  # noqa: E402

SITE = 'https://thanospolimeridis.github.io/greek-tt-stats/'
DEPLOY = 'Validate and publish static archive'
RELEASE_BRANCH = 'develop'


class Stop(Exception):
    """The run cannot go on: code 2 needs a person's review, code 3 could not run at all."""

    def __init__(self, code, message, summary=None):
        super().__init__(message)
        self.code, self.summary = code, summary or {}


class Restart(Exception):
    """The checkout received newer scripts: the run starts again so that it uses them."""


RESTARTED = 'GREEK_TT_UPDATE_RESTARTED'


@contextlib.contextmanager
def single_run(path):
    """Hold a lock file for the run; a lock left by a process that no longer exists is taken over."""
    path.parent.mkdir(parents=True, exist_ok=True)
    while True:
        try:
            handle = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            try:
                owner = int(path.read_text().strip() or 0)
                os.kill(owner, 0)
            except (ValueError, ProcessLookupError, FileNotFoundError):
                path.unlink(missing_ok=True)  # stale
                continue
            except PermissionError:
                pass
            raise Stop(3, f'Another update is running (process {owner}); nothing was started') from None
    try:
        with os.fdopen(handle, 'w') as lock:
            lock.write(str(os.getpid()))
        yield
    finally:
        path.unlink(missing_ok=True)


def unfinished(cycles):
    """The cutoff of a cycle that was started and never staged, or None."""
    for folder in sorted(cycles.glob('*')):
        note = folder/'cycle.json'
        if note.exists() and not json.loads(note.read_text()).get('staged'):
            return folder.name
    return None


def checked_through():
    coverage = json.loads((ROOT/'imports'/'provenance.json').read_text(encoding='utf-8'))['coverage']
    return coverage.get('batch', {}).get('as_of', '')


def wait_for_workflow(commit, name, minutes=30):
    """Wait until the named GitHub workflow has finished for a commit; False if it failed."""
    deadline = time.monotonic()+minutes*60
    while time.monotonic() < deadline:
        listing = subprocess.run(['gh', 'run', 'list', '--commit', commit, '--limit', '10', '--json', 'name,status,conclusion'],
                                 cwd=ROOT, text=True, capture_output=True)
        runs = [r for r in json.loads(listing.stdout or '[]') if r['name'] == name] if listing.returncode == 0 else []
        if runs and all(r['status'] == 'completed' for r in runs):
            return all(r['conclusion'] == 'success' for r in runs)
        time.sleep(20)
    raise Stop(2, f'Timed out waiting for "{name}" on {commit[:7]}')


def live_version(attempts=20, pause=15):
    """The version the public site reports; the CDN can lag a deploy by a minute or two."""
    for _ in range(attempts):
        try:
            with urllib.request.urlopen(f'{SITE}version.json?t={int(time.time())}', timeout=20) as response:
                yield json.loads(response.read().decode('utf-8')).get('version')
        except (OSError, ValueError):
            yield None
        time.sleep(pause)


def publish():
    """Cut a patch release of what is staged and publish it. Returns the version once the site reports it."""
    cut = subprocess.run([sys.executable, str(SCRIPTS/'release.py'), 'patch'], cwd=ROOT, text=True, capture_output=True)
    if cut.returncode:
        raise Stop(2, f'The refresh is staged, but the release was not cut: {(cut.stderr or cut.stdout).strip()}')
    version = read_version(ROOT)
    push = subprocess.run(['git', 'push', '--atomic', 'origin', RELEASE_BRANCH, f'{RELEASE_BRANCH}:main', f'v{version}'],
                          cwd=ROOT, text=True, capture_output=True, env={**os.environ, 'PUBLISH': '1'})
    if push.returncode:
        raise Stop(2, f'Release {version} is cut locally, but the push was refused: {push.stderr.strip()}')
    commit = refresh.git('rev-parse', 'HEAD')
    if not wait_for_workflow(commit, DEPLOY):
        raise Stop(2, f'Release {version} was pushed, but its deploy failed; the public site still shows the release before it')
    for seen in live_version():
        if seen == version:
            return version
    raise Stop(2, f'Release {version} was deployed, but the public site does not report it yet')


def revised_rankings(cache):
    """Ranking lists the source has changed since the archive imported them. One request per category.

    Only the newest list of each category is compared: the source has been seen to
    revise a list in the days after publishing it. A reviewed source exception counts
    as unchanged. Nothing is written; a revised list is taken over with
    import_rankings.py --replace once a person has looked at it.
    """
    history = ranking_history.FOLDER
    manifest = json.loads((history/'provenance.json').read_text(encoding='utf-8'))
    categories = sorted({r['request']['form']['agecategoryid'] for r in manifest['requests'].values()
                         if (r['request'].get('form') or {}).get('agecategoryid')}, key=int)
    exceptions = import_rankings.load_exceptions(import_rankings.EXCEPTIONS)
    client = Client(cache, delay=3)
    selector, _ = client.get('/customer_ranking.php?customer=24')
    names = dict(options(selector, 'agecategoryid'))
    revised = []
    for category in categories:
        if category not in names:
            continue
        try:
            snapshot, found = import_rankings.read_snapshot(client, category, 'latest', exceptions)
        except DataError as exc:
            revised.append(f'{names[category]} (could not be read: {exc})')
            continue
        date = snapshot.coverage['rankings'][-1]['date']
        held = [r for r in import_rankings.read_rows(history/ranking_history.shard_name(date))
                if r['category'] == names[category] and r['date'] == date]
        masked = {item['row'] for item in found}
        if held and import_rankings.comparable(held, masked) != import_rankings.comparable(snapshot.data['rankings'].values(), masked):
            revised.append(f'{names[category]} {date} (--replace {category}:{date})')
    return revised


def describe(summary):
    """The outcome of a run in one or two plain sentences."""
    status, news = summary.get('status'), '; '.join(summary.get('news') or [])
    if status == 'published':
        return f"Published as v{summary['version']}: {news or 'refreshed'}."
    if status == 'staged':
        return f'New results are staged but not published ({news}): other unreleased work is waiting on develop.'
    if status == 'nothing_new':
        return 'Nothing new at the source. Nothing was changed.'
    done = {'published': f" (v{summary.get('version')} was published first)", 'staged': ' (new results were staged first)'}.get(summary.get('done'), '')
    lead = {'stopped': 'Stopped for review', 'failed': 'Failed part-way'}.get(status, 'Could not run')
    return f"{lead}{done}: {summary.get('reason', 'no reason given')}"


def log_run(summary, path=None, now=None):
    """Append the run's summary and its time to the run log: the record of every unattended run."""
    path = path or refresh.CAPTURE/'update-runs.log'
    path.parent.mkdir(parents=True, exist_ok=True)
    at = now or dt.datetime.now().astimezone().isoformat(timespec='seconds')
    with path.open('a', encoding='utf-8') as log:
        log.write(json.dumps({'at': at, **summary}, ensure_ascii=False, sort_keys=True)+'\n')


def notify(text, title='Greek TT Archive'):
    """Show a desktop notification on macOS. A machine that cannot show one is not an error."""
    if sys.platform != 'darwin':
        return False
    quoted = lambda value: '"'+value.replace('\\', '\\\\').replace('"', '\\"')+'"'  # noqa: E731
    script = f'display notification {quoted(text[:300])} with title {quoted(title)}'
    try:
        return subprocess.run(['osascript', '-e', script], capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def update(args):
    """One run. Returns the summary; raises Stop when it cannot finish."""
    refresh.git('fetch', 'origin', RELEASE_BRANCH, 'main')
    branch = refresh.git('branch', '--show-current')
    if args.publish and branch != RELEASE_BRANCH:
        raise Stop(3, f'Publishing runs from the checkout of {RELEASE_BRANCH}; this one is on {branch or "no branch"}')
    if branch == RELEASE_BRANCH:
        before = refresh.git('rev-parse', 'HEAD')
        refresh.git('merge', '--ff-only', f'origin/{RELEASE_BRANCH}')
        # This process loaded the scripts as they were; what was just merged may have changed them.
        if refresh.git('rev-parse', 'HEAD') != before and not os.environ.get(RESTARTED):
            raise Restart
    waiting = int(refresh.git('rev-list', '--count', f'origin/main..origin/{RELEASE_BRANCH}'))
    resumed = unfinished(refresh.CYCLES)
    as_of = resumed or args.as_of or refresh.yesterday()
    summary = {'as_of': as_of}
    if not resumed and as_of <= checked_through():
        refresh.say(f'The archive is already checked through {checked_through()}; nothing to do until a later day.')
        return {**summary, 'status': 'nothing_new'}
    try:
        result = refresh.run(argparse.Namespace(as_of=as_of, recheck_sheets=args.deep, offline=False, no_rankings=False,
                                                no_standings=False, no_stage=False, always=False, retries=3, retry_wait=10))
    except DataError as exc:
        raise Stop(2, f'The refresh through {as_of} stopped: {exc}', summary) from None
    summary.update(requests=result.get('requests'), news=result.get('news', []))
    # Only what this run's importer rejected: an older entry in the history's coverage is not news.
    rejected = [f"{r['category']} {r['date']} ({r['reason']})" for r in result.get('rejected_rankings') or []]
    if rejected:
        summary['rejected_rankings'] = rejected
    if result['result'] != 'staged':
        summary['status'] = 'nothing_new'
    else:
        summary.update(status='staged', commit=result['commit'])
        if args.publish and waiting:
            refresh.say(f'Staged, not published: {RELEASE_BRANCH} already held {waiting} unreleased commit(s) before this refresh. '
                        'They are published together with it when you release.')
        elif args.publish:
            try:
                summary.update(status='published', version=publish())
            except Stop as stop:
                raise Stop(stop.code, str(stop), summary) from None
            refresh.say(f"Published as release {summary['version']}: {SITE}")
    # What a person has to look at is reported once the refresh itself is staged and published.
    review = []
    if rejected:
        review.append('Ranking list(s) rejected and left out of the archive: '+'; '.join(rejected)
                      + '. Review them at the source; each is listed with its reason in the ranking history coverage.')
    if args.deep:
        day = dt.datetime.now(dt.timezone.utc).date().isoformat()
        revised = revised_rankings(refresh.CAPTURE/'rankings'/f'{day}-check'/'cache')
        if revised:
            summary['revised_rankings'] = revised
            review.append('The source revised ranking list(s) the archive already holds: '+'; '.join(revised)
                          + '. Review them, then take each over with scripts/import_rankings.py --replace.')
    if review:
        raise Stop(2, ' '.join(review), summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--publish', action='store_true', help='Publish a refresh as a patch release when nothing else is waiting')
    parser.add_argument('--deep', action='store_true', help='Read every match sheet and the latest ranking lists again')
    parser.add_argument('--as-of', help='Result cutoff, YYYY-MM-DD (default: yesterday in Athens)')
    parser.add_argument('--notify', action='store_true', help='Show the outcome as a desktop notification (macOS)')
    args = parser.parse_args()
    summary, code = {}, 0
    try:
        with single_run(refresh.CAPTURE/'update.lock'):
            summary = update(args)
    except Restart:
        refresh.say('The checkout was brought up to date; starting again with the current scripts.')
        sys.stdout.flush()
        os.execve(sys.executable, [sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]], {**os.environ, RESTARTED: '1'})
    except Stop as stop:
        # What was done before the stop stays in the summary, e.g. a refresh that was staged.
        summary, code = {**stop.summary, 'done': stop.summary.get('status'), 'status': 'stopped' if stop.code == 2 else 'not_run',
                         'reason': str(stop)}, stop.code
        refresh.say(f"{'Stopped for review' if stop.code == 2 else 'Not run'}: {stop}")
    except DataError as exc:
        summary, code = {'status': 'not_run', 'reason': str(exc)}, 3
        refresh.say(f'Not run: {exc}')
    except Exception as exc:  # an unattended run must always leave a record
        summary, code = {'status': 'failed', 'reason': f'{type(exc).__name__}: {exc}'}, 3
        refresh.say(f'Failed: {summary["reason"]}')
    log_run(summary)
    if args.notify:
        notify(describe(summary))
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True), flush=True)
    raise SystemExit(code)


if __name__ == '__main__':
    main()
