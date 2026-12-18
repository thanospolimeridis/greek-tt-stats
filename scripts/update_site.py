#!/usr/bin/env python3
"""Check the source for anything new and bring the site up to date, in one command.

    python3 scripts/update_site.py              check; if anything is new, refresh and stage it on develop
    python3 scripts/update_site.py --publish    ... and publish it as a patch release
    python3 scripts/update_site.py --deep       the slower pass: every match sheet is read again
    python3 scripts/update_site.py --publish --notify --weekly 1
                                                as the scheduled job runs it (scripts/schedule_update.py)

One run does this:

1. Only one run at a time: a run that is still going is never taken over, however
   long it lasts (a Mac asleep can stretch one past the next day's start). It waits
   for the network, then puts right what an earlier run left unfinished. A cycle
   that was cut short is dropped, with anything it had half written, because what
   it cached may be what stopped it. A results commit that could not be pushed is
   pushed, and a release that could not be pushed is dropped and cut again later. In the checkout of develop the run then brings the
   checkout up to date and starts again if that changed the scripts.
2. One refresh cycle for yesterday (scripts/refresh.py), always from the start. A
   cycle that finds nothing new writes nothing. Results are pushed on top of work
   another session pushed to develop meanwhile, unless that work changed the same
   files. When the source or the network does not answer, the cycle is tried again
   after a wait.
3. With --publish, every results commit of this job that is on develop and not yet
   public is published as one patch release: the ones this run staged and any an
   earlier run staged and could not publish. Other unreleased work on develop is never
   published this way; while there is some, the results wait with it. The run waits
   for the deploy and confirms that the public site reports the new version. A
   release that reached main and never reached the site is deployed again. When develop
   moved on GitHub while the run waited, what to publish is decided again.

Git and gh commands have time limits; one that runs out counts as trouble with the
network. A gh that is broken (signed out, missing) stops the run and says so.

One competition, ranking list or league table that cannot be taken over is left as
archived and does not hold the rest back. The run reports it once everything else is
staged and published, and then ends as stopped for review. A failed check stops the
run before anything is staged.

Exit status: 0 the site is up to date (updated, or nothing new); 2 a person should
look at something; 3 could not run or failed. The last line printed is a one-line
JSON summary, which is also appended with its time to capture/update-runs.log.
--notify shows the outcome on the desktop: a notification, and a dialog that stays
until it is dismissed when a person is needed. A scheduled run, or one that
publishes, also leaves its status on GitHub (report_to_github), where
.github/workflows/update-watch.yml opens an issue for the owner when a person is
needed or no run has finished for nine days. --weekly N makes a run do nothing once
a run has finished since weekday N began (1 Monday), so a job that starts every day
updates once a week and tries again on the days after a failure.

While the file capture/pause-update exists, a scheduled run (--weekly) does nothing
but say so: scripts/schedule_update.py pause and resume create and remove it, and a
rollback creates it. A run started by hand is not held back by it.
"""
import argparse
import contextlib
import datetime as dt
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import refresh  # noqa: E402
from build import read_version  # noqa: E402
from continue_archive import transient_failure  # noqa: E402
from import_csv import ROOT, DataError  # noqa: E402

SITE = 'https://thanospolimeridis.github.io/greek-tt-stats/'
DEPLOY = 'Validate and publish static archive'
RELEASE_BRANCH = 'develop'
OWN_REFRESH = re.compile(r'Refresh results through \d{4}-\d{2}-\d{2}: ')
OWN_RELEASE = re.compile(r'Release (\d+\.\d+\.\d+)')
RELEASE_FILES = {'VERSION', 'CHANGELOG.md'}
# What Git and GitHub print when the network, not the request, is the problem.
OFFLINE = re.compile(r'Could not resolve host|unable to access|Failed to connect|Connection refused|Operation timed out|'
                     r'Connection reset|Network is unreachable|Could not read from remote|nodename nor servname|timed out')
PAUSE = 'pause-update'  # in the capture folder
# A run that ended in one of these needs no second try in the same week.
FINISHED = ('published', 'staged', 'nothing_new', 'stopped')


class Stop(Exception):
    """The run cannot go on: code 2 needs a person's review, code 3 could not run at all."""

    def __init__(self, code, message, summary=None):
        super().__init__(message)
        self.code, self.summary = code, summary or {}


class Restart(Exception):
    """The checkout received newer scripts: the run starts again so that it uses them."""


RESTARTED = 'GREEK_TT_UPDATE_RESTARTED'


def started(pid):
    """When a process started, as ps tells it (the same text for as long as it runs); None when that cannot be told."""
    # In one locale and time zone, whoever asks: the same process must read the same in every run.
    ps = '/bin/ps' if os.path.exists('/bin/ps') else 'ps'
    try:
        said = subprocess.run([ps, '-o', 'lstart=', '-p', str(pid)], text=True, capture_output=True, timeout=10,
                              env={**os.environ, 'LC_ALL': 'C', 'TZ': 'UTC'})
    except (OSError, subprocess.SubprocessError):
        return None
    return (said.stdout.strip() or None) if said.returncode == 0 else None


@contextlib.contextmanager
def single_run(path, stale_hours=12):
    """Hold a lock file for the run: the number of this process and when it started.

    A lock is taken over when its process is gone, or when its number now belongs to a process that
    started at another time. A run that is still going is never taken over, however long it has lasted:
    on a Mac asleep with the lid shut, a run can outlast the next day's start. Only a lock without a start
    time, written by an older version, is judged by its age instead.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    while True:
        try:
            handle = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            try:
                number, _, since = path.read_text().strip().partition(' ')
                owner = int(number or 0)
                if owner <= 0:  # no number: the run died before it could write one
                    raise ProcessLookupError
                os.kill(owner, 0)
                if since:
                    now = started(owner)
                    if now is not None and now != since:  # the number was given to another process since
                        raise ProcessLookupError
                elif time.time()-path.stat().st_mtime > stale_hours*3600:
                    raise ProcessLookupError
            except (ValueError, ProcessLookupError, FileNotFoundError):
                path.unlink(missing_ok=True)  # stale
                continue
            except PermissionError:
                pass
            raise Stop(3, f'Another update is running (process {owner}); nothing was started', {'retry': True}) from None
    try:
        with os.fdopen(handle, 'w') as lock:
            lock.write(f'{os.getpid()} {started(os.getpid()) or ""}'.strip())
        yield
    finally:
        path.unlink(missing_ok=True)


def unfinished(cycles):
    """Folders of cycles that were started and never staged. A note that cannot be read counts as one."""
    found = []
    for folder in sorted(cycles.glob('*')):
        note = folder/'cycle.json'
        if not note.exists():
            continue
        try:
            staged = json.loads(note.read_text()).get('staged')
        except (OSError, ValueError, AttributeError):
            staged = None
        if not staged:
            found.append(folder)
    return found


def committed(folder):
    """Whether a cycle's results are in the commit checked out here: its plan is the committed one."""
    try:
        note = json.loads((folder/'cycle.json').read_text())
        plan = json.loads(refresh.git('show', 'HEAD:data/import-plan.json'))
    except (OSError, ValueError, AttributeError, DataError):
        return False
    return (plan.get('kind') == 'refresh' and bool(note.get('created_at')) and plan.get('created_at') == note['created_at']
            and plan.get('as_of') == note.get('as_of'))  # a start has whole seconds; two cycles can share one


def drop_unfinished():
    """Settle every cycle that was cut short. Returns what was done, in sentences.

    - A cycle whose results were committed (the run ended in the push, or while it
      waited for GitHub) is finished: it is marked staged and keeps its evidence,
      which the committed results cite. repair() pushes the commit if it is not
      on GitHub yet.
    - Any other such cycle is dropped, with what it had begun to write into the
      published inputs. It is not taken up again: a response it cached may be the
      very thing that stopped it (a page the source served wrongly for a moment),
      and its cutoff is no longer the current one. A new cycle reads everything
      again, and nothing is lost: until its commit, a cycle's results exist nowhere
      but in its own folder.
    A checkout with other changes is left exactly as it is, for a person to look at.
    """
    folders, done = unfinished(refresh.CYCLES), []
    for folder in [f for f in folders if committed(f)]:
        note = json.loads((folder/'cycle.json').read_text())
        refresh.atomic_json(folder/'cycle.json', {**note, 'staged': refresh.git('rev-parse', 'HEAD')})
        refresh.tidy(refresh.Cycle(folder.name, folder=folder))
        folders.remove(folder)
        done.append(f'The cycle through {folder.name}, whose results an earlier run had committed, was marked finished; its evidence is kept.')
    if not folders:
        return done
    changed = refresh.changed_paths()
    if refresh.unexpected([path for path in changed if not path.endswith('.tmp')]):
        return done
    if changed:
        refresh.restore_inputs()
        refresh.git('checkout', 'HEAD', '--', 'data/import-plan.json')
        (ROOT/'data'/'import-plan.json.tmp').unlink(missing_ok=True)
    for folder in folders:
        shutil.rmtree(folder, ignore_errors=True)
    return done+[f"The cycle through {', '.join(folder.name for folder in folders)}, which an earlier run did not finish, was dropped; "
                 'this run reads everything again.']


def checked_through():
    coverage = json.loads((ROOT/'imports'/'provenance.json').read_text(encoding='utf-8'))['coverage']
    return coverage.get('batch', {}).get('as_of', '')


def network_trouble(exc):
    """Whether an error says that the source, GitHub or the network did not answer, and a later try may work."""
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code == 429 or exc.code >= 500
    if isinstance(exc, (refresh.SourceUnavailable, urllib.error.URLError, TimeoutError, ConnectionError)):
        return True
    return isinstance(exc, DataError) and bool(transient_failure(str(exc)) or OFFLINE.search(str(exc)))


def wait_for_network(minutes=10, pause=20):
    """Wait until GitHub answers. A job started as the Mac wakes can run before the network is up."""
    deadline, said = time.monotonic()+minutes*60, ''
    while True:
        try:
            asked = subprocess.run(['git', 'ls-remote', '--heads', 'origin', RELEASE_BRANCH], cwd=ROOT, text=True, capture_output=True, timeout=60)
            if asked.returncode == 0:
                return
            said = asked.stderr.strip()
        except (OSError, subprocess.SubprocessError) as exc:
            said = str(exc)
        if time.monotonic() >= deadline:
            raise Stop(3, f"GitHub could not be reached for {minutes:g} minutes: {(said.splitlines() or ['no answer'])[-1]}", {'retry': True})
        time.sleep(pause)


def commits(span):
    """Commits in a range, oldest first, as (hash, subject)."""
    listing = refresh.git('log', '--reverse', '--format=%H %s', span)
    return [tuple(line.split(' ', 1)) for line in listing.splitlines() if line.strip()]


def touched(commit):
    return set(filter(None, refresh.git('diff-tree', '--no-commit-id', '--name-only', '-r', commit).splitlines()))


def own_refresh(commit, subject):
    """A commit a refresh cycle made: its subject, and nothing but the inputs a refresh may change."""
    return bool(OWN_REFRESH.match(subject)) and not refresh.unexpected(sorted(touched(commit)))


def own_release(commit, subject):
    return bool(OWN_RELEASE.fullmatch(subject)) and touched(commit) <= RELEASE_FILES


def repair():
    """Put right what a run that was cut short left in the checkout of develop. Returns what was done, in sentences.

    - Files a release cut left written and uncommitted are put back.
    - A release this job cut and could not push is dropped; it is cut again when the
      results are published.
    - Results commits this job made and could not push are pushed now, on top of
      whatever reached develop meanwhile.
    Anything else that is only in this checkout was not made by the update, and stops the run.
    """
    done = []
    leftovers = sorted(set(refresh.changed_paths()) & RELEASE_FILES)
    if leftovers:
        refresh.git('checkout', 'HEAD', '--', *leftovers)
        done.append('Files that an interrupted release had left half written were put back.')
    local = commits(f'origin/{RELEASE_BRANCH}..HEAD')
    while local and own_release(*local[-1]):
        version = OWN_RELEASE.fullmatch(local[-1][1])[1]
        if refresh.changed_paths():
            raise Stop(2, f'Release {version} was cut here and never pushed, and the checkout has other changes; nothing was touched')
        if refresh.git('ls-remote', '--tags', 'origin', f'refs/tags/v{version}'):
            raise Stop(2, f'Release {version} is tagged on GitHub but its commit is not on {RELEASE_BRANCH}; nothing was touched')
        subprocess.run(['git', 'tag', '-d', f'v{version}'], cwd=ROOT, capture_output=True)
        refresh.git('reset', '--hard', 'HEAD~1')
        local.pop()
        done.append(f'Release {version}, which an earlier run cut and could not push, was dropped; it is cut again when the results are published.')
    if not local:
        return done
    foreign = [subject for commit, subject in local if not own_refresh(commit, subject)]
    if foreign:
        raise Stop(2, f'The checkout of {RELEASE_BRANCH} holds {len(foreign)} commit(s) that are not on GitHub and that the update '
                      f'did not make (first: "{foreign[0]}"). Push or remove them; nothing was touched')
    if int(refresh.git('rev-list', '--count', f'HEAD..origin/{RELEASE_BRANCH}')):
        base = refresh.git('merge-base', 'HEAD', f'origin/{RELEASE_BRANCH}')
        mine = set(filter(None, refresh.git('diff', '--name-only', base, 'HEAD').splitlines()))
        both = refresh.shared_data(mine, base, f'origin/{RELEASE_BRANCH}')
        if both:
            raise Stop(2, f'The results an earlier run committed change data that newer work on {RELEASE_BRANCH} changed too, '
                          f'first {both[0]}; they are still in this checkout, unpushed')
        try:
            refresh.git('rebase', f'origin/{RELEASE_BRANCH}')
        except DataError:
            subprocess.run(['git', 'rebase', '--abort'], cwd=ROOT, capture_output=True)
            raise Stop(2, f'The results an earlier run committed could not be placed on top of newer work on {RELEASE_BRANCH}; '
                          'they are still in this checkout, unpushed') from None
    refresh.git('push', 'origin', f'HEAD:{RELEASE_BRANCH}')
    done.append(f'The results an earlier run committed and could not push are on {RELEASE_BRANCH} now.')
    return done


def unreleased():
    """What is on develop and not yet public: this job's results commits, and everything else (subjects)."""
    waiting = commits(f'origin/main..origin/{RELEASE_BRANCH}')
    own = [subject for commit, subject in waiting if own_refresh(commit, subject)]
    return own, [subject for commit, subject in waiting if not own_refresh(commit, subject)]


def workflow_runs(commit, name):
    """The runs of the named workflow for a commit; empty while GitHub has none or does not answer. A broken gh stops the run."""
    try:
        runs = refresh.github_runs(commit)
    except DataError as exc:
        raise Stop(2, f'{exc}. The run could not ask GitHub about "{name}" for {commit[:7]}') from None
    return [r for r in runs or [] if r.get('name') == name]


def gh(*args):
    """Ask gh to do something whose outcome the run checks for itself afterwards; never fails the run."""
    try:
        return subprocess.run(['gh', *args], cwd=ROOT, text=True, capture_output=True, timeout=refresh.GH_TIMEOUT).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def pushed(*args, publish=False):
    """git push, with a time limit; a push that runs out of time reads like one the network refused."""
    env = {**os.environ, 'PUBLISH': '1'} if publish else None
    try:
        return subprocess.run(['git', 'push', *args], cwd=ROOT, text=True, capture_output=True, env=env, timeout=refresh.GIT_TIMEOUT)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(['git', 'push', *args], 1, '', f'git push timed out after {refresh.GIT_TIMEOUT:g} seconds')


def wait_for_workflow(commit, name, minutes=30):
    """Wait until the named GitHub workflow has finished for a commit; False if it failed."""
    deadline = time.monotonic()+minutes*60
    while time.monotonic() < deadline:
        runs = workflow_runs(commit, name)
        if runs and all(r['status'] == 'completed' for r in runs):
            return all(r['conclusion'] == 'success' for r in runs)
        time.sleep(20)
    raise Stop(3, f'Timed out waiting for "{name}" on {commit[:7]}{refresh.last_gh_said()}', {'retry': True})


def live_marker():
    """What the public site's version.json says (its version and, in releases after 1.7.1, its totals), or None."""
    try:
        with urllib.request.urlopen(f'{SITE}version.json?t={int(time.time())}', timeout=20) as response:
            marker = json.loads(response.read().decode('utf-8'))
        return marker if isinstance(marker, dict) else None
    except (OSError, ValueError):
        return None


def live_version(attempts=20, pause=15):
    """The version the public site reports; the CDN can lag a deploy by a minute or two."""
    for _ in range(attempts):
        marker = live_marker()
        yield marker.get('version') if marker else None
        time.sleep(pause)


# How much a total on the public site may fall with a release before it is put back. Results fall
# only by records a reviewer accepted; athletes and ranking rows may also fall a little when the
# source's live ranking list loses someone.
LOSS_TOLERANCE = {'players': 0.02, 'rankings': 0.02}


def shrank(before, after, accepted):
    """The totals that fell more than a release may let them, in sentences; empty when none did."""
    if not before or not after or not isinstance(before.get('counts'), dict) or not isinstance(after.get('counts'), dict):
        return []
    found = []
    for kind, was in sorted(before['counts'].items()):
        now = after['counts'].get(kind)
        if not isinstance(was, int) or not isinstance(now, int) or now >= was:
            continue
        allowed = accepted if kind in ('matches', 'doubles', 'fixtures') else 0
        allowed = max(allowed, int(was*LOSS_TOLERANCE.get(kind, 0)))
        if was-now > allowed:
            found.append(f'{kind} fell from {was} to {now}')
    return found


def put_back(version):
    """Put an earlier release back on the public site and confirm it. Returns the version shown."""
    push = pushed('--force', 'origin', f'v{version}^{{commit}}:main', publish=True)
    if push.returncode:
        raise Stop(2, f"Release {version} could not be put back: {(push.stderr.strip().splitlines() or ['no message'])[-1]}")
    for seen in live_version(attempts=40):
        if seen == version:
            return version
    raise Stop(2, f'Release {version} was pushed back to main, but the public site does not show it yet')


def pause_updates(reason):
    paused = refresh.CAPTURE/PAUSE
    paused.parent.mkdir(parents=True, exist_ok=True)
    paused.write_text(f'{reason} ({dt.datetime.now().astimezone().isoformat(timespec="seconds")})\n')


class Moved(Exception):
    """develop moved on GitHub while the run waited to publish; what to publish is decided again."""


def caught_up(head):
    """Bring the checkout up to develop on GitHub when another session pushed there meanwhile. Raises Moved when it did."""
    refresh.git('fetch', 'origin', RELEASE_BRANCH, 'main')
    upstream = refresh.git('rev-parse', f'origin/{RELEASE_BRANCH}')
    if upstream == head:
        return
    try:
        refresh.git('merge-base', '--is-ancestor', head, upstream)
    except DataError:
        return  # not newer work on top of this one: release.py refuses, and a person looks
    refresh.git('merge', '--ff-only', f'origin/{RELEASE_BRANCH}')
    raise Moved(f'{RELEASE_BRANCH} moved on GitHub while the run waited; what to publish is decided again.')


def publish():
    """Cut a patch release of what is staged and publish it. Returns the version once the site reports it."""
    head = refresh.git('rev-parse', 'HEAD')
    before = live_marker()  # what the public site shows now, to compare with after the release
    if not wait_for_workflow(head, refresh.VALIDATION):
        raise Stop(2, f'"{refresh.VALIDATION}" failed for {head[:7]}; the results are on {RELEASE_BRANCH} and were not published')
    caught_up(head)
    try:
        cut = subprocess.run([sys.executable, str(SCRIPTS/'release.py'), 'patch'], cwd=ROOT, text=True, capture_output=True, timeout=300)
    except subprocess.TimeoutExpired:
        raise Stop(3, 'The refresh is staged, but cutting the release took more than five minutes', {'retry': True}) from None
    if cut.returncode:
        raise Stop(2, f'The refresh is staged, but the release was not cut: {(cut.stderr or cut.stdout).strip()}')
    version = read_version(ROOT)
    push = pushed('--atomic', 'origin', RELEASE_BRANCH, f'{RELEASE_BRANCH}:main', f'v{version}', publish=True)
    if push.returncode:
        # The release stays in this checkout; the next run drops it and cuts it again.
        retry = bool(OFFLINE.search(push.stderr))
        raise Stop(3 if retry else 2, f'Release {version} was cut, but its push did not go through: '
                                      f"{(push.stderr.strip().splitlines() or ['no message'])[-1]}", {'retry': retry})
    confirm_deploy(refresh.git('rev-parse', 'HEAD'), version)
    # The last line of defence: the public site must not show less than it did before this release.
    fell = shrank(before, live_marker(), len(refresh.accepted_changes(ROOT/'data'/'accepted-source-changes.json')))
    if fell and before.get('version'):
        put_back(before['version'])
        pause_updates(f'Release {version} was put back to {before["version"]} because {fell[0]}')
        raise Stop(2, f"Release {version} showed less than {before['version']} on the public site ({'; '.join(fell)}). "
                      f"Release {before['version']} was put back automatically and the weekly update is paused. "
                      'Find the cause, then resume with: python3 scripts/schedule_update.py resume')
    return version


def confirm_deploy(commit, version):
    if not wait_for_workflow(commit, DEPLOY):
        raise Stop(2, f'Release {version} was pushed, but its deploy failed; the public site still shows the release before it. '
                      'The next run starts the deploy again.')
    for seen in live_version():
        if seen == version:
            return version
    # GitHub reports the deploy as done; only the site's own cache has not caught up. The next run looks again.
    refresh.say(f'  Release {version} is deployed; the public site did not show it yet within a few minutes.')
    return version


def finish_deploy():
    """A release that reached main without reaching the public site is deployed again. Returns a sentence, or None.

    Only looked at when nothing is waiting to be published: main and develop are the same commit.
    """
    version = read_version(ROOT)
    seen = next(live_version(attempts=1, pause=0))
    if not version or seen is None or seen == version:
        return None  # up to date, or the site cannot be asked right now
    commit = refresh.git('rev-parse', 'origin/main')
    runs = workflow_runs(commit, DEPLOY)
    failed = [r for r in runs if r['status'] == 'completed' and r['conclusion'] != 'success']
    if runs and all(r['status'] == 'completed' for r in runs) and not failed:
        return None  # deployed; the site is only slow to show it
    for run in failed:
        gh('run', 'rerun', str(run['databaseId']))
    if not runs:  # the deploy never started for this release
        gh('workflow', 'run', DEPLOY, '--ref', 'main')
    time.sleep(20 if failed or not runs else 0)
    confirm_deploy(commit, version)
    return f'Release {version} had not reached the public site; it is deployed now.'


def one_cycle(as_of, args, tries=3, wait=10):
    """One refresh cycle, tried again after a wait when the source or the network does not answer."""
    for attempt in range(1, tries+1):
        try:
            if attempt > 1 and unpushed():
                # The try before committed its results and could not push them: settle that first, as a new run would.
                for sentence in drop_unfinished()+repair():
                    refresh.say('  '+sentence)
            return refresh.run(argparse.Namespace(as_of=as_of, recheck_sheets=args.deep, offline=False, no_rankings=False,
                                                  no_standings=False, no_stage=False, always=False, retries=3, retry_wait=10,
                                                  allow_large_change=getattr(args, 'allow_large_change', False)))
        except (DataError, OSError) as exc:
            if not network_trouble(exc):
                raise
            if attempt == tries:
                raise Stop(3, f'The source or the network did not answer in {tries} tries: {exc}', {'as_of': as_of, 'retry': True}) from None
            refresh.say(f'  No answer ({exc}); trying again in {wait:g} minutes ({attempt}/{tries-1}).')
            time.sleep(wait*60)


def unpushed():
    """Whether the checkout of develop holds commits that are not on GitHub."""
    return refresh.git('branch', '--show-current') == RELEASE_BRANCH and int(refresh.git('rev-list', '--count', f'origin/{RELEASE_BRANCH}..HEAD') or 0) > 0


def previous_issues(log):
    """The issue keys of the last run that had any to record, so a run can tell a new problem from one already told."""
    if not log.exists():
        return set()
    for line in reversed(log.read_text(encoding='utf-8').splitlines()):
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict) and 'issue_keys' in entry:
            return set(entry['issue_keys'])
    return set()


def sort_issues(issues, before):
    """Split a cycle's issues into what a person must look at now and what is for information.

    'act': every time (a published result the source changed, a step that failed).
    'once': the first time only (a delisted competition, a ranking list or league table
    the source serves broken). 'retry': only when the previous run had it too (the
    source did not answer for one competition). 'info': never (an unknown club).
    """
    attention, notices = [], []
    for item in issues:
        seen = item['key'] in before
        loud = item['level'] == 'act' or (item['level'] == 'once' and not seen) or (item['level'] == 'retry' and seen)
        (attention if loud else notices).append(item['text'])
    return attention, notices


def update(args):
    """One run. Returns the summary; raises Stop when it cannot finish."""
    wait_for_network()
    refresh.git('fetch', '--tags', 'origin', RELEASE_BRANCH, 'main')
    branch = refresh.git('branch', '--show-current')
    if args.publish and branch != RELEASE_BRANCH:
        raise Stop(3, f'Publishing runs from the checkout of {RELEASE_BRANCH}; this one is on {branch or "no branch"}')
    repaired = drop_unfinished()
    if branch == RELEASE_BRANCH:
        repaired += repair()
        before = refresh.git('rev-parse', 'HEAD')
        refresh.git('merge', '--ff-only', f'origin/{RELEASE_BRANCH}')
        # This process loaded the scripts as they were; what was just merged may have changed them.
        if refresh.git('rev-parse', 'HEAD') != before and not os.environ.get(RESTARTED):
            raise Restart
    for sentence in repaired:
        refresh.say(sentence)
    target = args.as_of or refresh.yesterday()
    summary = {'as_of': target, 'news': [], 'requests': 0}
    if repaired:
        summary['repaired'] = repaired
    attention, staged = [], None
    before = previous_issues(refresh.CAPTURE/'update-runs.log')
    if target <= checked_through():
        refresh.say(f'The archive is already checked through {checked_through()}.')
    else:
        try:
            result = one_cycle(target, args)
        except Stop as stop:
            raise Stop(stop.code, str(stop), {**summary, **stop.summary}) from None
        except DataError as exc:
            raise Stop(2, f'The refresh through {target} stopped: {exc}', summary) from None
        summary.update(news=result.get('news', []), requests=result.get('requests') or 0)
        issues = result.get('issues', [])
        attention, notices = sort_issues(issues, before)
        summary['issue_keys'] = [item['key'] for item in issues]
        if notices:
            summary['notices'] = notices
        staged = result.get('commit') if result['result'] == 'staged' else None
    summary['status'] = 'staged' if staged else 'nothing_new'
    if staged:
        summary['commit'] = staged
    # Publish what is ready: this run's results and any an earlier run staged and could not publish. Another
    # session may push to develop while the run waits for GitHub; then what is ready is decided again.
    for _ in range(3):
        try:
            release_what_is_ready(args, summary, staged, repaired)
            break
        except Moved as moved:
            refresh.say(f'  {moved}')
    else:
        raise Stop(3, f'{RELEASE_BRANCH} kept moving on GitHub while the run waited to publish', {**summary, 'retry': True})
    # What a person has to look at is reported once everything else is staged and published.
    if attention:
        summary['attention'] = attention
        raise Stop(2, ' '.join(attention), summary)
    return summary


def release_what_is_ready(args, summary, staged, repaired):
    """Publish the update's own results on develop when nothing else is waiting there. Fills in the summary."""
    own, other = unreleased() if (args.publish or staged) else ([], [])
    if args.publish and own and other:
        summary.update(status='staged', waiting_for=other)
        refresh.say(f'Staged, not published: {RELEASE_BRANCH} also holds {len(other)} unreleased commit(s) that the update did not make '
                    f'(first: "{other[0]}"). The results are published together with them when you release.')
    elif args.publish and own:
        try:
            summary.update(status='published', version=publish())
        except Stop as stop:
            raise Stop(stop.code, str(stop), {**summary, **stop.summary}) from None
        refresh.say(f"Published as release {summary['version']}: {SITE}")
    elif args.publish and not other:
        deployed = finish_deploy()
        if deployed:
            summary.update(status='published', version=read_version(ROOT), repaired=[*repaired, deployed])
            refresh.say(deployed)
        elif staged and summary['status'] == 'staged':
            # Another session released develop, and these results with it, while the run waited.
            summary.update(status='published', version=read_version(ROOT))
            refresh.say(f"Published with release {summary['version']}, which was cut elsewhere while this run waited.")


def describe(summary):
    """The outcome of a run in one or two plain sentences."""
    status, news = summary.get('status'), '; '.join(summary.get('news') or [])
    notices = summary.get('notices') or []
    note = f" Note: {notices[0]}{f' (+{len(notices)-1} more in the run log)' if len(notices) > 1 else ''}" if notices else ''
    if status == 'published':
        return f"Published as v{summary['version']}: {news or 'results that an earlier run had staged'}.{note}"
    if status == 'staged':
        waiting = summary.get('waiting_for')
        return (f"New results are staged but not published ({news or 'from an earlier run'}): "
                + (f'{len(waiting)} other unreleased commit(s) are waiting on develop.' if waiting else 'publishing was not asked for.')+note)
    if status == 'nothing_new':
        return 'Nothing new at the source. Nothing was changed.'+note
    if status == 'paused':
        return 'Paused: the weekly update did nothing.'
    done = {'published': f" (v{summary.get('version')} was published first)", 'staged': ' (new results were staged first)'}.get(summary.get('done'), '')
    lead = {'stopped': 'Please look', 'failed': 'Failed part-way'}.get(status, 'Could not run')
    again = ' It will be tried again on the next run.' if summary.get('retry') else ''
    return f"{lead}{done}: {summary.get('reason', 'no reason given')}{again}"


def log_run(summary, path=None, now=None):
    """Append the run's summary and its time to the run log: the record of every unattended run."""
    path = path or refresh.CAPTURE/'update-runs.log'
    at = now or dt.datetime.now().astimezone().isoformat(timespec='seconds')
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('a', encoding='utf-8') as log:
            log.write(json.dumps({'at': at, **summary}, ensure_ascii=False, sort_keys=True)+'\n')
    except OSError as exc:  # a full disk, say: the run still leaves its heartbeat and is still told
        print(f'The run could not be added to the run log ({exc}).', file=sys.stderr, flush=True)
        return False
    return True


def state_folder():
    """Where a run leaves its heartbeat: outside the project, so a watchdog can read it whatever happens to the project."""
    return Path(os.environ.get('GREEK_TT_STATE') or Path.home()/'Library'/'Application Support'/'greek-tt-stats')


def heartbeat(summary, folder=None, now=None):
    """Record that a run ended, and when the last one finished its work (scripts/schedule_update.py installs the watchdog)."""
    folder = folder or state_folder()
    try:
        folder.mkdir(parents=True, exist_ok=True)
        at = now or dt.datetime.now().astimezone().isoformat(timespec='seconds')
        (folder/'last-run.json').write_text(json.dumps({'at': at, 'status': summary.get('status')})+'\n')
        if summary.get('status') in FINISHED:
            (folder/'last-ok').write_text(at+'\n')
    except OSError:
        pass  # a heartbeat that cannot be written must not fail the run it reports


# A repository variable on GitHub that holds the outcome of the last scheduled run, for
# .github/workflows/update-watch.yml: it opens an issue, which GitHub e-mails, when a person is needed.
GITHUB_STATUS = 'WEEKLY_UPDATE_STATUS'


def report_to_github(summary, folder=None, now=None):
    """Leave the outcome where GitHub can see it, so that a problem is told even while the Mac is shut or away.

    Only the status, whether the next run tries again by itself, and two times are sent: when this run
    ended and when a run last finished its work.
    Best effort: a report that does not get through is told by GitHub itself, once the last one is too old.
    A test or a trial run, which has its own capture or state folder (GREEK_TT_CAPTURE, GREEK_TT_STATE),
    never reports: the variable is the scheduled job's alone.
    """
    if os.environ.get('GREEK_TT_CAPTURE') or os.environ.get('GREEK_TT_STATE'):
        return False
    folder = folder or state_folder()
    try:
        last_ok = (folder/'last-ok').read_text().strip()
    except OSError:
        last_ok = ''
    at = now or dt.datetime.now().astimezone().isoformat(timespec='seconds')
    value = json.dumps({'at': at, 'status': summary.get('status'), 'retry': bool(summary.get('retry')), 'last_ok': last_ok}, sort_keys=True)
    return gh('variable', 'set', GITHUB_STATUS, '--body', value)


def back_up():
    """Copy the source pages to the backup folder when they changed since the last copy (scripts/backup_capture.py).

    Returns a note when the backup failed. A backup never fails the run, and one that failed
    is made on the next daily start.
    """
    try:
        import backup_capture
        done = backup_capture.when_due(refresh.CAPTURE, state_folder())
    except Exception as exc:  # whatever goes wrong here, the update's own outcome stands
        return f'The backup of the source pages failed; the next daily start tries again: {exc}'
    if done:
        print(done, flush=True)
    return None


def week_done(log, weekday, now=None):
    """Whether a run has finished since the given weekday last began (1 Monday ... 7 Sunday, as launchd counts)."""
    now = now or dt.datetime.now().astimezone()
    start = (now-dt.timedelta(days=(now.weekday()-(weekday-1)) % 7)).replace(hour=0, minute=0, second=0, microsecond=0)
    if not log.exists():
        return False
    for line in reversed(log.read_text(encoding='utf-8').splitlines()):
        try:
            entry = json.loads(line)
            at = dt.datetime.fromisoformat(entry['at'])
        except (ValueError, KeyError, TypeError):
            continue
        if at < start:
            return False
        if entry.get('status') in FINISHED:
            return True
    return False


def stay_awake():
    """Keep the Mac from falling asleep, idle, while this run lasts (macOS); the guard ends with the run.

    Started from here and not by launchd, so the job keeps launching Python, the
    program macOS has allowed into the project folder.
    """
    if sys.platform != 'darwin':
        return None
    try:
        # -i: not idle; -s: not even with the lid shut, while on power (macOS ignores it on battery).
        return subprocess.Popen(['/usr/bin/caffeinate', '-i', '-s', '-w', str(os.getpid())], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return None


def quoted(value):
    return '"'+value.replace('\\', '\\\\').replace('"', '\\"')+'"'


def notify(text, title='Greek TT Archive'):
    """Show a desktop notification on macOS. A machine that cannot show one is not an error."""
    if sys.platform != 'darwin':
        return False
    script = f'display notification {quoted(text[:300])} with title {quoted(title)}'
    try:
        return subprocess.run(['osascript', '-e', script], capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def alert(text, title='Greek TT Archive: the update needs you'):
    """Show a dialog that stays on the screen until it is dismissed, for an outcome a person has to see (macOS)."""
    if sys.platform != 'darwin':
        return False
    script = f'display alert {quoted(title)} message {quoted(text[:900])} as warning giving up after 86400'
    try:
        # Left running on its own: the run ends, the dialog stays.
        subprocess.Popen(['osascript', '-e', script], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return True
    except OSError:
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--publish', action='store_true', help='Publish the results as a patch release when nothing else is waiting')
    parser.add_argument('--deep', action='store_true', help='Read every match sheet again')
    parser.add_argument('--as-of', help='Result cutoff, YYYY-MM-DD (default: yesterday in Athens)')
    parser.add_argument('--notify', action='store_true', help='Show the outcome on the desktop (macOS)')
    parser.add_argument('--allow-large-change', action='store_true',
                        help='Accept a cycle that looks like a fault at the source (a person decided it is real); never in the scheduled job')
    parser.add_argument('--weekly', type=int, choices=range(1, 8), metavar='WEEKDAY',
                        help='Do nothing if a run has finished since this weekday began (1 Monday ... 7 Sunday)')
    args = parser.parse_args()
    if args.as_of:
        try:
            dt.date.fromisoformat(args.as_of)
        except ValueError:
            parser.error('--as-of must be a date, YYYY-MM-DD')
    paused = refresh.CAPTURE/PAUSE
    if args.weekly and paused.exists():
        print(f'The weekly update is paused ({paused} exists); nothing was done. '
              'Resume it with: python3 scripts/schedule_update.py resume', flush=True)
        summary = {'status': 'paused'}
        log_run(summary)
        heartbeat(summary)  # not a finished run: the watchdog speaks up if the pause is forgotten
        if args.notify:
            report_to_github(summary)
        raise SystemExit(0)
    if args.weekly and week_done(refresh.CAPTURE/'update-runs.log', args.weekly):
        print("This week's update has already run; nothing to do.", flush=True)
        failed = back_up()  # one that failed after the run is made now
        if failed:
            print(failed, flush=True)
            if args.notify:
                notify(failed)
        raise SystemExit(0)
    if args.weekly:
        stay_awake()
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
        refresh.say(f"{'Please look' if stop.code == 2 else 'Not run'}: {stop}")
    except DataError as exc:
        summary, code = {'status': 'not_run', 'reason': str(exc), 'retry': network_trouble(exc)}, 3
        refresh.say(f'Not run: {exc}')
    except Exception as exc:  # an unattended run must always leave a record
        summary, code = {'status': 'failed', 'reason': f'{type(exc).__name__}: {exc}'}, 3
        refresh.say(f'Failed: {summary["reason"]}')
    log_run(summary)
    heartbeat(summary)
    if args.notify or args.publish:  # the scheduled job, or a run by hand that publishes in its place
        report_to_github(summary)
    failed = back_up()  # after the run is logged, so the copy holds its line
    if failed:
        refresh.say(failed)
    if args.notify:
        notify(describe({**summary, 'notices': [*(summary.get('notices') or []), failed]} if failed else summary))
        if summary['status'] in ('stopped', 'failed') or (summary['status'] == 'not_run' and not summary.get('retry')):
            alert(describe(summary))
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True), flush=True)
    raise SystemExit(code)


if __name__ == '__main__':
    main()
