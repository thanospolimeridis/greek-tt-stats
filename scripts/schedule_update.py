#!/usr/bin/env python3
"""Run the site update every week by itself, as a macOS background job. No one starts it or watches it.

    python3 scripts/schedule_update.py show       the job as it would be installed; changes nothing
    python3 scripts/schedule_update.py install    install it: Mondays at 07:30 (--weekday, --hour, --minute)
    python3 scripts/schedule_update.py status     whether it is installed, and the last runs
    python3 scripts/schedule_update.py run        start the installed job now, as the system would
    python3 scripts/schedule_update.py remove     uninstall it

The job is a launchd agent of the logged-in user. At its time it runs

    python3 scripts/update_site.py --publish --notify

in the checkout of `develop`, with this Python. If the Mac is asleep at that time it
runs when the Mac wakes; if the Mac is switched off, that week's run is skipped. Each
run shows a desktop notification, adds one line to capture/update-runs.log and writes
everything it prints to capture/update-site.log.

The first run started by the system makes macOS ask once whether Python may read the
folder the project is in. Use `run` after `install`, while you are at the Mac, to
answer it; an unanswered question would make the unattended run fail.
"""
import argparse
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import refresh  # noqa: E402
from import_csv import ROOT  # noqa: E402

LABEL = 'io.github.greek-tt-stats.weekly-update'
DAYS = ('Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday')
BRANCH = 'develop'


def agent_file():
    return Path.home()/'Library'/'LaunchAgents'/f'{LABEL}.plist'


def develop_checkout(listing):
    """The folder where `develop` is checked out, from `git worktree list --porcelain`; None if nowhere."""
    folder = None
    for line in listing.splitlines():
        if line.startswith('worktree '):
            folder = Path(line[len('worktree '):])
        elif line == f'branch refs/heads/{BRANCH}':
            return folder
    return None


def job(checkout, python, capture, weekday=1, hour=7, minute=30):
    """The launchd job: what runs, where, when and where its output goes."""
    tools = [str(Path(python).parent), '/opt/homebrew/bin', '/usr/local/bin', '/usr/bin', '/bin', '/usr/sbin', '/sbin']
    return {
        'Label': LABEL,
        'ProgramArguments': [str(python), str(Path(checkout)/'scripts'/'update_site.py'), '--publish', '--notify'],
        'WorkingDirectory': str(checkout),
        # git, gh and node are found through PATH; launchd starts jobs with a minimal one.
        'EnvironmentVariables': {'PATH': os.pathsep.join(dict.fromkeys(tools)), 'PYTHONUTF8': '1', 'PYTHONUNBUFFERED': '1'},
        'StartCalendarInterval': {'Weekday': weekday, 'Hour': hour, 'Minute': minute},
        'StandardOutPath': str(Path(capture)/'update-site.log'),
        'StandardErrorPath': str(Path(capture)/'update-site.log'),
        'ProcessType': 'Background',
    }


def make_ready(checkout, python):
    """Bring the develop checkout up to date and confirm its update script accepts what the job passes.

    The job names its options once, at install time. A checkout that is behind would
    run an older script that rejects them, and an unattended run would fail unseen.
    Returns a reason when the checkout is not ready, else None.
    """
    for command in (['git', 'fetch', '--quiet', 'origin', BRANCH], ['git', 'merge', '--quiet', '--ff-only', f'origin/{BRANCH}']):
        done = subprocess.run(command, cwd=checkout, text=True, capture_output=True)
        if done.returncode:
            return f"{' '.join(command)} failed in {checkout}: {done.stderr.strip()}"
    usage = subprocess.run([str(python), str(Path(checkout)/'scripts'/'update_site.py'), '--help'], cwd=checkout, text=True, capture_output=True)
    if usage.returncode or not all(option in usage.stdout for option in ('--publish', '--notify')):
        return f'the update script in {checkout} does not accept --publish --notify; {BRANCH} needs the current scripts first'
    return None


def launchctl(*args):
    return subprocess.run(['launchctl', *args], text=True, capture_output=True)


def domain():
    return f'gui/{os.getuid()}'


def last_runs(path, count=5):
    if not path.exists():
        return []
    lines = [line for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]
    return [json.loads(line) for line in lines[-count:]]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('command', choices=['show', 'install', 'status', 'run', 'remove'])
    parser.add_argument('--weekday', type=int, default=1, choices=range(7), help='0 Sunday, 1 Monday, ... 6 Saturday (default 1)')
    parser.add_argument('--hour', type=int, default=7, choices=range(24))
    parser.add_argument('--minute', type=int, default=30, choices=range(60))
    args = parser.parse_args()
    if sys.platform != 'darwin':
        raise SystemExit('This installs a macOS launchd job. On another system, schedule '
                         '"python3 scripts/update_site.py --publish" with its own scheduler.')
    target = agent_file()
    if args.command in ('show', 'install'):
        listing = subprocess.run(['git', 'worktree', 'list', '--porcelain'], cwd=ROOT, text=True, capture_output=True).stdout
        checkout = develop_checkout(listing)
        if checkout is None:
            raise SystemExit(f'No checkout of {BRANCH} was found. Publishing runs from one: add it with '
                             f'"git worktree add <folder> {BRANCH}" and run this again.')
        definition = job(checkout, sys.executable, refresh.CAPTURE, args.weekday, args.hour, args.minute)
        if args.command == 'show':
            sys.stdout.write(plistlib.dumps(definition).decode())
            return
        problem = make_ready(checkout, sys.executable)
        if problem:
            raise SystemExit(f'Not installed: {problem}')
        target.parent.mkdir(parents=True, exist_ok=True)
        launchctl('bootout', f'{domain()}/{LABEL}')  # an earlier copy, if there is one
        target.write_bytes(plistlib.dumps(definition))
        loaded = launchctl('bootstrap', domain(), str(target))
        if loaded.returncode:
            raise SystemExit(f'The job file was written to {target}, but launchd did not load it: {loaded.stderr.strip()}')
        print(f'Installed: every {DAYS[args.weekday]} at {args.hour:02d}:{args.minute:02d}, in {checkout}.')
        print('Start it once now with "python3 scripts/schedule_update.py run" and answer the macOS question about folder access.')
    elif args.command == 'remove':
        launchctl('bootout', f'{domain()}/{LABEL}')
        existed = target.exists()
        target.unlink(missing_ok=True)
        print('Removed.' if existed else 'It was not installed.')
    elif args.command == 'run':
        started = launchctl('kickstart', f'{domain()}/{LABEL}')
        if started.returncode:
            raise SystemExit(f'Not started: {started.stderr.strip() or "the job is not installed"}')
        print(f'Started. Follow it in {refresh.CAPTURE/"update-site.log"}; a notification shows the outcome.')
    else:
        if not target.exists():
            print('Not installed.')
        else:
            definition = plistlib.loads(target.read_bytes())
            when = definition['StartCalendarInterval']
            state = launchctl('print', f'{domain()}/{LABEL}')
            print(f"Installed: every {DAYS[when['Weekday']]} at {when['Hour']:02d}:{when['Minute']:02d}, in {definition['WorkingDirectory']}"
                  + ('.' if state.returncode == 0 else ', but launchd has not loaded it; run "install" again.'))
        runs = last_runs(refresh.CAPTURE/'update-runs.log')
        print('Last runs:' if runs else 'No run recorded yet.')
        for entry in runs:
            import update_site
            print(f"  {entry.get('at', '?')}  {update_site.describe(entry)}")


if __name__ == '__main__':
    main()
